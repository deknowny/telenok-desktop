#!/usr/bin/env python3
"""Turns a checkout of Telegram-macOS 13.5.0 (46a3378ec0) into Telenok: name, icon, accent, no Telegram updates.

    apply.py <checkout>        applies everything; fails when upstream's text is not what it expects
    apply.py <checkout> --key  writes TELENOK_API_ID / TELENOK_API_HASH from the environment, prints neither
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path(sys.argv[1]).resolve()
BUNDLE, OLD_BUNDLE = "me.telenok.app", "ru.keepcoder.Telegram"
TEAM, OLD_TEAM = "TQ9W23PU82", "6N38VWS5BX"


def edit(path, *pairs):
    file = SRC / path
    text = file.read_text()
    for old, new, count in pairs:
        found = text.count(old)
        if found != count:
            sys.exit("%s: expected %d of %r, found %d" % (path, count, old[:70], found))
        text = text.replace(old, new)
    file.write_text(text)
    print("edited", path)


def key():
    number, value = os.environ.get("TELENOK_API_ID", ""), os.environ.get("TELENOK_API_HASH", "")
    if not re.fullmatch(r"\d+", number) or not re.fullmatch(r"[0-9a-f]{32}", value):
        sys.exit("TELENOK_API_ID / TELENOK_API_HASH are not set or not of the expected form")
    file = SRC / "packages/ApiCredentials/Sources/ApiCredentials/Config.swift"
    text = file.read_text()
    text, one = re.subn(r"(apiId:Int32 \{\s*return )\d+", lambda m: m.group(1) + number, text)
    text, two = re.subn(r'(apiHash:String \{\s*return ")[0-9a-f]+', lambda m: m.group(1) + value, text)
    if (one, two) != (1, 1):
        sys.exit("Config.swift: the key's place was not found")
    file.write_text(text)
    print("key written")


# --- Theme. ---

# Telegram's own light and dark themes, following the system, as upstream has them. Ours is only the accent: its blue
# (and the green of the classic outgoing bubbles) becomes soft violet, backgrounds and greys stay.
ACCENTS = {
    "dayClassicPalette": {
        "2481cc": "5b5788", "4c91c7": "6f6ba0", "4ba3e2": "6a66a0", "3ca7fe": "6a66a0", "004bad": "4a4675",
        "68a8e2": "8f8bc0", "ccddea": "d8d5ea", "edf4f9": "f1f0f8", "d9f4ff": "eae8f5",
        "eeffde": "e4e2f2", "dcf8c6": "e4e2f2", "c8ffa6": "d3d0ea", "00a700": "5b5788", "008c09": "5b5788"},
    "nightAccentPalette": {
        "2ea6ff": "8a86c0", "62bcf9": "b4b0dc", "3b6ba5": "4d4a75", "3d6ea3": "55527f", "3e6b9b": "55527f",
        "375d8a": "55527f", "416ead": "524f7d", "3864a0": "4a4772", "5280aa": "6a6795", "68a8e2": "8f8bc0"},
}


def theme():
    path = "packages/ColorPalette/Sources/ColorPalette/ColorPalette.swift"
    file = SRC / path
    text = file.read_text()
    for name, colours in ACCENTS.items():
        start = text.index("public let %s = ColorPalette(" % name)
        end = text.index("\n)\n", start)
        body = text[start:end]
        for old, new in colours.items():
            body, count = re.subn("NSColor\\(0x%s" % old, "NSColor(telenokAccent(0x%s, 0x%s)" % (old, new), body, flags=re.I)
            if not count:
                sys.exit("%s: no colour %s in upstream" % (name, old))
        text = text[:start] + body + text[end:]
    # TELENOK_BLUE=1 starts the app with Telegram's own accent, for the screens laid side by side.
    text += ("\nprivate let telenokBlue: Bool = ProcessInfo.processInfo.environment[\"TELENOK_BLUE\"] != nil\n"
             "private func telenokAccent(_ telegram: UInt32, _ telenok: UInt32) -> UInt32 {\n"
             "    return telenokBlue ? telegram : telenok\n}\n")
    file.write_text(text)
    print("edited", path)


# --- Name. ---

ENGLISH = """Login.New.PhoneNumber 1Xt-HY-uBw.title 4sb-4s-VLi.title 5kV-Vb-QxS.title Cag-YX-WT6.title uQy-DD-JDr.title
StorageUsage.TelegramUsage.Text StorageUsage.TelegramUsage.Empty StorageUsage.Calculating Passcode.TurnOnDescription
ShareExtension.Unauthorized.Description FastSettings.LockTelegram Passcode.SettingsViewController.LockTelegram
RequestAcces.Error.HaveNotAccess.Call RequestAcces.Error.HaveNotAccess.VideoMessages
RequestAcces.Error.HaveNotAccess.VoiceMessages Call.Screen.Error Call.Camera.Error VoiceChat.RequestAccess
VoiceChat.Settings.PushToTalk.Access VoiceChat.Settings.PushToTalk.Access.Old StatusBar.Activate
Telegram.UpgradeDatabase.Text UpdateApp.UpdateTelegram UpdateApp.TelegramUpdate Update.UpdateTelegram AppUpdate.Uptodate
Chat.Unsupported.MessageInfo Chat.Unsupported.BlockInfo PasscodeController.Text EmptyChat.StorageUsage.Tooltip.App
EmptyChat.StorageUsage.CacheDesc EmptyChat.StorageUsage.CacheDescEmpty CrashOnLaunch.Information
CrashRecovery.CheckingDetail CrashRecovery.Description CrashRecovery.Failed CrashRecovery.InstallingDetail
CrashRecovery.Quit CrashRecovery.ResetInfo CrashRecovery.Title CrashRecovery.UpToDateDetail CrashRecovery.Update
CrashReport.CardTitle LiteMode.Key.liquidGlass.Title Telenok.MessageTails""".split()
RUSSIAN = {
    "Login.New.PhoneNumber": "Введите номер вашего Telegram.\\nКод придёт туда, а не в СМС",
    "1Xt-HY-uBw.title": "Телёнок", "uQy-DD-JDr.title": "Телёнок",
    "4sb-4s-VLi.title": "Завершить Телёнок", "5kV-Vb-QxS.title": "О приложении Телёнок",
    "Cag-YX-WT6.title": "Скрыть Телёнок", "StatusBar.Activate": "Показать Телёнок",
    "FastSettings.LockTelegram": "Заблокировать Телёнок",
    "LiteMode.Key.liquidGlass.Title": "Стекло Telegram",
    "Telenok.MessageTails": "Хвостики у сообщений",
    "Passcode.SettingsViewController.LockTelegram": "Заблокировать Телёнок",
}


def name():
    swift = lambda one: '"%s"' % one.replace('"', '\\"')
    edit("packages/Localization/Sources/Localization/LocalizableExtension.swift",
         ("    let result = applyArguments(format, args, capture: capture)\n",
          "    format = telenokNamed(key: key, format, language: language.baseLanguageCode)\n"
          "    let result = applyArguments(format, args, capture: capture)\n", 1),
         ("    let format: String = resolveFormat(", "    var format: String = resolveFormat(", 1),
         # The Loom screens ask for a string without arguments here, past translate().
         ("    return _LocalizedStringFor(key, primary: language.primaryLanguage, secondary: language.secondaryLanguage) ?? key\n",
          "    return telenokNamed(key: key, _LocalizedStringFor(key, primary: language.primaryLanguage, "
          "secondary: language.secondaryLanguage) ?? key, language: language.baseLanguageCode)\n", 1),
         ("public func translate(key: String, _ args: [CVarArg]) -> String {",
          "// Telenok: the strings where Telegram's text names this app. Telegram as the network and the account stays.\n"
          "private let telenokKeys: Set<String> = [%s]\n"
          "private let telenokRussian: [String: String] = [%s]\n\n"
          "private func telenokNamed(key: String, _ value: String, language: String) -> String {\n"
          "    guard telenokKeys.contains(key) else {\n        return value\n    }\n"
          "    if language.hasPrefix(\"ru\") {\n"
          "        return telenokRussian[key] ?? value.replacingOccurrences(of: \"Telegram\", with: \"Телёнок\")\n    }\n"
          "    if key == \"LiteMode.Key.liquidGlass.Title\" {\n        return \"Telegram Glass\"\n    }\n"
          "    if key == \"Telenok.MessageTails\" {\n        return \"Message Tails\"\n    }\n"
          "    return value.replacingOccurrences(of: \"Telegram\", with: \"Telenok\")\n}\n\n"
          "public func translate(key: String, _ args: [CVarArg]) -> String {"
          % (", ".join(swift(one) for one in ENGLISH),
             ", ".join("%s: %s" % (swift(one), swift(two)) for one, two in RUSSIAN.items())), 1))
    # The title of a narrow window, the headers of alerts and of notifications.
    edit("packages/TelegramUtils/Sources/TelegramUtils/System.swift",
         ("public let appName = \"Telegram\"\n",
          "public var appName: String {\n"
          "    return appCurrentLanguage.baseLanguageCode.hasPrefix(\"ru\") ? \"Телёнок\" : \"Telenok\"\n}\n", 1))
    # The Swift module keeps its name: upstream finds classes by "Telegram.<class>".
    edit("Telegram.xcodeproj/project.pbxproj",
         ("PRODUCT_BUNDLE_IDENTIFIER = %s;\n\t\t\t\tPRODUCT_NAME = \"$(TARGET_NAME)\";" % OLD_BUNDLE,
          "PRODUCT_BUNDLE_IDENTIFIER = %s;\n\t\t\t\tPRODUCT_MODULE_NAME = Telegram;\n\t\t\t\tPRODUCT_NAME = Telenok;" % BUNDLE,
          2))
    edit("Telegram-Mac/Info.plist",
         ("\t<key>CFBundleName</key>\n", "\t<key>CFBundleDisplayName</key>\n\t<string>$(PRODUCT_NAME)</string>\n"
          "\t<key>LSHasLocalizedDisplayName</key>\n\t<true/>\n"
          "\t<key>CFBundleName</key>\n", 1))
    # On a Russian Mac the menu bar and the Dock say Телёнок.
    (SRC / "Telegram-Mac/ru.lproj/InfoPlist.strings").write_text(
        '"CFBundleName" = "Телёнок";\n"CFBundleDisplayName" = "Телёнок";\n', encoding="utf-8")
    edit("Telegram.xcodeproj/project.pbxproj",
         ("/* Begin PBXBuildFile section */\n", "/* Begin PBXBuildFile section */\n"
          "\t\t7E1E40AA0000000000000001 /* InfoPlist.strings in Resources */ = {isa = PBXBuildFile; "
          "fileRef = 7E1E40AA0000000000000002 /* InfoPlist.strings */; };\n", 1),
         ("/* Begin PBXFileReference section */\n", "/* Begin PBXFileReference section */\n"
          "\t\t7E1E40AA0000000000000003 /* ru */ = {isa = PBXFileReference; fileEncoding = 4; lastKnownFileType = "
          "text.plist.strings; name = ru; path = ru.lproj/InfoPlist.strings; sourceTree = \"<group>\"; };\n", 1),
         ("\t\t\t\tC253A9721D92F9F100CDC850 /* Localizable.strings */,\n",
          "\t\t\t\tC253A9721D92F9F100CDC850 /* Localizable.strings */,\n"
          "\t\t\t\t7E1E40AA0000000000000002 /* InfoPlist.strings */,\n", 1),
         ("\t\t\t\tD098C71E1D7E175A007784E4 /* MainMenu.xib in Resources */,\n",
          "\t\t\t\tD098C71E1D7E175A007784E4 /* MainMenu.xib in Resources */,\n"
          "\t\t\t\t7E1E40AA0000000000000001 /* InfoPlist.strings in Resources */,\n", 1),
         ("/* Begin PBXVariantGroup section */\n", "/* Begin PBXVariantGroup section */\n"
          "\t\t7E1E40AA0000000000000002 /* InfoPlist.strings */ = {\n\t\t\tisa = PBXVariantGroup;\n\t\t\tchildren = (\n"
          "\t\t\t\t7E1E40AA0000000000000003 /* ru */,\n\t\t\t);\n\t\t\tname = InfoPlist.strings;\n"
          "\t\t\tsourceTree = \"<group>\";\n\t\t};\n", 1))
    # Upstream shows a country's English name in every language, though Telegram sends the translated one too.
    edit("packages/PhoneNumberUtils/Sources/PhoneNumberUtils/CountryDisplay.swift",
         ("extension Country {\n", "extension Country {\n    public var shownName: String {\n"
          "        return self.localizedName ?? self.name\n    }\n", 1),
         ("\" \" + name + \" +", "\" \" + shownName + \" +", 1),
         ("            return self.name\n", "            return self.shownName\n", 2),
         ("+ \" \" + self.name\n", "+ \" \" + self.shownName\n", 1))


# The menu bar as upstream has it, then Telenok's English where it differs, then Russian.
def russian():
    """A Mac in Russian opens Telenok in Russian: upstream starts in English and only offers the translation, which it
    has to download first. The sign-in screens' official Russian text is inside, the rest comes by itself."""
    words = json.loads((pathlib.Path(__file__).parent / "ru-login.json").read_text(encoding="utf-8"))
    edit("packages/Localization/Sources/Localization/LocalizableExtension.swift",
         ("private let _appCurrentLanguage:Atomic<TelegramLocalization> = Atomic(value: TelegramLocalization("
          "primaryLanguage: Language(languageCode: \"en\", customPluralizationCode: nil, strings: [:]), "
          "secondaryLanguage: nil, localizedName: \"English\"))\n",
          "// Telenok: until a language is chosen or downloaded, a Mac in Russian has the sign-in screens in Russian.\n"
          "private let telenokStarter: [String: String] = [\n%s\n]\n"
          "private let telenokSystemRussian: Bool = Locale.preferredLanguages.first?.hasPrefix(\"ru\") ?? false\n"
          "private let telenokStarterLanguage = Language(languageCode: telenokSystemRussian ? \"ru\" : \"en\", "
          "customPluralizationCode: nil, strings: telenokSystemRussian ? telenokStarter : [:])\n"
          "private let _appCurrentLanguage:Atomic<TelegramLocalization> = Atomic(value: TelegramLocalization("
          "primaryLanguage: telenokStarterLanguage, "
          "secondaryLanguage: nil, localizedName: telenokSystemRussian ? \"Русский\" : \"English\"))\n"
          "/// Only the sign-in screens are in Russian yet: the whole translation is still to be downloaded.\n"
          "public var telenokNeedsRussian: Bool {\n"
          "    return telenokSystemRussian && appCurrentLanguage.primaryLanguage === telenokStarterLanguage\n}\n"
          % "\n".join("    %s: %s," % (json.dumps(one, ensure_ascii=False), json.dumps(words[one], ensure_ascii=False))
                      for one in sorted(words)), 1))
    edit("packages/AuthUI/Sources/AuthUI/AuthLoomLibrary.swift",
         ("        if otherAccountPhoneNumbers.1.isEmpty {\n            suggestedLanguageDisposable.set(",
          "        if telenokNeedsRussian {\n"
          "            suggestedLanguageDisposable.set(engine.localization.downloadAndApplyLocalization(accountManager: "
          "sharedContext.accountManager, languageCode: \"ru\").start())\n"
          "        } else if otherAccountPhoneNumbers.1.isEmpty {\n            suggestedLanguageDisposable.set(", 1))


