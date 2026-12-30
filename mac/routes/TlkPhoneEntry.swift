import Foundation

/// How the sign-in's phone field reads what people type and paste: the trunk «8» or a repeated «7» after +7 goes, a
/// pasted number does not change or lose the country, and a number that cannot be complete is not sent.
/// Digits only in and out: `code` is the calling code of the field, `number` what stands after it.
public enum TlkPhoneEntry {
    /// Whether the digits differ: spaces and the «+» are the app's own.
    public static func isAnother(_ number: String, than asked: String) -> Bool {
        return number.filter { $0.isNumber } != asked.filter { $0.isNumber }
    }

    public enum Issue: Equatable {
        case noCountry
        case length(code: String, needed: Int, typed: Int)
        case tooShort
    }

    /// The lengths after the code that have no exceptions; every other country only has an obvious minimum.
    private static let exactLengths: [String: Int] = [
        "7": 10, "1": 10, "375": 9, "380": 9, "998": 9, "996": 9, "992": 9, "994": 9, "995": 9, "374": 8
    ]
    private static let shortestFullNumber = 7
    /// How the eleven digits from 79 or 89 that are a local number begin: Brazil's area codes 79 and 89 before the 9 of
    /// a mobile, Indonesia's mobiles 0895 to 0899. The others there are a Russian number, as in any other country.
    private static let localBeginnings: [String: [String]] = [
        "55": ["799", "899"], "62": ["895", "896", "897", "898", "899"]
    ]

    /// The full number after an edit, when it is to be another one than the typed `code + number`.
    /// `isCountryChosen`: the country was picked by hand, so 89x and 79x after another code than +7 are a local number.
    public static func afterTyping(code: String, number: String, isCountryChosen: Bool) -> String? {
        let full = code + number
        // +89… is no country: the number was typed with the trunk 8 over an erased code.
        if full.count == 11, full.hasPrefix("89") {
            return "7" + full.dropFirst()
        }
        switch code {
        case "7":
            // No 89x and 79x codes in Russia and Kazakhstan. 87x and 84x are: those wait for the eleventh digit.
            if number.hasPrefix("89") || number.hasPrefix("79") || self.hasTrunkPrefix(number) {
                return code + number.dropFirst()
            }
            return nil
        case "1":
            if !isCountryChosen, number.count == 11, number.hasPrefix("89") || number.hasPrefix("79") {
                return "7" + number.dropFirst()
            }
            return nil
        default:
            return nil
        }
    }

    /// The full number after pasting `text` where `selection` (offsets in `number`'s digits) stands; nil when there is
    /// no digit in it. `isCountryChosen`: as in `afterTyping`. A country the screen opened with gives way to a Russian
    /// number (many people are abroad), except where the same digits are a local one.
    public static func afterPasting(_ text: String, code: String, number: String, selection: Range<Int>, isCountryChosen: Bool) -> String? {
        let digits = self.digits(text)
        guard !digits.isEmpty else {
            return nil
        }
        if self.hasPlus(text) {
            return self.corrected(digits)
        }
        if self.hasInternationalPrefix(digits) {
            return self.corrected(String(digits.dropFirst(2)))
        }
        if digits.count == 11 {
            let isLocal = (isCountryChosen && !code.isEmpty) || (self.localBeginnings[code] ?? []).contains { digits.hasPrefix($0) }
            if code == "7" || (code == "1" && !isLocal), digits.hasPrefix("8") || digits.hasPrefix("7") {
                return "7" + digits.dropFirst()
            }
            if !isLocal, digits.hasPrefix("89") || digits.hasPrefix("79") {
                return "7" + digits.dropFirst()
            }
        }
        if let length = self.exactLengths[code] {
            if digits.count == length {
                return code + digits
            }
            if digits.count == code.count + length, digits.hasPrefix(code) {
                return digits
            }
        } else if code.isEmpty {
            return self.corrected(digits)
        } else if digits.hasPrefix(code), digits.count >= code.count + 8 {
            return digits
        }
        // A piece of a number goes where the cursor is.
        let characters = Array(number)
        let start = min(max(0, selection.lowerBound), characters.count)
        let end = min(max(start, selection.upperBound), characters.count)
        let joined = String(characters[..<start]) + digits + String(characters[end...])
        return self.afterTyping(code: code, number: joined, isCountryChosen: isCountryChosen) ?? code + joined
    }

    /// Whether the pasted `text` says its country itself, with «+» or «00»: the country is then the person's choice.
    public static func namesCountry(_ text: String) -> Bool {
        let digits = self.digits(text)
        return !digits.isEmpty && (self.hasPlus(text) || self.hasInternationalPrefix(digits))
    }

    /// Why the number is not to be sent. `isKnownCountry`: the code belongs to a country.
    public static func issue(code: String, number: String, isKnownCountry: Bool) -> Issue? {
        let full = code + number
        // Telegram's test numbers and the anonymous ones of Fragment.
        if full.hasPrefix("999") || full.hasPrefix("888") {
            return nil
        }
        guard isKnownCountry else {
            return .noCountry
        }
        if let needed = self.exactLengths[code] {
            return number.count == needed ? nil : .length(code: code, needed: needed, typed: number.count)
        }
        return full.count < self.shortestFullNumber ? .tooShort : nil
    }

    /// A «+» before the first digit, whatever stands around it: Contacts copy a number with an invisible direction mark in
    /// front, links with «tel:». A mark that was not in a list once made +45 and its eight digits a number after +7.
    private static func hasPlus(_ text: String) -> Bool {
        for scalar in text.unicodeScalars {
            if scalar == "+" || scalar == "\u{FF0B}" {
                return true
            }
            if scalar.properties.numericType != nil {
                return false
            }
        }
        return false
    }

    private static func hasInternationalPrefix(_ digits: String) -> Bool {
        return digits.hasPrefix("00") && digits.count > 9
    }

    private static func corrected(_ full: String) -> String {
        for code in ["7", "1"] where full.hasPrefix(code) {
            return self.afterTyping(code: code, number: String(full.dropFirst()), isCountryChosen: false) ?? full
        }
        return self.afterTyping(code: "", number: full, isCountryChosen: false) ?? full
    }

    private static func hasTrunkPrefix(_ number: String) -> Bool {
        return number.count == 11 && (number.hasPrefix("7") || number.hasPrefix("8")) && !number.dropFirst().hasPrefix("0")
    }

    private static func digits(_ text: String) -> String {
        return String(text.compactMap { character in
            character.isNumber ? character.wholeNumberValue.flatMap { (0 ... 9).contains($0) ? Character(String($0)) : nil } : nil
        })
    }
}
