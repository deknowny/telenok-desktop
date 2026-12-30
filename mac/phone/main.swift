import AppKit

func country(_ id: String, _ code: String, _ pattern: String, prefixes: [String] = []) -> Country {
    .init(id: id, name: id, localizedName: id, countryCodes: [.init(code: code, prefixes: prefixes, patterns: [pattern])], hidden: false)
}
let countries = [country("RU", "7", "XXX XXX XXXX"), country("KZ", "7", "XXX XXX XX XX", prefixes: ["6", "7"]), country("ES", "34", "XXX XXX XXX"),
                 country("US", "1", "XXX XXX XXXX"), country("BR", "55", "XX XXXXX XXXX"), country("GB", "44", "XXXX XXXXXX"), country("DK", "45", "XXXX XXXX"), country("UA", "380", "XX XXX XX XX")]
var failed = 0

func check(_ what: String, from id: String, chosen: Bool = false, paste: String? = nil, type: String? = nil, inCode: String? = nil, _ expected: String) {
    let model = AuthPhoneInputModel()
    model.setCountries(countries)
    _ = model.selectCountry(id: id)
    if !chosen {
        let other = AuthPhoneInputModel()
        other.setCountries(countries)
        _ = other.codeEdited(model.code)
        run(what, other, paste, type, inCode, expected)
    } else {
        run(what, model, paste, type, inCode, expected)
    }
}

func run(_ what: String, _ model: AuthPhoneInputModel, _ paste: String?, _ type: String?, _ inCode: String?, _ expected: String) {
    if let paste { _ = model.numberEdited(paste, caret: paste.utf16.count) }
    if let inCode { _ = model.codeEdited(inCode) }
    for one in type ?? "" { _ = model.numberEdited(model.number + String(one), caret: nil) }
    let got = "+" + AuthPhoneInputModel.digits(model.code) + " " + AuthPhoneInputModel.digits(model.number)
    let known = model.selected != nil
    if got != expected || !known { failed += 1 }
    print(got == expected && known ? "ok  " : "FAIL", what, got == expected ? "" : "expected \(expected), got \(got)", known ? "" : "no country")
}

check("typed 8 after +7", from: "RU", type: "89121234567", "+7 9121234567")
check("typed 7 again after +7", from: "RU", type: "79121234567", "+7 9121234567")
check("typed as it should be", from: "RU", type: "9121234567", "+7 9121234567")
check("a city number with 8", from: "RU", type: "84951234567", "+7 4951234567")
check("a city number from 8", from: "RU", type: "8121234567", "+7 8121234567")
check("Kazakhstan", from: "RU", type: "7011234567", "+7 7011234567")
check("pasted with 8", from: "RU", paste: "8 (912) 123-45-67", "+7 9121234567")
check("pasted whole", from: "RU", paste: "+7 912 123-45-67", "+7 9121234567")
check("pasted with 8 abroad", from: "ES", paste: "8 912 123-45-67", "+7 9121234567")
check("pasted whole abroad", from: "ES", paste: "+7 912 123-45-67", "+7 9121234567")
check("pasted with 00", from: "RU", paste: "0044 7911 123456", "+44 7911123456")
check("pasted into the code", from: "RU", inCode: "+7 912 123-45-67", "+7 9121234567")
check("pasted into the code with 8", from: "RU", inCode: "89121234567", "+7 9121234567")
check("pasted into the code with 00", from: "RU", inCode: "00447911123456", "+44 7911123456")
check("a Spanish number", from: "ES", type: "612345678", "+34 612345678")
check("a Spanish number pasted", from: "ES", paste: "612 34 56 78", "+34 612345678")
check("Brazil's own 89", from: "BR", paste: "89 91234 5678", "+55 89912345678")
check("a chosen country stays", from: "BR", chosen: true, type: "89912345678", "+55 89912345678")
check("Russian over +1", from: "US", type: "89121234567", "+7 9121234567")
check("Ukraine", from: "UA", type: "671234567", "+380 671234567")

