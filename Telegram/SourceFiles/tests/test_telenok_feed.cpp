/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_api.h"
#include "telenok/feed/telenok_feed_config.h"
#include "telenok/feed/telenok_feed_events.h"
#include "telenok/feed/telenok_feed_inline.h"
#include "telenok/feed/telenok_feed_interests.h"
#include "tests/test_telenok_feed_fixtures.h"

#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>

#include <cmath>
#include <cstdio>
#include <functional>

namespace {

using namespace Telenok::Feed;

struct Check {
	const char *name = nullptr;
	std::function<void()> run;
};

QStringList Failures;

void Expect(bool condition, const QString &what) {
	if (!condition) {
		Failures.push_back(what);
	}
}

template <typename A, typename B>
void ExpectEq(const A &a, const B &b, const QString &what) {
	Expect(a == b, what);
}

[[nodiscard]] QJsonObject Object(const QByteArray &json) {
	return QJsonDocument::fromJson(json).object();
}

[[nodiscard]] int64_t Date(const char *text) {
	return ParseDate(QString::fromLatin1(text)).value_or(-1);
}

[[nodiscard]] QString Url(const std::optional<HttpRequest> &request) {
	return request ? request->url.toString(QUrl::FullyEncoded) : QString();
}

[[nodiscard]] std::optional<QByteArray> Gather(const char *text) {
	const auto answer = Inline::ParseAnswer(
		{ QString::fromLatin1(text) },
		QString());
	const auto chunks = std::get_if<Inline::Chunks>(&answer);
	if (!chunks || chunks->nextOffset) {
		return std::nullopt;
	}
	auto payload = Inline::Payload();
	if (!payload.add(chunks->chunks) || !payload.complete()) {
		return std::nullopt;
	}
	return payload.decoded();
}

void CheckRequests() {
	const auto server = DefaultServer();
	const auto feed = FeedRequest(server, u"c 1"_q, 80, u"tf1.x"_q);
	ExpectEq(Url(feed), u"https://api.telenok.me/v1/feed?limit=50&cursor=c%201"_q, "feed url");
	ExpectEq(feed->token, u"tf1.x"_q, "feed token");
	ExpectEq(feed->method, QByteArray("GET"), "feed method");
	const auto guest = FeedRequest(QUrl(u"http://127.0.0.1:8088"_q), std::nullopt, 12, QString());
	ExpectEq(Url(guest), u"http://127.0.0.1:8088/v1/feed?limit=12"_q, "guest url");
	ExpectEq(Url(FeedRequest(server, std::nullopt, 12, QString(), 7)), u"https://api.telenok.me/v1/feed?limit=12&topic_id=7"_q, "topic chip");
	Expect(guest->token.isEmpty(), "guest has no token");
	ExpectEq(Url(MineRequest(server, u"c"_q, 99, u"t"_q)), u"https://api.telenok.me/v1/feed/mine?limit=50&cursor=c"_q, "mine url");
	ExpectEq(Url(CommentsRequest(server, u"101"_q, QString())), u"https://api.telenok.me/v1/posts/101/comments"_q, "comments url");
	Expect(!CommentsRequest(server, QString(), QString()), "empty post id");

	const auto auth = AuthRequest(server, u"a=1&hash=2"_q);
	ExpectEq(auth.url.toString(), u"https://api.telenok.me/v1/auth/telegram"_q, "auth url");
	ExpectEq(auth.method, QByteArray("POST"), "auth method");
	ExpectEq(Object(auth.body).value(u"init_data"_q).toString(), u"a=1&hash=2"_q, "auth body");
	Expect(auth.token.isEmpty(), "auth has no token");

	const auto events = EventsRequest(server, Outbox::Body({ "{}" }), u"tf1.t"_q);
	ExpectEq(events.url.toString(), u"https://api.telenok.me/v1/events"_q, "events url");
	ExpectEq(events.body, QByteArray("{\"events\":[{}]}"), "events body");

	const auto visuality = VisualityRequest(server, 0.333, u"tf1.t"_q);
	ExpectEq(visuality.url.toString(), u"https://api.telenok.me/v1/profile"_q, "profile url");
	ExpectEq(Object(visuality.body).value(u"visuality"_q).toDouble(), 0.33, "visuality rounded");

	const auto topics = TopicsProfileRequest(server, { { 12, 1. }, { 3, 0.25 } }, 4, u"tf1.t"_q);
	const auto body = Object(topics.body);
	ExpectEq(body.keys(), QStringList({ u"topics"_q, u"version"_q }), "profile keys");
	ExpectEq(body.value(u"version"_q).toInt(), 4, "profile version");
	ExpectEq(body.value(u"topics"_q).toObject().value(u"3"_q).toDouble(), 0.25, "profile weight");
	ExpectEq(TopicsRequest(server).url.toString(), u"https://api.telenok.me/v1/topics"_q, "topics url");
	Expect(LegacyServers().contains(u"https://feed.garvis.sh/"_q), "legacy server");
	Expect(LegacyServers().contains(u"https://feed.telenok.me/"_q), "earlier default follows the default");
	Expect(!LegacyServers().contains(DefaultServer().toString()), "default is not legacy");
}

void CheckInitData() {
	const auto raw = u"query_id=AAH&user=%7B%22id%22%3A42%2C%22first_name%22%3A%22Ian%22%7D&auth_date=1763600000&hash=abc123"_q;
	const auto encoded = QString::fromLatin1(QUrl::toPercentEncoding(raw));
	ExpectEq(InitDataFromWebViewUrl(u"https://api.telenok.me/#tgWebAppData="_q + encoded + u"&tgWebAppVersion=9.1&tgWebAppPlatform=tdesktop"_q), std::make_optional(raw), "fragment");
	const auto raw2 = u"user=%7B%22id%22%3A1%7D&auth_date=1&hash=ff"_q;
	const auto encoded2 = QString::fromLatin1(QUrl::toPercentEncoding(raw2));
	ExpectEq(InitDataFromWebViewUrl(u"https://api.telenok.me/?tgWebAppData="_q + encoded2), std::make_optional(raw2), "query");
	Expect(!InitDataFromWebViewUrl(u"https://api.telenok.me/#tgWebAppVersion=9.1"_q), "no data");
	Expect(!InitDataFromWebViewUrl(u"https://api.telenok.me/#tgWebAppData=user%3D1%26auth_date%3D1"_q), "unsigned");
}

void CheckToken() {
	const auto token = ParseAuthResponse(R"({"token":"tf1.abc","expires_at":"2026-12-20T10:00:00Z","user_id":42})");
	Expect(token.has_value(), "token parsed");
	if (!token) {
		return;
	}
	ExpectEq(token->token, u"tf1.abc"_q, "token text");
	ExpectEq(token->expiresAt, Date("2026-12-20T10:00:00Z"), "token expiry");
	Expect(token->usable(Date("2026-12-01T00:00:00Z")), "usable");
	Expect(!token->usable(Date("2026-12-19T12:00:00Z")), "renew a day before");
	ExpectEq(Token::FromSerialized(token->serialize()), token, "stored");
	Expect(!ParseAuthResponse(R"({"error":"unauthorized","message":"x"})"), "error is no token");
	ExpectEq(FormatDate(Date("2026-11-15T12:00:00Z")), u"2026-11-15T12:00:00Z"_q, "date format");
	ExpectEq(Date("2026-11-15T12:00:00.250Z") - Date("2026-11-15T12:00:00Z"), int64_t(250), "fractions");
}

void CheckFeedPage() {
	const auto json = QByteArray(R"({"items":[
		{"id":"101","author":{"id":"7","tg_id":1234567890,"name":"Кофейня","handle":"coffee","kind":"business"},
		 "channel_message_id":55,"published_at":"2026-11-19T08:00:00Z","text":"Новый сорт","score":0.42,
		 "discussion":{"group_id":222,"top_message_id":9},"liked":false},
		{"id":"102","author":{"id":8,"name":"Без ника","handle":""},"channel_message_id":3,"score":0.1},
		{"id":"103","channel_message_id":4}
	],"next_cursor":"n1"})");
	const auto page = ParseFeedPage(json);
	Expect(page.has_value(), "page parsed");
	if (!page) {
		return;
	}
	ExpectEq(page->nextCursor, std::make_optional(u"n1"_q), "cursor");
	ExpectEq(int(page->items.size()), 2, "broken post skipped");
	if (page->items.size() == 2) {
		const auto &first = page->items[0];
		ExpectEq(first.id, u"101"_q, "id");
		ExpectEq(first.author.handle, u"coffee"_q, "handle");
		ExpectEq(first.author.tgId, std::make_optional(int64_t(1234567890)), "tg id");
		ExpectEq(first.messageId(), std::make_optional(int32_t(55)), "message id");
		ExpectEq(first.text, u"Новый сорт"_q, "text");
		ExpectEq(page->items[1].author.id, u"8"_q, "numeric author id");
		Expect(!page->items[1].author.tgId, "no tg id");
	}
	const auto empty = ParseFeedPage(R"({"items":[],"next_cursor":null})");
	Expect(empty && empty->items.empty() && !empty->nextCursor, "empty page");
}

