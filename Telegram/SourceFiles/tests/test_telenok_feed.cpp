/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_call_invite_copy.h"
#include "telenok/calls/telenok_call_invite_rules.h"
#include "telenok/calls/telenok_call_relay_rules.h"
#include "telenok/feed/telenok_feed_api.h"
#include "telenok/feed/telenok_feed_config.h"
#include "telenok/feed/telenok_feed_inline.h"
#include "telenok/net/telenok_router_watch.h"
#include "telenok/telenok_open_files.h"
#include "telenok/telenok_phone_entry.h"
#include "telenok/telenok_second_layer_rules.h"
#include "telenok/telenok_server_notices_rules.h"
#include "tests/test_telenok_feed_fixtures.h"

#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>

extern "C" {
#include <openssl/evp.h>
} // extern "C"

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
	ExpectEq(Url(CommentsRequest(server, u"101"_q, QString())), u"https://api.telenok.me/v1/posts/101/comments"_q, "comments url");
	Expect(!CommentsRequest(server, QString(), QString()), "empty post id");

	const auto auth = AuthRequest(server, u"a=1&hash=2"_q);
	ExpectEq(auth.url.toString(), u"https://api.telenok.me/v1/auth/telegram"_q, "auth url");
	ExpectEq(auth.method, QByteArray("POST"), "auth method");
	ExpectEq(Object(auth.body).value(u"init_data"_q).toString(), u"a=1&hash=2"_q, "auth body");
	Expect(auth.token.isEmpty(), "auth has no token");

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
	Expect(scores.at(13).folded, "folded");
	Expect(!scores.contains(14), "unknown");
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
	const auto keys = std::map<QString, QByteArray>{
		{ u"k1"_q, *FromHex(QString::fromLatin1(kConfigSigner)) },
	};
	ExpectEq(
		ConnectivityConfig::PinnedKeys()[u"k1"_q],
		*FromHex(u"fd0cfbf93bc1694e4922d413365f5e617c46023df2bb65b0c382bed910831893"_q),
		"pinned key");
	const auto verified = config
		? ConnectivityConfig::Verify(*config, keys)
		: std::nullopt;
	Expect(verified.has_value(), "config verifies");
	if (verified) {
		ExpectEq(verified->version, kConfigVersion, "config version");
		ExpectEq(verified->routeCount, kConfigRoutes, "config routes");
		ExpectEq(verified->signed_, *config, "kept as it came");
		Expect(ConnectivityConfig::Newer(*verified, QByteArray()), "beats nothing");
		Expect(!ConnectivityConfig::Newer(*verified, *config, keys), "same version");
		Expect(!ConnectivityConfig::Verify(*config), "the test key is not pinned");
		Expect(ConnectivityConfig::Newer(*verified, "garbage"), "beats garbage");
		Expect(!verified->mtProxies.empty(), "has mtproxies");
		const auto expected = MTProxyRoute{
			u"p2f4a413b5d54"_q,
			u"203.0.113.1"_q,
			1550,
			*FromHex(u"c1aace283267589f51e1de33a7d744d9"_q),
		};
		Expect(!verified->mtProxies.empty() && verified->mtProxies.front() == expected, "first mtproxy");

		auto object = Object(*config);
		const auto payload = object.value(u"payload"_q).toString();
		object.insert(u"payload"_q, QString(payload).replace(u"\"ttl\":"_q, u"\"ttl\": "_q));
		Expect(!ConnectivityConfig::Verify(QJsonDocument(object).toJson(), keys), "changed payload");
		object.insert(u"payload"_q, payload);
		Expect(ConnectivityConfig::Verify(QJsonDocument(object).toJson(), keys).has_value(), "re-encoded");
		object.insert(u"key"_q, u"k2"_q);
		Expect(!ConnectivityConfig::Verify(QJsonDocument(object).toJson(), keys), "unknown key");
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

void CheckCallRelay() {
	using namespace Telenok::Calls;

	for (const auto mode : { RelayMode::Auto, RelayMode::Always, RelayMode::Never }) {
		Expect(RelayModeFromKey(RelayModeKey(mode)) == mode, "mode key");
	}
	Expect(RelayModeFromKey(QByteArray()) == RelayMode::Auto, "auto by default");
	Expect(ChooseRelayOutcome(RelayMode::Auto, true) == RelayOutcome::Relay, "auto, relay");
	Expect(ChooseRelayOutcome(RelayMode::Auto, false) == RelayOutcome::Direct, "auto, no relay");
	Expect(ChooseRelayOutcome(RelayMode::Always, false) == RelayOutcome::Blocked, "always, no relay");
	Expect(ChooseRelayOutcome(RelayMode::Never, true) == RelayOutcome::Direct, "never");
	Expect(StartWithoutGrantAfter(RelayMode::Auto) == int64_t(2000), "auto, a late token");
	Expect(!StartWithoutGrantAfter(RelayMode::Always), "always waits for the token");

	const auto grant = RelayGrant::Parse(R"({"url":"wss://edge.telenok.me/v1/calls/ws","token":"t1.a.b","exp":1000})");
	Expect(grant && grant->expiresAt == 1'000'000, "grant");
	Expect(grant && grant->opens(900'000) && !grant->opens(990'000), "grant time");
	Expect(!RelayGrant::Parse(R"({"url":"ws://edge.telenok.me/","token":"t"})"), "TLS only");
	Expect(!RelayGrant::Parse(R"({"url":"wss://edge.telenok.me/","token":"t\r\nX: y"})"), "token goes to a header");
	Expect(!RelayGrant::Parse("{}"), "no grant");

	const auto server = RelayServer::From("91.108.13.2", 1400);
	Expect(server && server->ip == 0x5B6C0D02, "IPv4 server");
	Expect(!RelayServer::From("2001:67c::1", 1400), "no IPv6");
	Expect(!RelayServer::From("91.108.13", 1400), "a whole address");
	Expect(!RelayServer::From("91.108.13.2", 0), "a port");
	if (server) {
		Expect(RelayOpenFrame(0x0102, *server).toHex() == "010102045b6c0d020578", "open frame");
	}
	const auto data = ParseRelayFrame(RelayDataFrame(7, "abc"));
	Expect(data && data->op == RelayOp::Data && data->channel == 7 && data->body == "abc", "data frame");
	Expect(!ParseRelayFrame(QByteArray("\x03\x00", 2)), "a short frame");
	Expect(!ParseRelayFrame(QByteArray("\x09\x00\x01", 3)), "an unknown frame");

	const auto hello = QByteArray(16, 'T') + QByteArray(12, char(0xFF)) + QByteArray::fromHex("feffffff000000000000007b");
	Expect(IsReflectorHello(hello), "a hello");
	Expect(!IsReflectorHello(hello.left(27)), "a short hello");
	Expect(!IsReflectorHello(QByteArray(16, 'T') + QByteArray(24, 'd')), "data is no hello");

	auto channels = RelayChannels();
	const auto source = RelayChannels::Source{ .index = 1, .ip = 2, .port = 3 };
	const auto first = channels.get(source);
	const auto again = channels.get(source);
	Expect(first && first->second && first->first == 1, "a new channel");
	Expect(again && !again->second && again->first == 1, "the same channel");
	Expect(channels.source(1) == source, "back to the source");
	channels.close(1);
	const auto next = channels.get(source);
	Expect(!channels.source(1) && next && next->first == 2, "a number is not used twice");
}

void CheckCallInviteCopy() {
	using namespace Telenok::Calls;
	const auto drawer = [](const char *title) -> QByteArray {
		return QByteArray("{\"title\":\"") + title + "\",\"description\":\"d\","
			"\"facts\":[\"a\",\"b\"],\"illustration\":\"telenok\","
			"\"primary_button\":\"yes\",\"secondary_button\":\"no\"}";
	};
	const auto variant = [](
			const char *id,
			int weight,
			QByteArray languages) -> QByteArray {
		return QByteArray("{\"id\":\"") + id + "\",\"weight\":"
			+ QByteArray::number(weight) + ",\"languages\":{" + languages + "}}";
	};
	const auto answer = [](QByteArray variants) -> QByteArray {
		return QByteArray("{\"version\":1,\"variants\":[") + variants + "]}";
	};
	const QByteArray both = "\"en\":" + drawer("en") + ",\"ru\":" + drawer("ru");
	const auto parsed = InviteCopies::Parse(answer(variant("one", 100, both)));
	Expect(parsed.has_value(), "parsed");
	if (parsed) {
		const auto title = [&](const char *language) {
			const auto copy = parsed->copy(42, QString::fromLatin1(language));
			return copy ? copy->title : QString();
		};
		ExpectEq(title("ru"), u"ru"_q, "ru");
		ExpectEq(title("ru-raw"), u"ru"_q, "ru-raw");
		ExpectEq(title("uk"), u"ru"_q, "uk");
		ExpectEq(title("en_GB"), u"en"_q, "en_GB");
		ExpectEq(title("de"), u"en"_q, "de");
		ExpectEq(parsed->copy(42, u"ru"_q)->body(), u"d\n\na\nb"_q, "body");
	}

	// The same account gets the same variant on every platform.
	const auto split = InviteCopies::Parse(answer(
		variant("a", 30, "\"en\":" + drawer("first"))
			+ ","
			+ variant("b", 70, "\"en\":" + drawer("second"))));
	Expect(split.has_value(), "two variants");
	if (split) {
		ExpectEq(split->copy(2, u"en"_q)->title, u"first"_q, "low bucket");
		ExpectEq(split->copy(1, u"en"_q)->title, u"second"_q, "high bucket");
	}
	const auto none = InviteCopies::Parse(answer(QByteArray()));
	ExpectEq(none ? int(none->version()) : -1, 1, "version");
	Expect(none && !none->copy(42, u"en"_q), "no variants: the bundled texts");

	const QByteArray one = "\"en\":" + drawer("en");
	for (const auto &bad : {
		QByteArray(),
		QByteArray("[]"),
		answer(variant("a", 99, one)),
		answer(variant("a", 50, one) + "," + variant("a", 50, one)),
		answer(variant("a", 100, "\"en\":" + drawer(" "))),
		answer(variant("a", 100, "\"en\":" + drawer("a\\u202eb"))),
		answer(variant("a", 100, "\"en\":{}")),
		answer(variant("a", 100, one).replace("telenok", "unknown")),
		answer(variant("a", 100, one)).replace("\"b\"", "1"),
	}) {
		Expect(!InviteCopies::Parse(bad), QString::fromUtf8(bad));
	}

	for (const auto russian : { true, false }) {
		Expect(InviteCopy::Bundled(russian).valid(), "bundled");
	}
	ExpectEq(InviteQuery(InviteInRussian(u"ru-raw"_q)), u"invite-app ru"_q, "ru query");
	ExpectEq(InviteQuery(InviteInRussian(u"uk"_q)), u"invite-app ru"_q, "uk query");
	ExpectEq(InviteQuery(InviteInRussian(u"kk"_q)), u"invite-app ru"_q, "kk query");
	ExpectEq(InviteQuery(InviteInRussian(u"de"_q)), u"invite-app en"_q, "de query");
	Expect(InviteFitsError(u"PARTICIPANT_VERSION_OUTDATED"_q), "outdated");
	Expect(InviteFitsError(u"ERROR_INCOMPATIBLE"_q), "incompatible");
	Expect(InviteFitsError(u"ERROR_PEER_OUTDATED"_q), "peer outdated");
	Expect(!InviteFitsError(u"USER_PRIVACY_RESTRICTED"_q), "privacy");
	Expect(!InviteFitsError(u"ERROR_AUDIO_IO"_q), "audio");
}

// The cases of Android's CallInviteRulesTest and iOS's
// TelenokInviteRulesTests, the same data.
[[nodiscard]] QByteArray InviteRulesPayload(
		const QByteArray &overrides = QByteArray(),
		std::optional<int> schema = std::nullopt) {
	auto rule = Object("{\"point\":\"press\",\"surface\":\"none\","
		"\"auto_send\":false,\"title\":\"\",\"text\":\"\","
		"\"illustration\":\"phone\",\"buttons\":[],"
		"\"without_telenok\":false,\"first_call\":false,"
		"\"after_calls\":0,\"cooldown_hours\":6}");
	const auto extra = Object(overrides);
	for (auto i = extra.begin(); i != extra.end(); ++i) {
		rule.insert(i.key(), i.value());
	}
	auto assignment = QJsonObject{
		{ u"experiment"_q, u"call_invite"_q },
		{ u"version"_q, 4 },
		{ u"variant"_q, u"v_2"_q },
		{ u"start"_q, u"ci_42_4_v_2_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"_q },
		{ u"rules"_q, QJsonArray{ rule } },
	};
	if (schema) {
		assignment.insert(u"schema"_q, *schema);
	}
	return QJsonDocument(assignment).toJson(QJsonDocument::Compact);
}

void CheckInviteRulesDecode() {
	using namespace Telenok::Calls;
	Expect(InviteAssignment::Decode(InviteRulesPayload(), 42).has_value(), "valid");
	Expect(!InviteAssignment::Decode(InviteRulesPayload(), 43), "another account");
	for (const auto bad : {
		"{\"auto_send\":true}",
		"{\"point\":\"contact\",\"call_type\":\"video\"}",
		"{\"call_type\":\"hologram\"}",
		"{\"point\":\"dreaming\"}",
		"{\"surface\":\"html\"}",
		"{\"illustration\":\"cat\"}",
		"{\"image\":\"https://telenok.me.example.org/img.png\"}",
		"{\"image\":\"http://telenok.me/img.png\"}",
		"{\"image\":\"https://telenok.me:444/img.png\"}",
		"{\"image\":\"https://a@telenok.me/img.png\"}",
		"{\"after_calls\":2,\"first_call\":true}",
		"{\"after_calls\":10001}",
		"{\"after_calls\":\"2\"}",
		"{\"first_call\":1}",
		"{\"cooldown_hours\":8761}",
		"{\"cooldown_seconds\":-1}",
		"{\"cooldown_seconds\":31536001}",
		"{\"show_delay_ms\":5001}",
	}) {
		Expect(!InviteAssignment::Decode(InviteRulesPayload(bad), 42), bad);
	}
	Expect(InviteAssignment::Decode(InviteRulesPayload(
		"{\"image\":\"https://cdn.telenok.me/img.png\"}"), 42).has_value(), "image");
	Expect(!InviteAssignment::Decode(InviteRulesPayload({}, 2), 42), "schema 2");
	Expect(!InviteAssignment::Decode("{\"version\":5}", 42), "nothing else");
	Expect(!InviteAssignment::Decode(QByteArray(65537, ' '), 42), "too large");
	auto many = Object(InviteRulesPayload());
	auto rules = QJsonArray();
	for (auto i = 0; i != 33; ++i) {
		rules.push_back(many.value(u"rules"_q).toArray().at(0));
	}
	many.insert(u"rules"_q, rules);
	Expect(!InviteAssignment::Decode(QJsonDocument(many).toJson(), 42), "33 rules");
	const auto fine = rules.at(0).toObject();
	auto unknown = fine;
	unknown.insert(u"point"_q, u"dreaming"_q);
	many.insert(u"rules"_q, QJsonArray{ fine, fine });
	Expect(InviteAssignment::Decode(QJsonDocument(many).toJson(), 42).has_value(), "two rules");
	many.insert(u"rules"_q, QJsonArray{ fine, unknown });
	Expect(!InviteAssignment::Decode(QJsonDocument(many).toJson(), 42), "an unknown rule cancels the known one");
	auto control = Object(InviteRulesPayload());
	control.insert(u"rules"_q, QJsonArray());
	const auto holdout = InviteAssignment::Decode(QJsonDocument(control).toJson(), 42);
	Expect(holdout && holdout->rules.empty(), "the control group");
	control.remove(u"rules"_q);
	Expect(!InviteAssignment::Decode(QJsonDocument(control).toJson(), 42), "no rules: the usual sheet");
}

void CheckInviteRulesMatch() {
	using namespace Telenok::Calls;
	const auto assignment = InviteAssignment::Decode(InviteRulesPayload({}, 1), 42);
	Expect(assignment.has_value(), "decoded");
	if (!assignment) {
		return;
	}
	ExpectEq(
		assignment->link(),
		u"https://t.me/telenokapp?startapp=ci_42_4_v_2_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"_q,
		"link");
	const auto &rule = assignment->rules.front();
	Expect(rule.matches(InvitePoint::Press, 0, false, false, {}), "press");
	Expect(!rule.matches(InvitePoint::Dialing, 0, false, false, {}), "dialing");
	Expect(!rule.matches(InvitePoint::Press, 0, false, false, 3'600'000), "in an hour");
	Expect(rule.matches(InvitePoint::Press, 0, false, false, 6 * 3'600'000), "in six hours");

	const auto parsed = [](const char *overrides) {
		const auto one = InviteAssignment::Decode(InviteRulesPayload(overrides), 42);
		return one ? one->rules.front() : InviteRule();
	};
	const auto first = parsed("{\"first_call\":true}");
	Expect(first.matches(InvitePoint::Press, 0, false, false, {}), "the first call");
	Expect(!first.matches(InvitePoint::Press, 1, false, false, {}), "the second call");
	const auto third = parsed("{\"after_calls\":2}");
	Expect(!third.matches(InvitePoint::Press, 1, false, false, {}), "after two: early");
	Expect(third.matches(InvitePoint::Press, 2, false, false, {}), "after two");
	const auto video = parsed("{\"call_type\":\"video\"}");
	Expect(!video.matches(InvitePoint::Press, 0, false, false, {}), "video: audio");
	Expect(video.matches(InvitePoint::Press, 0, true, false, {}), "video");
	const auto absent = parsed("{\"without_telenok\":true}");
	Expect(!absent.matches(InvitePoint::Press, 0, false, false, {}), "unknown contact");
	Expect(absent.matches(InvitePoint::Press, 0, false, true, {}), "without Telenok");
	// The seconds are used instead of the older hours, a zero too.
	const auto seconds = parsed("{\"cooldown_seconds\":10}");
	Expect(!seconds.matches(InvitePoint::Press, 0, false, false, 9'999), "10 s: early");
	Expect(seconds.matches(InvitePoint::Press, 0, false, false, 10'000), "10 s");
	Expect(parsed("{\"cooldown_seconds\":0}").matches(
		InvitePoint::Press, 0, false, false, 1), "no limit");
}

void CheckInviteRulesCards() {
	using namespace Telenok::Calls;
	const auto card = [](const char *buttons) {
		return InviteAssignment::Decode(InviteRulesPayload(
			QByteArray("{\"surface\":\"banner\",\"title\":\"Позовите друга\","
				"\"text\":\"Отправить ссылку?\",\"buttons\":") + buttons + "}"), 42);
	};
	const auto good = card("[{\"action\":\"send\",\"title\":\"Пригласить\"}]");
	Expect(good.has_value(), "a card");
	if (good) {
		ExpectEq(good->rules.front().title, u"Позовите друга"_q, "title");
		Expect(good->rules.front().buttons.front().action == InviteAction::Send, "send");
	}
	const auto all = card("[{\"action\":\"share\",\"title\":\"1\"},"
		"{\"action\":\"send\",\"title\":\"2\"},{\"action\":\"copy\",\"title\":\"3\"},"
		"{\"action\":\"open\",\"title\":\"4\"},{\"action\":\"close\",\"title\":\"5\"}]");
	auto actions = QStringList();
	if (all) {
		for (const auto &button : all->rules.front().buttons) {
			actions.push_back(InviteActionKey(button.action));
		}
	}
	ExpectEq(actions.join(QChar(' ')), u"share send copy open close"_q, "the order of the buttons");
	for (const auto point : {
		"contact", "press", "dialing", "ringing", "active",
		"ended", "missed", "disconnected", "reconnecting",
	}) {
		const auto one = InviteAssignment::Decode(InviteRulesPayload(
			QByteArray("{\"point\":\"") + point + "\"}"), 42);
		Expect(one && InvitePointKey(one->rules.front().point) == QLatin1String(point), point);
	}
	Expect(!card("[]"), "no buttons");
	Expect(!card("[{\"action\":\"send\",\"title\":\"A\"},{\"action\":\"send\",\"title\":\"B\"}]"), "twice");
	Expect(!card("[{\"action\":\"teleport\",\"title\":\"A\"}]"), "unknown action");
	Expect(!card("[{\"action\":\"send\",\"title\":\" \"}]"), "blank button");
	Expect(!InviteAssignment::Decode(InviteRulesPayload(
		"{\"surface\":\"sheet\",\"title\":\"\",\"text\":\"t\","
		"\"buttons\":[{\"action\":\"close\",\"title\":\"A\"}]}"), 42), "no title");
	ExpectEq(
		InviteQuery(false, u"ci_42_4_v_2_aa"_q),
		u"invite-app en ci_42_4_v_2_aa"_q,
		"the bot gets the label");
}

void CheckInviteMatcher() {
	using namespace Telenok::Calls;
	const auto rule = [](InvitePoint point, int64_t cooldown = 0) {
		return InviteRule{ .point = point, .cooldownMs = cooldown };
	};
	const auto assignment = InviteAssignment{
		.version = 1,
		.variant = u"v"_q,
		.rules = {
			rule(InvitePoint::Ringing, 1000),
			rule(InvitePoint::Ringing),
			rule(InvitePoint::Ended),
			rule(InvitePoint::Disconnected),
		},
	};
	auto history = InviteHistory();
	auto call = InviteMatcher(0, false);
	const auto first = call.match(InvitePoint::Ringing, assignment, history, 5000);
	Expect(first && first->stamp == u"v.ringing.0"_q, "the first rule that fits");
	Expect(!call.match(InvitePoint::Ringing, assignment, history, 9000), "once in a call");
	Expect(!call.match(InvitePoint::Active, assignment, history, 5000), "no rule");

	history.remember(u"v.ringing.0"_q, 5000);
	history = InviteHistory::FromSerialized(history.serialize());
	const auto next = InviteMatcher(1, false).match(
		InvitePoint::Ringing, assignment, history, 5500);
	Expect(next && next->stamp == u"v.ringing.1"_q, "the next rule while the first waits");

	// Another contact has a history of their own.
	const auto other = InviteMatcher(0, false).match(
		InvitePoint::Ringing, assignment, InviteHistory(), 5500);
	Expect(other && other->stamp == u"v.ringing.0"_q, "another contact");

	// The limit counts from the show, not from the moment the rule fitted.
	const auto delayed = InviteAssignment::Decode(InviteRulesPayload(
		"{\"show_delay_ms\":1250,\"cooldown_seconds\":45}", 1), 42);
	Expect(delayed && delayed->rules.front().showDelayMs == 1250, "delay");
	if (delayed) {
		auto shown = InviteHistory();
		shown.remember(u"v_2.press.0"_q, 102'000);
		const auto at = [&](int64_t now) {
			return InviteMatcher(1, false).match(
				InvitePoint::Press, *delayed, shown, now).has_value();
		};
		Expect(!at(146'999) && at(147'000), "45 seconds after the show");
	}

	const auto end = [&](bool connected, bool disconnected) {
		const auto found = InviteMatcher(0, false).matchEnd(
			connected, disconnected, assignment, history, 0);
		return found ? found->stamp : QString();
	};
	ExpectEq(end(true, false), u"v.ended.2"_q, "ended");
	ExpectEq(end(false, false), u"v.ended.2"_q, "missed without its rule");
	ExpectEq(end(true, true), u"v.disconnected.3"_q, "disconnected");
	Expect(!InviteMatcher(0, false).matchEnd(
		true, false, InviteAssignment{ .variant = u"c"_q }, history, 0), "the control group");

	Expect(call.takeSend() && !call.takeSend() && call.sent(), "one invitation in a call");
	Expect(InviteConnectionFailed(QString()), "cut");
	Expect(!InviteConnectionFailed(u"PARTICIPANT_VERSION_OUTDATED"_q), "refused");
	Expect(InviteHistoryKey(1, 2) != InviteHistoryKey(2, 1), "the pair has an order");
}

void CheckInviteExposures() {
	using namespace Telenok::Calls;
	auto pending = QJsonArray();
	for (auto i = 0; i != 130; ++i) {
		pending = AppendInviteExposure(
			pending, QString::number(i), (i < 100) ? 1 : 2, u"v"_q, u"call"_q);
	}
	ExpectEq(int(pending.size()), kInviteExposuresKept, "kept");
	const auto batch = InviteExposuresBatch(pending);
	ExpectEq(int(batch.size()), kInviteExposuresBatch, "batch");
	ExpectEq(batch.at(0).toObject().value(u"event_id"_q).toString(), u"2"_q, "the oldest first");
	pending = WithoutInviteExposures(pending, batch);
	ExpectEq(int(pending.size()), 64, "the rest");
	ExpectEq(int(InviteExposuresBatch(pending).size()), 34, "one version in a batch");
	Expect(InviteExposuresBatch(QJsonArray()).isEmpty(), "nothing");
	for (const auto status : { 200, 400, 403, 422 }) {
		Expect(InviteExposuresSettled(status), QString::number(status));
	}
	for (const auto status : { 0, 401, 429, 500 }) {
		Expect(!InviteExposuresSettled(status), QString::number(status));
	}
	const auto body = Object(InviteAssignmentBody(u"ru"_q, 7));
	ExpectEq(int(body.size()), 3, "three fields, no person");
	ExpectEq(body.value(u"language"_q).toString(), u"ru"_q, "language");
	ExpectEq(body.value(u"build"_q).toInt(), 7, "build");
}

// Types digit by digit into a field with `code`, as the screen does.
[[nodiscard]] QString TypePhone(
		const QString &digits,
		QString code,
		bool kept = false) {
	auto number = QString();
	for (const auto ch : digits) {
		number += ch;
		if (const auto full = Telenok::PhoneEntry::AfterTyping(
				code,
				number,
				kept)) {
			code = full->startsWith(QChar('7')) ? u"7"_q : code;
			number = full->mid(code.size());
		}
	}
	return code + number;
}

[[nodiscard]] QString PastePhone(const QString &text, const QString &code) {
	return Telenok::PhoneEntry::AfterPasting(
		text,
		code,
		QString(),
		0,
		0).value_or(QString());
}

[[nodiscard]] QString PhoneCodeOf(QString full) {
	static const auto Codes = QStringList{
		u"1"_q, u"1242"_q, u"7"_q, u"33"_q, u"375"_q, u"380"_q, u"47"_q,
		u"44"_q, u"45"_q, u"49"_q, u"55"_q, u"62"_q, u"65"_q, u"81"_q,
		u"84"_q, u"852"_q, u"960"_q, u"961"_q,
	};
	while (!full.isEmpty() && !Codes.contains(full)) {
		full.chop(1);
	}
	return full;
}

[[nodiscard]] QString Shown(const Telenok::PhoneEntry::Fields &fields) {
	return fields.code + QChar(' ') + fields.number;
}

// Selects `from` ... `till` of the number's field and pastes, as QLineEdit
// does. The code and the number after it.
[[nodiscard]] QString PasteOver(
		const QString &was,
		int from,
		int till,
		const QString &text,
		const QString &code,
		bool chosen = false) {
	using namespace Telenok::PhoneEntry;
	const auto now = was.left(from) + text + was.mid(till);
	const auto pasted = FindPasted(
		was,
		now,
		from + int(text.size()),
		till - from);
	const auto number = Digits(now);
	const auto fields = AfterNumberEdit(
		code,
		number,
		pasted,
		PhoneCodeOf,
		chosen);
	return !pasted
		? u"typing"_q
		: Shown(fields.value_or(Fields{ code, number }));
}

void CheckPhoneTyping() {
	const auto russian = u"79123456789"_q;
	for (const auto &typed : { u"9123456789"_q, u"89123456789"_q, russian }) {
		ExpectEq(TypePhone(typed, u"7"_q), russian, typed);
	}
	ExpectEq(TypePhone(u"89123456789"_q, u"1"_q), russian, "8 after +1");
	ExpectEq(TypePhone(russian, u"1"_q), russian, "7 after +1");
	ExpectEq(TypePhone(u"89123456789"_q, QString()), russian, "8, no code");
	ExpectEq(TypePhone(u"9123456789"_q, u"8"_q), russian, "8 as the code");
	ExpectEq(TypePhone(u"84951234567"_q, u"7"_q), u"74951234567"_q, "8 495");
	ExpectEq(TypePhone(u"87012345678"_q, u"7"_q), u"77012345678"_q, "8 701");
	ExpectEq(TypePhone(u"77012345678"_q, u"7"_q), u"77012345678"_q, "7 701");

	// Abroad the code is the one of the computer's address.
	for (const auto &code : { u"31"_q, u"33"_q, u"375"_q, u"995"_q }) {
		ExpectEq(TypePhone(u"9123456789"_q, code), russian, "9 after +" + code);
	}
	for (const auto &code : { u"31"_q, u"49"_q, u"90"_q, u"380"_q, u"55"_q }) {
		ExpectEq(TypePhone(u"89123456789"_q, code), russian, "8 after +" + code);
		ExpectEq(TypePhone(russian, code), russian, "7 after +" + code);
	}
	ExpectEq(TypePhone(u"89123456789"_q, u"44"_q), russian, "8 after +44");
	ExpectEq(
		TypePhone(russian, u"31"_q, true),
		u"31"_q + russian,
		"the person chose the country");

	const std::pair<QString, QString> kept[] = {
		// Real numbers that begin alike, whole or with a digit too many.
		{ u"612345678"_q, u"31"_q },
		{ u"791234567"_q, u"31"_q },
		{ u"912345678"_q, u"34"_q },
		{ u"9123456789"_q, u"351"_q },
		{ u"9123456789"_q, u"380"_q },
		{ u"9123456789"_q, u"91"_q },
		{ u"79123456789"_q, u"91"_q },
		{ u"89123456789"_q, u"91"_q },
		{ u"7912345678"_q, u"44"_q },
		{ u"79123456789"_q, u"44"_q },
		{ u"89912345678"_q, u"52"_q },
		{ u"89512345678"_q, u"62"_q },
		{ u"79912345678"_q, u"55"_q },
		{ u"7012345678"_q, u"7"_q },
		{ u"8412345678"_q, u"7"_q },
		{ u"8722123456"_q, u"7"_q },
		{ u"2025550123"_q, u"1"_q },
		{ u"8925550123"_q, u"1"_q },
		{ u"291234567"_q, u"375"_q },
		{ u"15112345678"_q, u"49"_q },
		{ u"55501000136"_q, u"1"_q },
	};
	for (const auto &[digits, code] : kept) {
		ExpectEq(TypePhone(digits, code), code + digits, code + digits);
	}
}

// One edit in the field: `now` is what stands after the code.
void CheckPhoneEditing() {
	using namespace Telenok::PhoneEntry;
	const auto seven = u"7"_q;
	Expect(!AfterTyping(seven, u"912345678"_q), "the last digit erased");
	Expect(!AfterTyping(seven, u"912456789"_q), "a middle digit erased");
	Expect(!AfterTyping(seven, u"123456789"_q), "the first digit erased");
	Expect(!AfterTyping(seven, u"9120456789"_q), "a middle digit changed");
	Expect(!AfterTyping(seven, u"91234567890"_q), "a digit too many");
	Expect(!AfterTyping(seven, QString()), "all erased");
	Expect(!AfterTyping(QString(), QString()), "the code erased too");
	const auto russian = std::make_optional(u"79123456789"_q);
	Expect(AfterTyping(seven, u"89123456789"_q) == russian, "8 put first");
	Expect(AfterTyping(seven, u"79123456789"_q) == russian, "7 put first");
	Expect(!FindPasted(u"912 345"_q, u"912 35"_q, 5, 0), "erasing is no paste");
	Expect(!FindPasted(u"912 345"_q, u"9"_q, 1, 6), "nor a selection erased");
	Expect(!FindPasted(u"912 345"_q, u"8"_q, 1, 7), "nor a key over a selection");
	const auto same = FindPasted(u"+55"_q, u"+55 79 91234-5678"_q, 17, 3);
	Expect(same && same->text == u"+55 79 91234-5678"_q, "the same beginning");
}

void CheckPhonePasting() {
	const auto russian = u"79123456789"_q;
	for (const auto &text : {
		u"+7 (912) 345-67-89"_q,
		russian,
		u"8 (912) 345-67-89"_q,
		u"9123456789"_q,
		u"+7 8 912 345-67-89"_q,
		u"007 912 345-67-89"_q,
		u" +7\u00A0912 345 67 89\n"_q,
		u"912 345-67-89"_q,
	}) {
		ExpectEq(PastePhone(text, u"7"_q), russian, text);
	}
	ExpectEq(PastePhone(u"8 (912) 345-67-89"_q, u"1"_q), russian, "8, +1");
	ExpectEq(PastePhone(u"+7 912 345-67-89"_q, u"1"_q), russian, "+7, +1");
	ExpectEq(PastePhone(u"89123456789"_q, u"375"_q), russian, "8, +375");
	ExpectEq(PastePhone(u"89123456789"_q, QString()), russian, "8, no code");

	const auto belarus = u"375291234567"_q;
	ExpectEq(PastePhone(u"+375 29 123-45-67"_q, u"7"_q), belarus, "+375");
	ExpectEq(PastePhone(u"291234567"_q, u"375"_q), belarus, "375, local");
	ExpectEq(PastePhone(belarus, u"375"_q), belarus, "375, full");
	const auto german = u"4915112345678"_q;
	ExpectEq(PastePhone(u"+49 1511 2345678"_q, u"7"_q), german, "+49");
	ExpectEq(PastePhone(german, u"49"_q), german, "49, full");
	ExpectEq(PastePhone(u"15112345678"_q, u"49"_q), german, "49, local");
	ExpectEq(
		PastePhone(u"2025550123"_q, u"1"_q),
		u"12025550123"_q,
		"1, local");
	ExpectEq(
		PastePhone(u"+1 555 0100 0136"_q, u"7"_q),
		u"155501000136"_q,
		"+1");
	Expect(PastePhone(u"\u043F\u0440\u0438"_q, u"7"_q).isEmpty(), "letters");
}

void CheckPhonePastingInField() {
	const auto russian = u"7 9123456789"_q;
	const auto seven = u"7"_q;
	const auto old = u"900 000 0000"_q;
	const auto all = int(old.size());
	ExpectEq(PasteOver(old, 0, all, u"+79123456789"_q, seven), russian, "all, +7");
	ExpectEq(PasteOver(old, 0, all, u"9123456789"_q, seven), russian, "all, local");
	ExpectEq(PasteOver(old, 0, all, u"89123456789"_q, seven), russian, "all, 8");
	ExpectEq(PasteOver(u"8"_q, 0, 1, u"89123456789"_q, seven), russian, "over 8");
	ExpectEq(PasteOver(QString(), 0, 0, u"8 912 345-67-89"_q, seven), russian, "empty");
	ExpectEq(
		PasteOver(u"375"_q, 0, 3, u"+375291234567"_q, u"1"_q),
		u"375 291234567"_q,
		"over another code");
	ExpectEq(
		PasteOver(QString(), 0, 0, u"+375291234567"_q, u"37"_q),
		u"375 291234567"_q,
		"after a part of the code");
	ExpectEq(PasteOver(u"912 6789"_q, 3, 3, u"345"_q, seven), russian, "a piece");
	ExpectEq(
		PasteOver(u"912 000 0678 9"_q, 4, 9, u"345"_q, seven),
		russian,
		"a piece over a selection");
	ExpectEq(PasteOver(u"912"_q, 3, 3, u"3"_q, seven), u"typing"_q, "a key");
	// No such country: the pasted number goes out, not +7 and its digits.
	for (const auto &text : { u"+99966 12345"_q, u"0099966 12345"_q }) {
		ExpectEq(PasteOver(old, 0, all, text, seven), u" 9996612345"_q, text);
		ExpectEq(PasteOver(QString(), 0, 0, text, seven), u" 9996612345"_q, text);
	}
	ExpectEq(
		PasteOver(QString(), 0, 0, u"+888 1234 5678"_q, seven),
		u" 88812345678"_q,
		"a hidden country");

	// Whatever stands before the plus, and wherever the cursor is.
	const std::pair<QString, QString> foreign[] = {
		{ u"+44 7911 123456"_q, u"44 7911123456"_q },
		{ u"0044 7911 123456"_q, u"44 7911123456"_q },
		{ u"+45 12 34 56 78"_q, u"45 12345678"_q },
		{ u"\uFF0B45 12 34 56 78"_q, u"45 12345678"_q },
	};
	for (const auto &before : {
		QString(),
		u"\u202A"_q,
		u"\u202D"_q,
		u"\u200E"_q,
		u"\u2066"_q,
		u"\u2068"_q,
		u"\uFEFF"_q,
		u"tel:"_q,
		u"\u200Etel: ("_q,
	}) {
		for (const auto &[number, result] : foreign) {
			const auto text = before + number;
			ExpectEq(PasteOver(old, 0, all, text, seven), result, "all: " + text);
			ExpectEq(PasteOver(old, all, all, text, seven), result, "after: " + text);
			ExpectEq(PasteOver(old, 0, 0, text, seven), result, "before: " + text);
			ExpectEq(PasteOver(QString(), 0, 0, text, seven), result, "empty: " + text);
			ExpectEq(PasteOver(old, 0, all, text, u"1"_q, true), result, "chosen: " + text);
			for (const auto from : { 0, 1, 2 }) {
				const auto fields = Telenok::PhoneEntry::AfterCodeEdit(
					u"+7"_q,
					u"+7"_q.left(from) + text,
					from + int(text.size()),
					2 - from,
					PhoneCodeOf);
				ExpectEq(
					fields ? Shown(*fields) : u"a code"_q,
					result,
					"the code: " + text);
			}
		}
	}
	// The plus after a digit is not of the country.
	ExpectEq(PasteOver(old, 0, all, u"912 345 67 89+"_q, seven), russian, "a late plus");
}

// Selects `from` ... `till` of the code's field and pastes.
[[nodiscard]] QString PasteOverCode(
		const QString &was,
		int from,
		int till,
		const QString &text,
		bool chosen = false) {
	const auto fields = Telenok::PhoneEntry::AfterCodeEdit(
		was,
		was.left(from) + text + was.mid(till),
		from + int(text.size()),
		till - from,
		PhoneCodeOf,
		chosen);
	return fields ? Shown(*fields) : u"a code"_q;
}

void CheckPhonePastingInCode() {
	const auto russian = u"7 9123456789"_q;
	const auto belarus = u"375 291234567"_q;
	const auto seven = u"+7"_q;
	for (const auto &text : {
		u"+7 (912) 345-67-89"_q,
		u"79123456789"_q,
		u"8 (912) 345-67-89"_q,
		u"9123456789"_q,
		u"+7 8 912 345-67-89"_q,
		u"007 912 345-67-89"_q,
	}) {
		ExpectEq(PasteOverCode(seven, 2, 2, text), russian, "after: " + text);
		ExpectEq(PasteOverCode(seven, 0, 2, text), russian, "all: " + text);
		ExpectEq(PasteOverCode(seven, 1, 2, text), russian, "the digit: " + text);
	}
	for (const auto from : { 0, 1 }) {
		ExpectEq(PasteOverCode(seven, from, 2, u"84951234567"_q), u"7 4951234567"_q, "8 495");
		ExpectEq(PasteOverCode(seven, from, 2, u"87012345678"_q), u"7 7012345678"_q, "8 701");
		ExpectEq(PasteOverCode(seven, from, 2, u"7012345678"_q), u"7 7012345678"_q, "701");
	}
	ExpectEq(PasteOverCode(u"+1"_q, 0, 2, u"+79123456789"_q), russian, "over +1");
	ExpectEq(PasteOverCode(u"+1"_q, 0, 2, u"89123456789"_q), russian, "8 over +1");
	ExpectEq(PasteOverCode(u"+1"_q, 2, 2, u"89123456789"_q), russian, "8 after +1");
	ExpectEq(PasteOverCode(u"+"_q, 1, 1, u"89123456789"_q), russian, "no code");
	ExpectEq(PasteOverCode(u"+8"_q, 2, 2, u"9123456789"_q), russian, "8 as the code");

	// Over the code: the digits are read with their own one.
	const std::pair<QString, QString> over[] = {
		{ u"+375 29 123-45-67"_q, belarus },
		{ u"375291234567"_q, belarus },
		{ u"380291234567"_q, u"380 291234567"_q },
		{ u"4915112345678"_q, u"49 15112345678"_q },
		{ u"33612345678"_q, u"33 612345678"_q },
		{ u"+55 79 91234-5678"_q, u"55 79912345678"_q },
		{ u"+62 896 1234 5678"_q, u"62 89612345678"_q },
		{ u"+9607712345"_q, u"960 7712345"_q },
		{ u"+9613123456"_q, u"961 3123456"_q },
		{ u"+6581234567"_q, u"65 81234567"_q },
		{ u"6581234567"_q, u"65 81234567"_q },
		{ u"4712345678"_q, u"47 12345678"_q },
		{ u"85251234567"_q, u"852 51234567"_q },
		{ u"81312345678"_q, u"81 312345678"_q },
		{ u"84351234567"_q, u"84 351234567"_q },
		{ u"+84951234567"_q, u"84 951234567"_q },
		{ u"12425550123"_q, u"1242 5550123"_q },
		{ u"+99966 12345"_q, u" 9996612345"_q },
		{ u"0099966 12345"_q, u" 9996612345"_q },
		{ u"+888 1234 5678"_q, u" 88812345678"_q },
	};
	for (const auto &code : { seven, u"+1"_q, u"+55"_q, u"+62"_q, u"+375"_q }) {
		const auto size = int(code.size());
		for (const auto &[text, result] : over) {
			ExpectEq(PasteOverCode(code, 0, size, text), result, code + " all: " + text);
			ExpectEq(PasteOverCode(code, 1, size, text), result, code + " digits: " + text);
			if (text.startsWith(QChar('+')) || text.startsWith(u"00"_q)) {
				ExpectEq(PasteOverCode(code, size, size, text), result, code + " after: " + text);
			}
		}
	}

	// After the code: a local number of its country.
	ExpectEq(PasteOverCode(u"+375"_q, 4, 4, u"291234567"_q), belarus, "375, local");
	ExpectEq(PasteOverCode(u"+375"_q, 4, 4, u"375291234567"_q), belarus, "375, full");
	ExpectEq(PasteOverCode(u"+1"_q, 2, 2, u"2025550123"_q), u"1 2025550123"_q, "1, local");
	ExpectEq(PasteOverCode(u"+49"_q, 3, 3, u"15112345678"_q), u"49 15112345678"_q, "49, local");
	ExpectEq(PasteOverCode(u"+49"_q, 3, 3, u"4915112345678"_q), u"49 15112345678"_q, "49, full");
	ExpectEq(PasteOverCode(u"+62"_q, 3, 3, u"89612345678"_q), u"62 89612345678"_q, "62 896");
	ExpectEq(PasteOverCode(u"+55"_q, 3, 3, u"79912345678"_q), u"55 79912345678"_q, "55 79");
	ExpectEq(PasteOverCode(u"+55"_q, 3, 3, u"55991234567"_q), u"55 55991234567"_q, "55 55");
	for (const auto &text : { u"3"_q, u"375"_q, u"+375"_q, u"1242"_q }) {
		ExpectEq(PasteOverCode(seven, 0, 2, text), u"a code"_q, text);
	}
}

// Lead 24.12, the same on iOS and Android: a number without a code that begins
// with 79 or 89 is local where the person chose the country and when it is a
// real mobile of Brazil or Indonesia, else a Russian one.
void CheckPhoneCountryKept() {
	using namespace Telenok::PhoneEntry;
	const auto russian = u"7 9123456789"_q;
	const auto local = [](
			const QString &text,
			const QString &code,
			bool chosen) {
		return PasteOver(QString(), 0, 0, text, code, chosen);
	};
	for (const auto chosen : { false, true }) {
		const auto brazil = u"55 79991234567"_q;
		const auto indonesia = u"62 89612345678"_q;
		ExpectEq(local(u"79991234567"_q, u"55"_q, chosen), brazil, "55");
		ExpectEq(
			local(u"(89) 99123-4567"_q, u"55"_q, chosen),
			u"55 89991234567"_q,
			"55 89");
		ExpectEq(local(u"89612345678"_q, u"62"_q, chosen), indonesia, "62");
		ExpectEq(
			local(u"89512345678"_q, u"62"_q, chosen),
			u"62 89512345678"_q,
			"62 895");
		ExpectEq(
			local(u"89912345678"_q, u"62"_q, chosen),
			u"62 89912345678"_q,
			"62 899");
		ExpectEq(
			PasteOver(u"11 91234-5678"_q, 0, 13, u"79991234567"_q, u"55"_q, chosen),
			brazil,
			"55, over a number");
		ExpectEq(
			local(u"+55 79 99123-4567"_q, u"7"_q, chosen),
			brazil,
			"+55 over 7");
		ExpectEq(
			local(u"+7 912 345-67-89"_q, u"55"_q, chosen),
			russian,
			"+7 over 55");
		ExpectEq(local(u"89123456789"_q, u"7"_q, chosen), russian, "7");
		ExpectEq(
			PasteOverCode(u"+55"_q, 3, 3, u"79991234567"_q, chosen),
			brazil,
			"after +55");
		ExpectEq(
			TypePhone(u"79991234567"_q, u"55"_q, KeepsCountry(chosen, true, u"55"_q)),
			u"5579991234567"_q,
			"55, typed");
	}
	const auto text = u"89123456789"_q;
	for (const auto &code : { u"55"_q, u"62"_q }) {
		ExpectEq(local(u"8 912 345-67-89"_q, code, false), russian, code);
		ExpectEq(local(u"79123456789"_q, code, false), russian, code);
		ExpectEq(local(text, code, true), code + u" 89123456789"_q, code);
		const auto field = QString(QChar('+') + code);
		ExpectEq(PasteOverCode(field, 3, 3, text), russian, field);
	}
	ExpectEq(
		local(u"89612345678"_q, u"55"_q, false),
		u"7 9612345678"_q,
		"no 896 in Brazil");
	ExpectEq(
		local(u"79991234567"_q, u"62"_q, false),
		u"7 9991234567"_q,
		"no 79 in Indonesia");
	ExpectEq(local(text, u"49"_q, false), russian, "49, guessed");
	ExpectEq(local(text, u"49"_q, true), u"49 89123456789"_q, "49, chosen");
	ExpectEq(PasteOverCode(u"+49"_q, 3, 3, text), russian, "after a guess");
	ExpectEq(
		PasteOverCode(u"+49"_q, 3, 3, text, true),
		u"49 89123456789"_q,
		"after a chosen code");
	ExpectEq(TypePhone(text, u"1"_q), u"79123456789"_q, "1, guessed");
	ExpectEq(TypePhone(text, u"1"_q, true), u"189123456789"_q, "1, chosen");

	Expect(!KeepsCountry(true, true, u"7"_q), "Russia and Kazakhstan");
	Expect(!KeepsCountry(true, false, u"8"_q), "8 over an erased code");
	Expect(!KeepsCountry(false, true, u"49"_q), "a guess");
	Expect(NamesCountry(u" (+49) 1511 2345678"_q), "+");
	Expect(NamesCountry(u"0049 1511 2345678"_q), "00");
	Expect(!NamesCountry(u"00123"_q), "a short 00");
	Expect(!NamesCountry(text), "no code");
}

// Checks as the app does until it is told to start mthell anew: after how
// many seconds, -1 if not in `seconds`.
[[nodiscard]] int WatchFor(
		Telenok::Net::RouterWatch &watch,
		crl::time &now,
		int seconds,
		Telenok::Net::RouterWatch::Signs signs) {
	const auto began = now;
	while (now - began < seconds * crl::time(1000)) {
		now += Telenok::Net::RouterWatch::kCheckInterval;
		if (watch.check(now, signs)) {
			return int((now - began) / 1000);
		}
	}
	return -1;
}

void CheckRouterWatch() {
	using Watch = Telenok::Net::RouterWatch;
	const auto hour = 3600;
	const auto silent = Watch::Signs{ .running = true, .online = true };
	auto answered = silent;
	answered.answered = true;
	auto busy = silent;
	busy.busy = true;
	auto offline = silent;
	offline.online = false;
	auto stopped = silent;
	stopped.running = false;
	auto now = crl::time(1);
	{
		auto watch = Watch();
		// The first check only begins the count.
		ExpectEq(WatchFor(watch, now, hour, silent), 130, "first");
		ExpectEq(WatchFor(watch, now, hour, silent), 240, "second");
		ExpectEq(WatchFor(watch, now, hour, silent), 480, "third");
		ExpectEq(WatchFor(watch, now, hour, silent), 960, "fourth");
		ExpectEq(WatchFor(watch, now, hour, silent), 1800, "fifth");
		ExpectEq(WatchFor(watch, now, hour, silent), 1800, "longest");
		ExpectEq(WatchFor(watch, now, hour, silent), 1800, "still longest");
		// A short answer does not begin the circle again, a long one does.
		ExpectEq(WatchFor(watch, now, 60, answered), -1, "short answer");
		ExpectEq(WatchFor(watch, now, hour, silent), 1810, "after a short one");
		ExpectEq(WatchFor(watch, now, 620, answered), -1, "long answer");
		ExpectEq(WatchFor(watch, now, hour, silent), 130, "after a long one");
		watch.networkChanged();
		ExpectEq(WatchFor(watch, now, hour, silent), 130, "another network");
	}
	{
		auto watch = Watch();
		ExpectEq(WatchFor(watch, now, 110, silent), -1, "soon");
		ExpectEq(WatchFor(watch, now, 2 * hour, busy), -1, "a call");
		ExpectEq(WatchFor(watch, now, hour, silent), 130, "after the call");
		ExpectEq(WatchFor(watch, now, 2 * hour, offline), -1, "no network");
		ExpectEq(WatchFor(watch, now, 2 * hour, stopped), -1, "own proxy");
		ExpectEq(WatchFor(watch, now, 2 * hour, answered), -1, "all is well");
	}
	{
		auto watch = Watch();
		ExpectEq(WatchFor(watch, now, 110, silent), -1, "before the sleep");
		now += 8 * hour * crl::time(1000);
		ExpectEq(WatchFor(watch, now, hour, silent), 130, "after the sleep");
	}
}

void CheckSecondLayer() {
	using Rules = Telenok::SecondLayerRules;
	using Action = Rules::Action;
	const auto closed = Rules::Signs{
		.needed = true,
		.window = true,
		.login = true,
	};
	auto shown = closed;
	shown.shown = true;
	const auto second = crl::time(1000);
	{
		auto rules = Rules();
		Expect(rules.check(1, {}) == Action::None, "Telegram answers");
		auto hidden = closed;
		hidden.window = false;
		Expect(rules.check(1, hidden) == Action::None, "locked");
		auto early = closed;
		early.calm = true;
		Expect(rules.check(1, early) == Action::None, "just started");
		Expect(rules.check(2, closed) == Action::Show, "after the lock");
		Expect(rules.check(3, shown) == Action::None, "once");
		rules.closedByPerson();
		Expect(rules.check(4, closed) == Action::None, "closed");
		rules.askedAgain();
		Expect(rules.check(5, closed) == Action::Show, "asked again");
		auto answers = shown;
		answers.needed = false;
		Expect(rules.check(6, answers) == Action::Close, "Telegram is back");
		Expect(rules.check(7, closed) == Action::None, "answered just now");
		auto open = closed;
		open.needed = false;
		Expect(rules.check(6 + 40 * second, open) == Action::None, "open");
		Expect(
			rules.check(6 + 99 * second, closed) == Action::None,
			"answered less than a minute ago");
		Expect(
			rules.check(6 + 100 * second, closed) == Action::Show,
			"closed for a minute");
		Expect(rules.check(7 + 100 * second, answers) == Action::Close, "back");
		rules.askedAgain();
		Expect(
			rules.check(8 + 100 * second, closed) == Action::Show,
			"the person goes on in a closed network");
	}
	{
		auto rules = Rules();
		auto now = crl::time(1);
		rules.agreed(now);
		auto waits = shown;
		waits.needed = false; // There is a consent.
		waits.connected = true;
		Expect(rules.check(now, waits) == Action::None, "the old connection");
		Expect(
			rules.check(now + second, waits) == Action::Close,
			"connected");
		waits.connected = false;
		waits.asking = true;
		Expect(
			rules.check(now + 2 * second, waits) == Action::None,
			"a connection without an answer closes nothing");
		waits.asking = false;
		Expect(rules.check(now + 14 * second, waits) == Action::None, "waits");
		Expect(
			rules.check(now + 15 * second, waits) == Action::SayLonger,
			"no way yet");
		Expect(rules.check(now + 16 * second, waits) == Action::None, "said");
		rules.agreed(now + 20 * second);
		Expect(
			rules.check(now + 35 * second, waits) == Action::SayLonger,
			"said after another try");
		Expect(
			rules.check(now + 119 * second, waits) == Action::None,
			"still looked for");
		Expect(
			rules.check(now + 120 * second, waits) == Action::SayFailed,
			"100 seconds after the consent");
		Expect(
			rules.check(now + 121 * second, waits) == Action::None,
			"said once");
		waits.connected = true;
		Expect(rules.check(now + 124 * second, waits) == Action::Close, "late");
	}
	{
		auto rules = Rules();
		auto chats = closed;
		chats.login = false;
		auto working = chats;
		working.connected = true;
		Expect(rules.check(1, working) == Action::None, "the chats work");
		auto asking = chats;
		asking.asking = true;
		Expect(rules.check(1, asking) == Action::None, "not known yet");
		Expect(rules.check(2, chats) == Action::Show, "over the chats");
		rules.agreed(3);
		auto waits = chats;
		waits.shown = true;
		waits.needed = false;
		Expect(
			rules.check(3 + 15 * second, waits) == Action::CloseTrying,
			"the chats are let go");
	}
	{
		auto rules = Rules();
		auto chats = closed;
		chats.login = false;
		Expect(rules.check(second, closed) == Action::Show, "a sign in");
		rules.closedByPerson();
		rules.askedAgain();
		Expect(
			rules.check(4 * second, chats) == Action::None,
			"the sign in is cancelled just now");
		Expect(
			rules.check(5 * second, chats) == Action::Show,
			"the chats are closed too");
	}
}

void CheckOpenFiles() {
	const auto unlimited = ~uint64_t(0);
	const auto check = [](
			uint64_t soft,
			uint64_t hard,
			uint64_t wanted,
			std::optional<uint64_t> expected,
			const char *what) {
		ExpectEq(
			Telenok::OpenFilesLimitToSet(soft, hard, wanted),
			expected,
			what);
	};
	check(256, unlimited, 1024, 1024, "macOS");
	check(1024, 524288, 8192, 8192, "Linux");
	check(1024, 4096, 8192, 4096, "up to the hard limit");
	check(4096, 4096, 8192, std::nullopt, "nothing to raise");
	check(65536, unlimited, 8192, std::nullopt, "never lowered");
	check(unlimited, unlimited, 8192, std::nullopt, "unlimited");
	Expect(Telenok::RaiseOpenFilesLimit(), "the system's answer");
}

void CheckChatLine() {
	using namespace Telenok::Calls;
	const auto rules = ChatLineRules();
	const auto day = 24 * 3600;
	Expect(rules.due(1000, 0, 0), u"first"_q);
	Expect(!rules.due(1000 + day, 1000, 49), u"few messages"_q);
	Expect(!rules.due(999 + day, 1000, 50), u"early"_q);
	Expect(rules.due(1000 + day, 1000, 50), u"due"_q);
	Expect(!ChatLineRules{ .everyMessages = 0 }.due(1000, 0, 0), u"off"_q);

	const auto parsed = [](const QByteArray &fields) {
		const auto copies = InviteCopies::Parse(
			R"({"version":1,"variants":[{"id":"a","weight":100,)"
			+ fields
			+ R"("languages":{}}]})");
		return copies ? copies->chatLine(1) : ChatLineRules{ -1, -1 };
	};
	Expect(parsed("") == rules, u"bundled"_q);
	Expect(
		parsed(R"("chat_line_every_messages":0,"chat_line_min_hours":2,)")
			== ChatLineRules{ 0, 7200 },
		u"of the server"_q);
	Expect(
		parsed(R"("chat_line_every_messages":10001,)") == rules,
		u"out of the limits"_q);
}

// A package of the server: signed with a key made here, chosen by the rules
// of iOS and Android.
void CheckServerNotices() {
	using namespace Telenok;
	const auto notice = [](const QString &id, const QJsonObject &extra) {
		auto result = Object(R"({
"ru": { "title": "Заголовок", "text": "Текст" },
"en": { "title": "Title", "text": "Text" },
"icon": { "kind": "symbol", "value": "bell.fill" },
"action": "telenok://settings/themes", "dismissible": true,
"starts_at": 100, "ends_at": 200, "priority": 1,
"targeting": { "platforms": ["ios", "desktop"], "audience_percent": 100 }
})");
		result.insert(u"id"_q, id);
		for (auto i = extra.begin(); i != extra.end(); ++i) {
			result.insert(i.key(), i.value());
		}
		return result;
	};
	const auto payload = [](const QJsonArray &list) {
		return QJsonDocument(QJsonObject{
			{ u"format"_q, 2 },
			{ u"version"_q, 7 },
			{ u"notices"_q, list },
		}).toJson(QJsonDocument::Compact);
	};
	const auto target = ServerNotice::Target{
		.language = u"ru"_q,
		.version = u"0.1.0"_q,
		.build = 1000,
		.seed = u"seed"_q,
	};
	const auto chosen = [&](
			const QJsonArray &list,
			int64_t now = 150,
			const std::set<QString> &dismissed = {}) {
		const auto package = ServerNoticesPackage::Parse(payload(list));
		const auto result = package
			? package->select(now, target, dismissed).notice
			: std::nullopt;
		return result ? result->id : package ? u"none"_q : u"bad"_q;
	};
	const auto targeting = [](QJsonObject fields) {
		if (!fields.contains(u"platforms"_q)) {
			fields.insert(u"platforms"_q, QJsonArray{ u"desktop"_q });
		}
		if (!fields.contains(u"audience_percent"_q)) {
			fields.insert(u"audience_percent"_q, 100);
		}
		return QJsonObject{ { u"targeting"_q, fields } };
	};

	ExpectEq(chosen({ notice(u"a"_q, {}) }), u"a"_q, u"plain"_q);
	ExpectEq(chosen({}), u"none"_q, u"empty list"_q);
	ExpectEq(chosen({ notice(u"a"_q, {}) }, 99), u"none"_q, u"early"_q);
	ExpectEq(chosen({ notice(u"a"_q, {}) }, 200), u"none"_q, u"ended"_q);
	ExpectEq(
		chosen({ notice(u"a"_q, {}) }, 150, { u"a"_q }),
		u"none"_q,
		u"dismissed"_q);
	ExpectEq(
		chosen({
			notice(u"b"_q, {}),
			notice(u"a"_q, {}),
			notice(u"c"_q, { { u"priority"_q, 2 } }),
		}),
		u"c"_q,
		u"priority"_q);
	ExpectEq(
		chosen({ notice(u"b"_q, {}), notice(u"a"_q, {}) }),
		u"a"_q,
		u"smaller id"_q);
	ExpectEq(
		chosen({ notice(u"a"_q, targeting({
			{ u"platforms"_q, QJsonArray{ u"ios"_q, u"android"_q } },
		})) }),
		u"none"_q,
		u"phones only"_q);
	ExpectEq(
		chosen({ notice(u"a"_q, targeting({
			{ u"languages"_q, QJsonArray{ u"en"_q } },
		})) }),
		u"none"_q,
		u"language"_q);
	ExpectEq(
		chosen({ notice(u"a"_q, targeting({
			{ u"audience_percent"_q, 0 },
		})) }),
		u"none"_q,
		u"nobody"_q);
	ExpectEq(
		chosen({ notice(u"a"_q, targeting({
			{ u"min_version"_q, u"0.1"_q },
			{ u"max_version"_q, u"0.1.0"_q },
			{ u"min_build"_q, 1000 },
			{ u"max_build"_q, 1000 },
		})) }),
		u"a"_q,
		u"bounds are inclusive"_q);
	ExpectEq(
		chosen({ notice(u"a"_q, targeting({
			{ u"min_version"_q, u"0.1.1"_q },
		})) }),
		u"none"_q,
		u"old version"_q);
	ExpectEq(
		chosen({ notice(u"a"_q, targeting({ { u"max_build"_q, 999 } })) }),
		u"none"_q,
		u"new build"_q);
	ExpectEq(
		chosen({ notice(u"a"_q, { { u"ru"_q, u"text"_q } }) }),
		u"bad"_q,
		u"broken notice"_q);
	for (const auto &action : {
		u"telenok://nearby"_q,
		u"http://telenok.me"_q,
		u"https://user@telenok.me"_q,
		u"https://telenok.me/a b"_q,
		u"javascript:alert(1)"_q,
	}) {
		ExpectEq(
			chosen({ notice(u"a"_q, { { u"action"_q, action } }) }),
			u"none"_q,
			action);
	}

	auto release = targeting({ { u"max_build"_q, 1000 } });
	release.insert(u"dismiss_scope"_q, u"version"_q);
	release.insert(u"style"_q, u"critical"_q);
	release.insert(u"button"_q, QJsonObject{
		{ u"ru"_q, u"Обновить"_q },
		{ u"en"_q, u"Update"_q },
	});
	const auto parsed = ServerNoticesPackage::Parse(
		payload({ notice(u"r"_q, release) }));
	const auto selection = parsed
		? parsed->select(150, target, {})
		: ServerNoticesPackage::Selection();
	Expect(selection.notice.has_value(), u"release notice"_q);
	if (const auto &got = selection.notice) {
		ExpectEq(got->dismissKey(), u"r#1000#"_q, u"dismiss key"_q);
		ExpectEq(got->url, u"tg://settings/themes"_q, u"settings"_q);
		ExpectEq(got->copy(u"ru-RU"_q).title, u"Заголовок"_q, u"ru"_q);
		ExpectEq(got->copy(u"de"_q).title, u"Title"_q, u"en for others"_q);
		ExpectEq(got->button(u"ru"_q), u"Обновить"_q, u"button"_q);
		Expect(
			got->style == ServerNotice::Style::Critical,
			u"critical"_q);
	}
	Expect(selection.nextBoundary == int64_t(200), u"next change"_q);

	auto key = (EVP_PKEY*)(nullptr);
	const auto maker = EVP_PKEY_CTX_new_id(EVP_PKEY_ED25519, nullptr);
	EVP_PKEY_keygen_init(maker);
	EVP_PKEY_keygen(maker, &key);
	EVP_PKEY_CTX_free(maker);
	auto open = QByteArray(32, 0);
	auto openSize = size_t(open.size());
	EVP_PKEY_get_raw_public_key(
		key,
		reinterpret_cast<unsigned char*>(open.data()),
		&openSize);
	const auto text = payload({ notice(u"a"_q, {}) });
	auto signature = QByteArray(64, 0);
	auto signatureSize = size_t(signature.size());
	const auto signer = EVP_MD_CTX_new();
	EVP_DigestSignInit(signer, nullptr, nullptr, nullptr, key);
	EVP_DigestSign(
		signer,
		reinterpret_cast<unsigned char*>(signature.data()),
		&signatureSize,
		reinterpret_cast<const unsigned char*>(text.constData()),
		size_t(text.size()));
	EVP_MD_CTX_free(signer);
	EVP_PKEY_free(key);
	const auto envelope = [&](const QByteArray &body) {
		return QJsonDocument(QJsonObject{
			{ u"format"_q, 2 },
			{ u"key"_q, u"t"_q },
			{ u"payload"_q, QString::fromUtf8(body) },
			{ u"signature"_q, QString::fromLatin1(signature.toHex()) },
		}).toJson(QJsonDocument::Compact);
	};
	const auto keys = ServerNoticesPackage::Keys{ { u"t"_q, open } };
	const auto good = ServerNoticesPackage::Verify(envelope(text), keys);
	Expect(good && good->version() == 7, u"signed"_q);
	Expect(
		!ServerNoticesPackage::Verify(
			envelope(payload({ notice(u"b"_q, {}) })),
			keys),
		u"changed after signing"_q);
	Expect(
		!ServerNoticesPackage::Verify(envelope(text)),
		u"not our key"_q);
	Expect(
		ServerNoticesPackage::PinnedKeys().begin()->second.size() == 32,
		u"pinned key"_q);
}

[[nodiscard]] std::vector<Check> Checks() {
	return {
		{ "api.requests", CheckRequests },
		{ "api.init-data", CheckInitData },
		{ "api.token", CheckToken },
		{ "api.feed-page", CheckFeedPage },
		{ "api.person-posts", CheckPersonPosts },
		{ "api.post-extras", CheckPostExtras },
		{ "api.comments", CheckComments },
		{ "api.reports", CheckReports },
		{ "calls.relay", CheckCallRelay },
		{ "calls.invite", CheckCallInviteCopy },
		{ "net.router-watch", CheckRouterWatch },
		{ "net.second-layer", CheckSecondLayer },
		{ "calls.invite-rules", CheckInviteRulesDecode },
		{ "calls.invite-match", CheckInviteRulesMatch },
		{ "calls.invite-cards", CheckInviteRulesCards },
		{ "calls.invite-call", CheckInviteMatcher },
		{ "calls.invite-exposures", CheckInviteExposures },
		{ "accounts.open-files", CheckOpenFiles },
		{ "phone.typing", CheckPhoneTyping },
		{ "phone.editing", CheckPhoneEditing },
		{ "phone.pasting", CheckPhonePasting },
		{ "phone.field", CheckPhonePastingInField },
		{ "phone.code-field", CheckPhonePastingInCode },
		{ "phone.country", CheckPhoneCountryKept },
		{ "notices.server", CheckServerNotices },
		{ "calls.chat-line", CheckChatLine },
		{ "inline.queries", CheckInlineQueries },
		{ "inline.codec", CheckInlineCodec },
		{ "inline.server-fixtures", CheckFixtures },
		{ "inline.route-and-budget", CheckRoute },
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
