/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/weak_ptr.h"
#include "mtproto/sender.h"

class ChannelData;

namespace Main {
class Session;
} // namespace Main

namespace Telenok::Feed {

// One card: a post's messages (an album's all), oldest first.
using Post = std::vector<FullMsgId>;

struct FeedState {
	std::vector<Post> posts; // Top first.
	bool loading = true;
	bool exhausted = false;
};

// The subscribed channels' latest posts, newest first, read a few
// channels at a time (the most recently active first). Shared by the
// session's windows.
class Subscriptions final : public base::has_weak_ptr {
public:
	explicit Subscriptions(not_null<Main::Session*> session);

	[[nodiscard]] static std::shared_ptr<Subscriptions> For(
		not_null<Main::Session*> session);

	[[nodiscard]] rpl::producer<FeedState> state() const;
	void ensureStarted();
	void loadMore();
	// Reads the channels again; the shown posts stay until it is done.
	void refresh();

private:
	void push();

	bool _started = false;
	bool _refreshing = false;

	const not_null<Main::Session*> _session;
	MTP::Sender _api;
	std::vector<not_null<ChannelData*>> _channels;
	int _next = 0;
	int _pending = 0;
	std::vector<Post> _posts;
	rpl::variable<FeedState> _state;

};

// The feed (OD-340: subscriptions only) without the posts the reader hid.
class FeedData final : public base::has_weak_ptr {
public:
	explicit FeedData(not_null<Main::Session*> session);

	[[nodiscard]] rpl::producer<FeedState> state() const;
	[[nodiscard]] const FeedState &current() const;
	void loadMore();
	void refresh();
	// «Не показывать такое»: out of the feed for good, on this device.
	void hide(const Post &post);

private:
	void combine();
	[[nodiscard]] bool hidden(const Post &post) const;
	void loadHidden();
	void saveHidden();

	const not_null<Main::Session*> _session;
	const std::shared_ptr<Subscriptions> _local;
	FeedState _localState;
	base::flat_set<FullMsgId> _hidden;
	std::vector<FullMsgId> _hiddenOrder;
	rpl::variable<FeedState> _state;
	rpl::lifetime _lifetime;

};

} // namespace Telenok::Feed
