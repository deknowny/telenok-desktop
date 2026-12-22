/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/unique_qptr.h"
#include "telenok/feed/telenok_feed_data.h"
#include "ui/rp_widget.h"
#include "ui/text/text.h"

namespace Ui {
class ElasticScroll;
class ChatTheme;
class PopupMenu;
} // namespace Ui

class QNetworkAccessManager;
class HistoryItem;

namespace Window {
class SessionController;
} // namespace Window

namespace Telenok::Feed {

class PostCard;
struct CardData;

// The feed's posts, read from Telegram, as iOS's TelenokFeedPostItem cards,
// one card each. Comments open Telegram's own discussion.
class FeedList final : public Ui::RpWidget {
public:
	FeedList(
		QWidget *parent,
		not_null<Window::SessionController*> controller,
		not_null<FeedData*> data);

	void refresh();

private:
	struct Entry {
		Post post;
		QPointer<PostCard> card;
		// «Ещё N от канала» under the card.
		QPointer<Ui::RpWidget> more;
	};

	void resizeEvent(QResizeEvent *e) override;
	void paintEvent(QPaintEvent *e) override;

	void refreshEntries();
	void addMore(Entry &entry, FullMsgId first, int count);
	void layoutContent();
	void updateGeometry();
	void checkPreload();
	void itemChanged(not_null<HistoryItem*> item);
	[[nodiscard]] CardData cardFor(const Entry &entry) const;
	[[nodiscard]] std::vector<not_null<HistoryItem*>> itemsOf(
		const Post &post) const;
	[[nodiscard]] HistoryItem *mainItem(const Post &post) const;
	void addCallbacks(not_null<PostCard*> card, int index);
	void react(int index, const QString &emoji);
	void showMenu(int index, QPoint global);
	void leaveChannel(not_null<ChannelData*> channel, Post post);

	const not_null<Window::SessionController*> _controller;
	const not_null<Main::Session*> _session;
	const not_null<FeedData*> _data;
	rpl::lifetime _themeLifetime;
	const std::shared_ptr<Ui::ChatTheme> _theme;
	const std::unique_ptr<Ui::ElasticScroll> _scroll;
	const std::unique_ptr<QNetworkAccessManager> _network;
	QPointer<Ui::RpWidget> _content;
	std::vector<Entry> _entries;
	// The runs of one channel the reader opened, by the first folded post.
	base::flat_set<FullMsgId> _openedRuns;
	base::unique_qptr<Ui::PopupMenu> _menu;
	Ui::Text::String _emptyText = { 1 };

};

} // namespace Telenok::Feed
