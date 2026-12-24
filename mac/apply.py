#!/usr/bin/env python3
"""Turns a checkout of Telegram-macOS 13.2 (ec221d8560) into Telenok: name, icon, theme, bubbles, plates, no Telegram updates.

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


# --- Theme: Rum Highlight, the same colours as in Telenok Desktop (telenok-rum-highlight.py). ---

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
            body, count = re.subn("NSColor\\(0x%s" % old, "NSColor(0x" + new, body, flags=re.I)
            if not count:
                sys.exit("%s: no colour %s in upstream" % (name, old))
        text = text[:start] + body + text[end:]
    file.write_text(text)
    print("edited", path)


# --- Name. ---

ENGLISH = """Login.QR.Title Login.New.PhoneNumber 1Xt-HY-uBw.title 4sb-4s-VLi.title 5kV-Vb-QxS.title Cag-YX-WT6.title uQy-DD-JDr.title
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
CrashReport.CardTitle LiteMode.Key.liquidGlass.Title""".split()
RUSSIAN = {
    "Login.QR.Title": "Вход в Телёнок по QR-коду",
    "Login.New.PhoneNumber": "Введите номер вашего Telegram.\\nКод придёт туда, а не в СМС",
    "1Xt-HY-uBw.title": "Телёнок", "uQy-DD-JDr.title": "Телёнок",
    "4sb-4s-VLi.title": "Завершить Телёнок", "5kV-Vb-QxS.title": "О приложении Телёнок",
    "Cag-YX-WT6.title": "Скрыть Телёнок", "StatusBar.Activate": "Показать Телёнок",
    "FastSettings.LockTelegram": "Заблокировать Телёнок",
    "LiteMode.Key.liquidGlass.Title": "Стекло Telegram",
    "Passcode.SettingsViewController.LockTelegram": "Заблокировать Телёнок",
}


def name():
    swift = lambda one: '"%s"' % one.replace('"', '\\"')
    edit("packages/Localization/Sources/Localization/LocalizableExtension.swift",
         ("    if format == \"UndefinedKey\" {\n        return format\n    }\n\n    let ranges = extractArgumentRanges(format)",
          "    if format == \"UndefinedKey\" {\n        return format\n    }\n"
          "    format = telenokNamed(key: key, format, language: language.baseLanguageCode)\n\n"
          "    let ranges = extractArgumentRanges(format)", 1),
         ("    let format: String = resolveFormat(", "    var format: String = resolveFormat(", 1),
         ("public func translate(key: String, _ args: [CVarArg]) -> String {",
          "// Telenok: the strings where Telegram's text names this app. Telegram as the network and the account stays.\n"
          "private let telenokKeys: Set<String> = [%s]\n"
          "private let telenokRussian: [String: String] = [%s]\n\n"
          "private func telenokNamed(key: String, _ value: String, language: String) -> String {\n"
          "    guard telenokKeys.contains(key) else {\n        return value\n    }\n"
          "    if language.hasPrefix(\"ru\") {\n"
          "        return telenokRussian[key] ?? value.replacingOccurrences(of: \"Telegram\", with: \"Телёнок\")\n    }\n"
          "    if key == \"LiteMode.Key.liquidGlass.Title\" {\n        return \"Telegram Glass\"\n    }\n"
          "    return value.replacingOccurrences(of: \"Telegram\", with: \"Telenok\")\n}\n\n"
          "public func translate(key: String, _ args: [CVarArg]) -> String {"
          % (", ".join(swift(one) for one in ENGLISH),
             ", ".join("%s: %s" % (swift(one), swift(two)) for one, two in RUSSIAN.items())), 1))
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
    edit("packages/PhoneInputUI/Sources/PhoneInputUI/Auth_PhoneInput.swift",
         ("            return lhs.name < rhs.name\n",
          "            return lhs.shownName.localizedStandardCompare(rhs.shownName) == .orderedAscending\n", 1))


# The menu bar as upstream has it, then Telenok's English where it differs, then Russian.
MENU = [
    ("About Telegram", "About Telenok", "О программе «Телёнок»"), ("Preferences…", None, "Настройки…"),
    ("Services", None, "Службы"), ("Quick Switcher", None, "Быстрый переход"), ("Hide", None, "Скрыть"),
    ("Hide Telegram", "Hide Telenok", "Скрыть Телёнок"), ("Hide Others", None, "Скрыть остальные"),
    ("Show All", None, "Показать все"), ("Quit Telegram", "Quit Telenok", "Завершить Телёнок"),
    ("Edit", None, "Правка"), ("Undo", None, "Отменить"), ("Redo", None, "Повторить"), ("Find", None, "Найти"),
    ("Cut", None, "Вырезать"), ("Copy", None, "Скопировать"), ("Paste", None, "Вставить"),
    ("Paste and Match Style", None, "Вставить без форматирования"), ("Delete", None, "Удалить"),
    ("Select All", None, "Выбрать все"), ("Spelling and Grammar", None, "Правописание и грамматика"),
    ("Spelling", None, "Правописание"), ("Show Spelling and Grammar", None, "Показать правописание и грамматику"),
    ("Check Document Now", None, "Проверить документ"),
    ("Check Spelling While Typing", None, "Проверять правописание при вводе"),
    ("Check Grammar With Spelling", None, "Проверять грамматику вместе с правописанием"),
    ("Correct Spelling Automatically", None, "Исправлять ошибки автоматически"),
    ("Substitutions", None, "Замены"), ("Show Substitutions", None, "Показать замены"),
    ("Smart Copy/Paste", None, "Умное копирование и вставка"), ("Smart Quotes", None, "Умные кавычки"),
    ("Smart Dashes", None, "Умные тире"), ("Smart Links", None, "Умные ссылки"),
    ("Data Detectors", None, "Распознавание данных"), ("Text Replacement", None, "Замена текста"),
    ("Transformations", None, "Преобразования"), ("Make Upper Case", None, "Сделать прописными"),
    ("Make Lower Case", None, "Сделать строчными"), ("Capitalize", None, "Начинать с прописных"),
    ("View", None, "Вид"), ("Enter Full Screen", None, "Перейти в полноэкранный режим"),
    ("Window", None, "Окно"), ("Minimize", None, "Свернуть"), ("Zoom", None, "Изменить масштаб"),
    ("Bring All to Front", None, "Все окна на передний план"),
]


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
          "private let _appCurrentLanguage:Atomic<TelegramLocalization> = Atomic(value: TelegramLocalization("
          "primaryLanguage: Language(languageCode: telenokSystemRussian ? \"ru\" : \"en\", customPluralizationCode: nil, "
          "strings: telenokSystemRussian ? telenokStarter : [:]), "
          "secondaryLanguage: nil, localizedName: telenokSystemRussian ? \"Русский\" : \"English\"))\n"
          "/// Only the sign-in screens are in Russian yet: the whole translation is still to be downloaded.\n"
          "public var telenokNeedsRussian: Bool {\n"
          "    return telenokSystemRussian && appCurrentLanguage.primaryLanguage.strings.count == telenokStarter.count\n}\n"
          % "\n".join("    %s: %s," % (json.dumps(one, ensure_ascii=False), json.dumps(words[one], ensure_ascii=False))
                      for one in sorted(words)), 1))
    edit("packages/AuthUI/Sources/AuthUI/AuthController.swift",
         ("        if otherAccountPhoneNumbers.1.isEmpty {\n            suggestedLanguageDisposable.set(",
          "        if telenokNeedsRussian {\n"
          "            _ = engine.localization.downloadAndApplyLocalization(accountManager: sharedContext.accountManager, "
          "languageCode: \"ru\").start()\n"
          "        } else if otherAccountPhoneNumbers.1.isEmpty {\n            suggestedLanguageDisposable.set(", 1))


def menu():
    """Upstream's menu bar is English in every language and names Telegram; it follows the app's language here."""
    swift = lambda one: '"%s"' % one
    file = "Telegram-Mac/app/AppDelegate.swift"
    edit(file,
         ("                    applyUILocalization(localization)\n",
          "                    applyUILocalization(localization)\n                    telenokLocalizeMenu()\n", 2),
         ("                            applyUILocalization(settings)\n",
          "                            applyUILocalization(settings)\n                            telenokLocalizeMenu()\n", 1),
         # Updates come from us, so Telegram's own check is not in the menu.
         ("        #if APP_STORE\n        if let menu = NSApp.mainMenu?.item(at: 0)?.submenu, let sparkleItem = "
          "menu.item(withTag: 1000) {\n            menu.removeItem(sparkleItem)\n        }\n        #endif\n"
          "        installServicesMenu()\n",
          "        if let menu = NSApp.mainMenu?.item(at: 0)?.submenu, let sparkleItem = menu.item(withTag: 1000) {\n"
          "            menu.removeItem(sparkleItem)\n        }\n"
          "        installServicesMenu()\n        telenokLocalizeMenu()\n", 1),
         ("private func updateDeviceModel(_ network: Network, _ deviceModel: String) {",
          "// Telenok: upstream's title, ours in English, ours in Russian.\n"
          "private let telenokMenu: [(String, String, String)] = [\n%s\n]\n\n"
          "private func telenokLocalizeMenu() {\n"
          "    let russian = appCurrentLanguage.baseLanguageCode.hasPrefix(\"ru\")\n"
          "    func title(_ value: String) -> String {\n"
          "        guard let entry = telenokMenu.first(where: { $0.0 == value || $0.1 == value || $0.2 == value }) else {\n"
          "            return value\n        }\n"
          "        return russian ? entry.2 : entry.1\n    }\n"
          "    func apply(_ menu: NSMenu) {\n"
          "        menu.title = title(menu.title)\n"
          "        for item in menu.items {\n"
          "            item.title = title(item.title)\n"
          "            if let submenu = item.submenu {\n                apply(submenu)\n            }\n        }\n    }\n"
          "    DispatchQueue.main.async {\n        if let menu = NSApp.mainMenu {\n            apply(menu)\n        }\n    }\n}\n\n"
          "private func updateDeviceModel(_ network: Network, _ deviceModel: String) {"
          % ",\n".join("    (%s, %s, %s)" % (swift(one), swift(two or one), swift(three)) for one, two, three in MENU), 1))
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
                             "Telegram.xcodeproj", "packages/*/Sources", "Resources"],
                            cwd=SRC, check=True, capture_output=True, text=True).stdout.split("\n")
    for one in filter(None, listed):
        file = SRC / one
        text = file.read_text()
        file.write_text(text.replace(OLD_BUNDLE, BUNDLE).replace(OLD_TEAM, TEAM))
        print("ids", one)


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
    # The plane in the middle of the login QR code is an animation: the app's icon instead.
    edit("packages/AuthUI/Sources/AuthUI/Auth_Token.swift",
         ("    fileprivate let logoView = LottiePlayerView(frame: NSMakeRect(0, 0, 40, 40))",
          "    fileprivate let logoView = NSImageView(frame: NSMakeRect(0, 0, 44, 44))", 1),
         ("            if let data = LocalAnimatedSticker.login_airplane.data {\n"
          "                let colors:[LottieColor] = []\n"
          "                self.logoView.set(LottieAnimation(compressed: data, key: .init(key: .bundle(\"login_airplane\"), "
          "size: NSMakeSize(40, 40), backingScale: Int(System.backingScale), fitzModifier: nil), playPolicy: .loop, "
          "colors: colors))\n            }",
          "            self.logoView.image = NSApp.applicationIconImage", 1),
         ("            self.logoView.set(nil)", "            self.logoView.image = nil", 1))
    # The same plane, large, over the phone number, and the app's name under it.
    edit("packages/AuthUI/Sources/AuthUI/Auth_PhoneNumber.swift",
         ("    private let logo:LottiePlayerView = LottiePlayerView(frame: Auth_Insets.logoSize.bounds)",
          "    private let logo = NSImageView(frame: Auth_Insets.logoSize.bounds)", 1),
         ("            if let data = LocalAnimatedSticker.login_airplane.data {\n"
          "                let colors:[LottieColor] = []\n"
          "                self.logo.set(LottieAnimation(compressed: data, key: .init(key: .bundle(\"login_airplane\"), "
          "size: Auth_Insets.logoSize, backingScale: Int(System.backingScale), fitzModifier: nil), playPolicy: .loop, "
          "colors: colors))\n            }",
          "            self.logo.imageScaling = .scaleProportionallyUpOrDown\n"
          "            self.logo.image = NSImage(named: NSImage.applicationIconName)", 1),
         ("            self.logo.set(nil)", "            self.logo.image = nil", 1),
         (".initialize(string: appName, color:",
          ".initialize(string: appCurrentLanguage.baseLanguageCode.hasPrefix(\"ru\") ? \"Телёнок\" : \"Telenok\", color:", 1))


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
    edit("packages/TGUIKit/Sources/System.swift",
         ("    public static let liquidGlassAvailable: Bool = {\n",
          "    public static let telenokPlates: Bool = ProcessInfo.processInfo.environment[\"TELENOK_PLATES\"] != nil\n"
          "    public static let liquidGlassAvailable: Bool = {\n        if telenokPlates {\n            return false\n        }\n", 1))
    edit("packages/TGUIKit/Sources/LiquidGlassView.swift",
         # forceBlur asks for a blur by name (over photos and video): it stays a blur. So does a Mac without glass.
         ("            if newState.blurEnabled {\n",
          "            if newState.blurEnabled && (forceBlur || !(System.telenokPlates || System.liquidGlassAvailable)) {\n", 1),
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


if __name__ == "__main__":
    if sys.argv[2:] == ["--key"]:
        key()
    else:
        theme()
        name()
        russian()
        menu()
        identity()
        icon()
        updates()
        plates()
