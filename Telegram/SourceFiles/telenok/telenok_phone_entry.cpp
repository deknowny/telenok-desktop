/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_phone_entry.h"

#include <algorithm>

namespace Telenok::PhoneEntry {
namespace {

constexpr auto kMaxCode = 4;
constexpr auto kShortestFullNumber = 7;

// The lengths after the code that have no exceptions.
[[nodiscard]] int ExactLength(const QString &code) {
	struct Entry {
		const char *code = nullptr;
		int length = 0;
	};
	constexpr Entry kLengths[] = {
		{ "7", 10 },
		{ "1", 10 },
		{ "375", 9 },
		{ "380", 9 },
		{ "998", 9 },
		{ "996", 9 },
		{ "992", 9 },
		{ "994", 9 },
		{ "995", 9 },
		{ "374", 8 },
	};
	for (const auto &entry : kLengths) {
		if (code == QLatin1String(entry.code)) {
			return entry.length;
		}
	}
	return 0;
}

[[nodiscard]] bool Starts(const QString &text, const char *with) {
	return text.startsWith(QLatin1String(with));
}

[[nodiscard]] QString Seven(const QString &digits) {
	return QChar('7') + digits.mid(1);
}

[[nodiscard]] bool HasTrunkPrefix(const QString &number) {
	return (number.size() == 11)
		&& (Starts(number, "7") || Starts(number, "8"))
		&& (number[1] != QChar('0'));
}

[[nodiscard]] bool StartsWithPlus(const QString &text) {
	for (const auto ch : text) {
		switch (ch.unicode()) {
		case ' ':
		case 0x00A0:
		case '\n':
		case '\t':
		case '(':
		case 0x202A:
		case 0x202C:
		case 0x2060:
		case 0xFEFF: continue;
		}
		return (ch == QChar('+'));
	}
	return false;
}

[[nodiscard]] QString Corrected(const QString &full) {
	const auto code = (Starts(full, "7") || Starts(full, "1"))
		? full.left(1)
		: QString();
	return AfterTyping(code, full.mid(code.size())).value_or(full);
}

} // namespace

QString Digits(const QString &text) {
	auto result = QString();
	result.reserve(text.size());
	for (const auto ch : text) {
		const auto digit = ch.digitValue();
		if (digit >= 0 && digit <= 9 && ch.isDigit()) {
			result.append(QChar('0' + digit));
		}
	}
	return result;
}

std::optional<QString> AfterTyping(
		const QString &code,
		const QString &number) {
	const auto full = code + number;
	// +89... is no country: the number was typed with the trunk 8 over an
	// erased code.
	if (full.size() == 11 && Starts(full, "89")) {
		return Seven(full);
	}
	const auto mobile = Starts(number, "89") || Starts(number, "79");
	if (code == QLatin1String("7")) {
		// No 89x and 79x codes in Russia and Kazakhstan. 87x and 84x are:
		// those wait for the eleventh digit.
		if (mobile || HasTrunkPrefix(number)) {
			return code + number.mid(1);
		}
	} else if (code == QLatin1String("1")) {
		if (number.size() == 11 && mobile) {
			return Seven(number);
		}
	}
	return std::nullopt;
}

std::optional<QString> AfterPasting(
		const QString &text,
		const QString &code,
		const QString &number,
		int start,
		int end) {
	const auto digits = Digits(text);
	if (digits.isEmpty()) {
		return std::nullopt;
	} else if (StartsWithPlus(text)) {
		return Corrected(digits);
	} else if (Starts(digits, "00") && digits.size() > 9) {
		return Corrected(digits.mid(2));
	}
	if (digits.size() == 11) {
		const auto trunk = Starts(digits, "8") || Starts(digits, "7");
		const auto shared = (code == QLatin1String("7"))
			|| (code == QLatin1String("1"));
		if ((shared && trunk)
			|| Starts(digits, "89")
			|| Starts(digits, "79")) {
			return Seven(digits);
		}
	}
	if (const auto length = ExactLength(code)) {
		if (digits.size() == length) {
			return code + digits;
		} else if (digits.size() == code.size() + length
			&& digits.startsWith(code)) {
			return digits;
		}
	} else if (code.isEmpty()) {
		return Corrected(digits);
	} else if (digits.startsWith(code)
		&& digits.size() >= code.size() + 8) {
		return digits;
	}
	// A piece of a number goes where the cursor is.
	const auto size = int(number.size());
	const auto from = std::clamp(start, 0, size);
	const auto till = std::clamp(end, from, size);
	const auto joined = number.left(from) + digits + number.mid(till);
	return AfterTyping(code, joined).value_or(code + joined);
}

std::optional<Insertion> FindPasted(
		const QString &was,
		const QString &now,
		int cursor) {
	if (was == now || cursor <= 0 || cursor > now.size()) {
		return std::nullopt;
	}
	const auto after = int(now.size()) - cursor;
	const auto till = std::max(int(was.size()) - after, 0);
	const auto limit = std::min(till, cursor);
	auto from = 0;
	while (from < limit && was[from] == now[from]) {
		++from;
	}
	const auto text = now.mid(from, cursor - from);
	if (text.size() < 2) {
		return std::nullopt;
	}
	return Insertion{
		.text = text,
		.number = Digits(was),
		.start = int(Digits(was.left(from)).size()),
		.end = int(Digits(was.left(till)).size()),
	};
}

std::optional<QString> AfterPastingCode(
		const QString &was,
		const QString &now,
		int cursor) {
	const auto pasted = FindPasted(was, now, cursor);
	const auto digits = pasted ? Digits(pasted->text) : QString();
	if (digits.size() <= kMaxCode) {
		return std::nullopt;
	}
	// Pasted over the code: what both numbers begin with, the plus first of
	// all, is not seen as pasted. A local +7 number is still told by its look.
	const auto &code = pasted->number;
	const auto local = (code == QLatin1String("7"))
		&& (digits.size() == ExactLength(code))
		&& Starts(digits, "9");
	const auto whole = (pasted->start < pasted->end)
		&& StartsWithPlus(now)
		&& !local;
	const auto result = AfterPasting(
		whole ? now.left(cursor) : pasted->text,
		code,
		QString(),
		0,
		0);
	return (result && result->size() >= kShortestFullNumber)
		? result
		: std::nullopt;
}

} // namespace Telenok::PhoneEntry
