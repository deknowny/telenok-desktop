/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/weak_ptr.h"
#include "mtproto/sender.h"
#include "telenok/feed/telenok_feed_standalone.h"

#include <deque>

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

	friend inline bool operator==(
		const FeedState &,
		const FeedState &) = default;
};

// The reader's word on a channel, over the feed's own filter.
enum class ChannelMode {
	Auto,
	All, // Every post of the channel.
	Hidden, // None of its posts.
};

// The subscribed channels' posts, newest first: a day of every channel at
// first, deeper with every loadMore(). What a channel has not read yet keeps
// older posts of the others back, so nothing gets in above the reader. Posts
// that do not read on their own are left out (OD-409). Shared by the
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

	[[nodiscard]] ChannelMode mode(not_null<ChannelData*> channel) const;
	void setMode(not_null<ChannelData*> channel, ChannelMode mode);

private:
	struct Source {
		not_null<ChannelData*> channel;
		std::vector<StandalonePost> posts; // Newest first.
		std::map<int64, StandaloneReason> hidden;
		int read = 0; // Messages, service ones too.
		int64 offset = 0; // The oldest message read, of any kind.
		int judged = 0; // Posts among the newest kProfileMessages.
		TimeId oldest = 0; // The date read down to, 0 when not read yet.
		bool exhausted = false;
	};

	void push();
	void sendRequests();
	void request(int index);
	void received(int index, const std::vector<MsgId> &ids, bool last);
	[[nodiscard]] bool needsMore(const Source &source) const;
	[[nodiscard]] TimeId frontier() const;
	void loadModes();
	void saveModes();

	bool _started = false;
	bool _refreshing = false;

	const not_null<Main::Session*> _session;
	MTP::Sender _api;
	std::vector<Source> _sources;
	std::deque<int> _queue;
	int _pending = 0;
	TimeId _depth = 0; // How far back the channels are read.
	base::flat_map<PeerId, ChannelMode> _modes;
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