def menu():
    """The menu bar follows the app's language by itself; the name in it and the check for updates are ours to change."""
    swift = lambda one: '"%s"' % one
    # Updates come from us, so Telegram's own check is not in the menu.
    edit("Telegram-Mac/app/AppDelegate.swift",
         ("        #if APP_STORE\n        if let menu = NSApp.mainMenu?.item(at: 0)?.submenu, let sparkleItem = "
          "menu.item(withTag: 1000) {\n            menu.removeItem(sparkleItem)\n        }\n        #endif\n",
          "        if let menu = NSApp.mainMenu?.item(at: 0)?.submenu, let sparkleItem = menu.item(withTag: 1000) {\n"
          "            menu.removeItem(sparkleItem)\n        }\n"
          # AppKit draws a title once: without this the bar stays in the language of the start.
          "        telenokMenuLanguage = languageSignal.start(next: { _ in\n"
          "            func refresh(_ menu: NSMenu) {\n                menu.title = menu.title\n"
          "                for item in menu.items {\n                    item.title = item.title\n"
          "                    if let submenu = item.submenu, submenu !== NSApp.servicesMenu {\n"
          "                        refresh(submenu)\n                    }\n                }\n            }\n"
          "            if let menu = NSApp.mainMenu {\n                refresh(menu)\n            }\n        })\n", 1),
         ("    override func awakeFromNib() {\n",
          "    private var telenokMenuLanguage: Disposable?\n\n    override func awakeFromNib() {\n", 1))
    # A titled item asks Telegram's translation by its identifier each time, over any title set: ours go first there.
    ours = {"1Xt-HY-uBw": ("Telenok", "Телёнок"), "uQy-DD-JDr": ("Telenok", "Телёнок"),
            "5kV-Vb-QxS": ("About Telenok", "О программе «Телёнок»"), "Cag-YX-WT6": ("Hide Telenok", "Скрыть Телёнок"),
            "4sb-4s-VLi": ("Quit Telenok", "Завершить Телёнок")}
    edit("Telegram-Mac/app/MMMenuItem.swift",
         ("                return _NSLocalizedString(\"\\(identifier).title\")\n",
          "                return telenokTitle(identifier) ?? _NSLocalizedString(\"\\(identifier).title\")\n", 2),
         ("class MMMenuItem: NSMenuItem {\n",
          "private let telenokTitles: [String: (String, String)] = [\n%s\n]\n\n"
          "private func telenokTitle(_ identifier: String) -> String? {\n"
          "    guard let title = telenokTitles[identifier] else {\n        return nil\n    }\n"
          "    return appCurrentLanguage.baseLanguageCode.hasPrefix(\"ru\") ? title.1 : title.0\n}\n\n"
          "class MMMenuItem: NSMenuItem {\n"
          % ",\n".join("    %s: (%s, %s)" % (swift(one), swift(two), swift(three))
                       for one, (two, three) in ours.items()), 1))


