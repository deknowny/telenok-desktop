/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/timer.h"
#include "base/weak_ptr.h"
#include "mtproto/sender.h"
#include "telenok/feed/telenok_feed_api.h"
#include "telenok/feed/telenok_feed_events.h"
#include "telenok/feed/telenok_feed_inline.h"
#include "telenok/feed/telenok_feed_interests.h"

class QNetworkAccessManager;
class ChannelData;
class UserData;

namespace Main {
class Session;
} // namespace Main

namespace Telenok::Feed {

// The feed server's address: not set or a legacy default — production;
// set to an empty string — no server, «Новое» is the person's channels.
[[nodiscard]] std::optional<QUrl> ServerUrl();
[[nodiscard]] QString ServerAddress();
void SetServerAddress(const QString &address);
[[nodiscard]] QString BotUsername();
[[nodiscard]] QString InstallId();

// Broadcast channels the person is in, the most recently active first.
[[nodiscard]] std::vector<not_null<ChannelData*>> FollowedChannels(
	not_null<Main::Session*> session,
	int limit);

struct ServerPostInfo {
	QString postId;
	QString authorId;
	double score = 0.;

	friend inline bool operator==(
		const ServerPostInfo &,
		const ServerPostInfo &) = default;
};

// A post the server named: t.me/{handle}/{messageId}, or a channel without
// a username by its bare id, found among the person's own channels.
struct PostReference {
	QString handle;
	int64_t channelId = 0;
	int32_t messageId = 0;
	std::optional<ServerPostInfo> info;
	std::optional<PersonPost> person; // Drawn from the server's data.
};

// A post read from Telegram: its messages (an album's all).
struct ResolvedPost {
	std::vector<FullMsgId> ids;
	std::optional<ServerPostInfo> info;
	std::optional<PersonPost> person; // No ids: a person's own post.
};

struct MineResult {
	enum class Kind {
		Page,
		Guest,
		Failed,
	};
	Kind kind = Kind::Failed;
	MinePage page;
};

struct Visibility {
	std::vector<FullMsgId> ids;
	std::optional<ServerPostInfo> info; // A person's post, no messages.
	int position = 0;
	double fraction = 0.;
};

// One account's link to the feed server (iOS TelenokFeedLink by meaning):
// - sign-in: the account's own session asks Telegram for the feed bot's
//   Mini App (messages.requestWebView, then requestSimpleWebView), the
//   signed tgWebAppData goes to POST /v1/auth/telegram for a ~30 day token;
// - events: impressions and what the reader does with a server post, in
//   batches to POST /v1/events, kept in the account's storage meanwhile;
// - profile: visuality, and the cold-start topics scored on the device;
// - fallback: when HTTPS does not answer, pages and events go as inline
//   queries to the feed bot, the signed connectivity config comes too.
// Only posts the server ranked are spoken of: the reader's own channels'
// posts never leave the device.
class Link final : public base::has_weak_ptr {
public:
	explicit Link(not_null<Main::Session*> session);
	~Link();

	[[nodiscard]] static not_null<Link*> For(not_null<Main::Session*> session);

	[[nodiscard]] not_null<Main::Session*> session() const;

	// The feed opened: sign in if needed, send what waits.
	void start(std::optional<double> visuality = std::nullopt);
	void signIn();
	[[nodiscard]] bool signedIn() const;

	[[nodiscard]] std::optional<ServerPostInfo> serverPost(
		const std::vector<FullMsgId> &ids) const;
	void signal(SignalKind kind, const std::vector<FullMsgId> &ids);
	void signal(SignalKind kind, const ServerPostInfo &info);
	// False when it is not a server post: report it to Telegram instead.
	bool report(
		const std::vector<FullMsgId> &ids,
		ReportReason reason,
		const QString &comment,
		Fn<void(ReportOutcome)> done);

	void updateImpressions(const std::vector<Visibility> &visible);
	void endImpressions();
	void flush();

	void updateVisuality(double visuality);
	void updateInterestsIfNeeded();

	void commentScores(
		const std::vector<FullMsgId> &ids,
		Fn<void(std::map<int32_t, CommentScore>)> done);

