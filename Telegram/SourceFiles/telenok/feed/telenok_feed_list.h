/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/object_ptr.h"
#include "base/timer.h"
#include "telenok/feed/telenok_feed_data.h"
#include "ui/rp_widget.h"
#include "ui/text/text.h"

namespace Ui {
class ElasticScroll;
class ChatTheme;
class PopupMenu;
class RoundButton;
} // namespace Ui

class QNetworkAccessManager;
class HistoryItem;

namespace Window {
class SessionController;
} // namespace Window

namespace Telenok::Feed {

class PostCard;
struct CardData;

// One feed's posts as iOS's TelenokFeedPostItem cards: people's posts first
// (the server's data), then the channels' (read from Telegram), one card
// each. A person's post opens Telenok's own thread over the list.
class FeedList final : public Ui::RpWidget {
public:
	FeedList(
		QWidget *parent,
		not_null<Window::SessionController*> controller,
		not_null<FeedData*> data,
		Fn<void(Tab)> showTab);
	~FeedList();

	// The feed hid (another tab, another section): impressions end.
	void setActive(bool active);

private:
	struct Entry {
		Post post; // Empty for a person's post.
		std::optional<PersonEntry> person;
		QPointer<PostCard> card;
	};

	void resizeEvent(QResizeEvent *e) override;
	void paintEvent(QPaintEvent *e) override;

	void refreshEntries();
	void refreshEmptyActions();
	void layoutContent();
	void updateGeometry();
	void checkPreload();
	void reportImpressions();
	void checkReactions();
	void itemChanged(not_null<HistoryItem*> item);
	[[nodiscard]] CardData cardFor(const Entry &entry) const;
	[[nodiscard]] std::vector<not_null<HistoryItem*>> itemsOf(
		const Post &post) const;
	[[nodiscard]] HistoryItem *mainItem(const Post &post) const;
	void addCallbacks(not_null<PostCard*> card, int index);
	void react(int index, const QString &emoji);
	void showMenu(int index, QPoint global);
	void openThread(const PersonEntry &entry, const CardData &card);
	void leaveChannel(not_null<ChannelData*> channel, Post post);

	const not_null<Window::SessionController*> _controller;
	const not_null<Main::Session*> _session;
	const not_null<FeedData*> _data;
	rpl::lifetime _themeLifetime;
	const std::shared_ptr<Ui::ChatTheme> _theme;
	object_ptr<Ui::RoundButton> _primary = { nullptr };
	object_ptr<Ui::RoundButton> _secondary = { nullptr };
	const std::unique_ptr<Ui::ElasticScroll> _scroll;
	const std::unique_ptr<QNetworkAccessManager> _network;
	QPointer<Ui::RpWidget> _content;
	std::vector<Entry> _entries;
	object_ptr<Ui::RpWidget> _thread = { nullptr };
	base::unique_qptr<Ui::PopupMenu> _menu;
	bool _active = false;
	base::Timer _reactionsTimer;
	std::map<FullMsgId, bool> _liked;
	std::map<QString, bool> _personLiked;
	Ui::Text::String _emptyText = { 1 };

};

} // namespace Telenok::Feed
