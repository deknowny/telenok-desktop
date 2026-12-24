/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_list.h"

#include "api/api_bot.h"
#include "apiwrap.h"
#include "boxes/report_messages_box.h"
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
#include "telenok/feed/telenok_feed_channel_mode.h"
#include "telenok/feed/telenok_feed_standalone.h"
#include "ui/abstract_button.h"
#include "ui/chat/chat_theme.h"
#include "ui/layers/show.h"
#include "ui/painter.h"
#include "ui/ui_utility.h"
#include "ui/widgets/elastic_scroll.h"
#include "ui/widgets/popup_menu.h"
#include "window/section_widget.h"
#include "window/themes/window_theme.h"
#include "window/window_peer_menu.h"
#include "window/window_session_controller.h"
#include "styles/style_chat.h"
#include "styles/style_media_player.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"

#include <QtNetwork/QNetworkAccessManager>

namespace Telenok::Feed {
namespace {

constexpr auto kPreloadScreens = 2;

[[nodiscard]] FullMsgId EntryKey(const Post &post) {
	return post.empty() ? FullMsgId() : post.front();
}

// Past three posts in a row of one channel the rest is behind this: a service
// pill over the wallpaper, the whole row takes the click.
class MoreRow final : public Ui::AbstractButton {
public:
	MoreRow(QWidget *parent, int count)
	: AbstractButton(parent)
	, _text(tr::lng_telenok_feed_more_from_channel(
		tr::now,
		lt_amount,
		QString::number(count))) {
		setAccessibleName(_text);
		resize(width(), st::telenokFeedMoreHeight);
	}

private:
	void paintEvent(QPaintEvent *e) override {
		auto p = QPainter(this);
		PainterHighQualityEnabler hq(p);
		const auto &font = st::telenokFeedMoreFont;
		const auto w = font->width(_text) + 2 * st::telenokFeedMorePadding;
		const auto h = st::telenokFeedMorePill;
		const auto pill = QRect((width() - w) / 2, (height() - h) / 2, w, h);
		p.setPen(Qt::NoPen);
		p.setBrush(isOver() ? st::msgServiceBgSelected : st::msgServiceBg);
		p.drawRoundedRect(pill, h / 2., h / 2.);
		p.setFont(font);
		p.setPen(st::msgServiceFg);
		p.drawText(pill, _text, style::al_center);
	}

	void onStateChanged(State was, StateChangeSource source) override {
		update();
	}

	const QString _text;

};

} // namespace

FeedList::FeedList(
	QWidget *parent,
	not_null<Window::SessionController*> controller,
	not_null<FeedData*> data)
: RpWidget(parent)
, _controller(controller)
, _session(&controller->session())
, _data(data)
, _theme(Window::Theme::DefaultChatThemeOn(_themeLifetime))
, _scroll(std::make_unique<Ui::ElasticScroll>(this))
, _network(std::make_unique<QNetworkAccessManager>()) {
	_content = _scroll->setOwnedWidget(
		object_ptr<Ui::RpWidget>(_scroll.get()));
	_scroll->scrolls(
	) | rpl::on_next([=] {
		checkPreload();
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
		crl::on_main(this, [=] {
			checkPreload();
		});
	}, lifetime());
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
	const auto items = itemsOf(entry.post);
	return items.empty() ? CardData() : CardFromItems(items);
}

void FeedList::refresh() {
	_scroll->scrollToY(0);
	_data->refresh();
}

void FeedList::refreshEntries() {
	const auto &state = _data->current();
	auto old = base::flat_map<FullMsgId, QPointer<PostCard>>();
	for (auto &entry : _entries) {
		const auto key = EntryKey(entry.post);
		if (entry.card) {
			old.emplace(key, entry.card);
		}
		delete entry.more.data();
	}
	auto posts = std::vector<Post>();
	auto channels = std::vector<uint64>();
	for (const auto &post : state.posts) {
		if (!itemsOf(post).empty()) {
			posts.push_back(post);
			channels.push_back(EntryKey(post).peer.value);
		}
	}
	auto entries = std::vector<Entry>();
	const auto runs = FeedRuns(channels, [&](int index) {
		return _opened.contains(EntryKey(posts[index]));
	});
	for (const auto &run : runs) {
		for (auto i = run.from; i != run.till; ++i) {
			entries.push_back({ .post = posts[i] });
		}
		if (run.folded > 0) {
			auto keys = std::vector<FullMsgId>();
			for (auto i = run.from; i != run.till + run.folded; ++i) {
				keys.push_back(EntryKey(posts[i]));
			}
			addMore(entries.back(), std::move(keys), run.folded);
		}
	}
	for (auto i = 0; i != int(entries.size()); ++i) {
		auto &entry = entries[i];
		const auto key = EntryKey(entry.post);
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

void FeedList::addMore(
		Entry &entry,
		std::vector<FullMsgId> run,
		int count) {
	const auto row = Ui::CreateChild<MoreRow>(_content.data(), count);
	row->setClickedCallback([=] {
		for (const auto &id : run) {
			_opened.emplace(id);
		}
		// The row is deleted with the entries, not inside its own click.
		crl::on_main(this, [=] {
			refreshEntries();
		});
	});
	row->show();
	entry.more = row;
}

void FeedList::addCallbacks(not_null<PostCard*> card, int index) {
	const auto weak = QPointer<FeedList>(this);
	const auto &entry = _entries[index];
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
		if (ranges::contains(entry.post, id) && entry.card) {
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
	const auto ids = entry.post;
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
	if (channel && channel->amIn()) {
		// The reader over the feed's own choice, as in the channel's profile.
		for (const auto &action : ChannelModeActions(channel)) {
			_menu->addAction(
				action.text,
				action.handler,
				action.chosen ? &st::mediaPlayerMenuCheck : nullptr);
		}
	}
	_menu->addAction(tr::lng_telenok_feed_not_interested(tr::now), [=] {
		data->hide(ids);
		show->showToast(tr::lng_telenok_feed_hidden(tr::now));
	});
	if (main && main->suggestReport()) {
		// Telegram's own report, as in the channel itself (OD-340).
		const auto peer = main->history()->peer;
		auto reported = std::vector<MsgId>();
		for (const auto &id : ids) {
			reported.push_back(id.msg);
		}
		_menu->addAction(tr::lng_telenok_feed_report(tr::now), [=] {
			ShowReportMessageBox(show, peer, reported, {});
		});
	}
	if (_menu->empty()) {
		_menu = nullptr;
		return;
	}
	_menu->popup(global);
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
		if (const auto more = entry.more.data()) {
			more->setGeometry(0, top, width, more->height());
			top += more->height();
		}
	}
	_content->resize(width, top + st::telenokCardGap);
}

void FeedList::leaveChannel(not_null<ChannelData*> channel, Post post) {
	_session->changes().peerFlagsValue(
		channel,
		Data::PeerUpdate::Flag::ChannelAmIn
	) | rpl::filter([=](const Data::PeerUpdate &) {
		return !channel->amIn();
	}) | rpl::take(1) | rpl::on_next([=](const Data::PeerUpdate &) {
		_data->hide(post);
	}, lifetime());
	Window::DeleteAndLeaveHandler(_controller, channel)();
}

void FeedList::resizeEvent(QResizeEvent *e) {
	updateGeometry();
}

void FeedList::updateGeometry() {
	_scroll->setGeometry(rect());
	layoutContent();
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
		: tr::lng_telenok_feed_empty_following(tr::now);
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

} // namespace Telenok::Feed