def identity():
    """Upstream's bundle and team ids, everywhere the app itself reads them."""
    listed = subprocess.run(["git", "grep", "-lE", OLD_BUNDLE + "|" + OLD_TEAM, "--", "Telegram-Mac", "TelegramShare",
                             "Telegram.xcodeproj", ":(glob)packages/*/Sources/**", "Resources",
                             "submodules/BuildConfig/Sources"],
                            cwd=SRC, check=True, capture_output=True, text=True).stdout.split("\n")
    for one in filter(None, listed):
        file = SRC / one
        text = file.read_text()
        file.write_text(text.replace(OLD_BUNDLE, BUNDLE).replace(OLD_TEAM, TEAM))
        print("ids", one)
    # Where the app keeps its data: with upstream's ids it would be the folder of Telegram itself.
    config = (SRC / "packages/ApiCredentials/Sources/ApiCredentials/Config.swift").read_text()
    if BUNDLE not in config or TEAM not in config or OLD_BUNDLE in config or OLD_TEAM in config:
        sys.exit("Config.swift: the ids are not ours")


def own_data():
    """Nothing in common with Telegram's own app on the same Mac: its folders, keychain items and links stay its own."""
    # Folders beside the ones named by the bundle's id.
    edit("Telegram-Mac/packages-integration/hooks/LoomUIInstall.swift",
         ('"Telegram Loom Screens"', '"Telenok Loom Screens"', 1),
         ('"Telegram Loom Customizations"', '"Telenok Loom Customizations"', 1),
         ('"org.telegram.loom.override-key.v1"', '"me.telenok.loom.override-key.v1"', 1))
    edit("Telegram-Mac/packages-integration/hooks/LoomUpdatesInstall.swift",
         ('"Telegram Loom Updates"', '"Telenok Loom Updates"', 1), ('"Telegram Loom Sources"', '"Telenok Loom Sources"', 1))
    edit("Telegram-Mac/packages-integration/hooks/DevInspectorInstall.swift",
         ('"Telegram Desktop Dev/inspector.json"', '"Telenok Dev/inspector.json"', 1))
    edit("packages/LoomDeveloperBridge/Sources/LoomDeveloperBridge/Transport.swift",
         ('appendingPathComponent("Telegram")', 'appendingPathComponent("Telenok")', 1))
    edit("packages/OnDeviceSpeech/Sources/OnDeviceSpeech/SpeechModels.swift",
         ('appendingPathComponent("Telegram", isDirectory: true)', 'appendingPathComponent("Telenok", isDirectory: true)', 1))
    edit("packages/TelegramCallsCore/Sources/TelegramCallsCore/OpusDredWeightsLoader.swift",
         ('"Telegram/OpusDredWeights"', '"Telenok/OpusDredWeights"', 1))
    # The assistant inside (Dictator's package, a repository of its own that identity() does not reach) opened the folder of
    # Telegram's group by name and put away what lay in its teleharness-updates.
    assistant = "tools/agent-harness/Packages/LocalAgent/Sources/LocalAgent/"
    edit(assistant + "LocalAgentClient.swift",
         ('appGroup = "%s.%s"' % (OLD_TEAM, OLD_BUNDLE), 'appGroup = "%s.%s"' % (TEAM, BUNDLE), 1),
         ('"Library/Application Support/AgentHarness/agent.sock"', '"Library/Application Support/Telenok AgentHarness/agent.sock"', 1))
    edit(assistant + "LocalAgentPermissions.swift",
         ('sharedFolderName = "AgentHarness"', 'sharedFolderName = "Telenok AgentHarness"', 1))
    # The keychain has no folders, only names. Upstream leaves its release builds' names bare and puts a debug build's
    # under a scope; ours are always under a scope of our own, and nothing is copied there from the bare ones.
    edit("packages/ApiCredentials/Sources/ApiCredentials/Config.swift",
         ('        return prefix == "debug" || prefix.hasPrefix("debug-") ? prefix : nil\n', "        return prefix\n", 1))
    edit("submodules/telegram-ios/submodules/PasscodeCore/Sources/PasscodeKeychainScope.swift",
         ('root = "org.telegram.scoped."', 'root = "me.telenok.scoped."', 1))
    edit("Telegram-Mac/account/AccountManagerSetup.swift",
         ('"org.telegram.database.device-key.v1"', '"me.telenok.database.device-key.v1"', 1),
         ("    if !isFreshInstallation {\n        let migration = migrateWalletKeychainScope()\n",
          "    if !isFreshInstallation {\n        let migration = PasscodeKeychainScope.Migration.nothingToMigrate\n", 1))
    edit("packages/WebAppUI/Sources/WebAppUI/WebAppSecureStorage.swift",
         ('"TMASecureStorage"', '"me.telenok.TMASecureStorage"', 4))
    edit("packages/WebAppUI/Sources/WebAppUI/WebAppSecureStorageTransfer.swift",
         ('"TMASecureStorage"', '"me.telenok.TMASecureStorage"', 1),
         ('"TMASecureStorage.transfer.v1"', '"me.telenok.TMASecureStorage.transfer.v1"', 1))
    # Upstream takes tg:// links for itself at every start. Ours takes them only where nobody has them.
    edit("Telegram-Mac/app/AppDelegate.swift",
         ("        if let bundleId = bundleId {\n            LSSetDefaultHandlerForURLScheme(",
          "        if let bundleId = bundleId, LSCopyDefaultHandlerForURLScheme(\"tg\" as CFString) == nil {\n"
          "            LSSetDefaultHandlerForURLScheme(", 1))


