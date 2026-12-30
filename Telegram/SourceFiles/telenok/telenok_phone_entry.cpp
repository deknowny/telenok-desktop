/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_phone_entry.h"

#include <algorithm>
#include <iterator>

namespace Telenok::PhoneEntry {
namespace {

constexpr auto kMaxCode = 4;
constexpr auto kShortestFullNumber = 7;
constexpr auto kLongerThanLocal = 12;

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

// Eleven digits without a code, 8 912... or 7 912...
[[nodiscard]] bool IsRussianMobile(const QString &digits) {
	return (digits.size() == 11)
		&& (Starts(digits, "89") || Starts(digits, "79"));
}

// Those of them that are real mobiles of the country. Brazil: the area codes
// 79 and 89, then the 9 of the mobiles. Indonesia: 895 to 899, the only 89x
// in use.
[[nodiscard]] bool IsLocal(const QString &code, const QString &digits) {
	if (code == QLatin1String("55")) {
		return Starts(digits, "799") || Starts(digits, "899");
	}
	return (code == QLatin1String("62"))
		&& Starts(digits, "89")
		&& (digits.size() > 2)
		&& (digits[2] >= QChar('5'));
}

// The countries where no number has ten digits after the code, and where the
// mobiles do not begin with 9: ten digits from 9 there are a Russian mobile
// typed over the country of the computer, not a key pressed twice.
[[nodiscard]] bool ShorterThanRussian(const QString &code) {
	constexpr const char *kCodes[] = {
		"31", "32", "33", "34", "41", "48", "375", "381", "382", "420",
		"971", "972", "995",
	};
	return std::any_of(std::begin(kCodes), std::end(kCodes), [&](auto one) {
		return code == QLatin1String(one);
	});
}

// The countries where a mobile has ten digits and may begin so: the eleventh
// digit is a key pressed twice, not the end of a Russian number.
[[nodiscard]] bool MayBeOneTooMany(
		const QString &code,
		const QString &digits) {
	if (code == QLatin1String("91")) { // India: 79..., 89...
		return true;
	} else if (code == QLatin1String("44")) { // Britain: 79...
		return Starts(digits, "79");
	}
	return (code == QLatin1String("52") || code == QLatin1String("63"))
		&& Starts(digits, "89"); // Mexico, the Philippines.
}

[[nodiscard]] bool HasTrunkPrefix(const QString &number) {
	return (number.size() == 11)
		&& (Starts(number, "7") || Starts(number, "8"))
		&& (number[1] != QChar('0'));
}

// Whatever stands before the plus: contacts and web pages put invisible marks
// of the direction there, links have «tel:».
[[nodiscard]] bool StartsWithPlus(const QString &text) {
	for (const auto ch : text) {
		if (ch == QChar('+') || ch == QChar(0xFF0B)) {
			return true;
		} else if (ch.isDigit()) {
			return false;
		}
	}
	return false;
}

[[nodiscard]] QString Corrected(const QString &full) {
	const auto code = (Starts(full, "7") || Starts(full, "1"))
		? full.left(1)
		: QString();
	return AfterTyping(code, full.mid(code.size())).value_or(full);
}

// A number without its country put over the code 7: 912..., 701..., 8 912...,
// 8 495... The eleven digits of +81, +82, +852 and most of +84 do not look so.
[[nodiscard]] bool LocalOverSeven(const QString &digits) {
	if (digits.size() == 10) {
		return Starts(digits, "9") || Starts(digits, "7");
	} else if (digits.size() != 11 || !Starts(digits, "8")) {
		return false;
	}
	const auto area = digits.mid(1);
	return Starts(area, "3")
		|| (Starts(area, "4") && !Starts(area, "43") && !Starts(area, "45"))
		|| Starts(area, "7")
		|| Starts(area, "8")
		|| Starts(area, "9");
}

// The full number after pasting into the code's field.
[[nodiscard]] QString PastedInCode(const Insertion &pasted, bool kept) {
	const auto &code = pasted.number;
	const auto digits = Digits(pasted.text);
	if (StartsWithPlus(pasted.text)) {
		return Corrected(digits);
	} else if (Starts(digits, "00") && digits.size() > 9) {
		return Corrected(digits.mid(2));
	} else if (pasted.start == 0 && pasted.end == code.size()) {
		// The code is gone, so the digits have their own one.
		if (code != QLatin1String("7") || !LocalOverSeven(digits)) {
			return Corrected(digits);
		}
		return code + digits.right(10);
	} else if (pasted.start < code.size()) {
		return Corrected(code.left(pasted.start)
			+ digits
			+ code.mid(pasted.end));
	} else if (ExactLength(code)) {
		return AfterPasting(
			pasted.text,
			code,
			QString(),
			0,
			0,
			kept).value_or(code + digits);
	} else if (!kept && IsRussianMobile(digits) && !IsLocal(code, digits)) {
		return Seven(digits);
	}
	// Local numbers may begin with the digits of the code: +55 55 9....
	return (digits.startsWith(code) && digits.size() >= kLongerThanLocal)
		? digits
		: Corrected(code + digits);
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

bool KeepsCountry(bool chosen, bool known, const QString &code) {
	return known
		&& (code != QLatin1String("7"))
		&& chosen;
}

bool NamesCountry(const QString &text) {
	const auto digits = Digits(text);
	return !digits.isEmpty()
		&& (StartsWithPlus(text)
			|| (Starts(digits, "00") && digits.size() > 9));
}

std::optional<QString> AfterTyping(
		const QString &code,
		const QString &number,
		bool kept) {
	if (kept) {
		return std::nullopt;
	}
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
	} else if (!code.isEmpty()) {
		// The country of the computer's address, not of the number.
		if (IsRussianMobile(number)
			&& !IsLocal(code, number)
			&& !MayBeOneTooMany(code, number)) {
			return Seven(number);
		} else if (number.size() == 10
			&& Starts(number, "9")
			&& ShorterThanRussian(code)) {
			return QChar('7') + number;
		}
	}
	return std::nullopt;
}

std::optional<QString> AfterPasting(
		const QString &text,
		const QString &code,
		const QString &number,
		int start,
		int end,
		bool kept) {
	const auto digits = Digits(text);
	if (digits.isEmpty()) {
		return std::nullopt;
	} else if (StartsWithPlus(text)) {
		return Corrected(digits);
	} else if (Starts(digits, "00") && digits.size() > 9) {
		return Corrected(digits.mid(2));
	}
	if (digits.size() == 11 && !kept && !IsLocal(code, digits)) {
		const auto trunk = Starts(digits, "8") || Starts(digits, "7");
		const auto shared = (code == QLatin1String("7"))
			|| (code == QLatin1String("1"));
		if ((shared && trunk) || IsRussianMobile(digits)) {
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
	return AfterTyping(code, joined, kept).value_or(code + joined);
}

std::optional<Insertion> FindPasted(
		const QString &was,
		const QString &now,
		int cursor,
		int selected) {
	const auto size = int(now.size()) - (int(was.size()) - selected);
	const auto from = cursor - size;
	const auto till = from + selected;
	if (size < 2
		|| from < 0
		|| till > was.size()
		|| was.left(from) != now.left(from)
		|| was.mid(till) != now.mid(cursor)) {
		return std::nullopt;
	}
	return Insertion{
		.text = now.mid(from, size),
		.number = Digits(was),
		.start = int(Digits(was.left(from)).size()),
		.end = int(Digits(was.left(till)).size()),
	};
}

std::optional<Fields> AfterNumberEdit(
		const QString &code,
		const QString &number,
		const std::optional<Insertion> &pasted,
		const CodeOf &codeOf,
		bool chosen) {
	const auto known = !code.isEmpty() && (codeOf(code) == code);
	const auto kept = KeepsCountry(chosen, known, code);
	const auto full = pasted
		? AfterPasting(
			pasted->text,
			code,
			pasted->number,
			pasted->start,
			pasted->end,
			kept)
		: AfterTyping(code, number, kept);
	if (!full || *full == code + number) {
		return std::nullopt;
	}
	const auto same = known && full->startsWith(code);
	const auto now = same ? code : codeOf(*full);
	return Fields{ now, full->mid(now.size()) };
}

std::optional<Fields> AfterCodeEdit(
		const QString &was,
		const QString &now,
		int cursor,
		int selected,
		const CodeOf &codeOf,
		bool chosen) {
	const auto pasted = FindPasted(was, now, cursor, selected);
	if (!pasted || Digits(pasted->text).size() <= kMaxCode) {
		return std::nullopt;
	}
	const auto &old = pasted->number;
	const auto known = !old.isEmpty() && (codeOf(old) == old);
	const auto full = PastedInCode(
		*pasted,
		KeepsCountry(chosen, known, old));
	if (full.size() < kShortestFullNumber) {
		return std::nullopt;
	}
	const auto code = codeOf(full);
	return Fields{ code, full.mid(code.size()) };
}

} // namespace Telenok::PhoneEntry
