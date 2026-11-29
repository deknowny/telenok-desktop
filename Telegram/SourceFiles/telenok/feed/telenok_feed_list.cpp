/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_list.h"

#include "api/api_bot.h"
#include "apiwrap.h"
#include "boxes/share_box.h"
#include "core/click_handler_types.h"
#include "data/data_changes.h"
#include "data/data_channel.h"
#include "data/data_media_types.h"
#include "data/data_message_reactions.h"
#include "data/data_photo.h"
#include "data/data_session.h"
#include "history/history.h"
#include "history/history_item.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "telenok/feed/telenok_feed_card.h"
#include "telenok/feed/telenok_feed_link.h"
#include "telenok/feed/telenok_feed_thread.h"
#include "ui/chat/chat_theme.h"
#include "ui/layers/show.h"
#include "ui/painter.h"
#include "ui/ui_utility.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/elastic_scroll.h"
#include "ui/widgets/popup_menu.h"
#include "window/section_widget.h"
#include "window/themes/window_theme.h"
#include "window/window_peer_menu.h"
#include "window/window_session_controller.h"
#include "window/window_session_controller_link_info.h"
#include "styles/style_chat.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"

#include <QtNetwork/QNetworkAccessManager>

namespace Telenok::Feed {
namespace {

constexpr auto kReactionsCheckInterval = crl::time(2000);
constexpr auto kPreloadScreens = 2;

const auto kHeart = QString::fromUtf8("\xe2\x9d\xa4");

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

[[nodiscard]] QString EntryKey(const Post &post, const PersonEntry *person) {
	if (person) {
		return u"p:"_q + person->post.id;
	} else if (post.empty()) {
		return QString();
	}
	return u"m:%1:%2"_q
		.arg(post.front().peer.value)
		.arg(post.front().msg.bare);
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
, _scroll(std::make_unique<Ui::ElasticScroll>(this))
, _network(std::make_unique<QNetworkAccessManager>())
, _reactionsTimer([=] { checkReactions(); }) {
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
		button(_primary, tr::lng_telenok_feed_open_following(), st::defaultLightButton, [=] {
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
	_scroll->scrolls(
	) | rpl::on_next([=] {
		checkPreload();
		reportImpressions();
	}, _scroll->lifetime());
	_scroll->setOverscrollBg(QColor(0, 0, 0, 0));
	using Type = Ui::ElasticScroll::OverscrollType;
	_scroll->setOverscrollTypes(Type::Real, Type::Real);

	_session->data().itemDataChanges(
	) | rpl::on_next([=](not_null<HistoryItem*> item) {
		itemChanged(item);
	}, lifetime());

	_data->state(
	) | rpl::on_next([=](const FeedState &state) {
		refreshEntries();
		refreshEmptyActions();
		crl::on_main(this, [=] {
			checkPreload();
			reportImpressions();
		});
	}, lifetime());
}

FeedList::~FeedList() {
	if (_active) {
		Link::For(_session)->endImpressions();
	}
}

std::vector<not_null<HistoryItem*>> FeedList::itemsOf(
		const Post &post) const {
	auto result = std::vector<not_null<HistoryItem*>>();
	for (const auto &id : post) {
		if (const auto item = _session->data().message(id)) {
			result.push_back(item);
		}
	}
	return result;
}

HistoryItem *FeedList::mainItem(const Post &post) const {
	const auto items = itemsOf(post);
	for (const auto &item : items) {
		if (!item->originalText().text.isEmpty()) {
			return item;
		}
	}
	return items.empty() ? nullptr : items.front().get();
}

CardData FeedList::cardFor(const Entry &entry) const {
	if (entry.person) {
		auto result = CardFromServer(entry.person->post);
		const auto i = _personLiked.find(entry.person->post.id);
		if (i != end(_personLiked) && i->second != entry.person->post.liked) {
			// The reader's like since the page came.
			const auto liked = i->second;
			auto found = false;
			for (auto &reaction : result.reactions) {
				if (reaction.emoji == kHeart) {
					reaction.count = std::max(
						reaction.count + (liked ? 1 : -1),
						0);
					reaction.mine = liked;
					found = true;
				}
			}
			if (!found && liked) {
				result.reactions.push_back({
					.emoji = kHeart,
					.count = 1,
					.mine = true,
				});
			}
			result.reactions.erase(
				ranges::remove_if(result.reactions, [](const auto &r) {
					return !r.count && !r.mine;
				}),
				end(result.reactions));
		}
		return result;
	}
	const auto items = itemsOf(entry.post);
	return items.empty() ? CardData() : CardFromItems(items);
}

void FeedList::refreshEntries() {
	const auto &state = _data->current();
	auto old = base::flat_map<QString, QPointer<PostCard>>();
	for (auto &entry : _entries) {
		const auto key = EntryKey(
			entry.post,
			entry.person ? &*entry.person : nullptr);
		if (entry.card) {
			old.emplace(key, entry.card);
		}
	}
	auto entries = std::vector<Entry>();
	for (const auto &person : state.people) {
		entries.push_back({ .person = person });
	}
	for (const auto &post : state.posts) {
		if (!itemsOf(post).empty()) {
			entries.push_back({ .post = post });
		}
	}
	for (auto i = 0; i != int(entries.size()); ++i) {
		auto &entry = entries[i];
		const auto key = EntryKey(
			entry.post,
			entry.person ? &*entry.person : nullptr);
		const auto j = old.find(key);
		if (j != end(old) && j->second) {
			entry.card = j->second;
			old.erase(j);
			entry.card->setData(cardFor(entry));
		} else {
			entry.card = Ui::CreateChild<PostCard>(
				_content.data(),
				_network.get(),
				cardFor(entry),
				CardCallbacks());
			entry.card->show();
		}
		entry.card->setFirst(i == 0);
	}
	for (const auto &[key, card] : old) {
		delete card.data();
	}
	_entries = std::move(entries);
	for (auto i = 0; i != int(_entries.size()); ++i) {
		addCallbacks(_entries[i].card.data(), i);
	}
	layoutContent();
	update();
}

void FeedList::addCallbacks(not_null<PostCard*> card, int index) {
	const auto weak = QPointer<FeedList>(this);
	const auto &entry = _entries[index];
	if (entry.person) {
		const auto person = *entry.person;
		card->setCallbacks({
			.react = [=](QString) { react(index, QString()); },
			.openComments = [=] {
				if (const auto strong = weak.data()) {
					strong->openThread(person, card->data());
				}
			},
			.menu = [=](QPoint global) { showMenu(index, global); },
		});
		return;
	}
	const auto post = entry.post;
	const auto item = [=]() -> HistoryItem* {
		return weak ? weak->mainItem(post) : nullptr;
	};
	card->setCallbacks({
		.openAuthor = [=] {
			if (const auto main = item()) {
				_controller->showPeerHistory(main->history()->peer);
			}
		},
		.join = [=] {
			if (const auto main = item()) {
				if (const auto channel = main->history()->peer->asChannel()) {
					_session->api().joinChannel(channel);
				}
			}
		},
		.openPicture = [=](int i) {
			const auto &pictures = card->data().pictures;
			if (i >= 0 && i < int(pictures.size()) && pictures[i].photo) {
				_controller->openPhoto(
					pictures[i].photo,
					{ .id = pictures[i].context });
			}
		},
		.react = [=](QString emoji) { react(index, emoji); },
		.openComments = [=] {
			if (const auto main = item()) {
				_controller->showRepliesForMessage(main->history(), main->id);
			}
		},
		.button = [=](int row, int column) {
			if (const auto main = item()) {
				Api::ActivateBotCommand(ClickHandlerContext{
					.itemId = main->fullId(),
					.sessionWindow = base::make_weak(_controller.get()),
					.show = _controller->uiShow(),
				}, row, column);
			}
		},
		.menu = [=](QPoint global) { showMenu(index, global); },
		.open = [=] {
			if (const auto main = item()) {
				_controller->showPeerHistory(
					main->history()->peer,
					Window::SectionShow::Way::Forward,
					main->id);
			}
		},
		// iOS's swipe to share: Telegram's share box for the post.
		.share = [=] {
			if (const auto main = item()) {
				Link::For(_session)->signal(SignalKind::Share, post);
				FastShareMessage(_controller, main);
			}
		},
	});
}

void FeedList::react(int index, const QString &emoji) {
	if (index < 0 || index >= int(_entries.size())) {
		return;
	}
	auto &entry = _entries[index];
	if (entry.person) {
		const auto &post = entry.person->post;
		const auto i = _personLiked.find(post.id);
		const auto liked = !((i != end(_personLiked)) ? i->second : post.liked);
		_personLiked[post.id] = liked;
		Link::For(_session)->signal(
			liked ? SignalKind::Like : SignalKind::Unlike,
			entry.person->info);
		if (entry.card) {
			entry.card->setData(cardFor(entry));
		}
		return;
	}
	const auto main = mainItem(entry.post);
	if (!main || !main->canReact()) {
		return;
	}
	const auto id = emoji.isEmpty()
		? _session->data().reactions().favoriteId()
		: Data::ReactionId{ emoji };
	main->toggleReaction(
		id,
		emoji.isEmpty()
			? HistoryReactionSource::Quick
			: HistoryReactionSource::Existing);
	if (entry.card) {
		entry.card->setData(cardFor(entry));
	}
}

void FeedList::itemChanged(not_null<HistoryItem*> item) {
	const auto id = item->fullId();
	for (auto &entry : _entries) {
		if (!entry.person && ranges::contains(entry.post, id) && entry.card) {
			entry.card->setData(cardFor(entry));
		}
	}
}

void FeedList::showMenu(int index, QPoint global) {
	if (index < 0 || index >= int(_entries.size())) {
		return;
	}
	const auto &entry = _entries[index];
	const auto show = _controller->uiShow();
	const auto data = _data;
	_menu = base::make_unique_q<Ui::PopupMenu>(this, st::defaultPopupMenu);
	if (entry.person) {
		const auto person = *entry.person;
		_menu->addAction(tr::lng_telenok_feed_not_interested(tr::now), [=] {
			Link::For(_session)->signal(SignalKind::NotInterested, person.info);
			data->hidePerson(person.post.id);
			show->showToast(tr::lng_telenok_feed_hidden(tr::now));
		});
		_menu->popup(global);
		return;
	}
	const auto ids = entry.post;
	const auto link = Link::For(_session);
	const auto main = mainItem(ids);
	const auto channel = main ? main->history()->peer->asBroadcast() : nullptr;
	if (channel
		&& channel->amIn()
		&& !channel->amCreator()
		&& !channel->hasAdminRights()) {
		_menu->addAction(tr::lng_telenok_feed_leave_channel(tr::now), [=] {
			leaveChannel(channel, ids);
		});
	}
	if (_data->tab() != Tab::Mine) {
		_menu->addAction(tr::lng_telenok_feed_not_interested(tr::now), [=] {
			Link::For(_session)->signal(SignalKind::NotInterested, ids);
			data->hide(ids);
			show->showToast(tr::lng_telenok_feed_hidden(tr::now));
		});
	}
	if (link->serverPost(ids)) {
		const auto report = _menu->addAction(
			tr::lng_telenok_feed_report(tr::now),
			[] {});
		const auto reasons = _menu->ensureSubmenu(
			report,
			st::defaultPopupMenu);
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
	if (_menu->empty()) {
		_menu = nullptr;
		return;
	}
	_menu->popup(global);
}

void FeedList::openThread(const PersonEntry &entry, const CardData &card) {
	_thread = CreateThreadScreen(this, _network.get(), ThreadDescriptor{
		.card = card,
		.postId = entry.post.id,
		.session = _session,
		.back = crl::guard(this, [=] {
			crl::on_main(this, [=] {
				_thread.destroy();
			});
		}),
	});
	_thread->setGeometry(rect());
	_thread->show();
	_thread->raise();
}

void FeedList::refreshEmptyActions() {
	const auto &state = _data->current();
	const auto shown = !state.loading
		&& !state.guest
		&& _entries.empty();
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

void FeedList::layoutContent() {
	if (!_content) {
		return;
	}
	const auto width = _scroll->width();
	auto top = 0;
	for (const auto &entry : _entries) {
		if (const auto card = entry.card.data()) {
			if (card->width() != width) {
				card->resizeToWidth(width);
			}
			card->moveToLeft(0, top);
			top += card->height();
		}
	}
	_content->resize(width, top + st::telenokCardGap);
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

void FeedList::resizeEvent(QResizeEvent *e) {
	updateGeometry();
	refreshEmptyActions();
	if (_thread) {
		_thread->setGeometry(rect());
	}
}

void FeedList::updateGeometry() {
	_scroll->setGeometry(rect());
	layoutContent();
	reportImpressions();
}

void FeedList::paintEvent(QPaintEvent *e) {
	auto p = Painter(this);
	Window::SectionWidget::PaintBackground(
		p,
		_theme.get(),
		QSize(width(), height() * 2),
		e->rect());
	if (!_entries.empty()) {
		return;
	}
	const auto &state = _data->current();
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
	const auto w = st::telenokFeedEmptyWidth;
	const auto padding = st::telenokFeedEmptyPadding;
	const auto textWidth = w - padding.left() - padding.right();
	const auto h = padding.top()
		+ _emptyText.countHeight(textWidth)
		+ padding.bottom();
	const auto r = QRect((width() - w) / 2, (height() - h) / 3, w, h);
	PainterHighQualityEnabler hq(p);
	p.setPen(Qt::NoPen);
	p.setBrush(st::msgServiceBg);
	p.drawRoundedRect(r, st::telenokCardRadius, st::telenokCardRadius);
	p.setPen(st::msgServiceFg);
	_emptyText.draw(
		p,
		r.x() + padding.left(),
		r.y() + padding.top(),
		textWidth,
		style::al_top);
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

void FeedList::reportImpressions() {
	if (!_active || !_scroll->height()) {
		return;
	}
	const auto scrollTop = _scroll->scrollTop();
	const auto screen = _scroll->height();
	auto visible = std::vector<Visibility>();
	for (auto i = 0; i != int(_entries.size()); ++i) {
		const auto &entry = _entries[i];
		const auto card = entry.card.data();
		if (!card || card->height() <= 0) {
			continue;
		}
		const auto bubble = card->bubbleRect().translated(card->pos());
		const auto from = std::max(bubble.y(), scrollTop);
		const auto till = std::min(
			bubble.y() + bubble.height(),
			scrollTop + screen);
		const auto base = std::min(bubble.height(), screen);
		if (till <= from || base <= 0) {
			continue;
		}
		auto item = Visibility{
			.position = i,
			.fraction = double(till - from) / base,
		};
		if (entry.person) {
			item.info = entry.person->info;
		} else {
			item.ids = entry.post;
		}
		visible.push_back(std::move(item));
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

} // namespace Telenok::Feed