def recovery():
    """After a fall at the start upstream offers to download Telegram. Ours sends to our own site, in every build."""
    say = 'appCurrentLanguage.baseLanguageCode.hasPrefix("ru") ? "%s" : "%s"'
    edit("packages/CrashRecoveryUI/Sources/CrashRecoveryUI/CrashRecovery.swift",
         ('"https://macos.telegram.org"', '"https://telenok.me"', 1),
         ('"macappstore://apps.apple.com/app/id747648890"', '"https://telenok.me"', 1),
         ("    static let websiteDetail = L.crashRecovery.websiteDetail\n",
          "    static let websiteDetail = %s\n" % (say % ("Новая версия Телёнка — на telenok.me.", "The newest Telenok is at telenok.me.")), 1),
         ("    static let openWebsite = L.crashRecovery.openWebsite\n",
          "    static let openWebsite = %s\n" % (say % ("Открыть telenok.me", "Open telenok.me")), 1),
         ("    static let websiteLink = L.crashRecovery.websiteLink\n", '    static let websiteLink = "telenok.me"\n', 1))
    edit("Telegram-Mac/app/AppDelegate.swift",
         ("        #if APP_STORE\n        return .appStore\n        #elseif GITHUB || DEBUG\n        return .website\n"
          "        #else\n        return .updater(crashRecoveryUpdater())\n        #endif\n", "        return .website\n", 1))


