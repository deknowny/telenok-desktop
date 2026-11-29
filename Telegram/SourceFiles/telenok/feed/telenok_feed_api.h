/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QString>
#include <QtCore/QStringList>
#include <QtCore/QUrl>

#include <cstdint>
#include <map>
#include <optional>
#include <vector>

// Telenok's feed server (garvis telenok/server, contract openapi.yaml /v1):
// it ranks channel posts, the app shows them as Telegram's own messages read
// with the person's session and tells the server what was read and done.
// The protocol is the iOS client's TelenokFeedProtocol, by meaning.
namespace Telenok::Feed {

inline constexpr auto kPageLimit = 12;
inline constexpr auto kMaxPageLimit = 50;
inline constexpr auto kRequestTimeoutMs = 12000;

[[nodiscard]] QUrl DefaultServer(); // https://api.telenok.me/ (OD-323)
[[nodiscard]] QStringList LegacyServers();
[[nodiscard]] QString DefaultBotUsername(); // telenokapp

// Server times: ISO-8601 in UTC without fractions; unix milliseconds here.
[[nodiscard]] QString FormatDate(int64_t ms);
[[nodiscard]] std::optional<int64_t> ParseDate(const QString &value);

struct HttpRequest {
	QUrl url;
	QByteArray method;
	QByteArray body;
	QString token;
};

[[nodiscard]] std::optional<HttpRequest> FeedRequest(
	const QUrl &server,
	const std::optional<QString> &cursor,
	int limit,
	const QString &token,
	std::optional<int> topicId = std::nullopt);
[[nodiscard]] std::optional<HttpRequest> MineRequest(
	const QUrl &server,
	const std::optional<QString> &cursor,
	int limit,
	const QString &token);
[[nodiscard]] std::optional<HttpRequest> CommentsRequest(
	const QUrl &server,
	const QString &postId,
	const QString &token);
[[nodiscard]] HttpRequest AuthRequest(
	const QUrl &server,
	const QString &initData);
// The body is Outbox::Body of the lines.
[[nodiscard]] HttpRequest EventsRequest(
	const QUrl &server,
	const QByteArray &body,
	const QString &token);
[[nodiscard]] HttpRequest VisualityRequest(
	const QUrl &server,
	double visuality,
	const QString &token);
[[nodiscard]] HttpRequest TopicsProfileRequest(
	const QUrl &server,
	const std::map<int, double> &topics,
	int version,
	const QString &token);
[[nodiscard]] HttpRequest TopicsRequest(
	const QUrl &server,
	const QString &token = QString());

enum class ReportReason {
	Spam,
	Violence,
	Porn,
	Illegal,
	Other,
};
[[nodiscard]] QString ReportReasonKey(ReportReason reason);
[[nodiscard]] std::vector<ReportReason> ReportReasons();

// With the reader's token, or as a guest with the installation id.
[[nodiscard]] std::optional<HttpRequest> ReportRequest(
	const QUrl &server,
	const QString &postId,
	ReportReason reason,
	const QString &comment,
	const QString &token,
	const QString &install);

enum class ReportOutcome {
	Sent, // Received, or reported by this reader before.
	Gone, // 404 post_not_found.
	TooMany, // 429.
	Failed,
};
[[nodiscard]] ReportOutcome ReportOutcomeFor(
	int status,
	const QByteArray &body);

// 16..64 of [A-Za-z0-9_-], the server's valid_install.
[[nodiscard]] bool IsValidInstall(const QString &value);
[[nodiscard]] QString NewInstallId();

// The signed `tgWebAppData` of a requestWebView answer, decoded once,
// exactly Telegram.WebApp.initData; nullopt when it is not signed.
[[nodiscard]] std::optional<QString> InitDataFromWebViewUrl(
	const QString &url);

struct Author {
	QString id;
	QString account; // channel; user and the editors' posts: server data.
	std::optional<int64_t> tgId; // Bare id, without -100.
	QString handle;
	QString name;
	QString initials;
	double hue = 0.;

	[[nodiscard]] bool person() const;