void CheckMine() {
	const auto json = QByteArray(R"({"items":[{"id":"12","author":{"id":"3","tg_id":1000000001,"handle":"zerno_coffee","name":"Зерно"},
		"channel_message_id":101,"score":0,"text":"Раф","published_at":"2026-11-26T10:00:00Z",
		"activity":{"impressions":40,"readers":30,"read_through":12,"likes":5,"comments":2,"channel_opens":3,"shares":1,"show_less":0}},
		{"id":"bad"}],"next_cursor":null,
		"week":{"days":7,"since":"2026-11-19T10:00:00Z","posts":4,"activity":{"impressions":90,"readers":60,"read_through":20,"likes":9,"comments":4,"channel_opens":6,"shares":2,"show_less":1}}})");
	const auto page = ParseMinePage(json);
	Expect(page && page->items.size() == 1, "mine items");
	if (!page || page->items.empty()) {
		return;
	}
	ExpectEq(page->items[0].activity.readThrough, 12, "read through");
	ExpectEq(page->items[0].activity.readThroughPercent(), 40, "percent");
	ExpectEq(page->week ? page->week->activity.readers : -1, 60, "week");
	Expect(!page->empty, "not empty");
	const auto guest = ParseMinePage(R"({"items":[],"next_cursor":null,"empty":{"kind":"guest","text":"Войдите"}})");
	ExpectEq(guest && guest->empty ? guest->empty->kind : QString(), u"guest"_q, "guest");

	const auto order = ParseTopicOrder(R"({"version":3,"topics":[
		{"id":7,"label":"#путешествия","mine":true,"keywords":[{"term":"путешеств","weight":1}]},
		{"id":2,"label":"кофейня · обжарка","mine":false,"keywords":[{"term":"кофе","weight":1}]}]})");
	Expect(order.has_value(), "order parsed");
	if (order) {
		ExpectEq(order->order({ u"Кофе"_q, u"Кино"_q, u"Путешествия"_q }), QStringList({ u"Путешествия"_q, u"Кофе"_q, u"Кино"_q }), "chips order");
	}
	ExpectEq(TopicOrder().order({ u"Б"_q, u"А"_q }), QStringList({ u"Б"_q, u"А"_q }), "no order");
}

void CheckComments() {
	const auto page = ParseCommentsPage(R"({"post_id":"101","count":4,"comments":[
		{"message_id":11,"reply_to":null,"score":0.2,"folded":false},
		{"message_id":12,"reply_to":11,"score":0.9,"folded":false},
		{"message_id":13,"score":0.5,"folded":true}]})");
	Expect(page && page->comments.size() == 3, "comments parsed");
	if (!page) {
		return;
	}
	const auto scores = page->scores();
	ExpectEq(scores.at(12), (CommentScore{ 0.9, false }), "score");
	Expect(FoldedByServer(13, scores), "folded");
	Expect(!FoldedByServer(14, scores), "unknown not folded");
	const auto ids = std::vector<int32_t>{ 10, 11, 12, 13, 14 };
	ExpectEq(OrderByServer(ids, [](int32_t id) { return id; }, scores), (std::vector<int32_t>{ 12, 13, 11, 10, 14 }), "server order");

	using S = CommentInterest::Signals;
	Expect(!CommentInterest::Interesting(S{ .textChars = 2000 }, false), "long alone");
	Expect(CommentInterest::Score(S{ .textChars = 2000 }) <= 0.2001, "long score");
	Expect(!CommentInterest::Interesting(S{ .reactions = 1, .textChars = 60 }, false), "one reaction");
	Expect(!CommentInterest::Interesting(S{ .repliesFromOthers = 1, .textChars = 60 }, false), "one reply");
	Expect(CommentInterest::Interesting(S{ .repliesFromOthers = 2, .textChars = 60 }, false), "two replies");
	Expect(CommentInterest::Interesting(S{ .repliesFromOthers = 1, .reactions = 1, .textChars = 60 }, false), "reply and reaction");
	Expect(CommentInterest::Interesting(S{ .reactions = 10, .textChars = 60 }, false), "ten reactions");
	Expect(!CommentInterest::Interesting(S{ .reactions = 8, .textChars = 60 }, false), "eight reactions");
	Expect(!CommentInterest::Interesting(S{ .textChars = 60, .fromChannel = true }, false), "channel alone");
	Expect(CommentInterest::Interesting(S{ .reactions = 1, .textChars = 60, .fromChannel = true }, false), "channel with reaction");
	Expect(!CommentInterest::Interesting(S{ .repliesFromOthers = 4, .reactions = 20, .textChars = 60 }, true), "folded");
	Expect(!CommentInterest::Interesting(S{ .repliesFromOthers = 4, .reactions = 20 }, false), "no words");
}