def icon():
    layered = SRC / "Telegram-Mac/AppIcon.icon"
    shutil.rmtree(layered)
    (layered / "Assets").mkdir(parents=True)
    shutil.copy(HERE / "icon.json", layered / "icon.json")
    shutil.copy(HERE / "Telenok.png", layered / "Assets/Telenok.png")
    assets = SRC / "Telegram-Mac/Assets.xcassets"
    sizes = {"16": 16, "32": 32, "32-1": 32, "64": 64, "128": 128, "256": 256, "256-1": 256, "512": 512, "512-1": 512,
             "1024": 1024}
    files = {assets / ("AppIcon.appiconset/Logo_%s.png" % one): size for one, size in sizes.items()}
    for one in ("Icon_loginQRCap.imageset/qrlogo", "Icon_TelegramLogin.imageset/TelegramIcon"):
        for suffix in (".png", "@2x.png"):
            file = assets / (one + suffix)
            wide = subprocess.run(["sips", "-g", "pixelWidth", str(file)], check=True, capture_output=True, text=True)
            files[file] = int(wide.stdout.split()[-1])
    for file, size in files.items():
        if not file.exists():
            sys.exit("no %s" % file)
        subprocess.run(["sips", "-z", str(size), str(size), str(HERE / "icon-1024.png"), "--out", str(file)],
                       check=True, capture_output=True)
        print("icon", file.name, size)
    # The menu bar: one colour, drawn by the system for a light and a dark bar; a vector, so sharp at any scale.
    status = assets / "StatusIcon.imageset"
    for file in status.iterdir():
        file.unlink()
    shutil.copy(HERE / "status.svg", status / "StatusIcon.svg")
    (status / "Contents.json").write_text(json.dumps({
        "images": [{"idiom": "universal", "filename": "StatusIcon.svg"}], "info": {"version": 1, "author": "xcode"},
        "properties": {"preserves-vector-representation": True, "template-rendering-intent": "template"}}, indent=2))
    print("icon", "StatusIcon.svg")
    # The plane in the middle of the login QR code and over the phone number is an animation: the app's icon instead.
    edit("packages/AuthUI/Sources/AuthUI/AuthLoomMedia.swift",
         ("        case \"auth:qr-airplane\": return AuthAnimationLayer(sticker: .login_airplane, policy: .loop, "
          "followsTheme: false, colors: { [] })\n",
          "        case \"auth:qr-airplane\", \"auth:telenok\": return TelenokIconLayer()\n", 1),
         ("private final class AuthAnimationLayer: LoomHostedLayer {\n",
          "private final class TelenokIconLayer: LoomHostedLayer {\n    let layer = CALayer()\n    let playsMedia = false\n\n"
          "    init() {\n        layer.contentsGravity = .resizeAspect\n        layer.actions = [\"contents\": NSNull()]\n    }\n\n"
          "    func update(_ element: Element, size: CGSize, scale: CGFloat, space: CGColorSpace, theme: LoomTheme) {\n"
          "        guard size.width > 0, size.height > 0, layer.contents == nil else { return }\n"
          "        var rect = CGRect(x: 0, y: 0, width: size.width * scale, height: size.height * scale)\n"
          "        layer.contents = NSApp.applicationIconImage.cgImage(forProposedRect: &rect, context: nil, hints: nil)\n    }\n\n"
          "    func setPlayable(_ playable: Bool) {\n    }\n}\n\n"
          "private final class AuthAnimationLayer: LoomHostedLayer {\n", 1))
    edit("packages/AuthUI/Sources/AuthUI/Loom/auth.phone.loom",
         ('Media("lottie:login_airplane")', 'Media("auth:telenok")', 1))
    edit("packages/AuthUI/Sources/AuthUI/AuthPhoneNumberLoomLibrary.swift",
         ("import SwiftSignalKit\n", "import SwiftSignalKit\nimport Localization\n", 1),
         ("            \"appName\": .string(appName),\n",
          "            \"appName\": .string(appCurrentLanguage.baseLanguageCode.hasPrefix(\"ru\") ? \"Телёнок\" : \"Telenok\"),\n", 1))


def updates():
    # Upstream's updater would put Telegram over Telenok. Ours comes with our signature.
    edit("Telegram-Mac/updater/AppUpdateViewController.swift",
         ("private func resetUpdater() {\n", "private func resetUpdater() {\n    // Telenok: no update feed yet.\n    return;\n", 1))
    for one in ("Debug", "Release"):
        file = SRC / ("Telegram-Mac/%s.xcconfig" % one)
        text, count = re.subn(r"SFEED_URL = .*", "SFEED_URL = https:$(SIMPLE_SLASH)/updates.invalid/versions.xml", file.read_text())
        if count != 1:
            sys.exit("%s.xcconfig: no feed address" % one)
        file.write_text(text)


def plates():
    """Glass stays as in Telegram. Plates (OD-506) are what a Mac with glass shows once its owner turns the glass off;
    TELENOK_PLATES=1 starts the app that way, for the screens laid side by side."""
    edit("packages/LoomNative/Sources/LoomNative/Support/System.swift",
         ("    public static let liquidGlassAvailable: Bool = {\n",
          "    public static let telenokPlates: Bool = ProcessInfo.processInfo.environment[\"TELENOK_PLATES\"] != nil\n"
          "    public static let liquidGlassAvailable: Bool = {\n        if telenokPlates {\n            return false\n        }\n", 1))
    edit("packages/LoomNative/Sources/LoomNative/Controls/LiquidGlassView.swift",
         # forceBlur asks for a blur by name (over photos and video): it stays a blur. So does a Mac without glass.
         ("            } else if newState.blurEnabled {\n",
          "            } else if newState.blurEnabled && (forceBlur || !(System.telenokPlates || System.liquidGlassAvailable)) {\n", 1),
         ("                solid.backgroundColor = presentation.colors.background\n",
          "                solid.backgroundColor = LiquidGlassView.plate(presentation.colors)\n", 1),
         ("            solid.layer?.backgroundColor = palette.background.cgColor\n",
          "            solid.layer?.backgroundColor = LiquidGlassView.plate(palette).cgColor\n", 1),
         ("    private var usesGlass: Bool {\n",
          "    // Telenok: the plate, a step from the theme's own background.\n"
          "    private static func plate(_ colors: ColorPalette) -> NSColor {\n"
          "        return colors.background.blended(withFraction: colors.isDark ? 0.08 : 0.05, "
          "of: colors.isDark ? .white : .black) ?? colors.background\n    }\n\n"
          "    private var usesGlass: Bool {\n", 1))