	friend inline bool operator==(const Author &, const Author &) = default;
};

struct ServerImage {
	QString url;
	int width = 0;
	int height = 0;

	[[nodiscard]] double aspect() const; // 1 when unknown.
	[[nodiscard]] QUrl resolved(const QUrl &server) const;

	friend inline bool operator==(
		const ServerImage &,
		const ServerImage &) = default;
};

struct ServerStats {
	int likes = 0;
	int comments = 0;
	int views = 0;

	friend inline bool operator==(
		const ServerStats &,
		const ServerStats &) = default;
};

// The text's formatting as the server keeps it (bold, italic, spoiler, url…).
struct TextEntity {
	QString kind;
	int offset = 0;
	int length = 0;
	QString url;

	friend inline bool operator==(
		const TextEntity &,
		const TextEntity &) = default;
};

// One of a post's inline buttons: url | web_app | login_url | copy | callback.
struct PostButton {
	QString text;
	QString kind;
	QString url;
	QString value;

	friend inline bool operator==(
		const PostButton &,
		const PostButton &) = default;
};

// Who wrote a comment of Telenok's own thread, or a post's top commenter.
struct CommentAuthor {
	int64_t id = 0;
	QString kind; // user | ...
	QString name;
	QString username;
	double hue = 0.;
	QString avatarUrl;

	// Telegram's colour, 0…6.
	[[nodiscard]] int colorIndex() const;

	friend inline bool operator==(
		const CommentAuthor &,
		const CommentAuthor &) = default;
};

// What a card of the server's data shows besides the text and pictures
// (iOS TelenokFeedPersonAdapter).
struct PostExtras {
	std::vector<TextEntity> entities;
	QString forwardName; // «Переслано из …».
	bool edited = false;
	std::vector<std::vector<PostButton>> buttons;
	std::optional<int> peerColor; // The channel's name colour preset.
	bool verified = false;
	std::vector<CommentAuthor> commenters;
	bool appThread = false; // Telenok's own thread, not a discussion group.
	bool discussion = false;

	friend inline bool operator==(
		const PostExtras &,
		const PostExtras &) = default;
};

struct ServerPost {
	QString id;
	Author author;
	int64_t channelMessageId = 0;
	double score = 0.; // Logged with dwell, never shown.
	QString text;
	std::optional<int64_t> publishedAt;
	std::vector<ServerImage> images; // A photo, an album, a poster.
	ServerStats stats;
	bool liked = false;
	std::vector<std::pair<QString, int>> reactions; // Emoji, count.
	PostExtras extras;

	[[nodiscard]] std::optional<int32_t> messageId() const;
	// A person's own post: drawn from these fields, never read from Telegram.
	[[nodiscard]] bool personPost() const;
	[[nodiscard]] bool channelPost() const;

	friend inline bool operator==(
		const ServerPost &,
		const ServerPost &) = default;
};

// A person's own post (author.account user): no Telegram message behind it,
// the card is the server's data.
struct PersonPost {
	QString id;
	QString authorId;
	QString name;
	QString handle; // Without @, may be empty.
	std::optional<int64_t> tgId;
	QString initials;
	double hue = 0.;
	QString text;
	std::vector<ServerImage> images;
	std::optional<int64_t> publishedAt;
	ServerStats stats;
	bool liked = false;
	std::vector<std::pair<QString, int>> reactions;
	double score = 0.;
	PostExtras extras;
	bool editorial = false; // Telenok's own post: the verified mark.
	bool channel = false; // A channel's post read as data (a guest).

	// Telegram's colour of the author: the channel's preset when known,
	// else a person's tg_id % 7, else the server's hue.
	[[nodiscard]] int colorIndex() const;

	[[nodiscard]] static std::optional<PersonPost> From(const ServerPost &post);
	// Any post as server data: a guest reads channel posts this way too.
	[[nodiscard]] static PersonPost FromAny(const ServerPost &post);
	[[nodiscard]] bool empty() const;