void CheckMixing() {
	using Item = std::vector<int>;
	const auto keys = [](const Item &item) { return item; };
	const auto local = std::vector<Item>{ { 1 }, { 2 }, { 3 } };
	ExpectEq(Interleave(std::vector<Item>(), local, keys), local, "local alone");
	ExpectEq(Interleave(local, std::vector<Item>(), keys), local, "server alone");
	const auto server = std::vector<Item>{ { 10 }, { 2 }, { 11, 12 }, { 13 } };
	const auto mixed = std::vector<Item>{ { 10 }, { 1 }, { 2 }, { 11, 12 }, { 3 }, { 13 } };
	ExpectEq(Interleave(server, std::vector<Item>{ { 1 }, { 2 }, { 3 }, { 12 } }, keys), mixed, "mixed");
}

void CheckEvents() {
	ExpectEq(SignalLine(SignalKind::NotInterested, u"101"_q, u"7"_q, Date("2026-11-20T10:00:00Z")), QByteArray(R"({"event":{"at":"2026-11-20T10:00:00Z","author_id":"7","kind":"not_interested","post_id":"101"},"type":"signal"})"), "signal line");
	auto keys = QStringList();
	for (const auto kind : SignalKinds()) {
		keys.push_back(SignalKindKey(kind));
	}
	ExpectEq(keys.join(','), u"like,unlike,not_interested,undo_not_interested,hide_author,unhide_author,report,share,open_channel,open_post,subscribe,unsubscribe,vote,expand,open_media,expand_comments"_q, "kinds");

	auto tracker = DwellTracker();
	const auto post = ImpressionPost{ u"101"_q, u"7"_q, 0.42 };
	const auto t0 = Date("2026-11-20T10:00:00Z");
	Expect(tracker.update({ { post, 3, 0.2 } }, t0).empty(), "glimpse");
	Expect(tracker.update({ { post, 3, 0.8 } }, t0 + 1000).empty(), "half");
	Expect(tracker.update({ { post, 3, 0.93 } }, t0 + 2000).empty(), "more");
	const auto events = tracker.update({}, t0 + 3400);
	ExpectEq(events, (std::vector<DwellEvent>{ { u"101"_q, u"7"_q, 3, u"feed"_q, t0, 2400, 0.93, 0.42 } }), "dwell");
	if (!events.empty()) {
		const auto event = Object(DwellLine(events[0])).value(u"event"_q).toObject();
		ExpectEq(event.value(u"visible_ms"_q).toInt(), 2400, "visible ms");
		ExpectEq(event.value(u"started_at"_q).toString(), u"2026-11-20T10:00:00Z"_q, "started at");
		ExpectEq(event.value(u"max_fraction"_q).toDouble(), 0.93, "fraction");
	}
	ExpectEq(tracker.openCount(), 0, "closed");

	auto flick = DwellTracker();
	const auto quick = ImpressionPost{ u"7"_q, u"2"_q, 0.3 };
	const auto t1 = int64_t(1'763'600'000'000);
	const auto frames = std::vector<std::pair<int, double>>{ { 0, 0.1 }, { 50, 0.35 }, { 100, 0.62 }, { 200, 0.97 }, { 300, 0.71 }, { 400, 0.44 }, { 450, 0.12 } };
	for (const auto &[time, fraction] : frames) {
		Expect(flick.update({ { quick, 5, fraction } }, t1 + time).empty(), "flick frame");
	}
	ExpectEq(flick.update({}, t1 + 500), (std::vector<DwellEvent>{ { u"7"_q, u"2"_q, 5, u"feed"_q, t1, 300, 0.97, 0.3 } }), "flick sent");
	const auto below = Object(DwellLine({ u"7"_q, u"2"_q, 5, u"feed"_q, t1, 300, 0.49999, 0.3 })).value(u"event"_q).toObject();
	ExpectEq(below.value(u"max_fraction"_q).toDouble(), 0.499, "rounded down");
	const auto exact = Object(DwellLine({ u"7"_q, u"2"_q, 5, u"feed"_q, t1, 300, 0.29, 0.3 })).value(u"event"_q).toObject();
	ExpectEq(exact.value(u"max_fraction"_q).toDouble(), 0.29, "exact kept");

	auto ends = DwellTracker();
	const auto glance = ImpressionPost{ u"1"_q, u"a"_q, 0. };
	const auto long_ = ImpressionPost{ u"2"_q, u"b"_q, 1. };
	Expect(ends.update({ { glance, 0, 0.3 }, { long_, 1, 1. } }, t1).empty(), "both open");
	ExpectEq(ends.update({ { long_, 1, 1. } }, t1 + 1000), (std::vector<DwellEvent>{ { u"1"_q, u"a"_q, 0, u"feed"_q, t1, 1000, 0.3, 0. } }), "quarter");
	const auto edge = ImpressionPost{ u"3"_q, u"c"_q, 0. };
	Expect(ends.update({ { edge, 2, 0.2 }, { long_, 1, 1. } }, t1 + 2000).empty(), "edge open");
	Expect(ends.update({ { long_, 1, 1. } }, t1 + 3000).empty(), "never a quarter");
	const auto all = ends.endAll(t1 + 600'000);
	Expect(all.size() == 1 && all[0].postId == u"2"_q && all[0].visibleMs == DwellTracker::kMaxVisibleMs, "capped");
	ExpectEq(ends.openCount(), 0, "all ended");
}

void CheckOutbox() {
	const auto lines = [](const char *key, int from, int till) {
		auto result = std::vector<QByteArray>();
		for (auto i = from; i != till; ++i) {
			result.push_back(QByteArray("{\"") + key + "\":" + QByteArray::number(i) + '}');
		}
		return result;
	};
	auto outbox = Outbox();
	outbox.push(lines("n", 0, 39));
	Expect(!outbox.shouldFlushNow(), "not yet");
	outbox.push(lines("n", 39, 40));
	Expect(outbox.shouldFlushNow(), "flush at 40");
	outbox.push(lines("n", 40, 700));
	const auto batch = outbox.takeBatch();
	ExpectEq(int(batch.size()), Outbox::kMaxBatch, "batch size");
	ExpectEq(int(outbox.lines().size()), 200, "left");
	outbox.push(lines("n", 700, 701));
	outbox.putBack(batch);
	ExpectEq(outbox.lines().front(), QByteArray("{\"n\":0}"), "back in front");
	ExpectEq(outbox.lines().back(), QByteArray("{\"n\":700}"), "new at the end");
	outbox.push(lines("m", 0, 3000));
	ExpectEq(int(outbox.lines().size()), Outbox::kMaxQueue, "capped");
	ExpectEq(outbox.lines().back(), QByteArray("{\"m\":2999}"), "newest kept");
	ExpectEq(Outbox::Deserialize(Outbox::Serialize(batch)), batch, "stored");
	ExpectEq(Object(Outbox::Body({ "{\"a\":1}", "{\"b\":2}" })).value(u"events"_q).toArray().size(), 2, "body");
	Expect(Outbox::OutcomeFor(200) == Outbox::Outcome::Done, "200");
	Expect(Outbox::OutcomeFor(400) == Outbox::Outcome::Done, "400");
	Expect(Outbox::OutcomeFor(401) == Outbox::Outcome::Unauthorized, "401");
	Expect(Outbox::OutcomeFor(429) == Outbox::Outcome::Retry, "429");
	Expect(Outbox::OutcomeFor(503) == Outbox::Outcome::Retry, "503");
	Expect(Outbox::OutcomeFor(0) == Outbox::Outcome::Retry, "no answer");
}

void CheckReports() {
	const auto server = DefaultServer();
	const auto signedIn = ReportRequest(server, u"101"_q, ReportReason::Porn, u"  ужас  "_q, u"tf1.t"_q, QString());
	ExpectEq(Url(signedIn), u"https://api.telenok.me/v1/posts/101/report"_q, "report url");
	ExpectEq(signedIn ? signedIn->body : QByteArray(), QByteArray(R"({"comment":"ужас","reason":"porn"})"), "report body");
	const auto install = NewInstallId();
	Expect(IsValidInstall(install), "install id");
	const auto guest = ReportRequest(server, u"101"_q, ReportReason::Spam, QString(), QString(), install);
	Expect(guest && guest->token.isEmpty(), "guest report");
	ExpectEq(guest ? Object(guest->body).value(u"install"_q).toString() : QString(), install, "guest install");
	Expect(!ReportRequest(server, u"101"_q, ReportReason::Spam, QString(), QString(), QString()), "no install");
	Expect(!ReportRequest(server, u"101"_q, ReportReason::Spam, QString(), QString(), u"short"_q), "short install");
	Expect(!ReportRequest(server, QString(), ReportReason::Spam, QString(), u"t"_q, QString()), "no post");
	Expect(ReportOutcomeFor(200, R"({"status":"received"})") == ReportOutcome::Sent, "sent");
	Expect(ReportOutcomeFor(404, R"({"error":"post_not_found"})") == ReportOutcome::Gone, "gone");
	Expect(ReportOutcomeFor(404, QByteArray()) == ReportOutcome::Failed, "404 empty");
	Expect(ReportOutcomeFor(404, "<html>Not Found</html>") == ReportOutcome::Failed, "404 html");
	Expect(ReportOutcomeFor(429, QByteArray()) == ReportOutcome::TooMany, "429");
	Expect(ReportOutcomeFor(0, QByteArray()) == ReportOutcome::Failed, "0");
	Expect(!IsValidInstall(u"abcdefghijklmno!"_q), "bad char");
	Expect(!IsValidInstall(QString(65, 'a')), "too long");
}

void CheckInlineQueries() {
	using namespace Inline;
	ExpectEq(Query(Config()), std::make_optional(u"t1 cfg"_q), "cfg");
	ExpectEq(Query(FeedPageQuery{ std::nullopt, ForYou() }), std::make_optional(u"t1 feed - fy"_q), "feed");
	ExpectEq(Query(FeedPageQuery{ u"eyJ0Ijox"_q, ForYou(), 20 }), std::make_optional(u"t1 feed eyJ0Ijox fy 20"_q), "feed cursor");
	ExpectEq(Query(FeedPageQuery{ u"~AbC12"_q, Topic{ 7 } }), std::make_optional(u"t1 feed ~AbC12 t7"_q), "topic");
	ExpectEq(Query(FeedPageQuery{ std::nullopt, Hashtag{ u"кофе"_q } }), std::make_optional(u"t1 feed - h0LrQvtGE0LU"_q), "hashtag");
	ExpectEq(Query(EventsPart{ u"a1B2"_q, 2, 3, u"AbC-_"_q }), std::make_optional(u"t1 ev a1B2 2/3 AbC-_"_q), "events part");
	Expect(!Query(FeedPageQuery{ u"a+b"_q, ForYou() }), "bad cursor");
	Expect(!Query(FeedPageQuery{ u"~"_q, ForYou() }), "empty handle");
	Expect(!Query(FeedPageQuery{ QString(161, 'A'), ForYou() }), "long cursor");
	Expect(!Query(FeedPageQuery{ std::nullopt, ForYou(), 51 }), "limit");
	Expect(!Query(FeedPageQuery{ std::nullopt, Topic{ 0 } }), "topic 0");
	Expect(!Query(EventsPart{ u"b"_q, 4, 3, u"AA"_q }), "index past count");
	Expect(!Query(EventsPart{ u"b"_q, 1, 65, u"AA"_q }), "too many parts");
	Expect(!Query(EventsPart{ u"01234567890123456"_q, 1, 1, u"AA"_q }), "long batch id");
	Expect(!Query(EventsPart{ u"b"_q, 1, 1, QString(250, 'A') }), "long query");
	Expect(IsCursor(QString(160, 'A')), "160 cursor");
}

void CheckInlineCodec() {
	using namespace Inline;
	const auto payload = QByteArray(R"({"format":1,"key":"k1","payload":"{}","signature":"00"})");
	const auto encoded = Encode(payload);
	Expect(encoded && IsBase64Url(*encoded) && !encoded->contains('='), "encoded");
	ExpectEq(encoded ? Decode(*encoded) : std::nullopt, std::make_optional(payload), "round trip");
	const auto zeros = Encode(QByteArray(100'000, '\0'));
	Expect(zeros && zeros->size() < 1000, "zeros small");
	Expect(zeros && !Decode(*zeros, 50'000), "bomb refused");
	Expect(zeros && Decode(*zeros, 100'000) && Decode(*zeros, 100'000)->size() == 100'000, "zeros inflate");
	Expect(!Decode("not base64!"), "not base64");
	Expect(!Decode("AAAA"), "not deflate");
	for (auto count = 1; count <= 5; ++count) {
		auto bytes = QByteArray();
		for (auto i = 0; i != count; ++i) {
			bytes.append(char(250 - i));
		}
		ExpectEq(FromBase64Url(ToBase64Url(bytes)), std::make_optional(bytes), "base64url remainder");
	}

	auto x = uint64_t(0x9E3779B97F4A7C15ULL);
	auto random = QByteArray();
	for (auto i = 0; i != 40'000; ++i) {
		x ^= x << 13;
		x ^= x >> 7;
		x ^= x << 17;
		random.append(char(uint8_t(x)));
	}
	const auto big = Encode(random).value_or(QByteArray());
	const auto n = int((big.size() + 3499) / 3500);
	Expect(n > 8, "several pages");
	auto first = std::vector<QString>();
	auto second = std::vector<QString>();
	for (auto k = 0; k != n; ++k) {
		const auto text = u"t1 %1/%2 "_q.arg(k + 1).arg(n)
			+ QString::fromLatin1(big.mid(k * 3500, 3500));
		((k < 8) ? first : second).push_back(text);
	}
	auto gathered = Payload();
	const auto page1 = ParseAnswer(first, u"8"_q);
	const auto page2 = ParseAnswer(second, QString());
	const auto chunks1 = std::get_if<Chunks>(&page1);
	const auto chunks2 = std::get_if<Chunks>(&page2);
	Expect(chunks1 && chunks1->nextOffset == u"8"_q, "first page");
	Expect(chunks2 && !chunks2->nextOffset, "last page");
	if (chunks1 && chunks2) {
		Expect(gathered.add(chunks1->chunks), "add 1");
		Expect(!gathered.complete(), "not yet complete");
		Expect(gathered.add(chunks2->chunks), "add 2");
		ExpectEq(gathered.decoded(), std::make_optional(random), "joined");
	}
	auto mixed = Payload();
	Expect(mixed.add({ { 1, 2, "AA" } }), "repeat 1");
	Expect(mixed.add({ { 1, 2, "AA" } }), "repeat 2");
	Expect(!mixed.complete(), "half");
	Expect(!mixed.add({ { 2, 3, "BB" } }), "another count");
	Expect(!mixed.add({ { 1, 2, "CC" } }), "another slice");

	const auto error = ParseAnswer({ u"t1 ! expired"_q }, QString());
	Expect(std::get_if<Error>(&error) && std::get<Error>(error).code == u"expired"_q, "error");
	Expect(std::holds_alternative<Malformed>(ParseAnswer({}, QString())), "empty");
	Expect(std::holds_alternative<Malformed>(ParseAnswer({ u"hello"_q }, QString())), "hello");
	Expect(std::holds_alternative<Malformed>(ParseAnswer({ u"t1 3/2 AA"_q }, QString())), "3/2");
	Expect(std::holds_alternative<Malformed>(ParseAnswer({ u"t1 1/1 A=A"_q }, QString())), "padding");
}

void CheckFixtures() {
	using namespace TelenokFeedFixtures;
	const auto config = Gather(kConfigAnswer);
	ExpectEq(config ? int(config->size()) : 0, kConfigBytes, "config bytes");
	const auto verified = config
		? ConnectivityConfig::Verify(*config)
		: std::nullopt;
	Expect(verified.has_value(), "config verifies");
	if (verified) {
		ExpectEq(verified->version, kConfigVersion, "config version");
		ExpectEq(verified->routeCount, kConfigRoutes, "config routes");
		ExpectEq(verified->signed_, *config, "kept as it came");
		Expect(ConnectivityConfig::Newer(*verified, QByteArray()), "beats nothing");
		Expect(!ConnectivityConfig::Newer(*verified, *config), "same version");
		Expect(ConnectivityConfig::Newer(*verified, "garbage"), "beats garbage");
		Expect(!verified->mtProxies.empty(), "has mtproxies");
		const auto expected = MTProxyRoute{
			u"p639c452b4f89"_q,
			u"178.104.240.54"_q,
			1550,
			*FromHex(u"280597c4f8738458d70e44cbb8b46e8b"_q),
		};
		Expect(!verified->mtProxies.empty() && verified->mtProxies.front() == expected, "first mtproxy");

		auto object = Object(*config);
		const auto payload = object.value(u"payload"_q).toString();
		object.insert(u"payload"_q, QString(payload).replace(u"\"ttl\":"_q, u"\"ttl\": "_q));
		Expect(!ConnectivityConfig::Verify(QJsonDocument(object).toJson()), "changed payload");
		object.insert(u"payload"_q, payload);
		Expect(ConnectivityConfig::Verify(QJsonDocument(object).toJson()).has_value(), "re-encoded");
		object.insert(u"key"_q, u"k2"_q);
		Expect(!ConnectivityConfig::Verify(QJsonDocument(object).toJson()), "unknown key");
		Expect(!ConnectivityConfig::Verify(*config, { { u"k1"_q, QByteArray(32, 7) } }), "other key");
	}

	const auto route = [](const QString &secret) {
		return QJsonObject{
			{ u"id"_q, u"x"_q },
			{ u"kind"_q, u"mtproxy"_q },
			{ u"ip"_q, u"[2001:db8::1]"_q },
			{ u"port"_q, 443 },
			{ u"secret"_q, secret },
		};
	};
	const auto key = QString(u"ab"_q).repeated(16);
	const auto parsed = MTProxyRoute::Parse(route(key));
	ExpectEq(parsed ? parsed->host : QString(), u"2001:db8::1"_q, "ipv6");
	Expect(MTProxyRoute::Parse(route(u"dd"_q + key)).has_value(), "dd");
	Expect(MTProxyRoute::Parse(route(u"ee"_q + key + u"6578616d706c652e636f6d"_q)).has_value(), "ee");
	Expect(!MTProxyRoute::Parse(route(u"ee"_q + key)), "ee without domain");
	Expect(!MTProxyRoute::Parse(route(u"dd"_q + key + u"00"_q)), "dd too long");
	Expect(!MTProxyRoute::Parse(route(u"zz"_q)), "zz");
	auto web = route(key);
	web.insert(u"kind"_q, u"web"_q);
	Expect(!MTProxyRoute::Parse(web), "web");
	auto named = route(key);
	named.insert(u"ip"_q, u"proxy.example.com"_q);
	Expect(!MTProxyRoute::Parse(named), "dns name");
	auto noPort = route(key);
	noPort.insert(u"port"_q, 0);
	Expect(!MTProxyRoute::Parse(noPort), "port 0");

	const auto feed = Gather(kFeedAnswer);
	const auto page = feed ? Inline::ParseFeedPage(*feed) : std::nullopt;
	Expect(page && page->items.size() == 3, "inline page");
	if (page && page->items.size() == 3) {
		ExpectEq(page->items[0], (Inline::FeedItem{ u"4102"_q, u"channel"_q, 1234567890, u"coffee_spb"_q, 812, 0.734 }), "item");
		Expect(!page->items[1].handle && page->items[1].channelPost(), "no handle");
		Expect(!page->items[2].channelPost(), "app post");
		ExpectEq(page->next, std::make_optional(u"~Qm9vbXN0aWNr"_q), "next");
		Expect(page->next && Inline::IsCursor(*page->next), "next is a cursor");
		Expect(page->nextCursor && !Inline::IsCursor(*page->nextCursor), "long cursor");
	}
	const auto ack = Gather(kEventsAckAnswer);
	const auto ackReply = ack ? Inline::ParseEventsReply(*ack) : std::nullopt;
	Expect(ackReply
		&& std::holds_alternative<Inline::EventsAck>(*ackReply)
		&& std::get<Inline::EventsAck>(*ackReply).parts == 2, "ack");
	const auto result = Gather(kEventsResultAnswer);
	const auto resultReply = result ? Inline::ParseEventsReply(*result) : std::nullopt;
	Expect(resultReply
		&& std::holds_alternative<Inline::EventsResult>(*resultReply)
		&& std::get<Inline::EventsResult>(*resultReply).accepted == 3, "result");
}

void CheckEventsBatch() {
	auto lines = std::vector<QByteArray>();
	const auto at = Date("2026-11-26T10:00:00Z");
	for (auto i = 0; i != 300; ++i) {
		lines.push_back(DwellLine({
			QString::number(4000 + i),
			QString::number(i % 17),
			i,
			u"feed"_q,
			at + i * 1000,
			700 + i * 37,
			0.5 + (i % 50) / 100.,
			i / 300.,
		}));
	}
	const auto batch = Inline::EventsBatch::Make(lines, u"b7Q"_q);
	Expect(batch.has_value(), "batch");
	if (!batch) {
		return;
	}
	Expect(!batch->lines.empty(), "lines");
	Expect(int(batch->queries.size()) <= Inline::EventsBatch::kMaxParts, "parts");
	auto data = QByteArray();
	for (auto i = 0; i != int(batch->queries.size()); ++i) {
		const auto &query = batch->queries[i];
		Expect(query.toUtf8().size() <= 256, "query size");
		const auto words = query.split(' ');
		Expect(words.size() == 5 && words[0] == u"t1"_q && words[1] == u"ev"_q && words[2] == u"b7Q"_q, "query words");
		ExpectEq(words.value(3), u"%1/%2"_q.arg(i + 1).arg(batch->queries.size()), "query index");
		data += words.value(4).toLatin1();
	}
	ExpectEq(Inline::Decode(data), std::make_optional(Outbox::Body(batch->lines)), "reassembled");
	const auto one = Inline::EventsBatch::Make({ lines[0], lines[1] }, u"x"_q);
	Expect(one && one->queries.size() == 1, "one query");
	Expect(!Inline::EventsBatch::Make({}, u"x"_q), "empty");
	Expect(!Inline::EventsBatch::Make(lines, u"bad id"_q), "bad id");
	const auto wide = Inline::EventsBatch::Make(lines, u"w"_q, 200);
	Expect(wide && wide->queries.size() <= 64, "64 parts at most");
	const auto id = Inline::EventsBatch::NewId();
	Expect(id.size() == 12 && Inline::IsBase64Url(id), "new id");
}

void CheckRoute() {
	auto route = Inline::Route();
	using Path = Inline::Route::Path;
	const auto s = [](int seconds) { return int64_t(seconds) * 1000; };
	Expect(route.path(0) == Path::Https, "https first");
	route.httpsUnreachable(s(100));
	Expect(route.httpsDown(), "down");
	Expect(route.path(s(110)) == Path::Inline, "inline");
	Expect(route.path(s(131)) == Path::Https, "probe");
	Expect(route.path(s(132)) == Path::Inline, "one probe");
	route.httpsUnreachable(s(140));
	Expect(route.path(s(190)) == Path::Inline, "60 s");
	Expect(route.path(s(201)) == Path::Https, "second probe");
	for (auto i = 0; i != 10; ++i) {
		route.httpsUnreachable(s(1000));
	}
	Expect(route.path(s(1599)) == Path::Inline, "10 minutes");
	Expect(route.path(s(1601)) == Path::Https, "after 10 minutes");
	route.httpsAnswered();
	Expect(!route.httpsDown() && route.path(s(1000)) == Path::Https, "up");
	Expect(route.inlineAvailable(0), "inline available");
	route.inlineSilent(s(50));
	Expect(!route.inlineAvailable(s(60)), "inline backs off");
	Expect(route.inlineAvailable(s(81)), "inline back");
	route.inlineSilent(s(81));
	Expect(!route.inlineAvailable(s(140)), "inline 60 s");
	route.inlineAnswered();
	Expect(route.inlineAvailable(s(140)), "inline answered");
	Expect(Inline::Route::Unreachable(0, false), "no status");
	Expect(!Inline::Route::Unreachable(0, true), "canceled");
	Expect(!Inline::Route::Unreachable(404, false), "404");
	Expect(!Inline::Route::Unreachable(503, false), "503");

	auto budget = Inline::Budget(60., 20.);
	auto sent = std::vector<int64_t>();
	auto waits = std::vector<int64_t>();
	auto now = int64_t(0);
	for (auto i = 0; i != 200; ++i) {
		const auto wait = budget.take(now);
		waits.push_back(wait);
		sent.push_back(now + wait);
		now += 50;
	}
	for (const auto start : sent) {
		auto inMinute = 0;
		for (const auto time : sent) {
			if (time >= start && time < start + 60'000) {
				++inMinute;
			}
		}
		Expect(inMinute <= 81, "minute");
	}
	Expect(std::all_of(waits.begin(), waits.begin() + 20, [](int64_t w) { return w == 0; }), "burst");
	Expect(waits[30] > 0, "then waits");
}

constexpr auto kVocabulary = R"({"version":3,"model":"multilingual-e5-small-int8","topics":[{"id":1,"label":"#кофе","size":40,"keywords":[{"term":"#кофе","weight":1.0},{"term":"кофейн","weight":0.8},{"term":"обжарк","weight":0.7}]},{"id":2,"label":"#футбол","size":30,"keywords":[{"term":"#футбол","weight":1.0},{"term":"матч","weight":0.9},{"term":"сборна","weight":0.6}]},{"id":3,"label":"путешествия","size":12,"keywords":[{"term":"путеше","weight":1.0},{"term":"горы","weight":0.5}]}],"terms":{"stem_chars":6,"min_word_chars":3,"stop_words":["все","всё","это","для","вас","https"]}})";

void CheckInterests() {
	const auto vocabulary = ParseTopicVocabulary(kVocabulary);
	Expect(vocabulary && vocabulary->version == 3 && vocabulary->usable(), "vocabulary");
	if (!vocabulary) {
		return;
	}
	const auto vectors = std::vector<std::pair<QString, QStringList>>{
		{ u"Путешествия по Грузии: Тбилиси и горы #travel"_q, { u"путеше"_q, u"грузии"_q, u"тбилис"_q, u"горы"_q, u"#travel"_q } },
		{ u"Ёлка, ЁЖИК и всё это — для вас!"_q, { u"елка"_q, u"ежик"_q } },
		{ u"iPhone 17 Pro: обзор камеры"_q, { u"iphone"_q, u"pro"_q, u"обзор"_q, u"камеры"_q } },
		{ u"#Кофе_дня свежая обжарка 250г"_q, { u"#кофе_дня"_q, u"свежая"_q, u"обжарк"_q, u"250г"_q } },
		{ u"https://t.me/coffee_spb кофейня на Рубинштейна"_q, { u"coffee"_q, u"кофейн"_q, u"рубинш"_q } },
	};
	for (const auto &[input, expected] : vectors) {
		ExpectEq(vocabulary->terms.terms(input), expected, u"terms: "_q + input);
	}
	const auto channels = std::vector<ChannelText>{
		{ u"Зерно и кофейня"_q, u"Обжарка каждую неделю"_q, { u"Новая обжарка #кофе"_q, u"Кофейня открыта"_q } },
		{ u"Обжарщики"_q, QString(), { u"#кофе из Эфиопии"_q } },
		{ u"Матч ТВ"_q, QString(), { u"Сборная проиграла матч"_q } },
		{ u"Мемы"_q, QString(), { u"смешно"_q } },
	};
	const auto profile = InterestProfile::Compute(channels, *vocabulary);
	ExpectEq(profile.contains(1) ? profile.at(1) : 0., 1., "top topic");
	Expect(profile.contains(2) && profile.at(2) > 0.3 && profile.at(2) < 1., "second topic");
	Expect(!profile.contains(3), "no travel");
	Expect(InterestProfile::Compute({}, *vocabulary).empty(), "no channels");
	Expect(InterestProfile::Compute(channels, TopicVocabulary()).empty(), "no vocabulary");

	auto many = TopicVocabulary{ .version = 1 };
	auto posts = QStringList();
	for (auto id = 1; id <= 30; ++id) {
		many.topics.push_back({ id, u"t%1"_q.arg(id), 0, { { u"x%1zz"_q.arg(id), double(id) } } });
		posts.push_back(u"x%1zz"_q.arg(id));
	}
	const auto wide = InterestProfile::Compute({ { u"всё"_q, QString(), posts } }, many);
	ExpectEq(int(wide.size()), InterestProfile::kMaxTopics, "20 topics");
	Expect(!wide.contains(10), "weakest go");

	const auto a = InterestProfile::Fingerprint({ 3, 1, 2 });
	ExpectEq(a, InterestProfile::Fingerprint({ 1, 2, 3 }), "order free");
	Expect(a != InterestProfile::Fingerprint({ 1, 2 }), "changes");
	ExpectEq(int(a.size()), 64, "sha256 hex");
	using Last = InterestProfile::Last;
	Expect(InterestProfile::Due(std::nullopt, a, 3, 0), "never sent");
	Expect(!InterestProfile::Due(Last{ a, 3, 1000 }, a, 3, 2000), "fresh");
	Expect(InterestProfile::Due(Last{ a, 3, 1000 }, u"other"_q, 3, 2000), "subscriptions changed");
	Expect(InterestProfile::Due(Last{ a, 3, 1000 }, a, 4, 2000), "vocabulary changed");
	Expect(InterestProfile::Due(Last{ a, 3, 1000 }, a, 3, 1000 + InterestProfile::kRefreshMs), "a day passed");
	const auto last = InterestProfile::DeserializeLast(InterestProfile::SerializeLast(Last{ a, 3, 1000 }));
	Expect(last && last->fingerprint == a && last->version == 3 && last->at == 1000, "last stored");
}

void CheckPersonPosts() {
	const auto page = ParseFeedPage(R"({"items":[
		{"id":"201","author":{"id":"u5","account":"user","tg_id":5441187193,"name":"Ян К","handle":"ian","initials":"ЯК","hue":0.6},
		 "channel_message_id":0,"published_at":"2026-11-28T09:00:00Z","text":"Мой пост",
		 "media":{"album":{"_0":[{"url":"/v1/media/201/0","width":1200,"height":900},{"url":"https://api.telenok.me/v1/media/201/1","width":0,"height":0}]}},
		 "stats":{"likes":4,"comments":1,"shares":0,"views":70},"score":0.3,"liked":true,"reaction_counts":{"❤":3,"🔥":5,"👍":0}},
		{"id":"202","author":{"id":"u6","account":"user","name":"Без медиа","handle":"","initials":"","hue":0.1},
		 "published_at":"2026-11-28T08:00:00Z","text":"Текст","media":{"poll":{"_0":{"question":"?"}}},"score":0.2},
		{"id":"203","author":{"id":"7","account":"channel","tg_id":1234567890,"name":"Кофейня","handle":"coffee"},
		 "channel_message_id":55,"text":"Новый сорт",
		 "media":{"video":{"_0":{"url":"https://api.telenok.me/v1/media/203/0","poster":{"url":"https://api.telenok.me/v1/media/203/p","width":640,"height":360},"duration":3.5}}},"score":0.42}
	],"next_cursor":null})");
	Expect(page && page->items.size() == 3, "three posts");
	if (!page || page->items.size() != 3) {
		return;
	}
	const auto &person = page->items[0];
	Expect(person.personPost() && !person.channelPost(), "person post");
	const auto card = PersonPost::From(person);
	Expect(card.has_value(), "person card");
	if (card) {
		ExpectEq(card->name, u"Ян К"_q, "name");
		ExpectEq(card->handle, u"ian"_q, "handle");
		ExpectEq(card->initials, u"ЯК"_q, "initials");
		ExpectEq(int(card->images.size()), 2, "images");
		Expect(std::abs(card->images[0].aspect() - 1200. / 900.) < 1e-9, "aspect");
		ExpectEq(card->images[1].aspect(), 1., "unknown aspect");
		ExpectEq(card->images[0].resolved(DefaultServer()).toString(), u"https://api.telenok.me/v1/media/201/0"_q, "relative image");
		ExpectEq(card->images[1].resolved(DefaultServer()).toString(), u"https://api.telenok.me/v1/media/201/1"_q, "absolute image");
		ExpectEq(card->stats, (ServerStats{ 4, 1, 70 }), "stats");
		Expect(card->liked && !card->empty(), "liked, not empty");
		Expect(card->reactions.size() == 2 && card->reactions[0].first == u"🔥"_q && card->reactions[0].second == 5, "reaction chips, most first, no zeros");
	}
	const auto plain = PersonPost::From(page->items[1]);
	Expect(plain && plain->images.empty() && plain->initials == u"Б"_q, "plain person card");
	Expect(!page->items[1].messageId(), "no message id");
	const auto &channel = page->items[2];
	Expect(channel.channelPost() && !PersonPost::From(channel), "channel post");
	Expect(channel.images.size() == 1 && channel.images[0].url == u"https://api.telenok.me/v1/media/203/p"_q, "video poster");
	const auto old = ParseFeedPage(R"({"items":[{"id":"1","author":{"id":"7","name":"К","handle":"coffee"},"channel_message_id":5}],"next_cursor":null})");
	Expect(old && old->items.size() == 1 && old->items[0].author.account == u"channel"_q && old->items[0].channelPost(), "author without account");
}

void CheckPostExtras() {
	const auto json = QByteArray(R"({"items":[
		{"id":"c1-100","author":{"id":"1","account":"channel","tg_id":9500008,"name":"Игровой клуб","peer_color":{"id":2}},
		"channel_message_id":100,"text":"Дарим сюрприз","entities":[{"kind":"spoiler","offset":6,"length":7},{"kind":"bold","offset":0,"length":0}],
		"forward":{"name":"Jet Feed"},"edited_at":"2026-11-29T10:00:00Z",
		"buttons":[[{"text":"Участвую!","kind":"callback","data":"am9pbg=="}],[{"text":"Правила","kind":"url","url":"https://telenok.me"}]],
		"discussion":{"group_id":1,"top_message_id":1},
		"top_commenters":[{"id":9600001,"kind":"user","name":"Анна","hue":0.8,"avatar_url":"/a.jpg"},{"kind":"user"}]},
		{"id":"1","author":{"id":"1","account":"user","tg_id":5441187193,"name":"Ян","hue":0.28},"text":"привет!!","app_thread":true},
		{"id":"w","author":{"id":"telenok","account":"editorial","name":"Телёнок","verified":true},"text":"x"}],"next_cursor":null})");
	const auto page = ParseFeedPage(json);
	Expect(page && page->items.size() == 3, "extras items");
	if (!page || page->items.size() != 3) {
		return;
	}
	const auto &club = page->items[0].extras;
	ExpectEq(int(club.entities.size()), 1, "zero-length entity dropped");
	ExpectEq(club.forwardName, u"Jet Feed"_q, "forward");
	Expect(club.edited, "edited");
	ExpectEq(int(club.buttons.size()), 2, "button rows");
	ExpectEq(club.buttons.size() > 1 ? club.buttons[1][0].url : QString(), u"https://telenok.me"_q, "button url");
	ExpectEq(club.peerColor.value_or(-1), 2, "peer color");
	Expect(club.discussion && !club.appThread, "discussion");
	ExpectEq(int(club.commenters.size()), 1, "commenter without id dropped");
	ExpectEq(club.commenters.empty() ? 0 : club.commenters[0].colorIndex(), 5, "commenter colour");
	const auto person = PersonPost::FromAny(page->items[1]);
	Expect(person.extras.appThread && !person.channel, "person thread");
	ExpectEq(person.colorIndex(), int(5441187193LL % 7), "person tg_id % 7");
	ExpectEq(PersonPost::FromAny(page->items[0]).colorIndex(), 2, "channel preset");
	const auto editorial = PersonPost::FromAny(page->items[2]);
	Expect(editorial.editorial && editorial.extras.verified, "editorial verified");

	const auto thread = ParseCommentsPage(R"({"post_id":"1","count":2,"thread":"telenok","can_comment":true,"can_hide":false,
		"comments":[{"message_id":1,"score":0.5,"folded":false,"text":"Привет","date":"2026-11-29T10:00:00Z","own":false,
		"author":{"id":9600011,"kind":"user","name":"Мария","username":"maria_s","hue":0.36}},
		{"message_id":2,"reply_to":1,"score":0.5,"folded":false,"text":"Спасибо","own":true}]})");
	Expect(thread && thread->own() && thread->canComment && !thread->canHide, "telenok thread");
	if (thread && thread->comments.size() == 2) {
		ExpectEq(thread->comments[0].author ? thread->comments[0].author->name : QString(), u"Мария"_q, "comment author");
		Expect(thread->comments[0].date.has_value(), "comment date");
		Expect(thread->comments[1].own && thread->comments[1].replyTo == 1, "own answer");
	} else {
		Expect(false, "thread comments");
	}
	const auto added = ParseNewComment(R"({"message_id":7,"text":"Новый","own":true})");
	Expect(added && added->messageId == 7 && added->text == u"Новый"_q, "new comment");

	const auto server = QUrl(u"https://api.telenok.me/"_q);
	const auto post = NewCommentRequest(server, u"1"_q, u"Привет"_q, 3, u"Ян"_q, QString(), u"deknw"_q, u"t"_q);
	Expect(post && post->method == "POST" && post->url.path() == u"/v1/posts/1/comments"_q, "new comment request");
	Expect(post && post->body.contains("\"reply_to\":3"), "reply_to in body");
	Expect(!NewCommentRequest(server, u"1"_q, u"x"_q, std::nullopt, u"Ян"_q, QString(), QString(), QString()), "no token, no comment");
	const auto remove = RemoveCommentRequest(server, u"1"_q, 7, u"t"_q);
	Expect(remove && remove->method == "DELETE" && remove->url.path() == u"/v1/posts/1/comments/7"_q, "remove request");
	const auto report = ReportCommentRequest(server, u"1"_q, 7, ReportReason::Spam, QString(), u"0123456789abcdef"_q);
	Expect(report && report->url.path() == u"/v1/posts/1/comments/7/report"_q && report->body.contains("install"), "report comment");
}

[[nodiscard]] std::vector<Check> Checks() {
	return {
		{ "api.requests", CheckRequests },
		{ "api.init-data", CheckInitData },
		{ "api.token", CheckToken },
		{ "api.feed-page", CheckFeedPage },
		{ "api.person-posts", CheckPersonPosts },
		{ "api.post-extras", CheckPostExtras },
		{ "api.mine-and-topics", CheckMine },
		{ "api.comments", CheckComments },
		{ "api.mixing", CheckMixing },
		{ "events.lines-and-dwell", CheckEvents },
		{ "events.outbox", CheckOutbox },
		{ "api.reports", CheckReports },
		{ "inline.queries", CheckInlineQueries },
		{ "inline.codec", CheckInlineCodec },
		{ "inline.server-fixtures", CheckFixtures },
		{ "inline.events-batch", CheckEventsBatch },
		{ "inline.route-and-budget", CheckRoute },
		{ "interests.profile", CheckInterests },
	};
}

} // namespace

int main() {
	const auto checks = Checks();
	auto passed = 0;
	for (const auto &check : checks) {
		Failures.clear();
		check.run();
		if (Failures.isEmpty()) {
			++passed;
			std::printf("PASS %s\n", check.name);
		} else {
			std::printf(
				"FAIL %s: %s\n",
				check.name,
				Failures.join(u"; "_q).toUtf8().constData());
		}
	}
	std::printf("%d of %d checks passed.\n", passed, int(checks.size()));
	return (passed == int(checks.size())) ? 0 : 1;
}
