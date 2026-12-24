/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QString>

#include <optional>

// How the sign-in's phone field reads what people type and paste: the trunk
// «8» or a repeated «7» after +7 goes, a pasted number does not change or lose
// the country. Digits only in and out: `code` is the calling code of the
// field, `number` what stands after it. The rules and the examples are those
// of iOS's TlkPhoneEntry and Android's PhoneEntry. Pure rules, no widgets.
namespace Telenok::PhoneEntry {

[[nodiscard]] QString Digits(const QString &text);

// The full number after an edit, when it is to be another one than the typed
// `code + number`.
[[nodiscard]] std::optional<QString> AfterTyping(
	const QString &code,
	const QString &number);

// The full number after pasting `text` over the digits `start` ... `end` of
// `number`; nullopt when there is no digit in it.
[[nodiscard]] std::optional<QString> AfterPasting(
	const QString &text,
	const QString &code,
	const QString &number,
	int start,
	int end);

// What an edit of the field put into it, `cursor` stands after it.
struct Insertion {
	QString text;
	QString number; // The digits before the edit.
	int start = 0; // The digits of `number` the text replaced.
	int end = 0;
};

// nullopt when nothing or a single key was put in: that is typing.
[[nodiscard]] std::optional<Insertion> FindPasted(
	const QString &was,
	const QString &now,
	int cursor);

// The full number after a whole one was pasted into the code's field, whose
// text begins with «+»; nullopt for a code or a piece of a number.
[[nodiscard]] std::optional<QString> AfterPastingCode(
	const QString &was,
	const QString &now,
	int cursor);

} // namespace Telenok::PhoneEntry
