/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/weak_ptr.h"
#include "mtproto/sender.h"
#include "telenok/feed/telenok_feed_api.h"
#include "telenok/feed/telenok_feed_link.h"

class ChannelData;

namespace Main {
class Session;
} // namespace Main

namespace Telenok::Feed {

enum class Tab {
	New, // The server's picks: channels the person is not in, people's posts.
	Following, // The person's channels alone, newest first.
	Mine, // GET /v1/feed/mine: own posts and what readers did.
};

// One card: a post's messages (an album's all), oldest first.
using Post = std::vector<FullMsgId>;

struct PersonEntry {
	PersonPost post;
	ServerPostInfo info;
};

struct FeedState {
	std::vector<Post> posts; // Top first.
	std::vector<PersonEntry> people; // People's own posts, server order.
	bool loading = true;
	bool exhausted = false;
	bool guest = false;
	std::optional<MinePage::Week> week;
	std::map<FullMsgId, PostActivity> activity;
};

// The subscribed channels' latest posts, newest first, read a few
// channels at a time (the most recently active first). Shared by
// «Новое» and «Подписки» of a session.
class Subscriptions final : public base::has_weak_ptr {
public:
	explicit Subscriptions(not_null<Main::Session*> session);

	[[nodiscard]] static std::shared_ptr<Subscriptions> For(
		not_null<Main::Session*> session);

	[[nodiscard]] rpl::producer<FeedState> state() const;
	void ensureStarted();
	void loadMore();
	void refresh();

private:
	void push();

	bool _started = false;

	const not_null<Main::Session*> _session;
	MTP::Sender _api;
	std::vector<not_null<ChannelData*>> _channels;
	int _next = 0;
	int _pending = 0;
	std::vector<Post> _posts;
	rpl::variable<FeedState> _state;

};

class FeedData final : public base::has_weak_ptr {
public:
	FeedData(not_null<Main::Session*> session, Tab tab);

	[[nodiscard]] Tab tab() const;
	[[nodiscard]] rpl::producer<FeedState> state() const;
	[[nodiscard]] const FeedState &current() const;
	void loadMore();
	void refresh();
	// «Не показывать такое», «Пожаловаться»: out of the feed for good.
	void hide(const Post &post);
	void hidePerson(const QString &postId);
	void setTopic(std::optional<int> topicId);

private:
	void requestServerPage(bool refresh);
	void requestMine();
	void combine();
	[[nodiscard]] bool hidden(const Post &post) const;
	void loadHidden();
	void saveHidden();

	const not_null<Main::Session*> _session;
	const Tab _tab;
	std::shared_ptr<Subscriptions> _local;
	FeedState _localState;
	std::vector<Post> _server;
	std::vector<PersonEntry> _people;
	base::flat_set<QString> _hiddenPeople;
	bool _serverLoading = false;
	int _generation = 0;
	bool _serverExhausted = false;
	FeedState _mine;
	base::flat_set<FullMsgId> _hidden;
	std::vector<FullMsgId> _hiddenOrder;
	rpl::variable<FeedState> _state;
	rpl::lifetime _lifetime;

};

} // namespace Telenok::Feed