	friend inline bool operator==(
		const PersonPost &,
		const PersonPost &) = default;
};

struct FeedPage {
	std::vector<ServerPost> items;
	std::optional<QString> nextCursor;
};
// A post the app cannot read is left out, not the whole page.
[[nodiscard]] std::optional<FeedPage> ParseFeedPage(const QByteArray &json);

struct PostActivity {
	int impressions = 0;
	int readers = 0;
	int readThrough = 0;
	int likes = 0;
	int comments = 0;
	int channelOpens = 0;
	int shares = 0;
	int showLess = 0;

	[[nodiscard]] int readThroughPercent() const;

	friend inline bool operator==(
		const PostActivity &,
		const PostActivity &) = default;
};

struct MinePage {
	struct Item {
		ServerPost post;
		PostActivity activity;
	};
	struct Week {
		int days = 0;
		int posts = 0;
		PostActivity activity;
	};
	struct Empty {
		QString kind; // guest | no_posts
		QString text;
	};
	std::vector<Item> items;
	std::optional<QString> nextCursor;
	std::optional<Week> week;
	std::optional<Empty> empty;
};
[[nodiscard]] std::optional<MinePage> ParseMinePage(const QByteArray &json);

struct TopicOrder {
	struct Topic {
		int id = 0;
		QString label;
		bool mine = false;
		QStringList terms;
	};
	std::vector<Topic> topics;

	// Chips in the reader's order: a chip takes the place of the first
	// topic whose label or terms name it, the rest keep their order after.
	[[nodiscard]] QStringList order(const QStringList &chips) const;
};
[[nodiscard]] std::optional<TopicOrder> ParseTopicOrder(const QByteArray &json);

struct CommentScore {
	double score = 0.;
	bool folded = false;

	friend inline bool operator==(
		const CommentScore &,
		const CommentScore &) = default;
};

struct CommentsPage {
	struct Comment {
		int64_t messageId = 0;
		std::optional<int64_t> replyTo;
		double score = 0.;
		bool folded = false;
		// Telenok's own thread (`thread` = `telenok`): the comment itself.
		QString text;
		std::optional<int64_t> date; // Unix ms.
		std::optional<CommentAuthor> author;
		bool own = false; // The signed-in reader wrote it.
		int reactions = 0;
	};
	QString postId;
	int count = 0;
	std::vector<Comment> comments;
	QString thread; // telenok | telegram
	bool canComment = false;
	bool canHide = false;

	[[nodiscard]] bool own() const; // Telenok's own thread.
	[[nodiscard]] std::map<int32_t, CommentScore> scores() const;
};
[[nodiscard]] std::optional<CommentsPage> ParseCommentsPage(
	const QByteArray &json);
// POST /v1/posts/{id}/comments answers with the new comment alone.
[[nodiscard]] std::optional<CommentsPage::Comment> ParseNewComment(
	const QByteArray &json);

// Telenok's own thread: the writer's name from the app's Telegram session.
[[nodiscard]] std::optional<HttpRequest> NewCommentRequest(
	const QUrl &server,
	const QString &postId,
	const QString &text,
	std::optional<int64_t> replyTo,
	const QString &firstName,
	const QString &lastName,
	const QString &username,
	const QString &token);
// The writer deletes their comment, the post's author hides another's.
[[nodiscard]] std::optional<HttpRequest> RemoveCommentRequest(
	const QUrl &server,
	const QString &postId,
	int64_t messageId,
	const QString &token);
[[nodiscard]] std::optional<HttpRequest> ReportCommentRequest(
	const QUrl &server,
	const QString &postId,
	int64_t messageId,
	ReportReason reason,
	const QString &token,
	const QString &install);

struct Token {
	QString token;
	int64_t expiresAt = 0; // Unix ms.

	// Good for a day more at least: renewed before it fails.
	[[nodiscard]] bool usable(int64_t nowMs) const;
	[[nodiscard]] bool alive(int64_t nowMs) const;
	[[nodiscard]] QByteArray serialize() const;
	[[nodiscard]] static std::optional<Token> FromSerialized(
		const QByteArray &data);

	friend inline bool operator==(const Token &, const Token &) = default;
};
[[nodiscard]] std::optional<Token> ParseAuthResponse(const QByteArray &json);

} // namespace Telenok::Feed
