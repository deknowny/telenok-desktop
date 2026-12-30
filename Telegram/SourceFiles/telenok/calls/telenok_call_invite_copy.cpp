/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_call_invite_copy.h"

#include <QtCore/QCryptographicHash>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>

#include <cmath>
#include <set>

namespace Telenok::Calls {
namespace {

constexpr auto kMaxVariants = 8;

[[nodiscard]] std::optional<InviteCopy> ParseCopy(const QJsonValue &value) {
	const auto object = value.toObject();
	const auto facts = object.value(QLatin1String("facts"));
	const auto illustration = object.value(QLatin1String("illustration"));
	const auto picture = illustration.toString();
	if (!facts.isArray()
		|| (!illustration.isUndefined()
			&& !illustration.isNull()
			&& picture != QLatin1String("telenok")
			&& picture != QLatin1String("phone")
			&& picture != QLatin1String("message"))) {
		return std::nullopt;
	}
	auto result = InviteCopy{
		.title = object.value(QLatin1String("title")).toString(),
		.description = object.value(QLatin1String("description")).toString(),
		.primaryButton = object.value(
			QLatin1String("primary_button")).toString(),
		.secondaryButton = object.value(
			QLatin1String("secondary_button")).toString(),
	};
	for (const auto &fact : facts.toArray()) {
		result.facts.push_back(fact.toString());
	}
	return result.valid() ? std::make_optional(result) : std::nullopt;
}

// SHA-256 of the big-endian id, the first 4 bytes modulo 100.
[[nodiscard]] int Bucket(uint64_t accountId) {
	auto bytes = QByteArray();
	for (auto shift = 56; shift >= 0; shift -= 8) {
		bytes.append(char(uchar((accountId >> shift) & 0xFF)));
	}
	const auto digest = QCryptographicHash::hash(
		bytes,
		QCryptographicHash::Sha256);
	auto head = uint32_t(0);
	for (auto i = 0; i != 4; ++i) {
		head = (head << 8) | uint32_t(uchar(digest[i]));
	}
	return int(head % 100);
}

[[nodiscard]] QString Locale(const QString &language) {
	return language.toLower().replace(QChar('_'), QChar('-'));
}

} // namespace

bool InvitePlain(const QString &text, int limit) {
	if (text.trimmed().isEmpty() || text.size() > limit) {
		return false;
	}
	for (const auto code : text.toUcs4()) {
		const auto category = QChar::category(char32_t(code));
		if (category == QChar::Other_Control
			|| category == QChar::Other_Format) {
			return false;
		}
	}
	return true;
}

std::optional<int64_t> InviteInteger(const QJsonValue &value) {
	const auto number = value.toDouble(-1.);
	return (value.isDouble()
		&& number >= 0.
		&& number < 9007199254740992.
		&& number == std::floor(number))
		? std::make_optional(int64_t(number))
		: std::nullopt;
}

bool InviteCopy::valid() const {
	if (!InvitePlain(title, 64)
		|| !InvitePlain(description, 180)
		|| !InvitePlain(primaryButton, 28)
		|| !InvitePlain(secondaryButton, 28)
		|| facts.size() < 2
		|| facts.size() > 3) {
		return false;
	}
	for (const auto &fact : facts) {
		if (!InvitePlain(fact, 90)) {
			return false;
		}
	}
	return true;
}

QString InviteCopy::body() const {
	auto result = description + QStringLiteral("\n");
	for (const auto &fact : facts) {
		result += QChar('\n') + fact;
	}
	return result;
}

InviteCopy InviteCopy::Bundled(bool russian) {
	return russian
		? InviteCopy{
			.title = QStringLiteral("Помочь другу"),
			.description = QStringLiteral(
				"Отправить ссылку на Телёнок в чат с собеседником?"),
			.facts = {
				QStringLiteral("Ссылка появится в вашем чате."),
				QStringLiteral("Друг сможет скачать Телёнок и перезвонить."),
			},
			.primaryButton = QStringLiteral("Пригласить в Телёнок"),
			.secondaryButton = QStringLiteral("Отмена"),
		}
		: InviteCopy{
			.title = QStringLiteral("Help a friend"),
			.description = QStringLiteral(
				"Send a link to Telenok in your chat?"),
			.facts = {
				QStringLiteral("The link will appear in your chat."),
				QStringLiteral(
					"Your friend can download Telenok and call you back."),
			},
			.primaryButton = QStringLiteral("Invite to Telenok"),
			.secondaryButton = QStringLiteral("Cancel"),
		};
}

std::optional<InviteCopies> InviteCopies::Parse(const QByteArray &json) {
	if (json.size() > kMaxBytes) {
		return std::nullopt;
	}
	const auto object = QJsonDocument::fromJson(json).object();
	const auto variants = object.value(QLatin1String("variants"));
	const auto version = InviteInteger(object.value(QLatin1String("version")));
	if (!version || !variants.isArray()) {
		return std::nullopt;
	}
	auto result = InviteCopies();
	result._version = *version;
	auto ids = std::set<QString>();
	auto sum = int64_t(0);
	for (const auto &value : variants.toArray()) {
		const auto entry = value.toObject();
		const auto id = entry.value(QLatin1String("id"));
		const auto weight = InviteInteger(entry.value(QLatin1String("weight")));
		const auto languages = entry.value(QLatin1String("languages"));
		if (!id.isString()
			|| !weight
			|| *weight < 1
			|| *weight > 100
			|| !languages.isObject()
			|| !ids.emplace(id.toString()).second) {
			return std::nullopt;
		}
		auto variant = Variant{
			.id = id.toString(),
			.weight = int(*weight),
		};
		const auto every = InviteInteger(
			entry.value(QLatin1String("chat_line_every_messages")));
		const auto hours = InviteInteger(
			entry.value(QLatin1String("chat_line_min_hours")));
		if (every && *every <= 10'000) {
			variant.line.everyMessages = int(*every);
		}
		if (hours && *hours <= 24 * 365) {
			variant.line.minSeconds = int(*hours) * 3600;
		}
		const auto map = languages.toObject();
		for (auto i = map.begin(); i != map.end(); ++i) {
			auto copy = ParseCopy(i.value());
			if (!copy) {
				return std::nullopt;
			}
			variant.languages.emplace(i.key(), std::move(*copy));
		}
		sum += *weight;
		result._variants.push_back(std::move(variant));
	}
	if (result._variants.size() > kMaxVariants
		|| (!result._variants.empty() && sum != 100)) {
		return std::nullopt;
	}
	return result;
}

const InviteCopies::Variant *InviteCopies::variant(
		uint64_t accountId) const {
	auto bucket = Bucket(accountId);
	for (const auto &variant : _variants) {
		if (bucket < variant.weight) {
			return &variant;
		}
		bucket -= variant.weight;
	}
	return nullptr;
}

ChatLineRules InviteCopies::chatLine(uint64_t accountId) const {
	const auto found = variant(accountId);
	return found ? found->line : ChatLineRules();
}

bool ChatLineRules::due(int64_t now, int64_t previous, int after) const {
	return (everyMessages > 0)
		&& (!previous
			|| (after >= everyMessages && now - previous >= minSeconds));
}

std::optional<InviteCopy> InviteCopies::copy(
		uint64_t accountId,
		const QString &language) const {
	const auto locale = Locale(language);
	const auto base = locale.section(QChar('-'), 0, 0);
	const auto cyrillic = (base == QLatin1String("ru"))
		|| (base == QLatin1String("uk"))
		|| (base == QLatin1String("be"))
		|| (base == QLatin1String("kk"));
	const auto found = variant(accountId);
	if (!found) {
		return std::nullopt;
	}
	for (const auto &key : {
		locale,
		base,
		cyrillic ? QStringLiteral("ru") : base,
		QStringLiteral("en"),
	}) {
		const auto i = found->languages.find(key);
		if (i != found->languages.end()) {
			return i->second;
		}
	}
	return std::nullopt;
}

bool InviteInRussian(const QString &language) {
	const auto base = Locale(language).section(QChar('-'), 0, 0);
	return (base == QLatin1String("ru"))
		|| (base == QLatin1String("uk"))
		|| (base == QLatin1String("be"))
		|| (base == QLatin1String("kk"));
}

QString InviteFailed(bool russian) {
	return russian
		? QStringLiteral("Не удалось отправить приглашение.")
		: QStringLiteral("Couldn\u2019t send the invitation.");
}

QString ChatLineText(bool russian, const QString &name) {
	return name + (russian
		? QStringLiteral(" пока не в Телёнке")
		: QStringLiteral(" isn't on Telenok yet"));
}

QString ChatLineButton(bool russian) {
	return russian
		? QStringLiteral("Пригласить в Телёнок")
		: QStringLiteral("Invite to Telenok");
}

QString InviteQuery(bool russian, const QString &start) {
	return (russian
		? QStringLiteral("invite-app ru")
		: QStringLiteral("invite-app en"))
		+ (start.isEmpty() ? QString() : (QChar(' ') + start));
}

bool InviteFitsError(const QString &error) {
	return (error == QLatin1String("PARTICIPANT_VERSION_OUTDATED"))
		|| (error == QLatin1String("CALL_PROTOCOL_LAYER_INVALID"))
		|| (error == QLatin1String("ERROR_INCOMPATIBLE"))
		|| (error == QLatin1String("ERROR_PEER_OUTDATED"));
}

} // namespace Telenok::Calls
