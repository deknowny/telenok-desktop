/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Telenok {

enum class BrandValue {
	NotBrand, // Not a brand key: apply the server's value as is.
	Keep, // A brand key without our translation: keep the built-in English.
	Replace, // A brand key: use the replacement instead of the server's value.
};

// Telegram as the name of *this app* never comes from the server's
// language pack: for the keys whose built-in English names Telenok, the
// server value is replaced with ours (Russian) or dropped (other languages,
// which keep the English built into lang.strings).
[[nodiscard]] BrandValue BrandOverride(
	const QByteArray &key,
	const QString &languageId,
	QByteArray *replacement);

// Our values for this language, also for the keys the server pack never
// sends (Telenok's own keys): applied on top of the built-in English.
void ForEachBrandValue(
	const QString &languageId,
	Fn<void(const QByteArray &key, const QByteArray &value)> callback);

// Telenok's own texts are in English and in Russian, as on iOS only these two
// are in the language list and are suggested.
[[nodiscard]] bool LanguageOffered(const QString &languageId);

} // namespace Telenok
