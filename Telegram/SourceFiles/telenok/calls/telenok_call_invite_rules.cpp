/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_call_invite_rules.h"

#include "telenok/calls/telenok_call_invite_copy.h"

#include <QtCore/QCryptographicHash>
#include <QtCore/QJsonDocument>
#include <QtCore/QUrl>

#include <algorithm>
#include <utility>

namespace Telenok::Calls {
namespace {

constexpr auto kMaxCalls = 10'000;
constexpr auto kMaxCooldownHours = 8760;
constexpr auto kMaxCooldownSeconds = 31'536'000;
constexpr auto kMaxShowDelay = 5000;
constexpr auto kMaxImageUrl = 2048;
constexpr auto kMaxStamps = 128;

template <typename Enum>
struct Key {
	Enum value;
	const char *name;
};

constexpr Key<InvitePoint> kPoints[] = {
	{ InvitePoint::Contact, "contact" },
	{ InvitePoint::Press, "press" },
	{ InvitePoint::Dialing, "dialing" },
	{ InvitePoint::Ringing, "ringing" },
	{ InvitePoint::Active, "active" },
	{ InvitePoint::Ended, "ended" },
	{ InvitePoint::Missed, "missed" },
	{ InvitePoint::Disconnected, "disconnected" },
	{ InvitePoint::Reconnecting, "reconnecting" },
};
constexpr Key<InviteAction> kActions[] = {
	{ InviteAction::Send, "send" },
	{ InviteAction::Copy, "copy" },
	{ InviteAction::Share, "share" },
	{ InviteAction::Open, "open" },
	{ InviteAction::Close, "close" },
};
constexpr Key<InviteSurface> kSurfaces[] = {
	{ InviteSurface::Sheet, "sheet" },
	{ InviteSurface::Banner, "banner" },
	{ InviteSurface::None, "none" },
};
constexpr Key<InviteIllustration> kIllustrations[] = {
	{ InviteIllustration::Telenok, "telenok" },
	{ InviteIllustration::Phone, "phone" },
	{ InviteIllustration::Message, "message" },
};

template <typename Enum, size_t Size>
[[nodiscard]] QString NameOf(const Key<Enum> (&keys)[Size], Enum value) {
	for (const auto &key : keys) {
		if (key.value == value) {
			return QString::fromLatin1(key.name);
		}
	}
	return QString();
}

// Reads an object strictly: a value of a wrong type is an error.
class Reader final {
public:
	explicit Reader(QJsonObject object) : _object(std::move(object)) {
	}

	[[nodiscard]] bool has(const char *key) const {
		const auto found = value(key);
		return !found.isUndefined() && !found.isNull();
	}
	[[nodiscard]] QJsonValue value(const char *key) const {
		return _object.value(QLatin1String(key));
	}

	[[nodiscard]] QString string(const char *key, bool required = false) {
		if (!has(key)) {
			_failed = _failed || required;
			return QString();
		}
		_failed = _failed || !value(key).isString();
		return value(key).toString();
	}
	[[nodiscard]] bool flag(const char *key) {
		if (!has(key)) {
			return false;
		}
		_failed = _failed || !value(key).isBool();
		return value(key).toBool();
	}
	[[nodiscard]] int64_t number(const char *key, int64_t max) {
		if (!has(key)) {
			return 0;
		}
		const auto result = InviteInteger(value(key));
		_failed = _failed || !result || (*result > max);
		return result.value_or(0);
	}
	template <typename Enum, size_t Size>
	[[nodiscard]] Enum choice(
			const char *key,
			const Key<Enum> (&keys)[Size],
			std::optional<Enum> fallback = std::nullopt) {
		if (!has(key) && fallback) {
			return *fallback;
		}
		const auto name = string(key, true);
		for (const auto &one : keys) {
			if (name == QLatin1String(one.name)) {
				return one.value;
			}
		}
		_failed = true;
		return keys[0].value;
	}

