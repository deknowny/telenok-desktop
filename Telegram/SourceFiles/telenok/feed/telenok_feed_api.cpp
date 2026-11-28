/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_api.h"

#include <QtCore/QDateTime>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QRegularExpression>
#include <QtCore/QTimeZone>
#include <QtCore/QUuid>
#include <QtCore/QUrlQuery>

#include <algorithm>
#include <cmath>

namespace Telenok::Feed {
namespace {

[[nodiscard]] QString Base(const QUrl &server) {
	auto result = server.toString(QUrl::FullyEncoded);
	while (result.endsWith('/')) {
		result.chop(1);
	}
	return result;
}

[[nodiscard]] QUrl Path(const QUrl &server, const QString &path) {
	return QUrl(Base(server) + '/' + path, QUrl::StrictMode);
}

[[nodiscard]] QString EscapedId(const QString &id) {
	return QString::fromLatin1(QUrl::toPercentEncoding(id));
}

[[nodiscard]] QByteArray Compact(const QJsonObject &object) {
	return QJsonDocument(object).toJson(QJsonDocument::Compact);
}

[[nodiscard]] std::optional<QJsonObject> ParseObject(const QByteArray &json) {
	auto error = QJsonParseError();
	const auto document = QJsonDocument::fromJson(json, &error);
	if (error.error != QJsonParseError::NoError || !document.isObject()) {
		return std::nullopt;
	}
	return document.object();
}

// Ids are strings in the contract; a number is taken too.
[[nodiscard]] std::optional<QString> LosslessString(const QJsonValue &value) {
	if (value.isString()) {
		return value.toString();
	} else if (value.isDouble()) {
		return QString::number(value.toInteger());
	}
	return std::nullopt;
}

[[nodiscard]] std::optional<int64_t> Integer(const QJsonValue &value) {
	if (!value.isDouble()) {
		return std::nullopt;
	}
	const auto real = value.toDouble();
	if (real != std::floor(real)) {
		return std::nullopt;
	}
	return value.toInteger();
}

[[nodiscard]] std::optional<QString> OptionalString(const QJsonValue &value) {
	return value.isString() ? std::make_optional(value.toString()) : std::nullopt;
}

[[nodiscard]] std::optional<Author> ParseAuthor(const QJsonValue &value) {
	if (!value.isObject()) {
		return std::nullopt;
	}
	const auto object = value.toObject();
	const auto id = LosslessString(object.value(u"id"_q));
	if (!id) {
		return std::nullopt;
	}
	const auto account = object.value(u"account"_q);
	return Author{
		.id = *id,
		.account = account.isString() ? account.toString() : u"channel"_q,
		.tgId = Integer(object.value(u"tg_id"_q)),
		.handle = object.value(u"handle"_q).toString(),
		.name = object.value(u"name"_q).toString(),
		.initials = object.value(u"initials"_q).toString(),
		.hue = object.value(u"hue"_q).toDouble(0.),
	};
}

[[nodiscard]] std::optional<ServerImage> ParseImage(const QJsonValue &value) {
	const auto object = value.toObject();
	if (!object.value(u"url"_q).isString()) {
		return std::nullopt;
	}
	return ServerImage{
		.url = object.value(u"url"_q).toString(),
		.width = object.value(u"width"_q).toInt(0),
		.height = object.value(u"height"_q).toInt(0),
	};
}

// FeedMedia in Swift's enum encoding: {"photo":{"_0":…}}, {"album":{"_0":[…]}},
// {"video":{"_0":{"poster":…}}}; a link or a poll has no pictures here.
[[nodiscard]] std::vector<ServerImage> ParseImages(const QJsonValue &value) {
	auto result = std::vector<ServerImage>();
	const auto media = value.toObject();
	const auto inner = [&](const QString &key) {
		return media.value(key).toObject().value(u"_0"_q);
	};
	if (media.contains(u"photo"_q)) {
		if (auto image = ParseImage(inner(u"photo"_q))) {
			result.push_back(std::move(*image));
		}
	} else if (media.contains(u"album"_q)) {
		for (const auto &item : inner(u"album"_q).toArray()) {
			if (auto image = ParseImage(item)) {
				result.push_back(std::move(*image));
			}
		}
	} else if (media.contains(u"video"_q)) {
		const auto poster = inner(u"video"_q).toObject().value(u"poster"_q);
		if (auto image = ParseImage(poster)) {
			result.push_back(std::move(*image));
		}
	}
	return result;
}

[[nodiscard]] std::vector<std::pair<QString, int>> ParseReactions(
		const QJsonValue &value) {
	auto result = std::vector<std::pair<QString, int>>();
	const auto object = value.toObject();
	for (auto i = object.begin(); i != object.end(); ++i) {
		const auto count = i.value().toInt(0);
		if (count > 0) {
			result.emplace_back(i.key(), count);
		}
	}
	std::stable_sort(result.begin(), result.end(), [](
			const auto &a,
			const auto &b) {
		return a.second > b.second;
	});
	return result;
}

[[nodiscard]] std::optional<ServerPost> ParsePost(const QJsonObject &object) {
	const auto id = LosslessString(object.value(u"id"_q));
	const auto author = ParseAuthor(object.value(u"author"_q));
	const auto messageValue = object.value(u"channel_message_id"_q);
	const auto message = (messageValue.isUndefined() || messageValue.isNull())
		? std::make_optional(int64_t(0))
		: Integer(messageValue);
	if (!id || !author || !message) {
		return std::nullopt;
	}
	const auto stats = object.value(u"stats"_q).toObject();
	const auto published = object.value(u"published_at"_q);
	return ServerPost{
		.id = *id,
		.author = *author,
		.channelMessageId = *message,
		.score = object.value(u"score"_q).toDouble(0.),
		.text = object.value(u"text"_q).toString(),
		.publishedAt = published.isString()
			? ParseDate(published.toString())
			: std::nullopt,
		.images = ParseImages(object.value(u"media"_q)),
		.stats = {
			.likes = stats.value(u"likes"_q).toInt(0),
			.comments = stats.value(u"comments"_q).toInt(0),
			.views = stats.value(u"views"_q).toInt(0),
		},
		.liked = object.value(u"liked"_q).toBool(false),
		.reactions = ParseReactions(object.value(u"reaction_counts"_q)),
	};
}

[[nodiscard]] PostActivity ParseActivity(const QJsonValue &value) {
	const auto object = value.toObject();
	const auto get = [&](const char16_t *key) {
		return object.value(QString::fromUtf16(key)).toInt(0);
	};
	return {
		.impressions = get(u"impressions"),
		.readers = get(u"readers"),
		.readThrough = get(u"read_through"),
		.likes = get(u"likes"),
		.comments = get(u"comments"),
		.channelOpens = get(u"channel_opens"),
		.shares = get(u"shares"),
		.showLess = get(u"show_less"),
	};
}

[[nodiscard]] HttpRequest MakeRequest(
		QUrl url,
		QByteArray method,
		const QString &token,
		QByteArray body = QByteArray()) {
	return {
		.url = std::move(url),
		.method = std::move(method),
		.body = std::move(body),
		.token = token,
	};
}

[[nodiscard]] std::optional<HttpRequest> PageRequest(
		const QUrl &server,
		const QString &path,
		const std::optional<QString> &cursor,
		int limit,
		const QString &token) {
	auto url = Path(server, path);
	if (!url.isValid()) {
		return std::nullopt;
	}
	auto query = QUrlQuery();
	query.addQueryItem(
		u"limit"_q,
		QString::number(std::clamp(limit, 1, kMaxPageLimit)));
	if (cursor) {
		query.addQueryItem(
			u"cursor"_q,
			QString::fromLatin1(QUrl::toPercentEncoding(*cursor)));
	}
	url.setQuery(query.query(QUrl::FullyEncoded), QUrl::StrictMode);
	return MakeRequest(std::move(url), "GET", token);
}

[[nodiscard]] QStringList Words(const QString &text) {
	static const auto split = QRegularExpression(u"[^\\p{L}]+"_q);
	auto result = QStringList();
	for (const auto &word : text.toLower().split(split, Qt::SkipEmptyParts)) {
		if (word.size() >= 3) {
			result.push_back(word);
		}
	}
	return result;
}

} // namespace

QUrl DefaultServer() {
	return QUrl(u"https://api.telenok.me/"_q);
}

QStringList LegacyServers() {
	return {
		u"https://feed.telenok.me/"_q,
		u"https://feed.telenok.me"_q,
		u"https://feed.garvis.sh/"_q,
		u"https://feed.garvis.sh"_q,
	};
}

QString DefaultBotUsername() {
	return u"telenokapp"_q;
}

QString FormatDate(int64_t ms) {
	return QDateTime::fromMSecsSinceEpoch(ms, QTimeZone::utc()).toString(
		u"yyyy-MM-dd'T'HH:mm:ss'Z'"_q);
}

std::optional<int64_t> ParseDate(const QString &value) {
	auto date = QDateTime::fromString(value, Qt::ISODateWithMs);
	if (!date.isValid()) {
		date = QDateTime::fromString(value, Qt::ISODate);
	}
	if (!date.isValid()) {
		return std::nullopt;
	}
	return date.toMSecsSinceEpoch();
}

std::optional<HttpRequest> FeedRequest(
		const QUrl &server,
		const std::optional<QString> &cursor,
		int limit,
		const QString &token,
		std::optional<int> topicId) {
	auto result = PageRequest(server, u"v1/feed"_q, cursor, limit, token);
	if (result && topicId) {
		auto query = QUrlQuery(result->url);
		query.addQueryItem(u"topic_id"_q, QString::number(*topicId));
		result->url.setQuery(query);
	}
	return result;
}

std::optional<HttpRequest> MineRequest(
		const QUrl &server,
		const std::optional<QString> &cursor,
		int limit,
		const QString &token) {
	return PageRequest(server, u"v1/feed/mine"_q, cursor, limit, token);
}

std::optional<HttpRequest> CommentsRequest(
		const QUrl &server,
		const QString &postId,
		const QString &token) {
	if (postId.isEmpty()) {
		return std::nullopt;
	}
	return MakeRequest(
		Path(server, u"v1/posts/"_q + EscapedId(postId) + u"/comments"_q),
		"GET",
		token);
}

HttpRequest AuthRequest(const QUrl &server, const QString &initData) {
	return MakeRequest(
		Path(server, u"v1/auth/telegram"_q),
		"POST",
		QString(),
		Compact(QJsonObject{ { u"init_data"_q, initData } }));
}

HttpRequest EventsRequest(
		const QUrl &server,
		const QByteArray &body,
		const QString &token) {
	return MakeRequest(Path(server, u"v1/events"_q), "POST", token, body);
}

HttpRequest VisualityRequest(
		const QUrl &server,
		double visuality,
		const QString &token) {
	const auto rounded = std::round(std::clamp(visuality, 0., 1.) * 100.)
		/ 100.;
	return MakeRequest(
		Path(server, u"v1/profile"_q),
		"POST",
		token,
		Compact(QJsonObject{ { u"visuality"_q, rounded } }));
}

HttpRequest TopicsProfileRequest(
		const QUrl &server,
		const std::map<int, double> &topics,
		int version,
		const QString &token) {
	auto weights = QJsonObject();
	for (const auto &[id, weight] : topics) {
		weights.insert(QString::number(id), weight);
	}
	return MakeRequest(
		Path(server, u"v1/profile"_q),
		"POST",
		token,
		Compact(QJsonObject{
			{ u"topics"_q, weights },
			{ u"version"_q, version },
		}));
}

HttpRequest TopicsRequest(const QUrl &server, const QString &token) {
	return MakeRequest(Path(server, u"v1/topics"_q), "GET", token);
}

QString ReportReasonKey(ReportReason reason) {
	switch (reason) {
	case ReportReason::Spam: return u"spam"_q;
	case ReportReason::Violence: return u"violence"_q;
	case ReportReason::Porn: return u"porn"_q;
	case ReportReason::Illegal: return u"illegal"_q;
	case ReportReason::Other: return u"other"_q;
	}
	return u"other"_q;
}

std::vector<ReportReason> ReportReasons() {
	return {
		ReportReason::Spam,
		ReportReason::Violence,
		ReportReason::Porn,
		ReportReason::Illegal,
		ReportReason::Other,
	};
}

std::optional<HttpRequest> ReportRequest(
		const QUrl &server,
		const QString &postId,
		ReportReason reason,
		const QString &comment,
		const QString &token,
		const QString &install) {
	if (postId.isEmpty()) {
		return std::nullopt;
	}
	auto body = QJsonObject{ { u"reason"_q, ReportReasonKey(reason) } };
	const auto trimmed = comment.trimmed();
	if (!trimmed.isEmpty()) {
		body.insert(u"comment"_q, trimmed.left(500));
	}
	if (token.isEmpty()) {
		if (!IsValidInstall(install)) {
			return std::nullopt;
		}
		body.insert(u"install"_q, install);
	}
	return MakeRequest(
		Path(server, u"v1/posts/"_q + EscapedId(postId) + u"/report"_q),
		"POST",
		token,
		Compact(body));
}

ReportOutcome ReportOutcomeFor(int status, const QByteArray &body) {
	switch (status) {
	case 200: return ReportOutcome::Sent;
	case 404: {
		const auto object = ParseObject(body);
		return (object
			&& object->value(u"error"_q).toString() == u"post_not_found"_q)
			? ReportOutcome::Gone
			: ReportOutcome::Failed;
	}
	case 429: return ReportOutcome::TooMany;
	}
	return ReportOutcome::Failed;
}

bool IsValidInstall(const QString &value) {
	if (value.size() < 16 || value.size() > 64) {
		return false;
	}
	for (const auto ch : value) {
		const auto c = ch.unicode();
		const auto good = (c >= '0' && c <= '9')
			|| (c >= 'A' && c <= 'Z')
			|| (c >= 'a' && c <= 'z')
			|| c == '-'
			|| c == '_';
		if (!good) {
			return false;
		}
	}
	return true;
}

QString NewInstallId() {
	return QUuid::createUuid().toString(QUuid::WithoutBraces).toLower();
}

std::optional<QString> InitDataFromWebViewUrl(const QString &url) {
	const auto hash = url.indexOf('#');
	const auto question = url.indexOf('?');
	auto parts = QStringList();
	if (hash >= 0) {
		parts.push_back(url.mid(hash + 1));
	}
	if (question >= 0) {
		const auto end = (hash > question) ? hash : url.size();
		parts.push_back(url.mid(question + 1, end - question - 1));
	}
	for (const auto &part : parts) {
		for (const auto &pair : part.split('&', Qt::SkipEmptyParts)) {
			const auto equals = pair.indexOf('=');
			if (equals < 0 || pair.left(equals) != u"tgWebAppData"_q) {
				continue;
			}
			const auto decoded = QUrl::fromPercentEncoding(
				pair.mid(equals + 1).toUtf8());
			if (decoded.isEmpty()) {
				return std::nullopt;
			}
			for (const auto &field : decoded.split('&')) {
				if (field.section('=', 0, 0) == u"hash"_q) {
					return decoded;
				}
			}
			return std::nullopt;
		}
	}
	return std::nullopt;
}

bool Author::person() const {
	return !account.isEmpty() && account != u"channel"_q;
}

double ServerImage::aspect() const {
	return (width > 0 && height > 0) ? (double(width) / height) : 1.;
}

QUrl ServerImage::resolved(const QUrl &server) const {
	const auto value = QUrl(url);
	return value.scheme().isEmpty() ? server.resolved(value) : value;
}

bool ServerPost::personPost() const {
	return author.person();
}

bool ServerPost::channelPost() const {
	return messageId().has_value()
		&& !author.person()
		&& (!author.handle.isEmpty() || author.tgId.has_value());
}

std::optional<PersonPost> PersonPost::From(const ServerPost &post) {
	if (!post.personPost()) {
		return std::nullopt;
	}
	return FromAny(post);
}

PersonPost PersonPost::FromAny(const ServerPost &post) {
	return PersonPost{
		.id = post.id,
		.authorId = post.author.id,
		.name = post.author.name,
		.handle = post.author.handle,
		.tgId = post.author.tgId,
		.initials = post.author.initials.isEmpty()
			? post.author.name.left(1).toUpper()
			: post.author.initials,
		.hue = post.author.hue,
		.text = post.text,
		.images = post.images,
		.publishedAt = post.publishedAt,
		.stats = post.stats,
		.liked = post.liked,
		.reactions = post.reactions,
		.score = post.score,
	};
}

bool PersonPost::empty() const {
	return text.trimmed().isEmpty() && images.empty();
}

std::optional<int32_t> ServerPost::messageId() const {
	if (channelMessageId <= 0 || channelMessageId > INT32_MAX) {
		return std::nullopt;
	}
	return int32_t(channelMessageId);
}

std::optional<FeedPage> ParseFeedPage(const QByteArray &json) {
	const auto object = ParseObject(json);
	if (!object || !object->value(u"items"_q).isArray()) {
		return std::nullopt;
	}
	auto result = FeedPage();
	for (const auto &item : object->value(u"items"_q).toArray()) {
		if (auto post = ParsePost(item.toObject())) {
			result.items.push_back(std::move(*post));
		}
	}
	result.nextCursor = OptionalString(object->value(u"next_cursor"_q));
	return result;
}

int PostActivity::readThroughPercent() const {
	return (readers > 0)
		? int(std::round(double(readThrough) / readers * 100.))
		: 0;
}

std::optional<MinePage> ParseMinePage(const QByteArray &json) {
	const auto object = ParseObject(json);
	if (!object || !object->value(u"items"_q).isArray()) {
		return std::nullopt;
	}
	auto result = MinePage();
	for (const auto &value : object->value(u"items"_q).toArray()) {
		const auto item = value.toObject();
		if (auto post = ParsePost(item)) {
			result.items.push_back({
				.post = std::move(*post),
				.activity = ParseActivity(item.value(u"activity"_q)),
			});
		}
	}
	result.nextCursor = OptionalString(object->value(u"next_cursor"_q));
	const auto week = object->value(u"week"_q);
	if (week.isObject()) {
		const auto data = week.toObject();
		result.week = MinePage::Week{
			.days = data.value(u"days"_q).toInt(),
			.posts = data.value(u"posts"_q).toInt(),
			.activity = ParseActivity(data.value(u"activity"_q)),
		};
	}
	const auto empty = object->value(u"empty"_q);
	if (empty.isObject()) {
		const auto data = empty.toObject();
		result.empty = MinePage::Empty{
			.kind = data.value(u"kind"_q).toString(),
			.text = data.value(u"text"_q).toString(),
		};
	}
	return result;
}

QStringList TopicOrder::order(const QStringList &chips) const {
	const auto rank = [&](const QString &chip) -> std::optional<int> {
		const auto chipWords = Words(chip);
		if (chipWords.isEmpty()) {
			return std::nullopt;
		}
		for (auto index = 0; index != int(topics.size()); ++index) {
			auto names = Words(topics[index].label);
			for (const auto &term : topics[index].terms) {
				names += Words(term);
			}
			for (const auto &name : names) {
				for (const auto &word : chipWords) {
					if (word == name
						|| (name.size() >= 4 && word.startsWith(name))
						|| (word.size() >= 4 && name.startsWith(word))) {
						return index;
					}
				}
			}
		}
		return std::nullopt;
	};
	struct Ranked {
		int offset = 0;
		std::optional<int> rank;
	};
	auto ranked = std::vector<Ranked>();
	for (auto i = 0; i != chips.size(); ++i) {
		ranked.push_back({ i, rank(chips[i]) });
	}
	std::stable_sort(ranked.begin(), ranked.end(), [](
			const Ranked &a,
			const Ranked &b) {
		if (a.rank && b.rank) {
			return *a.rank < *b.rank;
		}
		return a.rank.has_value() && !b.rank.has_value();
	});
	auto result = QStringList();
	for (const auto &item : ranked) {
		result.push_back(chips[item.offset]);
	}
	return result;
}

std::optional<TopicOrder> ParseTopicOrder(const QByteArray &json) {
	const auto object = ParseObject(json);
	if (!object) {
		return std::nullopt;
	}
	auto result = TopicOrder();
	for (const auto &value : object->value(u"topics"_q).toArray()) {
		const auto topic = value.toObject();
		const auto id = Integer(topic.value(u"id"_q));
		if (!id) {
			return std::nullopt;
		}
		auto terms = QStringList();
		for (const auto &keyword : topic.value(u"keywords"_q).toArray()) {
			terms.push_back(keyword.toObject().value(u"term"_q).toString());
		}
		result.topics.push_back({
			.id = int(*id),
			.label = topic.value(u"label"_q).toString(),
			.mine = topic.value(u"mine"_q).toBool(false),
			.terms = std::move(terms),
		});
	}
	return result;
}

std::map<int32_t, CommentScore> CommentsPage::scores() const {
	auto result = std::map<int32_t, CommentScore>();
	for (const auto &comment : comments) {
		if (comment.messageId > 0 && comment.messageId <= INT32_MAX) {
			result[int32_t(comment.messageId)] = {
				.score = comment.score,
				.folded = comment.folded,
			};
		}
	}
	return result;
}

std::optional<CommentsPage> ParseCommentsPage(const QByteArray &json) {
	const auto object = ParseObject(json);
	if (!object) {
		return std::nullopt;
	}
	const auto postId = LosslessString(object->value(u"post_id"_q));
	if (!postId) {
		return std::nullopt;
	}
	auto result = CommentsPage{
		.postId = *postId,
		.count = object->value(u"count"_q).toInt(0),
	};
	for (const auto &value : object->value(u"comments"_q).toArray()) {
		const auto comment = value.toObject();
		const auto id = Integer(comment.value(u"message_id"_q));
		if (!id) {
			continue;
		}
		result.comments.push_back({
			.messageId = *id,
			.replyTo = Integer(comment.value(u"reply_to"_q)),
			.score = comment.value(u"score"_q).toDouble(0.),
			.folded = comment.value(u"folded"_q).toBool(false),
		});
	}
	return result;
}

bool Token::usable(int64_t nowMs) const {
	return (expiresAt - nowMs) > int64_t(24) * 60 * 60 * 1000;
}

bool Token::alive(int64_t nowMs) const {
	return !token.isEmpty() && expiresAt > nowMs;
}

QByteArray Token::serialize() const {
	return Compact(QJsonObject{
		{ u"token"_q, token },
		{ u"expires_at"_q, double(expiresAt) / 1000. },
	});
}

std::optional<Token> Token::FromSerialized(const QByteArray &data) {
	const auto object = ParseObject(data);
	if (!object) {
		return std::nullopt;
	}
	const auto token = object->value(u"token"_q).toString();
	const auto expires = object->value(u"expires_at"_q);
	if (token.isEmpty() || !expires.isDouble()) {
		return std::nullopt;
	}
	return Token{
		.token = token,
		.expiresAt = int64_t(std::llround(expires.toDouble() * 1000.)),
	};
}

std::optional<Token> ParseAuthResponse(const QByteArray &json) {
	const auto object = ParseObject(json);
	if (!object) {
		return std::nullopt;
	}
	const auto token = object->value(u"token"_q).toString();
	const auto expires = ParseDate(object->value(u"expires_at"_q).toString());
	if (token.isEmpty() || !expires) {
		return std::nullopt;
	}
	return Token{ .token = token, .expiresAt = *expires };
}

} // namespace Telenok::Feed
