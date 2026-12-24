/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_server_notices_rules.h"

#include <QtCore/QCryptographicHash>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QUrl>

extern "C" {
#include <openssl/evp.h>
} // extern "C"

#include <algorithm>
#include <array>
#include <cmath>
#include <memory>

namespace Telenok {
namespace {

constexpr auto kFormat = 2;
constexpr auto kKeySize = 32;
constexpr auto kSignatureSize = 64;
constexpr auto kPlatform = "desktop";

[[nodiscard]] std::optional<int64_t> Integer(const QJsonValue &value) {
	const auto number = value.toDouble();
	return (value.isDouble()
		&& std::abs(number) < 9007199254740992.
		&& number == std::floor(number))
		? std::make_optional(int64_t(number))
		: std::nullopt;
}

[[nodiscard]] bool Absent(const QJsonValue &value) {
	return value.isUndefined() || value.isNull();
}

[[nodiscard]] bool Signed(
		const QByteArray &payload,
		const QByteArray &signature,
		const QByteArray &key) {
	if (key.size() != kKeySize || signature.size() != kSignatureSize) {
		return false;
	}
	const auto pkey = std::unique_ptr<EVP_PKEY, decltype(&EVP_PKEY_free)>(
		EVP_PKEY_new_raw_public_key(
			EVP_PKEY_ED25519,
			nullptr,
			reinterpret_cast<const unsigned char*>(key.constData()),
			size_t(key.size())),
		&EVP_PKEY_free);
	const auto context = std::unique_ptr<
		EVP_MD_CTX,
		decltype(&EVP_MD_CTX_free)>(EVP_MD_CTX_new(), &EVP_MD_CTX_free);
	return pkey
		&& context
		&& (EVP_DigestVerifyInit(
			context.get(),
			nullptr,
			nullptr,
			nullptr,
			pkey.get()) == 1)
		&& (EVP_DigestVerify(
			context.get(),
			reinterpret_cast<const unsigned char*>(signature.constData()),
			size_t(signature.size()),
			reinterpret_cast<const unsigned char*>(payload.constData()),
			size_t(payload.size())) == 1);
}

[[nodiscard]] std::optional<std::array<uint32_t, 3>> Version(
		const QString &text) {
	auto result = std::array<uint32_t, 3>{};
	const auto parts = text.split(QChar('.'));
	if (parts.size() > int(result.size())) {
		return std::nullopt;
	}
	for (auto i = 0; i != int(parts.size()); ++i) {
		const auto digits = !parts[i].isEmpty()
			&& std::all_of(parts[i].begin(), parts[i].end(), [](QChar ch) {
				return (ch >= QChar('0')) && (ch <= QChar('9'));
			});
		auto ok = false;
		result[i] = parts[i].toUInt(&ok);
		if (!digits || !ok) {
			return std::nullopt;
		}
	}
	return result;
}

// telenok://nearby is only on iOS, so there is no address for it here.
[[nodiscard]] QString Address(const QString &action) {
	if (action == QLatin1String("telenok://settings")
		|| action == QLatin1String("telenok://settings/themes")
		|| action == QLatin1String("telenok://settings/devices")) {
		return QStringLiteral("tg://")
			+ action.mid(int(qstrlen("telenok://")));
	}
	const auto text = action.startsWith(QLatin1String("t.me/"))
		? (QStringLiteral("https://") + action)
		: action;
	const auto bad = std::any_of(text.begin(), text.end(), [](QChar ch) {
		return ch.isSpace()
			|| (ch == QChar('\\'))
			|| (ch.category() == QChar::Other_Control);
	});
	const auto url = QUrl(text, QUrl::StrictMode);
	return (!bad
		&& text.startsWith(QLatin1String("https://"))
		&& url.isValid()
		&& !url.host().isEmpty()
		&& url.userInfo().isEmpty())
		? text
		: QString();
}

[[nodiscard]] std::optional<ServerNotice::Copy> ParseCopy(
		const QJsonValue &value) {
	const auto object = value.toObject();
	const auto title = object.value(QLatin1String("title"));
	const auto text = object.value(QLatin1String("text"));
	return (title.isString() && text.isString())
		? std::make_optional(ServerNotice::Copy{
			.title = title.toString(),
			.text = text.toString(),
		})
		: std::nullopt;
}

[[nodiscard]] std::optional<std::vector<QString>> ParseStrings(
		const QJsonValue &value) {
	if (!value.isArray()) {
		return std::nullopt;
	}
	auto result = std::vector<QString>();
	for (const auto &entry : value.toArray()) {
		if (!entry.isString()) {
			return std::nullopt;
		}
		result.push_back(entry.toString());
	}
	return result;
}

[[nodiscard]] bool ParseTargeting(
		const QJsonObject &object,
		ServerNotice &to) {
	const auto platforms = ParseStrings(
		object.value(QLatin1String("platforms")));
	const auto percent = Integer(
		object.value(QLatin1String("audience_percent")));
	const auto languages = object.value(QLatin1String("languages"));
	if (!platforms || !percent) {
		return false;
	}
	to.platforms = *platforms;
	to.audiencePercent = *percent;
	if (!Absent(languages)) {
		const auto list = ParseStrings(languages);
		if (!list) {
			return false;
		}
		to.languages = *list;
	}
	const auto version = [&](
			const char *key,
			std::optional<QString> &field) {
		const auto value = object.value(QLatin1String(key));
		if (Absent(value)) {
			return true;
		} else if (!value.isString()) {
			return false;
		}
		field = value.toString();
		return true;
	};
	const auto build = [&](
			const char *key,
			std::optional<int64_t> &field) {
		const auto value = object.value(QLatin1String(key));
		if (Absent(value)) {
			return true;
		}
		field = Integer(value);
		return field.has_value();
	};
	return version("min_version", to.minVersion)
		&& version("max_version", to.maxVersion)
		&& build("min_build", to.minBuild)
		&& build("max_build", to.maxBuild);
}

[[nodiscard]] std::optional<ServerNotice> ParseNotice(
		const QJsonObject &object) {
	const auto string = [&](const char *key) {
		return object.value(QLatin1String(key)).toString();
	};
	const auto ru = ParseCopy(object.value(QLatin1String("ru")));
	const auto en = ParseCopy(object.value(QLatin1String("en")));
	const auto icon = object.value(QLatin1String("icon")).toObject();
	const auto kind = icon.value(QLatin1String("kind")).toString();
	const auto value = icon.value(QLatin1String("value")).toString();
	const auto dismissible = object.value(QLatin1String("dismissible"));
	const auto startsAt = Integer(object.value(QLatin1String("starts_at")));
	const auto endsAt = Integer(object.value(QLatin1String("ends_at")));
	const auto priority = Integer(object.value(QLatin1String("priority")));
	auto result = ServerNotice();
	if (string("id").isEmpty()
		|| !ru
		|| !en
		|| (kind != QLatin1String("emoji")
			&& kind != QLatin1String("symbol"))
		|| value.isEmpty()
		|| !object.value(QLatin1String("action")).isString()
		|| !dismissible.isBool()
		|| !startsAt
		|| !endsAt
		|| !priority
		|| !ParseTargeting(
			object.value(QLatin1String("targeting")).toObject(),
			result)) {
		return std::nullopt;
	}
	const auto button = object.value(QLatin1String("button")).toObject();
	const auto buttonRu = button.value(QLatin1String("ru")).toString();
	const auto buttonEn = button.value(QLatin1String("en")).toString();
	if (!buttonRu.trimmed().isEmpty() && !buttonEn.trimmed().isEmpty()) {
		result.buttonRu = buttonRu.trimmed();
		result.buttonEn = buttonEn.trimmed();
	}
	const auto style = string("style"); // An unknown one is a usual notice.
	result.style = (style == QLatin1String("critical"))
		? ServerNotice::Style::Critical
		: (style == QLatin1String("important"))
		? ServerNotice::Style::Important
		: ServerNotice::Style::Info;
	(kind == QLatin1String("emoji") ? result.emoji : result.symbol) = value;
	result.id = string("id");
	result.ru = *ru;
	result.en = *en;
	result.url = Address(string("action"));
	result.dismissible = dismissible.toBool();
	result.dismissPerVersion = (string("dismiss_scope")
		== QLatin1String("version"));
	result.startsAt = *startsAt;
	result.endsAt = *endsAt;
	result.priority = *priority;
	return result;
}

// Salted by the campaign, so two of them can choose different people.
[[nodiscard]] int64_t Cohort(const QString &seed, const QString &id) {
	const auto digest = QCryptographicHash::hash(
		(seed + QChar(':') + id).toUtf8(),
		QCryptographicHash::Sha256);
	auto head = uint32_t(0);
	for (auto i = 0; i != 4; ++i) {
		head = (head << 8) | uint32_t(uchar(digest[i]));
	}
	return int64_t(head % 100);
}

} // namespace

QString NoticeLanguage(const QString &code) {
	const auto base = code.toLower().replace(
		QChar('_'),
		QChar('-')).section(QChar('-'), 0, 0);
	return base.isEmpty() ? QStringLiteral("en") : base;
}

const ServerNotice::Copy &ServerNotice::copy(const QString &language) const {
	return (NoticeLanguage(language) == QLatin1String("ru")) ? ru : en;
}

const QString &ServerNotice::button(const QString &language) const {
	return (NoticeLanguage(language) == QLatin1String("ru"))
		? buttonRu
		: buttonEn;
}

QString ServerNotice::dismissKey() const {
	return dismissPerVersion
		? (id
			+ QChar('#')
			+ (maxBuild ? QString::number(*maxBuild) : QString())
			+ QChar('#')
			+ maxVersion.value_or(QString()))
		: id;
}

bool ServerNotice::fits(const Target &target) const {
	const auto has = [](
			const std::vector<QString> &list,
			const QString &value) {
		return std::find(list.begin(), list.end(), value) != list.end();
	};
	if (url.isEmpty()
		|| !has(platforms, QString::fromLatin1(kPlatform))
		|| (!languages.empty() && !has(languages, target.language))) {
		return false;
	}
	const auto version = Version(target.version);
	if (minVersion) {
		const auto bound = Version(*minVersion);
		if (!version || !bound || *version < *bound) {
			return false;
		}
	}
	if (maxVersion) {
		const auto bound = Version(*maxVersion);
		if (!version || !bound || *bound < *version) {
			return false;
		}
	}
	return (!minBuild || target.build >= *minBuild)
		&& (!maxBuild || target.build <= *maxBuild)
		&& (audiencePercent <= 100)
		&& (Cohort(target.seed, id) < audiencePercent);
}

const ServerNoticesPackage::Keys &ServerNoticesPackage::PinnedKeys() {
	// The same as on iOS and Android; a rotation key goes next to k1.
	static const auto result = Keys{
		{ QStringLiteral("k1"), QByteArray::fromHex(
			"fd0cfbf93bc1694e4922d413365f5e61"
			"7c46023df2bb65b0c382bed910831893") },
	};
	return result;
}

std::optional<ServerNoticesPackage> ServerNoticesPackage::Verify(
		const QByteArray &signedJson,
		const Keys &keys) {
	if (signedJson.size() > kMaxBytes) {
		return std::nullopt;
	}
	const auto object = QJsonDocument::fromJson(signedJson).object();
	const auto key = keys.find(object.value(QLatin1String("key")).toString());
	const auto payload = object.value(
		QLatin1String("payload")).toString().toUtf8();
	const auto hex = object.value(
		QLatin1String("signature")).toString().toLatin1();
	return (Integer(object.value(QLatin1String("format"))) == kFormat
		&& key != keys.end()
		&& hex.size() == 2 * kSignatureSize
		&& Signed(payload, QByteArray::fromHex(hex), key->second))
		? Parse(payload)
		: std::nullopt;
}

std::optional<ServerNoticesPackage> ServerNoticesPackage::Parse(
		const QByteArray &payload) {
	const auto object = QJsonDocument::fromJson(payload).object();
	const auto version = Integer(object.value(QLatin1String("version")));
	const auto notices = object.value(QLatin1String("notices"));
	const auto delivery = object.value(QLatin1String("delivery"));
	if (Integer(object.value(QLatin1String("format"))) != kFormat
		|| !version
		|| *version <= 0
		|| !notices.isArray()) {
		return std::nullopt;
	}
	auto result = ServerNoticesPackage();
	result._version = *version;
	if (!Absent(delivery)) {
		const auto fields = delivery.toObject();
		const auto poll = Integer(
			fields.value(QLatin1String("poll_interval_s")));
		const auto timeout = Integer(
			fields.value(QLatin1String("request_timeout_s")));
		if (!poll
			|| !timeout
			|| *poll < 30
			|| *poll > 900
			|| *timeout < 5
			|| *timeout > 15) {
			return std::nullopt;
		}
		result._pollSeconds = int(*poll);
		result._timeoutSeconds = int(*timeout);
	}
	for (const auto &entry : notices.toArray()) {
		auto notice = ParseNotice(entry.toObject());
		if (!notice) {
			return std::nullopt;
		}
		result._notices.push_back(std::move(*notice));
	}
	return result;
}

ServerNoticesPackage::Selection ServerNoticesPackage::select(
		int64_t now,
		const ServerNotice::Target &target,
		const std::set<QString> &dismissed) const {
	auto result = Selection();
	for (const auto &notice : _notices) {
		if (notice.endsAt <= now
			|| dismissed.contains(notice.dismissKey())
			|| !notice.fits(target)) {
			continue;
		}
		const auto started = (notice.startsAt <= now);
		const auto boundary = started ? notice.endsAt : notice.startsAt;
		result.nextBoundary = std::min(
			result.nextBoundary.value_or(boundary),
			boundary);
		const auto &best = result.notice;
		if (started
			&& (!best
				|| notice.priority > best->priority
				|| (notice.priority == best->priority
					&& notice.id < best->id))) {
			result.notice = notice;
		}
	}
	return result;
}

} // namespace Telenok