def card():
    """The list of chats is a rounded card over the window's background, as in 13.3.0; 13.5.0 put it flush to the edge."""
    edit("Telegram-Mac/app/ApplicationContext.swift",
         ("        } else {\n            leftController.insets = NSEdgeInsets()\n        }\n",
          "        } else {\n            leftController.insets = NSEdgeInsets(top: 8, left: 8, bottom: 8, right: 0)\n        }\n", 1),
         ("        appliedChromeMode = mode\n",
          "        appliedChromeMode = mode\n        leftController.genericView.compactCorners = mode == .compact\n", 1))
    edit("Telegram-Mac/app/MainViewController.swift",
         ("    private var backdrop: MainShellBackdrop?\n",
          "    private var backdrop: MainShellBackdrop?\n\n"
          "    /// Telenok: the card's corners; none in a window of one column.\n"
          "    var compactCorners: Bool = false {\n        didSet {\n            applyCornerRadius()\n        }\n    }\n\n"
          "    private func applyCornerRadius() {\n"
          "        let radius = MainShellLoomLibrary.shellCornerRadius(compact: compactCorners)\n"
          "        contentView.layer?.cornerRadius = radius\n"
          "        backdrop?.update(cornerRadius: radius)\n    }\n", 1),
         ("        backdrop.update(cornerRadius: 0)\n", "        applyCornerRadius()\n", 1),
         ("        contentView.layer?.masksToBounds = true\n        addSubview(contentView)\n",
          "        contentView.layer?.masksToBounds = true\n        addSubview(contentView)\n        applyCornerRadius()\n", 1),
         ("makeMainShellBackdrop(context: context, cornerRadius: 0)",
          "makeMainShellBackdrop(context: context, cornerRadius: MainShellLoomLibrary.shellCornerRadius(compact: false))", 1))


def circles():
    """The circle of whoever has no photo is drawn at once on every screen: drawn aside, 13.5.0 itself loses some for good,
    on the stand in the list and once at the top of the settings."""
    edit("packages/LoomPeerImages/Sources/LoomPeerImages/LoomPeerAvatars.swift",
         ("    public var loadsPlaceholdersSynchronously = false\n", "    public var loadsPlaceholdersSynchronously = true\n", 1))
    # The same loss once in the chat's header: letters there are drawn at once too.
    edit("packages/ChatUI/Sources/ChatUI/ChatHeaderTitlePartsLoom.swift",
         ("font: .avatar(12), synchronousLoad: false, disableForum: spec.disableForum)",
          "font: .avatar(12), synchronousLoad: spec.representation == nil, disableForum: spec.disableForum)", 1))


def tails():
    """"Message Tails" in Appearance: on at first, since the look on a Mac stays native (OD-529); off, bubbles have none."""
    edit("packages/TelegramTheme/Sources/TelegramTheme/ChatMessageBubbleImages.swift",
         ("func messageBubbleArguments(",
          "/// Telenok: tails at the messages, there until they are turned off in Appearance.\n"
          "public var telenokMessageTails: Bool {\n"
          "    get {\n        return UserDefaults.standard.object(forKey: \"telenok.messageTails\") as? Bool ?? true\n    }\n"
          "    set {\n        UserDefaults.standard.set(newValue, forKey: \"telenok.messageTails\")\n"
          "        clearMessageBubbleImageCache()\n    }\n}\n\n"
          "public let telenokMessageTailsChanged = Notification.Name(\"telenok.messageTailsChanged\")\n\n"
          "func messageBubbleArguments(", 1),
         ("    return (topLeftRadius, topRightRadius, bottomLeftRadius, bottomRightRadius, drawTail)\n",
          "    return (topLeftRadius, topRightRadius, bottomLeftRadius, bottomRightRadius, drawTail && telenokMessageTails)\n", 1))
    edit("packages/LoomTelegram/Sources/LoomTelegram/Resources/TelegramLibraries.json",
         ('      {"name": "bubbles","parameters": ["on"],"kind": "action","access": "app","summary": "Sets the bubbles chat mode."},\n',
          '      {"name": "bubbles","parameters": ["on"],"kind": "action","access": "app","summary": "Sets the bubbles chat mode."},\n'
          '      {"name": "messageTails","parameters": ["on"],"kind": "action","access": "app","summary": "Turns the tails of message bubbles on or off."},\n', 1))
    edit("packages/SettingsUI/Sources/SettingsUI/Loom/settings.appearance.loom",
         ('            appearance.bubbles(!data.bubbled)\n',
          '            appearance.bubbles(!data.bubbled)\n'
          '        } else if id == "telenok_message_tails" {\n            appearance.messageTails(!data.tails)\n', 1),
         ('        if data.bubbled {\n            RowSeparator()\n            LinkRow(',
          '        if data.bubbled {\n            RowSeparator()\n'
          '            SwitchRow(title: l10n("Telenok.MessageTails"), on: data.tails, id: "telenok_message_tails", enabled: data.ready)\n'
          '            RowSeparator()\n            LinkRow(', 1),
         ('state data = ["ready": false, "bubbled": false,', 'state data = ["ready": false, "bubbled": false, "tails": false,', 1))
    edit("packages/SettingsUI/Sources/SettingsUI/AppAppearanceLoomLibrary.swift",
         ("        fields[\"bubbled\"] = .bool(presentation.bubbled)\n",
          "        fields[\"bubbled\"] = .bool(presentation.bubbled)\n        fields[\"tails\"] = .bool(telenokMessageTails)\n", 1),
         ("        libraries.implementAction(\"appearance.fontSize\") {",
          "        libraries.implementAction(\"appearance.messageTails\") { args, _ in\n"
          "            telenokMessageTails = args.first?.isTruthy ?? false\n"
          "            NotificationCenter.default.post(name: telenokMessageTailsChanged, object: nil)\n        }\n\n"
          "        libraries.implementAction(\"appearance.fontSize\") {", 1))
    # Open chats take the new shape with a new theme object, the way they take a new wallpaper.
    edit("Telegram-Mac/app/AppDelegate.swift",
         ("                NotificationCenter.default.addObserver(forName: NSWindow.didChangeBackingPropertiesNotification, object: window, queue: nil, using: { notification in\n",
          "                NotificationCenter.default.addObserver(forName: telenokMessageTailsChanged, object: nil, queue: .main, using: { _ in\n"
          "                    guard let settings = basicTheme.with({ $0 }) else { return }\n"
          "                    let theme = updateTheme(with: settings, animated: false, resolvedSystemPalette: settings.palette, scaleFactor: System.backingScale)\n"
          "                    self.enumerateApplicationContexts({ context in\n"
          "                        telegramUpdateTheme(theme, window: context.context.window, animated: false)\n"
          "                        context.applyNewTheme()\n                    })\n"
          "                    self.enumerateExternalChatContexts({ context in\n"
          "                        telegramUpdateTheme(theme, window: context.window, animated: false)\n                    })\n"
          "                })\n\n"
          "                NotificationCenter.default.addObserver(forName: NSWindow.didChangeBackingPropertiesNotification, object: window, queue: nil, using: { notification in\n", 1))


