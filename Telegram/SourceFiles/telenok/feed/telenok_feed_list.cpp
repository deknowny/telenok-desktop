/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_list.h"

#include "data/data_peer_values.h"
#include "data/data_session.h"
#include "data/data_user.h"
#include "history/history.h"
#include "history/history_item.h"
#include "history/view/history_view_element.h"
#include "history/view/history_view_service_message.h"
#include "history/view/reactions/history_view_reactions_button.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "telenok/feed/telenok_feed_link.h"
#include "telenok/feed/telenok_feed_person.h"
#include "data/data_changes.h"
#include "data/data_channel.h"
#include "ui/ui_utility.h"
#include "ui/chat/chat_style.h"
#include "ui/chat/chat_theme.h"
#include "ui/layers/show.h"
#include "ui/painter.h"
#include "ui/widgets/elastic_scroll.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/labels.h"
#include "window/window_session_controller_link_info.h"
#include "ui/widgets/popup_menu.h"
#include "window/section_widget.h"
#include "window/themes/window_theme.h"
#include "window/window_peer_menu.h"
#include "window/window_session_controller.h"
#include "styles/style_chat.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"

#include <QtNetwork/QNetworkAccessManager>

namespace Telenok::Feed {
namespace {

constexpr auto kReactionsCheckInterval = crl::time(2000);
constexpr auto kPreloadScreens = 2;

[[nodiscard]] QString ReasonText(ReportReason reason) {
	switch (reason) {
	case ReportReason::Spam: return tr::lng_telenok_feed_report_spam(tr::now);
	case ReportReason::Violence:
		return tr::lng_telenok_feed_report_violence(tr::now);
	case ReportReason::Porn: return tr::lng_telenok_feed_report_porn(tr::now);
	case ReportReason::Illegal:
		return tr::lng_telenok_feed_report_illegal(tr::now);
	case ReportReason::Other: return tr::lng_telenok_feed_report_other(tr::now);
	}
	return QString();
}

[[nodiscard]] QString OutcomeText(ReportOutcome outcome) {
	switch (outcome) {
	case ReportOutcome::Sent:
		return tr::lng_telenok_feed_report_sent(tr::now);
	case ReportOutcome::Gone:
		return tr::lng_telenok_feed_report_gone(tr::now);
	case ReportOutcome::TooMany:
		return tr::lng_telenok_feed_report_too_many(tr::now);
	case ReportOutcome::Failed:
		return tr::lng_telenok_feed_report_failed(tr::now);
	}
	return QString();
}

[[nodiscard]] QString WeekText(const MinePage::Week &week) {
	const auto &a = week.activity;
	return tr::lng_telenok_feed_week(
		tr::now,
		lt_posts,
		QString::number(week.posts),
		lt_impressions,
		QString::number(a.impressions),
		lt_readers,
		QString::number(a.readers),
		lt_likes,
		QString::number(a.likes),
		lt_comments,
		QString::number(a.comments));
}

[[nodiscard]] QString ActivityText(const PostActivity &a) {
	return tr::lng_telenok_feed_activity(
		tr::now,
		lt_impressions,
		QString::number(a.impressions),
		lt_readers,
		QString::number(a.readers),
		lt_percent,
		QString::number(a.readThroughPercent()),
		lt_likes,
		QString::number(a.likes),
		lt_comments,
		QString::number(a.comments),
		lt_shares,
		QString::number(a.shares));
}

} // namespace

FeedList::FeedList(
	QWidget *parent,
	not_null<Window::SessionController*> controller,
	not_null<FeedData*> data,
	Fn<void(Tab)> showTab)
: RpWidget(parent)
, _controller(controller)
, _session(&controller->session())
, _data(data)
, _theme(Window::Theme::DefaultChatThemeOn(_themeLifetime))
, _chatStyle(std::make_unique<Ui::ChatStyle>(_session->colorIndicesValue()))
, _scroll(std::make_unique<Ui::ElasticScroll>(this))
, _network(std::make_unique<QNetworkAccessManager>())
, _reactionsTimer([=] { checkReactions(); }) {
	_chatStyle->apply(_theme.get());

	if (_data->tab() == Tab::Mine) {
		_week.create(this, QString(), st::telenokFeedWeek);
		_week->hide();
	}
	const auto openBot = [=](const QString &start) {
		_controller->showPeerByLink(Window::PeerByLinkInfo{
			.usernameOrId = BotUsername(),
			.resolveType = Window::ResolveType::BotStart,
			.startToken = start,
		});
	};
	const auto button = [&](
			object_ptr<Ui::RoundButton> &field,
			rpl::producer<QString> text,
			const style::RoundButton &st,
			Fn<void()> callback) {
		field.create(this, std::move(text), st);
		field->setClickedCallback(std::move(callback));
		field->hide();
	};
	switch (_data->tab()) {
	case Tab::New:
		button(_primary, tr::lng_telenok_feed_connect(), st::defaultActiveButton, [=] {
			openBot(u"connect"_q);
		});
		button(_secondary, tr::lng_telenok_feed_open_following(), st::defaultLightButton, [=] {
			showTab(Tab::Following);
		});
		break;
	case Tab::Following:
		button(_primary, tr::lng_telenok_feed_open_new(), st::defaultActiveButton, [=] {
			showTab(Tab::New);
		});
		break;
	case Tab::Mine:
		button(_primary, tr::lng_telenok_feed_write(), st::defaultActiveButton, [=] {
			openBot(u"post"_q);
		});
		break;
	}

	_content = _scroll->setOwnedWidget(
		object_ptr<Ui::RpWidget>(_scroll.get()));
	_list = Ui::CreateChild<HistoryView::ListWidget>(
		_content.data(),
		_session,
		static_cast<HistoryView::ListDelegate*>(this));
	_list->show();
	_list->heightValue(
	) | rpl::on_next([=] {
		layoutContent();
	}, _list->lifetime());
	_scroll->scrolls(
	) | rpl::on_next([=] {
		updateInnerVisibleArea();
	}, _scroll->lifetime());
	_scroll->setOverscrollBg(QColor(0, 0, 0, 0));
	using Type = Ui::ElasticScroll::OverscrollType;
	_scroll->setOverscrollTypes(Type::Real, Type::Real);
	_list->scrollKeyEvents(
	) | rpl::on_next([=](not_null<QKeyEvent*> e) {
		_scroll->keyPressEvent(e);
	}, _scroll->lifetime());

	_data->state(
	) | rpl::on_next([=](const FeedState &state) {
		refreshWeek();
		refreshPeople();
		refreshEmptyActions();
		crl::on_main(this, [=] {
			checkPreload();
			reportImpressions();
		});
	}, lifetime());
}

void FeedList::refreshEmptyActions() {
	const auto &state = _data->current();
	const auto shown = !state.loading
		&& !state.guest
		&& state.posts.empty()
		&& state.people.empty();
	auto top = height() / 2;
	for (const auto button : { _primary.data(), _secondary.data() }) {
		if (!button) {
			continue;
		}
		button->setVisible(shown);
		if (shown) {
			button->moveToLeft((width() - button->width()) / 2, top);
			button->raise();
			top += button->height() + st::telenokFeedEmptyPadding.top();
		}
	}
}

void FeedList::refreshPeople() {
	const auto &people = _data->current().people;
	auto same = (people.size() == _cards.size());
	for (auto i = 0; same && i != int(people.size()); ++i) {
		same = _cards[i] && (_cards[i]->entry().post.id == people[i].post.id);
	}
	if (same) {
		return;
	}
	for (const auto &card : _cards) {
		delete card.data();
	}
	_cards.clear();
	for (const auto &entry : people) {
		const auto info = entry.info;
		const auto id = entry.post.id;
		const auto card = Ui::CreateChild<PersonCard>(
			_content.data(),
			_network.get(),
			entry,
			[=](bool liked) {
				Link::For(_session)->signal(
					liked ? SignalKind::Like : SignalKind::Unlike,
					info);
			},
			crl::guard(this, [=] {
				Link::For(_session)->signal(SignalKind::NotInterested, info);
				_data->hidePerson(id);
			}));
		card->show();
		card->heightValue(
		) | rpl::on_next([=] {
			layoutContent();
		}, card->lifetime());
		_cards.push_back(card);
	}
	layoutContent();
}

void FeedList::layoutContent() {
	if (!_content || !_list) {
		return;
	}
	const auto width = _scroll->width();
	auto top = 0;
	for (const auto &card : _cards) {
		if (card) {
			if (card->width() != width) {
				card->resizeToWidth(width);
			}
			card->moveToLeft(0, top);
			top += card->height();
		}
	}
	_listTop = top;
	_list->moveToLeft(0, top);
	_content->resize(width, top + _list->height());
}

void FeedList::leaveChannel(not_null<ChannelData*> channel, Post post) {
	const auto info = Link::For(_session)->serverPost(post);
	_session->changes().peerFlagsValue(
		channel,
		Data::PeerUpdate::Flag::ChannelAmIn
	) | rpl::filter([=](const Data::PeerUpdate &) {
		return !channel->amIn();
	}) | rpl::take(1) | rpl::on_next([=](const Data::PeerUpdate &) {
		if (info) {
			Link::For(_session)->signal(SignalKind::Unsubscribe, *info);
		}
		_data->hide(post);
	}, lifetime());
	Window::DeleteAndLeaveHandler(_controller, channel)();
}

FeedList::~FeedList() {
	if (_active) {
		Link::For(_session)->endImpressions();
	}
}

void FeedList::setActive(bool active) {
	if (_active == active) {
		return;
	}
	_active = active;
	if (_active) {
		_reactionsTimer.callEach(kReactionsCheckInterval);
		reportImpressions();
	} else {
		_reactionsTimer.cancel();
		checkReactions();
		Link::For(_session)->endImpressions();
	}
}

void FeedList::refreshWeek() {
	if (!_week) {
		return;
	}
	const auto &state = _data->current();
	const auto text = state.guest
		? tr::lng_telenok_feed_mine_guest(tr::now)
		: state.week
		? WeekText(*state.week)
		: QString();
	_week->setText(text);
	_week->setVisible(!text.isEmpty());
	updateGeometry();
}

void FeedList::resizeEvent(QResizeEvent *e) {
	updateGeometry();
	refreshEmptyActions();
}

void FeedList::updateGeometry() {
	auto top = 0;
	if (_week && !_week->isHidden()) {
		const auto &padding = st::telenokFeedWeekPadding;
		_week->resizeToWidth(width() - padding.left() - padding.right());
		_week->moveToLeft(padding.left(), padding.top());
		top = padding.top() + _week->height() + padding.bottom();
	}
	const auto rect = QRect(0, top, width(), std::max(height() - top, 0));
	_scroll->setGeometry(rect);
	if (rect.isEmpty()) {
		return;
	}
	_list->resizeToWidth(rect.width(), std::max(rect.height() - _listTop, 0));
	layoutContent();
	if (!_viewerRefreshed) {
		_viewerRefreshed = true;
		_list->refreshViewer();
	}
	updateInnerVisibleArea();
}

void FeedList::paintEvent(QPaintEvent *e) {
	auto p = QPainter(this);
	Window::SectionWidget::PaintBackground(
		p,
		_theme.get(),
		QSize(width(), height() * 2),
		e->rect());
}

void FeedList::updateInnerVisibleArea() {
	const auto scrollTop = _scroll->scrollTop();
	_list->setVisibleTopBottom(
		scrollTop - _listTop,
		scrollTop + _scroll->height() - _listTop);
	checkPreload();
	reportImpressions();
}

void FeedList::checkPreload() {
	const auto &state = _data->current();
	if (state.loading || state.exhausted || !_scroll->height()) {
		return;
	}
	const auto left = _scroll->scrollTopMax() - _scroll->scrollTop();
	if (left < kPreloadScreens * _scroll->height()) {
		_data->loadMore();
	}
}

const Post *FeedList::postOf(not_null<HistoryItem*> item) const {
	const auto id = item->fullId();
	for (const auto &post : _data->current().posts) {
		if (ranges::contains(post, id)) {
			return &post;
		}
	}
	return nullptr;
}

void FeedList::reportImpressions() {
	if (!_active || !_list || !_scroll->height()) {
		return;
	}
	const auto &posts = _data->current().posts;
	const auto scrollTop = _scroll->scrollTop();
	const auto screen = _scroll->height();
	auto visible = std::vector<Visibility>();
	for (auto i = 0; i != int(_cards.size()); ++i) {
		const auto card = _cards[i].data();
		if (!card || card->height() <= 0) {
			continue;
		}
		const auto from = std::max(card->y(), scrollTop);
		const auto till = std::min(card->y() + card->height(), scrollTop + screen);
		const auto base = std::min(card->height(), screen);
		if (till > from) {
			visible.push_back({
				.info = card->entry().info,
				.position = i,
				.fraction = double(till - from) / base,
			});
		}
	}
	const auto top = scrollTop - _listTop;
	const auto bottom = top + screen;
	auto heights = std::map<int, std::pair<int, int>>();
	for (auto y = top; y < bottom;) {
		const auto view = _list->lookupItemByY(y);
		if (!view || view->height() <= 0) {
			break;
		}
		const auto id = view->data()->fullId();
		for (auto i = 0; i != int(posts.size()); ++i) {
			if (ranges::contains(posts[i], id)) {
				auto &[shown, total] = heights[i];
				const auto from = std::max(view->y(), top);
				const auto till = std::min(view->y() + view->height(), bottom);
				shown += std::max(till - from, 0);
				total += view->height();
				break;
			}
		}
		const auto next = view->y() + view->height();
		if (next <= y) {
			break;
		}
		y = next;
	}
	for (const auto &[index, value] : heights) {
		const auto &[shown, total] = value;
		const auto base = std::min(total, screen);
		visible.push_back({
			.ids = posts[index],
			.position = int(_cards.size()) + index,
			.fraction = base > 0 ? (double(shown) / base) : 0.,
		});
	}
	Link::For(_session)->updateImpressions(visible);
}

void FeedList::checkReactions() {
	const auto link = Link::For(_session);
	for (const auto &post : _data->current().posts) {
		if (!link->serverPost(post)) {
			continue;
		}
		auto liked = false;
		for (const auto &id : post) {
			if (const auto item = _session->data().message(id)) {
				liked = liked || !item->chosenReactions().empty();
			}
		}
		const auto key = post.front();
		const auto i = _liked.find(key);
		if (i == end(_liked)) {
			_liked.emplace(key, liked);
		} else if (i->second != liked) {
			i->second = liked;
			link->signal(liked ? SignalKind::Like : SignalKind::Unlike, post);
		}
	}
}

HistoryView::Context FeedList::listContext() {
	return HistoryView::Context::ChatPreview;
}

bool FeedList::listScrollTo(int top, bool syntetic) {
	top = std::clamp(top + _listTop, 0, _scroll->scrollTopMax());
	if (_scroll->scrollTop() == top) {
		updateInnerVisibleArea();
		return false;
	}
	_scroll->scrollToY(top);
	return true;
}

void FeedList::listCancelRequest() {
	_list->cancelSelection();
}

void FeedList::listDeleteRequest() {
}

void FeedList::listTryProcessKeyInput(not_null<QKeyEvent*> e) {
}

rpl::producer<Data::MessagesSlice> FeedList::listSource(
		Data::MessagePosition aroundId,
		int limitBefore,
		int limitAfter) {
	return _data->state(
	) | rpl::map([](const FeedState &state) {
		auto result = Data::MessagesSlice();
		for (const auto &post : ranges::views::reverse(state.posts)) {
			for (const auto &id : ranges::views::reverse(post)) {
				result.ids.push_back(id);
			}
		}
		result.skippedBefore = 0;
		result.skippedAfter = 0;
		result.fullCount = int(result.ids.size());
		return result;
	});
}

bool FeedList::listAllowsMultiSelect() {
	return false;
}

bool FeedList::listIsItemGoodForSelection(not_null<HistoryItem*> item) {
	return false;
}

bool FeedList::listIsLessInOrder(
		not_null<HistoryItem*> first,
		not_null<HistoryItem*> second) {
	const auto &posts = _data->current().posts;
	const auto indexOf = [&](not_null<HistoryItem*> item) {
		const auto id = item->fullId();
		for (auto i = 0; i != int(posts.size()); ++i) {
			if (ranges::contains(posts[i], id)) {
				return i;
			}
		}
		return int(posts.size());
	};
	const auto a = indexOf(first);
	const auto b = indexOf(second);
	return (a != b) ? (a < b) : (first->id < second->id);
}

bool FeedList::listInvertedOrder() {
	return true;
}

bool FeedList::listHidesDates() {
	return true;
}

void FeedList::listFillContextMenu(
		not_null<Ui::PopupMenu*> menu,
		HistoryItem *item) {
	const auto post = item ? postOf(item) : nullptr;
	if (!post) {
		return;
	}
	const auto ids = *post;
	const auto link = Link::For(_session);
	const auto show = _controller->uiShow();
	const auto data = _data;
	const auto &state = _data->current();
	const auto activity = state.activity.find(ids.front());
	menu->addSeparator();
	if (activity != end(state.activity)) {
		menu->addAction(ActivityText(activity->second), [] {
		})->setEnabled(false);
	}
	const auto channel = item->history()->peer->asBroadcast();
	if (channel
		&& channel->amIn()
		&& !channel->amCreator()
		&& !channel->hasAdminRights()) {
		menu->addAction(tr::lng_telenok_feed_leave_channel(tr::now), [=] {
			leaveChannel(channel, ids);
		});
	}
	if (_data->tab() != Tab::Mine) {
		menu->addAction(tr::lng_telenok_feed_not_interested(tr::now), [=] {
			Link::For(_session)->signal(SignalKind::NotInterested, ids);
			data->hide(ids);
			show->showToast(tr::lng_telenok_feed_hidden(tr::now));
		});
	}
	if (!link->serverPost(ids)) {
		return;
	}
	const auto report = menu->addAction(
		tr::lng_telenok_feed_report(tr::now),
		[] {});
	const auto reasons = menu->ensureSubmenu(report, st::defaultPopupMenu);
	for (const auto reason : ReportReasons()) {
		reasons->addAction(ReasonText(reason), [=] {
			const auto sent = Link::For(_session)->report(
				ids,
				reason,
				QString(),
				[=](ReportOutcome outcome) {
					show->showToast(OutcomeText(outcome));
				});
			if (sent) {
				data->hide(ids);
			}
		});
	}
}

void FeedList::listSelectionChanged(HistoryView::SelectedItems &&items) {
}

void FeedList::listMarkReadTill(not_null<HistoryItem*> item) {
}

void FeedList::listMarkContentsRead(
		const base::flat_set<not_null<HistoryItem*>> &items) {
}

HistoryView::MessagesBarData FeedList::listMessagesBar(
		const std::vector<not_null<HistoryView::Element*>> &elements,
		bool markLastAsRead) {
	return {};
}

void FeedList::listContentRefreshed() {
}

void FeedList::listUpdateDateLink(
		ClickHandlerPtr &link,
		not_null<HistoryView::Element*> view) {
}

bool FeedList::listElementHideReply(
		not_null<const HistoryView::Element*> view) {
	return false;
}

bool FeedList::listElementShownUnread(
		not_null<const HistoryView::Element*> view) {
	return false;
}

bool FeedList::listIsGoodForAroundPosition(
		not_null<const HistoryView::Element*> view) {
	return view->data()->isRegular();
}

void FeedList::listSendBotCommand(
		const QString &command,
		const FullMsgId &context) {
}

void FeedList::listSearch(const QString &query, const FullMsgId &context) {
}

void FeedList::listHandleViaClick(not_null<UserData*> bot) {
}

not_null<Ui::ChatTheme*> FeedList::listChatTheme() {
	return _theme.get();
}

HistoryView::CopyRestrictionType FeedList::listCopyRestrictionType(
		HistoryItem *item) {
	return HistoryView::CopyRestrictionType::None;
}

HistoryView::CopyRestrictionType FeedList::listCopyMediaRestrictionType(
		not_null<HistoryItem*> item) {
	return HistoryView::CopyRestrictionType::None;
}

HistoryView::CopyRestrictionType FeedList::listSelectRestrictionType() {
	return HistoryView::CopyRestrictionType::None;
}

auto FeedList::listAllowedReactionsValue()
-> rpl::producer<Data::AllowedReactions> {
	return Data::PeerAllowedReactionsValue(
		not_null<PeerData*>(_session->user()));
}

void FeedList::listShowPremiumToast(not_null<DocumentData*> document) {
}

void FeedList::listOpenPhoto(not_null<PhotoData*> photo, FullMsgId context) {
	_controller->openPhoto(photo, { .id = context });
}

void FeedList::listOpenDocument(
		not_null<DocumentData*> document,
		FullMsgId context,
		bool showInMediaView) {
	_controller->openDocument(document, showInMediaView, { .id = context });
}

void FeedList::listPaintEmpty(
		Painter &p,
		const Ui::ChatPaintContext &context) {
	const auto &state = _data->current();
	if (!state.people.empty()) {
		return;
	}
	const auto text = state.loading
		? tr::lng_telenok_feed_loading(tr::now)
		: (_data->tab() == Tab::Mine)
		? (state.guest
			? tr::lng_telenok_feed_mine_guest(tr::now)
			: tr::lng_telenok_feed_empty_mine(tr::now))
		: (_data->tab() == Tab::Following)
		? tr::lng_telenok_feed_empty_following(tr::now)
		: tr::lng_telenok_feed_empty_new(tr::now);
	_emptyText.setText(st::serviceTextStyle, text);
	const auto width = st::telenokFeedEmptyWidth;
	const auto padding = st::telenokFeedEmptyPadding;
	const auto textWidth = width - padding.left() - padding.right();
	const auto height = padding.top()
		+ _emptyText.countHeight(textWidth)
		+ padding.bottom();
	const auto r = QRect(
		(_scroll->width() - width) / 2,
		(_scroll->height() - height) / 3,
		width,
		height);
	HistoryView::ServiceMessagePainter::PaintBubble(p, context.st, r);
	p.setPen(st::msgServiceFg);
	_emptyText.draw(
		p,
		r.x() + padding.left(),
		r.y() + padding.top(),
		textWidth,
		style::al_top);
}

QString FeedList::listElementAuthorRank(
		not_null<const HistoryView::Element*> view) {
	return {};
}

bool FeedList::listElementHideTopicButton(
		not_null<const HistoryView::Element*> view) {
	return true;
}

History *FeedList::listTranslateHistory() {
	return nullptr;
}

void FeedList::listAddTranslatedItems(
		not_null<HistoryView::TranslateTracker*> tracker) {
}

not_null<Window::SessionController*> FeedList::listWindow() {
	return _controller;
}

not_null<QWidget*> FeedList::listEmojiInteractionsParent() {
	return _scroll.get();
}

not_null<const Ui::ChatStyle*> FeedList::listChatStyle() {
	return _chatStyle.get();
}

rpl::producer<bool> FeedList::listChatWideValue() {
	return rpl::single(false);
}

std::unique_ptr<HistoryView::Reactions::Manager>
FeedList::listMakeReactionsManager(
		QWidget *wheelEventsTarget,
		Fn<void(QRect)> update) {
	return std::make_unique<HistoryView::Reactions::Manager>(
		wheelEventsTarget,
		std::move(update));
}

void FeedList::listVisibleAreaUpdated() {
}

std::shared_ptr<Ui::Show> FeedList::listUiShow() {
	return _controller->uiShow();
}

void FeedList::listShowPollResults(
		not_null<PollData*> poll,
		FullMsgId context) {
}

void FeedList::listCancelUploadLayer(not_null<HistoryItem*> item) {
}

bool FeedList::listAnimationsPaused() {
	return false;
}

auto FeedList::listSendingAnimation()
-> Ui::MessageSendingAnimationController* {
	return nullptr;
}

Ui::ChatPaintContext FeedList::listPreparePaintContext(
		Ui::ChatPaintContextArgs &&args) {
	const auto visibleAreaTopLocal = _scroll->mapFromGlobal(
		args.visibleAreaPositionGlobal).y();
	const auto viewport = QRect(
		0,
		args.visibleAreaTop - visibleAreaTopLocal,
		args.visibleAreaWidth,
		_scroll->height());
	const auto area = QRect(
		0,
		args.visibleAreaTop,
		args.visibleAreaWidth,
		args.visibleAreaHeight);
	return args.theme->preparePaintContext(
		_chatStyle.get(),
		viewport,
		area,
		args.clip,
		false);
}

bool FeedList::listMarkingContentRead() {
	return false;
}

bool FeedList::listIgnorePaintEvent(QWidget *w, QPaintEvent *e) {
	return false;
}

bool FeedList::listShowReactPremiumError(
		not_null<HistoryItem*> item,
		const Data::ReactionId &id) {
	return Window::ShowReactPremiumError(_controller, item, id);
}

base::unique_qptr<Ui::PopupMenu> FeedList::listFillSenderUserpicMenu(
		PeerId userpicPeerId) {
	return nullptr;
}

void FeedList::listWindowSetInnerFocus() {
}

bool FeedList::listAllowsDragForward() {
	return false;
}

void FeedList::listLaunchDrag(
		std::unique_ptr<QMimeData> data,
		Fn<void()> finished) {
}

Ui::ElasticScroll *FeedList::listScrollArea() const {
	return _scroll.get();
}

} // namespace Telenok::Feed