// Pasted over a number that is selected whole: the field gives the new text only.
func over(_ what: String, _ paste: String, _ expected: String) {
    let model = AuthPhoneInputModel()
    model.setCountries(countries)
    _ = model.codeEdited("+7")
    _ = model.numberEdited("9121234567", caret: nil)
    run(what, model, paste, nil, nil, expected)
}
over("00 over a number", "0044 7911 123456", "+44 7911123456")
over("+ over a number", "+44 7911 123456", "+44 7911123456")
over("8 over a number", "8 (912) 765-43-21", "+7 9127654321")
over("Denmark over a number", "+45 12 34 56 78", "+45 12345678")

// A real field and its editor in a window that is never shown; the paste goes the way of Cmd-V, from a pasteboard of our own.
final class Field: NSObject, NSTextFieldDelegate {
    let model = AuthPhoneInputModel(), field = NSTextField(frame: NSRect(x: 0, y: 0, width: 300, height: 30)), window: NSWindow, isCode: Bool
    lazy var paste = TlkPhonePaste(field)
    var editor: NSTextView { return field.currentEditor() as! NSTextView }
    init(isCode: Bool, number: String) {
        self.isCode = isCode
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 300, height: 30), styleMask: [.titled], backing: .buffered, defer: true)
        super.init()
        model.setCountries(countries)
        _ = model.codeEdited("+7")
        window.contentView!.addSubview(field)
        field.delegate = self
        sync()
        window.makeFirstResponder(field)
        if isCode { _ = model.numberEdited(number, caret: nil) } else { for one in number { editor.insertText(String(one), replacementRange: NSRange(location: NSNotFound, length: 0)) } }
    }
    func sync() {
        let text = isCode ? model.code : model.number
        if field.stringValue != text { field.stringValue = text }
        paste.set(text)
    }
    func controlTextDidChange(_ notification: Notification) {
        let text = field.stringValue, piece = paste.piece(in: text), caret = editor.selectedRange.location
        let change = isCode ? model.codeEdited(text, paste: piece) : model.numberEdited(text, caret: caret, paste: piece)
        sync()
        if let caret = change.numberCaret, !isCode { editor.selectedRange = NSRange(location: caret, length: 0) }
    }
    func put(_ text: String, at place: Int, over length: Int) {
        let count = (field.stringValue as NSString).length, start = min(place, count)
        editor.selectedRange = NSRange(location: start, length: min(length, count - start))
        let board = NSPasteboard.withUniqueName()
        board.clearContents()
        board.setString(text, forType: .string)
        if !editor.readSelection(from: board, type: .string) { failed += 1; print("FAIL the field took no paste") }
        board.releaseGlobally()
    }
}
func beside(_ what: String, _ typed: String, _ paste: String, at place: Int, over length: Int = 0, isCode: Bool = false, _ expected: String) {
    let one = Field(isCode: isCode, number: typed)
    one.put(paste, at: place, over: length)
    run(what, one.model, nil, nil, nil, expected)
}
for (name, gb, dk) in [("+", "+44 7911 123456", "+45 12 34 56 78"), ("00", "0044 7911 123456", "0045 12 34 56 78")] {
    for (number, wanted) in [(gb, "+44 7911123456"), (dk, "+45 12345678")] {
        for (where_, place, length) in [("over all", 0, 99), ("after", 99, 0), ("before", 0, 0), ("inside", 3, 0), ("over a part", 2, 4), ("over the end", 5, 99), ("over the beginning", 0, 5)] {
            beside("\(name) \(where_) \(number)", "9121234567", number, at: place, over: length, wanted)
            beside("\(name) \(where_) \(number), zeros there", "9001002000", number, at: place, over: length, wanted)
        }
        beside("\(name) after one digit", "9", number, at: 99, wanted)
        beside("\(name) after a zero", "0", number, at: 99, wanted)
        for (where_, place, length) in [("over the code", 0, 99), ("after the code", 99, 0), ("before the code", 0, 0), ("after the code's plus", 1, 0), ("over the code's digit", 1, 1)] {
            beside("\(name) \(where_) \(number)", "9121234567", number, at: place, over: length, isCode: true, wanted)
            beside("\(name) \(where_) \(number), no number yet", "", number, at: place, over: length, isCode: true, wanted)
        }
    }
}
// Contacts copy a number with an invisible mark in front, links with «tel:».
for (mark, name) in [("\u{202D}", "202D"), ("\u{202A}", "202A"), ("\u{200E}", "200E"), ("\u{2066}", "2066"), ("\u{2068}", "2068"), ("\u{FEFF}", "FEFF"), ("tel:", "tel:"), ("(", "(")] {
    for (number, wanted) in [("+45 12 34 56 78", "+45 12345678"), ("0045 12 34 56 78", "+45 12345678"), ("+44 7911 123456", "+44 7911123456")] {
        for (where_, typed, place, length) in [("in an empty field", "", 0, 0), ("over all", "9121234567", 0, 99), ("after", "9121234567", 99, 0), ("over a part", "9001002000", 2, 4)] {
            beside("\(name) \(number) \(where_)", typed, mark + number + "\u{202C}", at: place, over: length, wanted)
        }
        beside("\(name) \(number) after the code", "9121234567", mark + number + "\u{202C}", at: 99, isCode: true, wanted)
    }
    for number in ["+7 912 123-45-67", "8 (912) 123-45-67", "7 912 123 45 67", "912 123-45-67", "007 912 123 45 67"] {
        for (where_, typed, place, length, isCode) in [("in an empty field", "", 0, 0, false), ("over all", "9001002000", 0, 99, false), ("after", "9001002000", 99, 0, false),
                                                       ("over a part", "9001002000", 2, 4, false), ("after the code", "9001002000", 99, 0, true)] {
            beside("\(name) \(number) \(where_)", typed, mark + number + "\u{202C}", at: place, over: length, isCode: isCode, "+7 9121234567")
        }
    }
}
beside("+7 after a digit", "9", "+7 912 123-45-67", at: 99, "+7 9121234567")
beside("8 over a part", "9001002000", "8 (912) 123-45-67", at: 2, over: 4, "+7 9121234567")
beside("a piece at the end", "912", "1234567", at: 99, "+7 9121234567")
beside("a piece over a part", "9120004567", "123", at: 4, over: 3, "+7 9121234567")
beside("a piece with zeros after a zero", "900", "1234567", at: 99, "+7 9001234567")
beside("a digit typed", "912123456", "7", at: 99, "+7 9121234567")
func intoCode(_ what: String, _ paste: String, _ expected: String) {
    let model = AuthPhoneInputModel()
    model.setCountries(countries)
    _ = model.codeEdited("+7")
    _ = model.numberEdited("9121234567", caret: nil)
    run(what, model, nil, nil, paste, expected)
}
intoCode("a whole number into the code over a number", "+45 12 34 56 78", "+45 12345678")
check("typed with 00", from: "RU", type: "00447911123456", "+44 7911123456")

// Typed or pasted before Telegram's list of countries is here.
func early(_ what: String, paste: String? = nil, type: String? = nil, _ expected: String) {
    let model = AuthPhoneInputModel()
    if let paste { _ = model.numberEdited(paste, caret: nil) }
    // The first digits may all come to the number's field: the other one is not in focus yet.
    for one in type ?? "" { _ = model.numberEdited(model.number + String(one), caret: nil) }
    let blamed = model.hasResolvedCountry && model.selected == nil
    if blamed { failed += 1; print("FAIL", what, "the code is called wrong before the countries are here") }
    model.setCountries(countries)
    _ = model.countriesCame()
    let got = "+" + AuthPhoneInputModel.digits(model.code) + " " + AuthPhoneInputModel.digits(model.number)
    if got != expected || model.selected == nil { failed += 1 }
    print(got == expected && model.selected != nil ? "ok  " : "FAIL", what, got)
}
early("typed before the countries", type: "79121234567", "+7 9121234567")
early("typed with 8 before the countries", type: "89121234567", "+7 9121234567")
early("pasted before the countries", paste: "8 912 123-45-67", "+7 9121234567")
early("Spain before the countries", type: "34612345678", "+34 612345678")
exit(failed == 0 ? 0 : 1)
