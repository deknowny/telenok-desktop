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

ACCENT, OUT, IN, BAR, BLOCK, GREY = "67648c", "3f3d55", "1d1d1d", "1a1a1a", "1c1c1d", "8d8e93"
COLORS = {
    "basicAccent": ACCENT, "accent": ACCENT, "link": "a19ed0", "accentIcon": ACCENT, "badge": ACCENT,
    "background": "000000", "text": "ffffff", "grayText": GREY, "darkGrayText": "98989e",
    "redUI": "eb5545", "greenUI": "30cf30", "grayUI": BAR, "accentSelect": OUT, "selectText": "4a4866",
    "border": "2a2a2c", "grayBackground": BLOCK, "grayForeground": "313135", "grayIcon": GREY,
    "badgeMuted": "666666", "selectMessage": "191919", "monospacedPre": "ffffff", "monospacedCode": "a19ed0",
    "selectTextBubble_incoming": "4a4866", "selectTextBubble_outgoing": "7c79a3",
    "bubbleBackground_incoming": IN, "bubbleBorder_incoming": IN, "bubbleBorder_outgoing": OUT,
    "grayTextBubble_incoming": GREY, "grayTextBubble_outgoing": "a2a1b0",
    "grayIconBubble_incoming": GREY, "grayIconBubble_outgoing": "a2a1b0",
    "accentIconBubble_incoming": GREY, "accentIconBubble_outgoing": "a2a1b0",
    "linkBubble_incoming": "a19ed0", "selectMessageBubble": "232325",
    "fileActivityBackground": ACCENT, "fileActivityBackgroundBubble_incoming": ACCENT,
    "fileActivityForegroundBubble_incoming": "ffffff", "fileActivityForegroundBubble_outgoing": OUT,
    "waveformForeground": ACCENT, "webPreviewActivity": ACCENT, "chatReplyTitle": "a19ed0",
    "bubbleBackgroundHighlight_incoming": "4a4866", "bubbleBackgroundHighlight_outgoing": "5a5779",
    "chatDateActive": "1f1f1f", "chatDateText": "ffffff",
    "revealAction_neutral1_background": ACCENT, "revealAction_accent_background": ACCENT,
    "revealAction_inactive_background": "313135",
    "chatBackground": "000000", "listBackground": "0f0f0f", "listGrayText": GREY,
    "focusAnimationColor": ACCENT,
}


def grey(match):
    """The night palette's blue greys, plain."""
    value = match.group(1)
    red, green, blue = (int(value[i:i + 2], 16) for i in (0, 2, 4))
    return "NSColor(0x" + "%02x" % round(0.299 * red + 0.587 * green + 0.114 * blue) * 3


def palette(text):
    start = text.index("public let nightAccentPalette = ColorPalette(")
    body = text[start:text.index("\n)\n", start) + 3]
    left = dict(COLORS)
    lines = []
    for line in body.split("\n"):
        name = re.match(r"\s*(\w+)\s*:\s*NSColor\(0x[0-9a-fA-F]{6}", line)
        if name and name.group(1) in left:
            line = re.sub(r"NSColor\(0x[0-9a-fA-F]{6}", "NSColor(0x" + left.pop(name.group(1)), line, count=1)
        elif name and "NSColor(0xb1c3d5" in line:
            line = re.sub(r"NSColor\(0x(b1c3d5)", grey, line)
        lines.append(line)
    body = "\n".join(lines)
    if left:
        sys.exit("palette: no such colours in upstream: %s" % sorted(left))
    for old, new in (
        ("nightAccentPalette", "rumHighlightPalette"),
        ("isNative: true", "isNative: false"),
        ("tinted: true", "tinted: false"),
        ('name:"nightAccent"', 'name:"Rum Highlight"'),
        ("[NSColor(0x416EAD), NSColor(0x3864A0)]", "[NSColor(0x%s)]" % OUT),
        ("grayHighlight: NSColor(0x18222d).darker(amount: 0.08)", "grayHighlight: NSColor(0x191919)"),
        ("accentList: [", "accentList: [PaletteAccentColor(NSColor(0x%s)),\n        " % ACCENT),
    ):
        if body.count(old) != 1:
            sys.exit("palette: %r found %d times" % (old, body.count(old)))
        body = body.replace(old, new)
    if "0x18222d" in body.lower() or "0x213040" in body.lower():
        sys.exit("palette: a blue background is left")
    return "\n// Telenok: the owner's theme, made by mac/apply.py.\n" + body


