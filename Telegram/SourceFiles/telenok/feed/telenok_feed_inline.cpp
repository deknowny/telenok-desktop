/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_inline.h"

#include "telenok/feed/telenok_feed_events.h"

#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QRandomGenerator>

#include <zlib.h>

#include <algorithm>
#include <cmath>

namespace Telenok::Feed::Inline {
namespace {

[[nodiscard]] bool IsBase64UrlChar(char16_t c) {
	return (c >= '0' && c <= '9')
		|| (c >= 'A' && c <= 'Z')
		|| (c >= 'a' && c <= 'z')
		|| c == '-'
		|| c == '_';
}

[[nodiscard]] std::optional<QString> TabWord(const Tab &tab) {
	if (std::holds_alternative<ForYou>(tab)) {
		return u"fy"_q;
	} else if (const auto topic = std::get_if<Topic>(&tab)) {
		return (topic->id > 0)
			? std::make_optional(u"t"_q + QString::number(topic->id))
			: std::nullopt;
	}
	const auto &tag = std::get<Hashtag>(tab).tag;
	const auto encoded = ToBase64Url(tag.toUtf8());
	auto hasSpace = false;
	for (const auto ch : tag) {
		if (ch.isSpace()) {
			hasSpace = true;
		}
	}
	if (tag.isEmpty() || hasSpace || encoded.size() > 64) {
		return std::nullopt;
	}
	return u"h"_q + QString::fromLatin1(encoded);
}

[[nodiscard]] std::optional<QJsonObject> ParseObject(const QByteArray &json) {
	auto error = QJsonParseError();
	const auto document = QJsonDocument::fromJson(json, &error);
	if (error.error != QJsonParseError::NoError || !document.isObject()) {
		return std::nullopt;
	}
	return document.object();
}

[[nodiscard]] std::optional<int64_t> Integer(const QJsonValue &value) {
	if (!value.isDouble() || value.toDouble() != std::floor(value.toDouble())) {
		return std::nullopt;
	}
	return value.toInteger();
}

[[nodiscard]] std::optional<std::vector<QString>> Parts(
		const QByteArray &encoded,
		const QString &id) {
	auto width = 2;
	for (auto pass = 0; pass != 2; ++pass) {
		const auto prefix = (u"t1 ev "_q + id + ' ').toUtf8().size();
		const auto room = kMaxQueryBytes - int(prefix) - (2 * width + 1) - 1;
		if (room <= 0) {
			return std::nullopt;
		}
		const auto count = std::max(
			1,
			int((encoded.size() + room - 1) / room));
		const auto neededWidth = int(QString::number(count).size());
		if (neededWidth <= width) {
			auto queries = std::vector<QString>();
			for (auto index = 0; index != count; ++index) {
				const auto slice = encoded.mid(index * room, room);
				const auto query = Query(EventsPart{
					.batch = id,
					.index = index + 1,
					.count = count,
					.data = QString::fromLatin1(slice),
				});
				if (!query) {
					return std::nullopt;
				}
				queries.push_back(*query);
			}
			if (int(queries.size()) > kMaxEventParts) {
				return std::nullopt;
			}
			return queries;
		}
		width = neededWidth;
	}
	return std::nullopt;
}

} // namespace

std::optional<QString> Query(const Command &command) {
	auto text = QString();
	if (std::holds_alternative<Config>(command)) {
		text = u"t1 cfg"_q;
	} else if (const auto feed = std::get_if<FeedPageQuery>(&command)) {
		auto cursor = u"-"_q;
		if (feed->cursor) {
			if (!IsCursor(*feed->cursor)) {
				return std::nullopt;
			}
			cursor = *feed->cursor;
		}
		const auto tab = TabWord(feed->tab);
		if (!tab) {
			return std::nullopt;
		}
		text = u"t1 feed "_q + cursor + ' ' + *tab;
		if (feed->limit) {
			if (*feed->limit < 1 || *feed->limit > kMaxFeedLimit) {
				return std::nullopt;
			}
			text += ' ' + QString::number(*feed->limit);
		}
	} else {
		const auto &part = std::get<EventsPart>(command);
		if (part.batch.size() > 16
			|| !IsBase64Url(part.batch)
			|| !IsBase64Url(part.data)
			|| part.count < 1
			|| part.count > kMaxEventParts
			|| part.index < 1
			|| part.index > part.count) {
			return std::nullopt;
		}
		text = u"t1 ev %1 %2/%3 %4"_q
			.arg(part.batch)
			.arg(part.index)
			.arg(part.count)
			.arg(part.data);
	}
	if (text.toUtf8().size() > kMaxQueryBytes) {
		return std::nullopt;
	}
	return text;
}

bool IsCursor(const QString &value) {
	if (value.startsWith('~')) {
		return value.size() >= 2
			&& value.size() <= 17
			&& IsBase64Url(value.mid(1));
	}
	return value.size() <= kMaxInlineCursor && IsBase64Url(value);
}

bool IsBase64Url(const QByteArray &value) {
	return !value.isEmpty() && std::all_of(
		value.begin(),
		value.end(),
		[](char c) { return IsBase64UrlChar(char16_t(uchar(c))); });
}

bool IsBase64Url(const QString &value) {
	return !value.isEmpty() && std::all_of(
		value.begin(),
		value.end(),
		[](QChar c) { return IsBase64UrlChar(c.unicode()); });
}

QByteArray ToBase64Url(const QByteArray &data) {
	return data.toBase64(
		QByteArray::Base64UrlEncoding | QByteArray::OmitTrailingEquals);
}

std::optional<QByteArray> FromBase64Url(const QByteArray &text) {
	if (!IsBase64Url(text) || (text.size() % 4) == 1) {
		return std::nullopt;
	}
	auto result = QByteArray::fromBase64Encoding(
		text,
		QByteArray::Base64UrlEncoding
			| QByteArray::AbortOnBase64DecodingErrors);
	if (!result) {
		return std::nullopt;
	}
	return std::move(*result);
}

std::optional<QByteArray> Deflate(const QByteArray &data) {
	if (data.isEmpty()) {
		return std::nullopt;
	}
	auto stream = z_stream();
	if (deflateInit2(
			&stream,
			Z_DEFAULT_COMPRESSION,
			Z_DEFLATED,
			-MAX_WBITS,
			8,
			Z_DEFAULT_STRATEGY) != Z_OK) {
		return std::nullopt;
	}
	auto result = QByteArray(
		int(deflateBound(&stream, uLong(data.size()))),
		Qt::Uninitialized);
	stream.next_in = reinterpret_cast<Bytef*>(const_cast<char*>(
		data.constData()));
	stream.avail_in = uInt(data.size());
	stream.next_out = reinterpret_cast<Bytef*>(result.data());
	stream.avail_out = uInt(result.size());
	const auto code = deflate(&stream, Z_FINISH);
	const auto written = int(stream.total_out);
	deflateEnd(&stream);
	if (code != Z_STREAM_END) {
		return std::nullopt;
	}
	result.resize(written);
	return result;
}

std::optional<QByteArray> Inflate(const QByteArray &data, int maxBytes) {
	if (data.isEmpty() || data.size() > kMaxPayloadBytes) {
		return std::nullopt;
	}
	auto stream = z_stream();
	if (inflateInit2(&stream, -MAX_WBITS) != Z_OK) {
		return std::nullopt;
	}
	auto result = QByteArray();
	auto buffer = QByteArray(64 * 1024, Qt::Uninitialized);
	stream.next_in = reinterpret_cast<Bytef*>(const_cast<char*>(
		data.constData()));
	stream.avail_in = uInt(data.size());
	auto code = Z_OK;
	while (code == Z_OK) {
		stream.next_out = reinterpret_cast<Bytef*>(buffer.data());
		stream.avail_out = uInt(buffer.size());
		code = inflate(&stream, Z_NO_FLUSH);
		if (code != Z_OK && code != Z_STREAM_END) {
			break;
		}
		result.append(buffer.constData(), buffer.size() - stream.avail_out);
		if (result.size() > maxBytes) {
			code = Z_DATA_ERROR;
			break;
		}
		if (code == Z_OK && stream.avail_in == 0 && stream.avail_out != 0) {
			code = Z_BUF_ERROR;
			break;
		}
	}
	inflateEnd(&stream);
	if (code != Z_STREAM_END || result.isEmpty()) {
		return std::nullopt;
	}
	return result;
}

std::optional<QByteArray> Encode(const QByteArray &payload) {
	if (const auto deflated = Deflate(payload)) {
		return ToBase64Url(*deflated);
	}
	return std::nullopt;
}

std::optional<QByteArray> Decode(const QByteArray &text, int maxBytes) {
	if (const auto deflated = FromBase64Url(text)) {
		return Inflate(*deflated, maxBytes);
	}
	return std::nullopt;
}

Answer ParseAnswer(
		const std::vector<QString> &texts,
		const QString &nextOffset) {
	if (texts.size() == 1 && texts.front().startsWith(u"t1 ! "_q)) {
		const auto code = texts.front().mid(5).trimmed();
		if (code.isEmpty()) {
			return Malformed();
		}
		return Error{ code };
	}
	auto chunks = std::vector<Chunk>();
	for (const auto &text : texts) {
		if (!text.startsWith(u"t1 "_q)) {
			return Malformed();
		}
		const auto rest = text.mid(3);
		const auto space = rest.indexOf(' ');
		if (space < 0) {
			return Malformed();
		}
		const auto numbers = rest.left(space).split('/');
		const auto slice = rest.mid(space + 1);
		if (numbers.size() != 2) {
			return Malformed();
		}
		auto indexOk = false;
		auto countOk = false;
		const auto index = numbers[0].toInt(&indexOk);
		const auto count = numbers[1].toInt(&countOk);
		if (!indexOk
			|| !countOk
			|| count < 1
			|| index < 1
			|| index > count
			|| !IsBase64Url(slice)) {
			return Malformed();
		}
		chunks.push_back({ index, count, slice.toLatin1() });
	}
	if (chunks.empty()) {
		return Malformed();
	}
	return Chunks{
		.chunks = std::move(chunks),
		.nextOffset = nextOffset.isEmpty()
			? std::nullopt
			: std::make_optional(nextOffset),
	};
}

bool Payload::add(const std::vector<Chunk> &chunks) {
	for (const auto &chunk : chunks) {
		if (_count && *_count != chunk.count) {
			return false;
		} else if (chunk.count > kMaxChunks) {
			return false;
		}
		_count = chunk.count;
		const auto i = _slices.find(chunk.index);
		if (i != end(_slices) && i->second != chunk.slice) {
			return false;
		}
		_slices[chunk.index] = chunk.slice;
	}
	return true;
}

bool Payload::complete() const {
	return _count && int(_slices.size()) == *_count;
}

std::optional<QByteArray> Payload::joined() const {
	if (!complete()) {
		return std::nullopt;
	}
	auto result = QByteArray();
	for (auto index = 1; index <= *_count; ++index) {
		const auto i = _slices.find(index);
		if (i == end(_slices)) {
			return std::nullopt;
		}
		result.append(i->second);
	}
	return result;
}

std::optional<QByteArray> Payload::decoded() const {
	if (const auto text = joined()) {
		return Decode(*text);
	}
	return std::nullopt;
}

bool FeedItem::channelPost() const {
	return account == u"channel"_q && peer > 0 && msg > 0;
}

std::optional<FeedPage> ParseFeedPage(const QByteArray &json) {
	const auto object = ParseObject(json);
	if (!object || !object->value(u"items"_q).isArray()) {
		return std::nullopt;
	}
	auto result = FeedPage();
	for (const auto &value : object->value(u"items"_q).toArray()) {
		const auto item = value.toObject();
		const auto idValue = item.value(u"id"_q);
		const auto id = idValue.isString()
			? std::make_optional(idValue.toString())
			: Integer(idValue)
			? std::make_optional(QString::number(idValue.toInteger()))
			: std::nullopt;
		const auto peer = Integer(item.value(u"peer"_q));
		const auto msg = Integer(item.value(u"msg"_q));
		if (!id || !peer || !msg || *msg < INT32_MIN || *msg > INT32_MAX) {
			continue;
		}
		const auto handle = item.value(u"handle"_q).toString();
		const auto account = item.value(u"account"_q);
		result.items.push_back({
			.id = *id,
			.account = account.isString() ? account.toString() : u"channel"_q,
			.peer = *peer,
			.handle = handle.isEmpty()
				? std::nullopt
				: std::make_optional(handle),
			.msg = int32_t(*msg),
			.score = item.value(u"score"_q).toDouble(0.),
		});
	}
	const auto string = [&](const QString &key) {
		const auto value = object->value(key);
		return value.isString()
			? std::make_optional(value.toString())
			: std::nullopt;
	};
	result.nextCursor = string(u"next_cursor"_q);
	result.next = string(u"next"_q);
	return result;
}

std::optional<EventsReply> ParseEventsReply(const QByteArray &json) {
	const auto object = ParseObject(json);
	if (!object) {
		return std::nullopt;
	}
	if (const auto accepted = Integer(object->value(u"accepted"_q))) {
		return EventsResult{
			.accepted = int(*accepted),
			.rejected = int(Integer(object->value(u"rejected"_q)).value_or(0)),
		};
	}
	const auto part = Integer(object->value(u"part"_q));
	const auto parts = Integer(object->value(u"parts"_q));
	const auto have = Integer(object->value(u"have"_q));
	if (part && parts && have) {
		return EventsAck{ int(*part), int(*parts), int(*have) };
	}
	return std::nullopt;
}

std::optional<EventsBatch> EventsBatch::Make(
		const std::vector<QByteArray> &lines,
		const QString &id,
		int maxParts) {
	if (lines.empty() || id.size() > 16 || !IsBase64Url(id)) {
		return std::nullopt;
	}
	auto count = std::min(int(lines.size()), Outbox::kMaxBatch);
	while (count >= 1) {
		const auto taken = std::vector<QByteArray>(
			lines.begin(),
			lines.begin() + count);
		if (const auto encoded = Encode(Outbox::Body(taken))) {
			const auto queries = Parts(*encoded, id);
			if (queries
				&& int(queries->size()) <= std::min(maxParts, kMaxEventParts)) {
				return EventsBatch{
					.id = id,
					.lines = taken,
					.queries = *queries,
				};
			}
		}
		if (count == 1) {
			break;
		}
		count /= 2;
	}
	return std::nullopt;
}

QString EventsBatch::NewId() {
	auto bytes = QByteArray(9, Qt::Uninitialized);
	for (auto &byte : bytes) {
		byte = char(QRandomGenerator::system()->bounded(256));
	}
	return QString::fromLatin1(ToBase64Url(bytes));
}

Route::Path Route::path(int64_t nowMs) {
	if (!_httpsDown) {
		return Path::Https;
	} else if (!_probing && nowMs >= _httpsProbeAt) {
		_probing = true;
		return Path::Https;
	}
	return Path::Inline;
}

bool Route::httpsDown() const {
	return _httpsDown;
}

bool Route::inlineAvailable(int64_t nowMs) const {
	return nowMs >= _inlineNotBefore;
}

int64_t Route::inlineNotBefore() const {
	return _inlineNotBefore;
}

void Route::httpsAnswered() {
	_httpsDown = false;
	_probing = false;
	_httpsRetryDelay = 0;
	_httpsProbeAt = 0;
}

void Route::httpsUnreachable(int64_t nowMs) {
	_httpsRetryDelay = _httpsDown
		? std::min(
			int64_t(kMaxRetryMs),
			std::max(int64_t(kFirstRetryMs), _httpsRetryDelay * 2))
		: int64_t(kFirstRetryMs);
	_httpsDown = true;
	_probing = false;
	_httpsProbeAt = nowMs + _httpsRetryDelay;
}

void Route::inlineAnswered() {
	_inlineRetryDelay = 0;
	_inlineNotBefore = 0;
}

void Route::inlineSilent(int64_t nowMs) {
	_inlineRetryDelay = !_inlineRetryDelay
		? int64_t(kFirstRetryMs)
		: std::min(int64_t(kMaxRetryMs), _inlineRetryDelay * 2);
	_inlineNotBefore = nowMs + _inlineRetryDelay;
}

bool Route::Unreachable(int status, bool canceled) {
	return (status <= 0) && !canceled;
}

Budget::Budget(double perMinute, double burst)
: _perMinute(perMinute)
, _burst(burst)
, _tokens(burst) {
}

int64_t Budget::take(int64_t nowMs) {
	if (_updatedAt) {
		const auto elapsed = std::max(int64_t(0), nowMs - *_updatedAt);
		_tokens = std::min(
			_burst,
			_tokens + (elapsed / 1000.) * _perMinute / 60.);
	}
	_updatedAt = nowMs;
	_tokens -= 1.;
	if (_tokens >= 0.) {
		return 0;
	}
	return int64_t(std::ceil(-_tokens * 60. / _perMinute * 1000.));
}

} // namespace Telenok::Feed::Inline
