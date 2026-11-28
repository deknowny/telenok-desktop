/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_events.h"

#include "telenok/feed/telenok_feed_api.h"

#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>

#include <algorithm>
#include <cmath>
#include <set>

namespace Telenok::Feed {
namespace {

[[nodiscard]] QByteArray Line(const QString &type, const QJsonObject &event) {
	return QJsonDocument(QJsonObject{
		{ u"type"_q, type },
		{ u"event"_q, event },
	}).toJson(QJsonDocument::Compact);
}

} // namespace

QString SignalKindKey(SignalKind kind) {
	switch (kind) {
	case SignalKind::Like: return u"like"_q;
	case SignalKind::Unlike: return u"unlike"_q;
	case SignalKind::NotInterested: return u"not_interested"_q;
	case SignalKind::UndoNotInterested: return u"undo_not_interested"_q;
	case SignalKind::HideAuthor: return u"hide_author"_q;
	case SignalKind::UnhideAuthor: return u"unhide_author"_q;
	case SignalKind::Report: return u"report"_q;
	case SignalKind::Share: return u"share"_q;
	case SignalKind::OpenChannel: return u"open_channel"_q;
	case SignalKind::OpenPost: return u"open_post"_q;
	case SignalKind::Subscribe: return u"subscribe"_q;
	case SignalKind::Unsubscribe: return u"unsubscribe"_q;
	case SignalKind::Vote: return u"vote"_q;
	case SignalKind::Expand: return u"expand"_q;
	case SignalKind::OpenMedia: return u"open_media"_q;
	case SignalKind::ExpandComments: return u"expand_comments"_q;
	}
	return QString();
}

std::vector<SignalKind> SignalKinds() {
	return {
		SignalKind::Like,
		SignalKind::Unlike,
		SignalKind::NotInterested,
		SignalKind::UndoNotInterested,
		SignalKind::HideAuthor,
		SignalKind::UnhideAuthor,
		SignalKind::Report,
		SignalKind::Share,
		SignalKind::OpenChannel,
		SignalKind::OpenPost,
		SignalKind::Subscribe,
		SignalKind::Unsubscribe,
		SignalKind::Vote,
		SignalKind::Expand,
		SignalKind::OpenMedia,
		SignalKind::ExpandComments,
	};
}

QByteArray DwellLine(const DwellEvent &event) {
	// Rounded down: a share just under a half must not cross it.
	const auto fraction = std::floor(
		std::clamp(event.maxFraction, 0., 1.) * 1000. + 1e-6) / 1000.;
	return Line(u"dwell"_q, QJsonObject{
		{ u"post_id"_q, event.postId },
		{ u"author_id"_q, event.authorId },
		{ u"position"_q, event.position },
		{ u"surface"_q, event.surface },
		{ u"started_at"_q, FormatDate(event.startedAt) },
		{ u"visible_ms"_q, event.visibleMs },
		{ u"max_fraction"_q, fraction },
		{ u"score"_q, std::isfinite(event.score) ? event.score : 0. },
	});
}

QByteArray SignalLine(
		SignalKind kind,
		const QString &postId,
		const QString &authorId,
		int64_t at) {
	return Line(u"signal"_q, QJsonObject{
		{ u"kind"_q, SignalKindKey(kind) },
		{ u"post_id"_q, postId },
		{ u"author_id"_q, authorId },
		{ u"at"_q, FormatDate(at) },
	});
}

DwellTracker::DwellTracker(QString surface) : _surface(std::move(surface)) {
}

int DwellTracker::openCount() const {
	return int(_open.size());
}

std::vector<DwellEvent> DwellTracker::update(
		const std::vector<Visible> &visible,
		int64_t nowMs) {
	auto events = std::vector<DwellEvent>();
	auto seen = std::set<QString>();
	for (const auto &item : visible) {
		if (!seen.emplace(item.post.postId).second) {
			continue;
		}
		if (auto event = updateOne(item, nowMs)) {
			events.push_back(std::move(*event));
		}
	}
	auto gone = std::vector<Visible>();
	for (const auto &[id, value] : _open) {
		if (!seen.contains(id)) {
			gone.push_back({ value.post, value.position, 0. });
		}
	}
	for (const auto &item : gone) {
		if (auto event = updateOne(item, nowMs)) {
			events.push_back(std::move(*event));
		}
	}
	return events;
}

std::optional<DwellEvent> DwellTracker::updateOne(
		const Visible &item,
		int64_t nowMs) {
	const auto &id = item.post.postId;
	const auto fraction = std::clamp(item.fraction, 0., 1.);
	auto i = _open.find(id);
	if (i == end(_open)) {
		if (fraction <= 0.) {
			return std::nullopt;
		}
		i = _open.emplace(id, Open{
			.post = item.post,
			.position = item.position,
			.startedAt = nowMs,
		}).first;
	}
	auto &value = i->second;
	value.maxFraction = std::max(value.maxFraction, fraction);
	if (fraction >= kVisible && !value.since) {
		value.since = nowMs;
	}
	if (fraction < kVisible && value.since) {
		value.visibleMs += std::max(int64_t(0), nowMs - *value.since);
		value.since = std::nullopt;
	}
	if (fraction >= kGlimpse && !value.glimpseSince) {
		value.glimpseSince = nowMs;
	}
	if (fraction < kGlimpse && value.glimpseSince) {
		value.glimpseMs += std::max(int64_t(0), nowMs - *value.glimpseSince);
		value.glimpseSince = std::nullopt;
	}
	if (fraction <= 0.) {
		const auto result = line(value);
		_open.erase(i);
		return result;
	}
	return std::nullopt;
}

std::vector<DwellEvent> DwellTracker::endAll(int64_t nowMs) {
	auto values = std::vector<Open>();
	for (auto &[id, value] : _open) {
		values.push_back(value);
	}
	_open.clear();
	std::stable_sort(values.begin(), values.end(), [](
			const Open &a,
			const Open &b) {
		return a.position < b.position;
	});
	auto events = std::vector<DwellEvent>();
	for (auto &value : values) {
		if (value.since) {
			value.visibleMs += std::max(int64_t(0), nowMs - *value.since);
			value.since = std::nullopt;
		}
		if (value.glimpseSince) {
			value.glimpseMs += std::max(
				int64_t(0),
				nowMs - *value.glimpseSince);
			value.glimpseSince = std::nullopt;
		}
		if (auto event = line(value)) {
			events.push_back(std::move(*event));
		}
	}
	return events;
}

std::optional<DwellEvent> DwellTracker::line(const Open &value) const {
	if (value.maxFraction < kGlimpse) {
		return std::nullopt;
	}
	const auto ms = (value.maxFraction >= kVisible)
		? value.visibleMs
		: value.glimpseMs;
	return DwellEvent{
		.postId = value.post.postId,
		.authorId = value.post.authorId,
		.position = value.position,
		.surface = _surface,
		.startedAt = value.startedAt,
		.visibleMs = int(std::clamp(ms, int64_t(0), int64_t(kMaxVisibleMs))),
		.maxFraction = value.maxFraction,
		.score = value.post.score,
	};
}

Outbox::Outbox(std::vector<QByteArray> lines) : _lines(std::move(lines)) {
	trim();
}

const std::vector<QByteArray> &Outbox::lines() const {
	return _lines;
}

bool Outbox::empty() const {
	return _lines.empty();
}

bool Outbox::shouldFlushNow() const {
	return int(_lines.size()) >= kFlushAt;
}

void Outbox::push(const std::vector<QByteArray> &lines) {
	_lines.insert(end(_lines), lines.begin(), lines.end());
	trim();
}

std::vector<QByteArray> Outbox::takeBatch() {
	return take(kMaxBatch);
}

std::vector<QByteArray> Outbox::take(int count) {
	count = std::clamp(count, 0, int(_lines.size()));
	auto batch = std::vector<QByteArray>(
		_lines.begin(),
		_lines.begin() + count);
	_lines.erase(_lines.begin(), _lines.begin() + count);
	return batch;
}

void Outbox::drop(int count) {
	count = std::clamp(count, 0, int(_lines.size()));
	_lines.erase(_lines.begin(), _lines.begin() + count);
}

void Outbox::putBack(const std::vector<QByteArray> &batch) {
	_lines.insert(_lines.begin(), batch.begin(), batch.end());
	trim();
}

void Outbox::trim() {
	if (int(_lines.size()) > kMaxQueue) {
		_lines.erase(
			_lines.begin(),
			_lines.begin() + (int(_lines.size()) - kMaxQueue));
	}
}

Outbox::Outcome Outbox::OutcomeFor(int status) {
	if (status >= 200 && status < 300) {
		return Outcome::Done;
	} else if (status == 401) {
		return Outcome::Unauthorized;
	} else if (status == 429) {
		return Outcome::Retry;
	} else if (status >= 400 && status < 500) {
		return Outcome::Done;
	}
	return Outcome::Retry;
}

QByteArray Outbox::Body(const std::vector<QByteArray> &lines) {
	auto result = QByteArray("{\"events\":[");
	for (auto i = 0; i != int(lines.size()); ++i) {
		if (i) {
			result.append(',');
		}
		result.append(lines[i]);
	}
	return result.append("]}");
}

QByteArray Outbox::Serialize(const std::vector<QByteArray> &lines) {
	auto result = QByteArray();
	for (const auto &line : lines) {
		result.append(line).append('\n');
	}
	return result;
}

std::vector<QByteArray> Outbox::Deserialize(const QByteArray &data) {
	auto result = std::vector<QByteArray>();
	for (const auto &line : data.split('\n')) {
		if (!line.isEmpty()) {
			result.push_back(line);
		}
	}
	return result;
}

} // namespace Telenok::Feed