def theme():
    path = "packages/ColorPalette/Sources/ColorPalette/ColorPalette.swift"
    file = SRC / path
    text = file.read_text()
    file.write_text(text + palette(text))
    print("edited", path)
    edit("packages/ThemeSettings/Sources/ThemeSettings/ThemeSettings.swift",
         ("return ThemePaletteSettings(palette: dayClassicPalette, bubbled: false, fontSize: 13, "
          "wallpaper: ThemeWallpaper(), defaultDark: defDark, defaultDay: defDay, defaultIsDark: false,",
          "return ThemePaletteSettings(palette: rumHighlightPalette, bubbled: true, fontSize: 13, "
          "wallpaper: ThemeWallpaper(), defaultDark: defDark, defaultDay: defDay, defaultIsDark: true,", 1))

    # Before the settings are read: the login screen draws its text and buttons with this one.
    edit("packages/TelegramTheme/Sources/TelegramTheme/Appearance.swift",
         ("telegramUpdateTheme(generateTheme(palette: dayClassicPalette, cloudTheme: nil, bubbled: false,",
          "telegramUpdateTheme(generateTheme(palette: rumHighlightPalette, cloudTheme: nil, bubbled: true,", 1))
    # Upstream follows the system by default: moments after the start it would replace this theme with its own light or
    # blue one. The setting stays, off until the user turns it on.
    edit("packages/ThemeSettings/Sources/ThemeSettings/AutoNightThemePreferences.swift",
         ("            self.systemBased = true\n", "            self.systemBased = false\n", 1))


def bubbles():
    # Without tails, as on the phones. The switch «Хвостики у сообщений» comes later.
    edit("packages/TelegramTheme/Sources/TelegramTheme/ChatMessageBubbleImages.swift",
         ("drawTail = true", "drawTail = false", 2))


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
    """Plates instead of Liquid Glass (OD-506), the iPhone's colours; upstream's own switch brings the glass back."""
    edit("packages/InAppSettings/Sources/InAppSettings/BaseApplicationSettings.swift",
         ("forKey: LiteMode.CodingKeys.liquidGlassEnabled)) ?? true", "forKey: LiteMode.CodingKeys.liquidGlassEnabled)) ?? false", 1),
         ("keys: [LiteModeKey], liquidGlassEnabled: Bool = true)", "keys: [LiteModeKey], liquidGlassEnabled: Bool = false)", 1),
         ("keys: LiteMode.allKeys, liquidGlassEnabled: true)", "keys: LiteMode.allKeys, liquidGlassEnabled: false)", 1))
    # Before the settings are read (the login screen) there is no glass either.
    edit("packages/TGUIKit/Sources/System.swift",
         ("public static var liquidGlass: Bool = liquidGlassAvailable {", "public static var liquidGlass: Bool = false {", 1))
    edit("packages/TGUIKit/Sources/LiquidGlassView.swift",
         # forceBlur asks for a blur by name (over photos and video): it stays a blur.
         ("            if newState.blurEnabled {\n", "            if newState.blurEnabled && forceBlur {\n", 1),
         ("                solid.backgroundColor = presentation.colors.background\n",
          "                solid.backgroundColor = LiquidGlassView.plate(presentation.colors)\n", 1),
         ("            solid.layer?.backgroundColor = palette.background.cgColor\n",
          "            solid.layer?.backgroundColor = LiquidGlassView.plate(palette).cgColor\n", 1),
         ("? NSColor.white.withAlphaComponent(0.10)\n                : NSColor.black.withAlphaComponent(0.04)",
          "? NSColor.white.withAlphaComponent(0.07)\n                : NSColor.black.withAlphaComponent(0.06)", 1),
         ("effectView.layer?.borderWidth = 0.5", "effectView.layer?.borderWidth = 1.0 / System.backingScale", 1),
         ("    private var usesGlass: Bool {\n",
          "    // Telenok: the plate, as on the iPhone.\n"
          "    private static func plate(_ colors: ColorPalette) -> NSColor {\n"
          "        return colors.isDark ? NSColor(0x2c2c31) : NSColor(0xebebf0)\n    }\n\n"
          "    private var usesGlass: Bool {\n", 1))


if __name__ == "__main__":
    if sys.argv[2:] == ["--key"]:
        key()
    else:
        theme()
        bubbles()
        name()
        menu()
        identity()
        icon()
        updates()
        plates()
