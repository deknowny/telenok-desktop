/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Telenok::Feed {

// The feed's standalone filter (OD-409): a post stays in the feed when it
// reads as a post on its own. All of it is worked out on the device from the
// channel's loaded posts, the chats keep every post. The rules are garvis
// telenok/feed-filter/classify.py's, one for one, and the test runs its
// fixtures.json, as iOS and Android do.

enum class StandaloneMedia {
	None,
	Photo,
	Video,
	Round,
	Gif,
	Sticker,
	Audio,
	Voice,
	File,
	WebPage,
	Poll,
	Other,
};

// Why a post is left out of the feed.
enum class StandaloneReason {
	Autoposter, // The channel posts by machine.
	Fragment, // Does not read on its own.
	Link, // A bare link.
	Digest, // A rubric of headlines.
	Wire, // A one-liner of a channel that posts dozens a day.
};

// One message of a channel, as the filter reads it.
struct StandalonePost {
	int64 id = 0;
	int64 date = 0;
	uint64 groupedId = 0;
	QString text;
	StandaloneMedia media = StandaloneMedia::None;
	bool replyInChannel = false; // To a post of the same channel.
	bool linkEntity = false;
	bool buttons = false;
	bool viaBot = false;
};

// A channel is judged by this many of its newest messages, however many are
// loaded (as iOS): judged by all of them, an autoposter turned plain on
// a deeper page, and its hidden posts came in above those already read.
inline constexpr auto kProfileMessages = 30;

// One channel's posts to leave out, every message of a hidden album. The
// channel is judged by its `judged` newest posts.
[[nodiscard]] std::map<int64, StandaloneReason> StandaloneHidden(
	std::vector<StandalonePost> posts,
	int judged = kProfileMessages);

// A stretch of the feed: the posts [from, till) as they are, then `folded`
// more under one row.
struct FeedRun {
	int from = 0;
	int till = 0;
	int folded = 0;

	friend inline bool operator==(
		const FeedRun &,
		const FeedRun &) = default;
};

// Past three posts in a row of one channel the rest of the run folds, unless
// the reader opened it: a run with any `opened` post stays open, whichever
// posts were hidden from it or came on top since.
[[nodiscard]] std::vector<FeedRun> FeedRuns(
	const std::vector<uint64> &channels,
	const std::function<bool(int)> &opened);

// What a page of a channel's history gave.
struct HistoryPage {
	std::vector<int64> ids; // The messages not read before, newest first.
	int64 offset = 0; // The oldest one read, the next page is asked from it.
	bool exhausted = false;
};

// `ids` are all of the page's messages, service ones too: a page without
// a single post is not the end of the channel.
[[nodiscard]] HistoryPage ReadHistoryPage(
	int64 offset,
	const std::vector<int64> &ids,
	bool last);

} // namespace Telenok::Feed
