/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QString>

#include <cstdint>
#include <map>
#include <optional>
#include <variant>
#include <vector>

// The feed server's fallback channel (telenok/server README «Запасной канал:
// inline», src/inline.rs): when our HTTPS does not answer and Telegram does,
// the app asks the feed bot with messages.getInlineBotResults and reads the
// answer from the results' message texts. Wire format only, version t1.
namespace Telenok::Feed::Inline {

inline constexpr auto kMaxQueryBytes = 256;
inline constexpr auto kMaxEventParts = 64;
inline constexpr auto kMaxFeedLimit = 50;
inline constexpr auto kMaxInlineCursor = 160;
inline constexpr auto kMaxPayloadBytes = 512 * 1024;
inline constexpr auto kMaxInflatedBytes = 4 * 1024 * 1024;

struct ForYou {
};
struct Topic {
	int32_t id = 0;
};
struct Hashtag {
	QString tag;
};
using Tab = std::variant<ForYou, Topic, Hashtag>;

struct Config {
};
struct FeedPageQuery {
	std::optional<QString> cursor;
	Tab tab;
	std::optional<int> limit;
};
struct EventsPart {
	QString batch;
	int index = 0;
	int count = 0;
	QString data;
};
using Command = std::variant<Config, FeedPageQuery, EventsPart>;

// nullopt when the server would not answer it.
[[nodiscard]] std::optional<QString> Query(const Command &command);
[[nodiscard]] bool IsCursor(const QString &value);

[[nodiscard]] bool IsBase64Url(const QByteArray &value);
[[nodiscard]] bool IsBase64Url(const QString &value);
[[nodiscard]] QByteArray ToBase64Url(const QByteArray &data);
[[nodiscard]] std::optional<QByteArray> FromBase64Url(const QByteArray &text);

// Raw DEFLATE (RFC 1951), as the server's flate2 reads and writes it.
[[nodiscard]] std::optional<QByteArray> Deflate(const QByteArray &data);
[[nodiscard]] std::optional<QByteArray> Inflate(
	const QByteArray &data,
	int maxBytes = kMaxInflatedBytes);
[[nodiscard]] std::optional<QByteArray> Encode(const QByteArray &payload);
[[nodiscard]] std::optional<QByteArray> Decode(
	const QByteArray &text,
	int maxBytes = kMaxInflatedBytes);

struct Chunk {
	int index = 0;
	int count = 0;
	QByteArray slice;

	friend inline bool operator==(const Chunk &, const Chunk &) = default;
};

struct Chunks {
	std::vector<Chunk> chunks;
	std::optional<QString> nextOffset;
};
struct Error {
	QString code; // unavailable, expired, too_large, busy, bad_batch...
};
struct Malformed {
};
using Answer = std::variant<Chunks, Error, Malformed>;

[[nodiscard]] Answer ParseAnswer(
	const std::vector<QString> &texts,
	const QString &nextOffset);

// The chunks of one payload across the answer's pages, joined in order.
class Payload final {
public:
	static constexpr auto kMaxChunks = 256;

	// False when the chunks do not belong together: start again.
	[[nodiscard]] bool add(const std::vector<Chunk> &chunks);
	[[nodiscard]] bool complete() const;
	[[nodiscard]] std::optional<QByteArray> joined() const;
	[[nodiscard]] std::optional<QByteArray> decoded() const;

private:
	std::map<int, QByteArray> _slices;
	std::optional<int> _count;

};

// `t1 feed`: post ids; the app reads the posts with its own session.
struct FeedItem {
	QString id;
	QString account; // channel | user
	int64_t peer = 0; // Bare channel id.
	std::optional<QString> handle;
	int32_t msg = 0;
	double score = 0.;

	[[nodiscard]] bool channelPost() const;

	friend inline bool operator==(const FeedItem &, const FeedItem &) = default;
};
struct FeedPage {
	std::vector<FeedItem> items;
	std::optional<QString> nextCursor; // For GET /v1/feed?cursor=.
	std::optional<QString> next; // For the next `t1 feed <next>`.
};
[[nodiscard]] std::optional<FeedPage> ParseFeedPage(const QByteArray &json);

struct EventsAck {
	int part = 0;
	int parts = 0;
	int have = 0;
};
struct EventsResult {
	int accepted = 0;
	int rejected = 0;
};
using EventsReply = std::variant<EventsAck, EventsResult>;
[[nodiscard]] std::optional<EventsReply> ParseEventsReply(
	const QByteArray &json);

// An events batch cut into `t1 ev` queries.
struct EventsBatch {
	static constexpr auto kMaxParts = 16;

	QString id;
	std::vector<QByteArray> lines;
	std::vector<QString> queries;

	// The first lines of `lines` that fit in maxParts queries (halving
	// until they do); nullopt when not even one line fits.
	[[nodiscard]] static std::optional<EventsBatch> Make(
		const std::vector<QByteArray> &lines,
		const QString &id,
		int maxParts = kMaxParts);
	[[nodiscard]] static QString NewId();
};

// HTTPS first; when it does not answer at all the feed goes through inline
// queries until HTTPS is probed again: 30 s after it failed, then twice as
// long each time, at most 10 minutes. Inline backs off the same way.
class Route final {
public:
	static constexpr auto kFirstRetryMs = 30'000;
	static constexpr auto kMaxRetryMs = 600'000;

	enum class Path {
		Https,
		Inline,
	};

	[[nodiscard]] Path path(int64_t nowMs);
	[[nodiscard]] bool httpsDown() const;
	[[nodiscard]] bool inlineAvailable(int64_t nowMs) const;
	[[nodiscard]] int64_t inlineNotBefore() const;

	void httpsAnswered();
	void httpsUnreachable(int64_t nowMs);
	void inlineAnswered();
	void inlineSilent(int64_t nowMs);

	// Only «no HTTP status at all» is unreachable; a cancel is ours.
	[[nodiscard]] static bool Unreachable(int status, bool canceled);

private:
	bool _httpsDown = false;
	int64_t _httpsRetryDelay = 0;
	int64_t _httpsProbeAt = 0;
	bool _probing = false;
	int64_t _inlineRetryDelay = 0;
	int64_t _inlineNotBefore = 0;

};

// The server answers at most 120 queries a minute a person: a token bucket.
class Budget final {
public:
	explicit Budget(double perMinute = 60., double burst = 20.);

	// Reserves one query's slot: 0 when it may go now, else ms to wait.
	[[nodiscard]] int64_t take(int64_t nowMs);

private:
	double _perMinute = 0.;
	double _burst = 0.;
	double _tokens = 0.;
	std::optional<int64_t> _updatedAt;

};

} // namespace Telenok::Feed::Inline