	void fail() {
		_failed = true;
	}
	[[nodiscard]] bool failed() const {
		return _failed;
	}

private:
	QJsonObject _object;
	bool _failed = false;

};

// HTTPS on telenok.me or its subdomains, no port and no user.
[[nodiscard]] bool ImageAllowed(const QString &image) {
	if (image.toUtf8().size() > kMaxImageUrl) {
		return false;
	}
	const auto url = QUrl(image, QUrl::StrictMode);
	const auto host = url.host();
	return url.isValid()
		&& (url.scheme() == QLatin1String("https"))
		&& (url.port() == -1)
		&& url.userInfo().isEmpty()
		&& (host == QLatin1String("telenok.me")
			|| host.endsWith(QLatin1String(".telenok.me")));
}

[[nodiscard]] std::optional<InviteRule> ParseRule(const QJsonValue &value) {
	if (!value.isObject()) {
		return std::nullopt;
	}
	auto reader = Reader(value.toObject());
	auto result = InviteRule{
		.point = reader.choice("point", kPoints),
		.surface = reader.choice("surface", kSurfaces),
		.title = reader.string("title"),
		.text = reader.string("text"),
		.illustration = reader.choice(
			"illustration",
			kIllustrations,
			std::make_optional(InviteIllustration::Telenok)),
		.image = reader.string("image"),
		.withoutTelenok = reader.flag("without_telenok"),
		.firstCall = reader.flag("first_call"),
		.afterCalls = int(reader.number("after_calls", kMaxCalls)),
		.showDelayMs = int(reader.number("show_delay_ms", kMaxShowDelay)),
	};
	const auto hours = reader.number("cooldown_hours", kMaxCooldownHours);
	const auto seconds = reader.number(
		"cooldown_seconds",
		kMaxCooldownSeconds);
	result.cooldownMs = 1000 * (reader.has("cooldown_seconds")
		? seconds
		: (hours * 3600));

	const auto type = reader.string("call_type");
	if (type == QLatin1String("audio") || type == QLatin1String("video")) {
		result.video = (type == QLatin1String("video"));
	} else if (reader.has("call_type")) {
		reader.fail();
	}
	if (reader.flag("auto_send") // Only on a press, OD-399.
		|| (reader.has("image") && !ImageAllowed(result.image))
		|| (result.firstCall && result.afterCalls > 0)
		|| (result.point == InvitePoint::Contact && result.video)) {
		reader.fail();
	}

	auto actions = std::set<InviteAction>();
	if (reader.has("buttons")) {
		if (!reader.value("buttons").isArray()) {
			return std::nullopt;
		}
		for (const auto &item : reader.value("buttons").toArray()) {
			auto button = Reader(item.toObject());
			const auto title = button.string("title", true);
			const auto action = button.choice("action", kActions);
			if (button.failed()
				|| !InvitePlain(title, 28)
				|| !actions.emplace(action).second) {
				return std::nullopt;
			}
			result.buttons.push_back({ title, action });
		}
	}
	const auto shown = (result.surface != InviteSurface::None);
	if (reader.failed()
		|| (result.buttons.empty() == shown)
		|| (shown
			&& (!InvitePlain(result.title, 64)
				|| !InvitePlain(result.text, 180)))) {
		return std::nullopt;
	}
	return result;
}

[[nodiscard]] bool ValidVariant(const QString &variant) {
	return !variant.isEmpty()
		&& (variant.size() <= 32)
		&& std::all_of(variant.begin(), variant.end(), [](QChar ch) {
			const auto code = ch.unicode();
			return (code >= '0' && code <= '9')
				|| (code >= 'A' && code <= 'Z')
				|| (code >= 'a' && code <= 'z')
				|| (code == '-')
				|| (code == '_');
		});
}

[[nodiscard]] bool Hex(const QString &value) {
	return std::all_of(value.begin(), value.end(), [](QChar ch) {
		const auto code = ch.unicode();
		return (code >= '0' && code <= '9')
			|| (code >= 'a' && code <= 'f')
			|| (code >= 'A' && code <= 'F');
	});
}

} // namespace

QString InvitePointKey(InvitePoint point) {
	return NameOf(kPoints, point);
}

QString InviteActionKey(InviteAction action) {
	return NameOf(kActions, action);
}

bool InviteEndPoint(InvitePoint point) {
	return (point == InvitePoint::Ended)
		|| (point == InvitePoint::Missed)
		|| (point == InvitePoint::Disconnected);
}

bool InviteRule::matches(
		InvitePoint at,
		int previous,
		bool videoCall,
		bool absent,
		std::optional<int64_t> elapsedMs) const {
	return (point == at)
		&& (!firstCall || !previous)
		&& (previous >= afterCalls)
		&& (!withoutTelenok || absent)
		&& (!video || *video == videoCall)
		&& (!cooldownMs || !elapsedMs || *elapsedMs >= cooldownMs);
}

QString InviteAssignment::link() const {
	return QStringLiteral("https://t.me/telenokapp?startapp=") + start;
}

std::optional<InviteAssignment> InviteAssignment::Decode(
		const QByteArray &json,
		uint64_t caller) {
	if (json.size() > kMaxBytes) {
		return std::nullopt;
	}
	auto reader = Reader(QJsonDocument::fromJson(json).object());
	const auto version = InviteInteger(reader.value("version")).value_or(0);
	auto result = InviteAssignment{
		.version = version,
		.variant = reader.string("variant", true),
		.start = reader.string("start", true),
	};
	const auto rules = reader.value("rules");
	if (reader.failed()
		|| !rules.isArray()
		|| rules.toArray().size() > kMaxRules
		|| (reader.has("schema")
			&& InviteInteger(reader.value("schema")) != 1)
		|| version <= 0
		|| !ValidVariant(result.variant)) {
		return std::nullopt;
	}
	for (const auto &value : rules.toArray()) {
		auto rule = ParseRule(value);
		if (!rule) {
			return std::nullopt;
		}
		result.rules.push_back(std::move(*rule));
	}
	const auto prefix = QStringLiteral("ci_%1_%2_").arg(caller).arg(version)
		+ result.variant
		+ QChar('_');
	if (!result.start.startsWith(prefix)
		|| (result.start.size() != prefix.size() + 32)
		|| !Hex(result.start.mid(prefix.size()))) {
		return std::nullopt;
	}
	return result;
}

void InviteHistory::remember(const QString &stamp, int64_t nowMs) {
	shown[stamp] = nowMs;
	while (shown.size() > kMaxStamps) {
		shown.erase(std::min_element(
			shown.begin(),
			shown.end(),
			[](const auto &a, const auto &b) { return a.second < b.second; }));
	}
}

QByteArray InviteHistory::serialize() const {
	auto stamps = QJsonObject();
	for (const auto &[stamp, at] : shown) {
		stamps.insert(stamp, double(at));
	}
	return QJsonDocument(QJsonObject{
		{ QStringLiteral("calls"), calls },
		{ QStringLiteral("without_telenok"), withoutTelenok },
		{ QStringLiteral("shown"), stamps },
	}).toJson(QJsonDocument::Compact);
}

InviteHistory InviteHistory::FromSerialized(const QByteArray &data) {
	const auto object = QJsonDocument::fromJson(data).object();
	auto result = InviteHistory{
		.calls = std::clamp(
			object.value(QLatin1String("calls")).toInt(),
			0,
			kMaxCalls),
		.withoutTelenok = object.value(
			QLatin1String("without_telenok")).toBool(),
	};
	const auto stamps = object.value(QLatin1String("shown")).toObject();
	for (auto i = stamps.begin(); i != stamps.end(); ++i) {
		result.shown.emplace(i.key(), int64_t(i.value().toDouble()));
	}
	return result;
}

QByteArray InviteHistoryKey(uint64_t caller, uint64_t peer) {
	return "telenok_invite_" + QCryptographicHash::hash(
		QByteArray::number(qulonglong(caller))
			+ ':'
			+ QByteArray::number(qulonglong(peer)),
		QCryptographicHash::Sha256).toHex();
}

InviteMatcher::InviteMatcher(int previous, bool video)
: _previous(previous)
, _video(video) {
}

std::optional<InviteMatcher::Match> InviteMatcher::match(
		InvitePoint point,
		const InviteAssignment &assignment,
		const InviteHistory &history,
		int64_t nowMs) {
	if (_visited.count(point)) {
		return std::nullopt;
	}
	auto index = 0;
	for (const auto &rule : assignment.rules) {
		const auto stamp = assignment.variant
			+ QChar('.')
			+ InvitePointKey(point)
			+ QChar('.')
			+ QString::number(index++);
		const auto i = history.shown.find(stamp);
		const auto elapsed = (i != history.shown.end())
			? std::make_optional(nowMs - i->second)
			: std::nullopt;
		if (rule.matches(
				point,
				_previous,
				_video,
				history.withoutTelenok,
				elapsed)) {
			_visited.emplace(point);
			return Match{ rule, stamp };
		}
	}
	return std::nullopt;
}

std::optional<InviteMatcher::Match> InviteMatcher::matchEnd(
		bool connected,
		bool disconnected,
		const InviteAssignment &assignment,
		const InviteHistory &history,
		int64_t nowMs) {
	const auto point = disconnected
		? InvitePoint::Disconnected
		: connected
		? InvitePoint::Ended
		: InvitePoint::Missed;
	if (auto result = match(point, assignment, history, nowMs)) {
		return result;
	}
	return match(InvitePoint::Ended, assignment, history, nowMs);
}

bool InviteMatcher::takeSend() {
	return !std::exchange(_sent, true);
}

bool InviteMatcher::sent() const {
	return _sent;
}

bool InviteConnectionFailed(const QString &error) {
	for (const auto refusal : {
		"USER_PRIVACY_RESTRICTED",
		"PARTICIPANT_VERSION_OUTDATED",
		"CALL_PROTOCOL_LAYER_INVALID",
		"ERROR_INCOMPATIBLE",
		"ERROR_PEER_OUTDATED",
		"ERROR_PRIVACY",
		"ERROR_AUDIO_IO",
		"ERROR_LOCALIZED",
		"ERROR_CONNECTION_SERVICE",
		"ERROR_INSECURE_UPGRADE",
	}) {
		if (error == QLatin1String(refusal)) {
			return false;
		}
	}
	return true;
}

QByteArray InviteAssignmentBody(const QString &language, int build) {
	return QJsonDocument(QJsonObject{
		{ QStringLiteral("language"), language },
		{ QStringLiteral("build"), build },
		{ QStringLiteral("policy_revision"), 0 },
	}).toJson(QJsonDocument::Compact);
}

QJsonArray AppendInviteExposure(
		QJsonArray pending,
		const QString &eventId,
		int64_t version,
		const QString &variant,
		const QString &event) {
	pending.push_back(QJsonObject{
		{ QStringLiteral("event_id"), eventId },
		{ QStringLiteral("revision"), double(version) },
		{ QStringLiteral("variant"), variant },
		{ QStringLiteral("event"), event },
	});
	while (pending.size() > kInviteExposuresKept) {
		pending.removeFirst();
	}
	return pending;
}

QJsonArray InviteExposuresBatch(const QJsonArray &pending) {
	auto result = QJsonArray();
	const auto same = [&](const QJsonObject &item, const char *key) {
		const auto name = QLatin1String(key);
		return item.value(name) == pending.at(0).toObject().value(name);
	};
	for (const auto &value : pending) {
		const auto item = value.toObject();
		if (result.size() >= kInviteExposuresBatch
			|| !same(item, "revision")
			|| !same(item, "variant")) {
			break;
		}
		result.push_back(item);
	}
	return result;
}

QJsonArray WithoutInviteExposures(
		const QJsonArray &pending,
		const QJsonArray &sent) {
	const auto id = QLatin1String("event_id");
	auto ids = std::set<QString>();
	for (const auto &value : sent) {
		ids.emplace(value.toObject().value(id).toString());
	}
	auto result = QJsonArray();
	for (const auto &value : pending) {
		if (!ids.count(value.toObject().value(id).toString())) {
			result.push_back(value);
		}
	}
	return result;
}

QByteArray InviteExposuresBody(const QJsonArray &batch) {
	return QJsonDocument(QJsonObject{
		{ QStringLiteral("events"), batch },
	}).toJson(QJsonDocument::Compact);
}

bool InviteExposuresSettled(int status) {
	return (status == 200)
		|| (status == 400)
		|| (status == 403)
		|| (status == 422);
}

} // namespace Telenok::Calls
