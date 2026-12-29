/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QString>

#include <functional>
#include <optional>

// How the sign-in's phone field reads what people type and paste: the trunk
// «8» or a repeated «7» after +7 goes, a pasted number does not change or lose
// the country. Digits only in and out: `code` is the calling code of the
// field, `number` what stands after it. The rules and the examples are those
// of iOS's TlkPhoneEntry and Android's PhoneEntry. Pure rules, no widgets.
namespace Telenok::PhoneEntry {

[[nodiscard]] QString Digits(const QString &text);

// Whether the country stays whatever number without a code comes: the person
// chose it, not the app. `known`: the code is a country's. Where the app
// guessed it, 11 digits that begin with 79 or 89 are a Russian abroad, and so
// are 10 from 9 where numbers are shorter, except for what may be a number of
// that country.
[[nodiscard]] bool KeepsCountry(
	bool chosen,
	bool known,
	const QString &code);

// The text names its country itself: «+...» or «00...».
[[nodiscard]] bool NamesCountry(const QString &text);

// The full number after an edit, when it is to be another one than the typed
// `code + number`. `kept`: KeepsCountry().
[[nodiscard]] std::optional<QString> AfterTyping(
	const QString &code,
	const QString &number,
	bool kept = false);

// The full number after pasting `text` over the digits `start` ... `end` of
// `number`; nullopt when there is no digit in it.
[[nodiscard]] std::optional<QString> AfterPasting(
	const QString &text,
	const QString &code,
	const QString &number,
	int start,
	int end,
	bool kept = false);

// What an edit of the field put into it, `cursor` stands after it.
struct Insertion {
	QString text;
	QString number; // The digits before the edit.
	int start = 0; // The digits of `number` the text replaced.
	int end = 0;
};

// `selected`: how many characters of `was` were selected before the edit.
// nullopt when nothing or a single key was put in: that is typing.
[[nodiscard]] std::optional<Insertion> FindPasted(
	const QString &was,
	const QString &now,
	int cursor,
	int selected);

// What the two fields are to have, digits only. A number of no country is
// whole in `number`, so that it is sent as it is.
struct Fields {
	QString code;
	QString number;
};

// The code of the country a full number belongs to, empty when there is none.
using CodeOf = std::function<QString(const QString &full)>;

// After an edit of the number's field, nullopt to leave it as it is.
// `chosen`: the person chose the country, here and below.
[[nodiscard]] std::optional<Fields> AfterNumberEdit(
	const QString &code,
	const QString &number,
	const std::optional<Insertion> &pasted,
	const CodeOf &codeOf,
	bool chosen = false);

// After an edit of the code's field, whose text begins with «+». Not nullopt
// only when a whole number was pasted: it takes the place of the old one.
[[nodiscard]] std::optional<Fields> AfterCodeEdit(
	const QString &was,
	const QString &now,
	int cursor,
	int selected,
	const CodeOf &codeOf,
	bool chosen = false);

} // namespace Telenok::PhoneEntry
