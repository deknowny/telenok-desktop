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
#include <vector>

// What the app tells the feed server about the posts it ranked:
// `POST /v1/events` lines, impressions with their reading time, the queue.
namespace Telenok::Feed {

enum class SignalKind {
	Like,
	Unlike,
	NotInterested,
	UndoNotInterested,
	HideAuthor,
	UnhideAuthor,
	Report,
	Share,
	OpenChannel,
	OpenPost,
	Subscribe,
	Unsubscribe, // Left the post's channel from the feed.
	Vote,
	Expand,
	OpenMedia,
	ExpandComments,
};
[[nodiscard]] QString SignalKindKey(SignalKind kind);
[[nodiscard]] std::vector<SignalKind> SignalKinds();

inline constexpr auto kFeedSurface = "feed";

struct DwellEvent {
	QString postId;
	QString authorId;
	int position = 0;
	QString surface;
	int64_t startedAt = 0;
	int visibleMs = 0;
	double maxFraction = 0.;
	double score = 0.;

	friend inline bool operator==(
		const DwellEvent &,
		const DwellEvent &) = default;
};

[[nodiscard]] QByteArray DwellLine(const DwellEvent &event);
[[nodiscard]] QByteArray SignalLine(
	SignalKind kind,
	const QString &postId,
	const QString &authorId,
	int64_t at);

struct ImpressionPost {
	QString postId;
	QString authorId;
	double score = 0.;

	friend inline bool operator==(
		const ImpressionPost &,
		const ImpressionPost &) = default;
};

// An impression ends when its post leaves the screen and gives one dwell
// line: the time at half visible or more when it reached half, else the
// time at a quarter or more, nothing when it never reached a quarter.
// A quick flick past (under 0.8 s at half) is sent like any other line:
// the server reads it as «not for me».
class DwellTracker final {
public:
	static constexpr auto kVisible = 0.5;
	static constexpr auto kGlimpse = 0.25;
	static constexpr auto kFlickMs = 800;
	static constexpr auto kMaxVisibleMs = 120'000;

	struct Visible {
		ImpressionPost post;
		int position = 0;
		double fraction = 0.; // Of itself or of the screen, the smaller.
	};

	explicit DwellTracker(QString surface = QString::fromLatin1(kFeedSurface));

	// The posts on screen now; one missing from `visible` has left it.
	[[nodiscard]] std::vector<DwellEvent> update(
		const std::vector<Visible> &visible,
		int64_t nowMs);
	// The feed hid: every impression ends.
	[[nodiscard]] std::vector<DwellEvent> endAll(int64_t nowMs);
	[[nodiscard]] int openCount() const;

private:
	struct Open {
		ImpressionPost post;
		int position = 0;
		int64_t startedAt = 0;
		int64_t visibleMs = 0;
		std::optional<int64_t> since;
		int64_t glimpseMs = 0;
		std::optional<int64_t> glimpseSince;
		double maxFraction = 0.;
	};

	[[nodiscard]] std::optional<DwellEvent> updateOne(
		const Visible &item,
		int64_t nowMs);
	[[nodiscard]] std::optional<DwellEvent> line(const Open &value) const;

	QString _surface;
	std::map<QString, Open> _open;

};

// The lines waiting for the server: a batch leaves at kFlushAt lines or
// after a short wait, at most kMaxBatch per call, a batch the server did
// not take goes back to the front, at most kMaxQueue wait.
class Outbox final {
public:
	static constexpr auto kMaxBatch = 500;
	static constexpr auto kFlushAt = 40;
	static constexpr auto kFlushDelayMs = 10'000;
	static constexpr auto kRetryDelayMs = 30'000;
	static constexpr auto kMaxQueue = 2000;

	explicit Outbox(std::vector<QByteArray> lines = {});

	[[nodiscard]] const std::vector<QByteArray> &lines() const;
	[[nodiscard]] bool empty() const;
	[[nodiscard]] bool shouldFlushNow() const;

	void push(const std::vector<QByteArray> &lines);
	[[nodiscard]] std::vector<QByteArray> takeBatch();
	[[nodiscard]] std::vector<QByteArray> take(int count);
	void drop(int count);
	void putBack(const std::vector<QByteArray> &batch);

	enum class Outcome {
		Done, // 2xx, or a 4xx other than 401/429: never worth sending again.
		Unauthorized,
		Retry,
	};
	[[nodiscard]] static Outcome OutcomeFor(int status); // 0: no answer.

	[[nodiscard]] static QByteArray Body(const std::vector<QByteArray> &lines);
	[[nodiscard]] static QByteArray Serialize(
		const std::vector<QByteArray> &lines);
	[[nodiscard]] static std::vector<QByteArray> Deserialize(
		const QByteArray &data);

private:
	void trim();

	std::vector<QByteArray> _lines;

};

} // namespace Telenok::Feed