def split_rows(body):
    """The rows of a dictionary literal: [(key, expression)]."""
    rows, depth, start, i, quoted = [], 0, 0, 0, []
    while i < len(body):
        c = body[i]
        if quoted and quoted[-1] == '"':
            if body.startswith("\\(", i):
                quoted.append("("); i += 1
            elif c == "\\":
                i += 1
            elif c == '"':
                quoted.pop()
        elif c == '"':
            quoted.append('"')
        elif c in "([{":
            if quoted:
                quoted.append(c)
            else:
                depth += 1
        elif c in ")]}":
            if quoted:
                quoted.pop()
            else:
                depth -= 1
        elif c == "," and not depth and not quoted:
            rows.append(body[start:i]); start = i + 1
        i += 1
    rows.append(body[start:])
    out = []
    for row in filter(None, map(str.strip, rows)):
        key, value = re.fullmatch(r'("[\w.-]+"): *(.+)', row, re.S).groups()
        out.append((key, value))
    return out


def long():
    """Dictionaries too long for the compiler on a slow Mac: every value gets a line and a type of its own, nothing else changes."""
    for path, head in (
        ("SettingsUI/PrivacySecurityLoomLibrary", 'return .record([\n            "loaded":'),
        ("GroupCallScreenUI/GroupCallSettingsLoomLibrary", 'return .record([\n            "ready":'),
        ("SettingsUI/EditAccountInfoLoomLibrary", 'return .record([\n            "firstName":'),
        ("StarsUI/StarGift_NftValue_LoomLibrary", 'return .record([\n            "ready":'),
        ("PeerInfoUI/AgentPickerLoomLibrary", 'return .record([\n            "active":'),
        ("MonetizationUI/FragmentStarMonetizationLoomLibrary", 'return .record([\n                "id": .string(id), "source"'),
        ("StarsUI/StarTransactionLoomLibrary", 'giftDetails = .record([\n                    "title": .string(gift.title),\n                    "number": number.map'),
        ("WalletUI/WalletCollectibleDetailsLoomLibrary", 'let fields: [String: Value] = [\n            "ready":'),
        ("PeerInfoUI/PeerMediaGroupMembersLoomLibrary", 'var fields: LoomRecord = [\n                "id": .string(id), "title"'),
        ("CommunityUI/CommunityViewLoomLibrary", 'let fields: [String: Value] = [\n                "id":'),
        ("ChatUI/ChatGroupCallLoomLibrary", 'return [\n            "scheduledAt":'),
    ):
        module, name = path.split("/")
        path = "packages/%s/Sources/%s/%s.swift" % (module, module, name)
        text = open(SRC / path, encoding="utf-8").read()
        if text.count(head) != 1:
            sys.exit("%s: %d of %r" % (path, text.count(head), head))
        at = text.index(head)
        margin = text[text.rindex("\n", 0, at) + 1:at]
        opening = at + head.index("[\n") + 1
        end = text.index("\n" + margin + "]", opening)
        rows = split_rows(text[opening:end])
        lines = "".join("let telenokRow%d: Value = %s\n%s" % (n, value, margin) for n, (_, value) in enumerate(rows))
        table = "".join("\n%s    %s: telenokRow%d," % (margin, key, n) for n, (key, _) in enumerate(rows))
        open(SRC / path, "w", encoding="utf-8").write(text[:at] + lines + text[at:opening] + table + text[end:])
        print("edited", path, len(rows))
    edit("Telegram-Mac/app/LaunchTimeline.swift",
         ("                try? handle.close()\n", "                handle.closeFile()\n", 1))