	// «Новое» from the server: a new snapshot on refresh, else the next
	// page of the current one; nullopt on a network error.
	void requestFeedPage(
		bool refresh,
		int limit,
		Fn<void(std::optional<std::vector<PostReference>>)> done);
	[[nodiscard]] bool feedExhausted() const;
	// A topic chip of GET /v1/topics; nullopt: «Все». Starts a new snapshot.
	void setTopic(std::optional<int> topicId);
	void requestMine(Fn<void(MineResult)> done);
	// Whether the server's first post is one the reader has not seen in
	// «Новое» yet (the feed button's dot).
	void checkNewPosts(Fn<void(bool)> done);
	void requestTopicOrder(Fn<void(std::optional<TopicOrder>)> done);

	// Reads the posts from Telegram with the account's session, in order;
	// posts of channels that do not resolve or gone messages are dropped.
	void resolvePosts(
		std::vector<PostReference> references,
		Fn<void(std::vector<ResolvedPost>)> done);

	// Telenok's own thread of a server post (app_thread): the whole of it,
	// a new comment, deleting or hiding one, reporting one.
	void requestThread(
		const QString &postId,
		Fn<void(std::optional<CommentsPage>)> done);
	void sendComment(
		const QString &postId,
		const QString &text,
		std::optional<int64_t> replyTo,
		Fn<void(std::optional<CommentsPage::Comment>)> done);
	void removeComment(
		const QString &postId,
		int64_t messageId,
		Fn<void(bool)> done);
	void reportComment(
		const QString &postId,
		int64_t messageId,
		ReportReason reason,
		Fn<void(ReportOutcome)> done);

private:
	struct HttpResponse {
		int status = 0;
		QByteArray body;
		bool unreachable = false;
	};
	struct InlineResult {
		enum class Kind {
			Payload,
			Error,
			Silent,
		};
		Kind kind = Kind::Silent;
		QByteArray data;
		QString code;
	};
	struct Snapshot {
		std::optional<int> topicId;
		std::optional<QString> cursor;
		std::optional<QString> inlineCursor;
		bool exhausted = false;
	};

	void http(const HttpRequest &request, Fn<void(HttpResponse)> done);
	void resolveBot(Fn<void(UserData*)> done);
	void requestInitData(Fn<void(std::optional<QString>)> done);
	void applyToken(Token token);
	[[nodiscard]] std::optional<Token> token() const;
	void setToken(std::optional<Token> token);

	void inlineAsk(const QString &query, Fn<void(InlineResult)> done);
	void inlinePage(
		not_null<UserData*> bot,
		const QString &query,
		const QString &offset,
		std::shared_ptr<Inline::Payload> payload,
		int pages,
		Fn<void(InlineResult)> done);
	void fallbackEngaged();

	void push(const std::vector<QByteArray> &lines);
	void scheduleFlush(crl::time delay);
	void flushInline();
	void sendInlinePart(int index);
	void saveOutbox();
	void loadKnownPosts();
	void saveKnownPosts();
	void remember(const ServerPostInfo &info, const std::vector<FullMsgId> &ids);

	void sendVisualityIfNeeded();

	void acceptPage(
		const FeedPage &page,
		bool first,
		Fn<void(std::optional<std::vector<PostReference>>)> done);
	void requestInlineFeedPage(
		int limit,
		bool retried,
		Fn<void(std::optional<std::vector<PostReference>>)> done);

	const not_null<Main::Session*> _session;
	MTP::Sender _api;
	std::unique_ptr<QNetworkAccessManager> _network;
	UserData *_bot = nullptr;

	Outbox _outbox;
	std::optional<Inline::EventsBatch> _inlineBatch;
	DwellTracker _dwell;
	base::Timer _flushTimer;
	bool _sending = false;

	bool _signingIn = false;
	crl::time _signInNotBefore = 0;
	std::optional<double> _pendingVisuality;
	bool _computingInterests = false;

	Inline::Budget _budget;
	Snapshot _snapshot;
	std::map<FullMsgId, ServerPostInfo> _known;
	std::vector<FullMsgId> _knownOrder;
	bool _knownLoaded = false;
	base::Timer _saveKnownTimer;
	std::map<QString, std::pair<crl::time, std::map<int32_t, CommentScore>>> _comments;

};

} // namespace Telenok::Feed
