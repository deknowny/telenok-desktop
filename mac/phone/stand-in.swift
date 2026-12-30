// What the phone field takes from TelegramCore, for a check without the app.
struct Country: Equatable {
    struct CountryCode: Equatable { let code: String; let prefixes: [String]; let patterns: [String] }
    let id: String, name: String, localizedName: String?, countryCodes: [CountryCode], hidden: Bool
    var emojiName: String { name }
}
func formatPhoneNumber(_ string: String) -> String { string }