def trace():
    """TELENOK_TRACE=1, on the stand: the way of every circle of the list, to find where one is lost on a first start.
    The stand's people are invented; without the variable nothing is written."""
    edit("packages/LoomPeerImages/Sources/LoomPeerImages/LoomPeerAvatars.swift",
         ("public final class LoomPeerAvatars: LoomImageSource, LoomPeerLookup {\n",
          "private let telenokTraces = ProcessInfo.processInfo.environment[\"TELENOK_TRACE\"] != nil\n\n"
          "private func telenokTrace(_ text: @autoclosure () -> String) {\n"
          "    if telenokTraces {\n        fputs(\"circle source \" + text() + \"\\n\", stderr)\n    }\n}\n\n"
          "public final class LoomPeerAvatars: LoomImageSource, LoomPeerLookup {\n", 1),
         ("        guard let peer = peers[load.peerId] else {\n            load.disposable.set(nil)\n",
          "        guard let peer = peers[load.peerId] else {\n            telenokTrace(\"\\(load.peerId.toInt64()) unknown yet\")\n"
          "            load.disposable.set(nil)\n", 1),
         ("            load.disposable.set(nil)\n            update(cached, false)\n",
          "            load.disposable.set(nil)\n            telenokTrace(\"\\(load.peerId.toInt64()) kept \\(load.size)\")\n"
          "            update(cached, false)\n", 1),
         ("        load.disposable.set((LoomPeerAvatars.signal(",
          "        telenokTrace(\"\\(load.peerId.toInt64()) asked\")\n        load.disposable.set((LoomPeerAvatars.signal(", 1),
         ("|> deliverOnImageDisplayQueue).start(next: { image, animated in\n            update(image, animated)\n",
          "|> deliverOnImageDisplayQueue).start(next: { image, animated in\n"
          "            telenokTrace(\"\\(peer.id.toInt64()) drawn \\(image == nil ? \"empty\" : \"well\")\")\n"
          "            update(image, animated)\n", 1),
         ("            load.disposable.dispose()\n            self?.loads",
          "            load.disposable.dispose()\n            telenokTrace(\"\\(load.peerId.toInt64()) given up\")\n            self?.loads", 1))
    edit("packages/Loom/Sources/LoomUI/Layers.swift",
         ("final class ImageLayer: LoomLayer {\n",
          "private let telenokTraces = ProcessInfo.processInfo.environment[\"TELENOK_TRACE\"] != nil\n\n"
          "final class ImageLayer: LoomLayer {\n"
          "    private func telenokTrace(_ what: @autoclosure () -> String) {\n"
          "        guard telenokTraces, let name = sourceKey?.name, name.hasPrefix(\"peer:\") else { return }\n"
          "        fputs(\"circle layer \\(UInt(bitPattern: ObjectIdentifier(self).hashValue) % 100000) \\(name) \" + what() + \"\\n\", stderr)\n"
          "    }\n\n", 1),
         ("    func reset(keepContents: Bool = false) {\n",
          "    func reset(keepContents: Bool = false) {\n        telenokTrace(\"reset, picture kept: \\(keepContents)\")\n", 1),
         ("            guard let self = self, self.generation == g else { return }\n            let loading = LoomImageLoad.loading === self\n",
          "            guard let self = self, self.generation == g else { return }\n            let loading = LoomImageLoad.loading === self\n"
          "            self.telenokTrace(\"came \\(image == nil ? \"empty\" : \"well\"), at once: \\(loading), \"\n"
          "                              + \"already shown: \\(image != nil && image === LoomImageLoad.offered)\")\n", 1),
         ("generation == g, contents != nil { contents = nil }\n",
          "generation == g, contents != nil {\n            telenokTrace(\"cleared after asking\")\n            contents = nil\n        }\n", 1),
         ("        let fromThumbnail = fadesFromThumbnail && image != nil\n",
          "        let fromThumbnail = fadesFromThumbnail && image != nil\n"
          "        telenokTrace(\"shows \\(image == nil ? \"nothing\" : \"it\") in \\(bounds.size)\")\n", 1))


# --- The connection engine. ---

IOS = "submodules/telegram-ios/submodules/"


def engine():
    """One engine always: neither Telegram's server nor a slow network moves us to MtProtoKit. Its streams also say
    which protocol TLS agreed on and take only a certificate the system trusts (the engine is apart, engine/split.py)."""
    network = IOS + "TelegramCore/Sources/Network/"
    edit(network + "Network.swift",
         ("    let build = networkEngineStateBuild(appVersion: appVersion)\n    if let rustDisabled = networkEngineServerFlag(appConfiguration: appConfiguration) {\n"
          "        if rustDisabled {\n            return \"mtproto_engine_rust_disabled\"\n        }\n"
          "    } else if let engineState = engineState, engineState.serverDisabledRust(build: build) {\n"
          "        return \"mtproto_engine_rust_disabled for another account\"\n    }\n"
          "    if let engineState = engineState, engineState.locallyDisabledRust(build: build, timestamp: timestamp) {\n"
          "        return \"engine crash loop\"\n    }\n    return nil\n", "    return nil\n", 1),
         ("                rustDisabledReason = networkLivenessDisabledReason()\n", "                rustDisabledReason = nil\n", 1),
         ("        let _ = self.rustEngineDisabled.swap(true)\n        let _ = self.rustEngineWaitsForWebProxy.swap(false)\n"
          "        self.switchEngine(to: .mtProtoKit, reason: reason)\n",
          "        Logger.shared.log(\"Network\", \"the engine stays: \\(reason)\")\n", 1))
    edit(IOS + "MTProtoRustEngine/Sources/MTProtoRustEngine/RustStreamHost.swift",
         ("                    sec_protocol_options_set_verify_block(security, { _, _, complete in\n"
          "                        complete(true)\n                    }, queue)\n",
          "                    sec_protocol_options_set_verify_block(security, { _, trust, complete in\n"
          "                        let chain = sec_trust_copy_ref(trust).takeRetainedValue()\n"
          "                        let named = SecTrustSetPolicies(chain, SecPolicyCreateSSL(true, serverName as CFString)) == errSecSuccess\n"
          "                        complete(named && !serverName.isEmpty && SecTrustEvaluateWithError(chain, nil))\n"
          "                    }, DispatchQueue.global(qos: .userInitiated))\n", 1),
         ("            mt_stream_opened(self.engine, stream)\n",
          "            let tls = nw_connection_copy_protocol_metadata(connection, nw_protocol_copy_tls_definition())\n"
          "            if let tls {\n"
          "                let agreed = sec_protocol_metadata_get_negotiated_protocol(nw_tls_copy_sec_protocol_metadata(tls)).map { String(cString: $0) } ?? \"\"\n"
          "                agreed.withCString { mt_stream_opened_alpn(self.engine, stream, MTString(data: $0, length: strlen($0))) }\n"
          "            } else {\n                mt_stream_opened(self.engine, stream)\n            }\n", 1))


if __name__ == "__main__":
    if sys.argv[2:] == ["--key"]:
        key()
    else:
        theme()
        name()
        russian()
        menu()
        identity()
        own_data()
        recovery()
        icon()
        updates()
        plates()
        card()
        circles()
        tails()
        trace()
        long()
        engine()
