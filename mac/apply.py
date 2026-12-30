#!/usr/bin/env python3
"""Turns a checkout of Telegram-macOS 13.5.0 (46a3378ec0) into Telenok: name, icon, accent, no Telegram updates.

    apply.py <checkout>        applies everything; fails when upstream's text is not what it expects
    apply.py <checkout> --key  writes TELENOK_API_ID / TELENOK_API_HASH from the environment, prints neither
"""
import hashlib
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
        if name == "dayClassicPalette":  # The green theme a person may choose has the classic green messages too, and keeps them.
            ours, green = "NSColor(telenokAccent(0xdcf8c6, 0xe4e2f2))", "NSColor(0xdcf8c6)"
            taken = "PaletteAccentColor(NSColor(0x5a9e29), [%s, %s])"
            if body.count(taken % (ours, ours)) != 1:
                sys.exit("the green theme is not where it was")
            body = body.replace(taken % (ours, ours), taken % (green, green))
        text = text[:start] + body + text[end:]
    # TELENOK_BLUE=1 starts the app with Telegram's own accent, for the screens laid side by side.
    text += ("\nprivate let telenokBlue: Bool = ProcessInfo.processInfo.environment[\"TELENOK_BLUE\"] != nil\n"
             "private func telenokAccent(_ telegram: UInt32, _ telenok: UInt32) -> UInt32 {\n"
             "    return telenokBlue ? telegram : telenok\n}\n")
    file.write_text(text)
    print("edited", path)


# --- Name. ---

# Where Telegram's text names this app: [Russian, English], ours. None is Telegram's own text with the name put in as it is.
# Telegram as the network and the account keeps its name, in Telegram's words too.
WORDS = json.loads((HERE / "words.json").read_text(encoding="utf-8"))
# Russian for what Telegram has only in English so far. Its own words, when they come from the server, win.
NEW = json.loads((HERE / "words-new.json").read_text(encoding="utf-8"))


def name():
    swift = lambda one: json.dumps(one, ensure_ascii=False)
    ours = lambda at: ",\n".join("    %s: %s" % (swift(one), swift(two[at])) for one, two in sorted(WORDS.items()) if two[at] is not None)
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
          "private let telenokRussian: [String: String] = [\n%s\n]\n"
          "private let telenokEnglish: [String: String] = [\n%s\n]\n"
          "private let telenokNew: [String: String] = [\n%s\n]\n\n"
          "private func telenokNamed(key: String, _ value: String, language: String) -> String {\n"
          "    if language.hasPrefix(\"ru\"), let own = telenokNew[key], value.range(of: \"[а-яё]\", options: [.regularExpression, .caseInsensitive]) == nil {\n"
          "        return own\n    }\n"
          "    guard telenokKeys.contains(key) else {\n        return value\n    }\n"
          "    if language.hasPrefix(\"ru\") {\n"
          "        if let own = telenokRussian[key] {\n            return own\n        }\n"
          # Not translated yet: Telegram's English is on the screen, and so is ours.
          "        if value.range(of: \"[а-яё]\", options: [.regularExpression, .caseInsensitive]) != nil {\n"
          "            return value.replacingOccurrences(of: \"Telegram\", with: \"Телёнок\")\n        }\n    }\n"
          "    return telenokEnglish[key] ?? value.replacingOccurrences(of: \"Telegram\", with: \"Telenok\")\n}\n\n"
          "public func translate(key: String, _ args: [CVarArg]) -> String {"
          % (", ".join(swift(one) for one in sorted(WORDS)), ours(0), ours(1),
             ",\n".join("    %s: %s" % (swift(one), swift(NEW[one])) for one in sorted(NEW))), 1))
    # The same in Telegram's own English file, so that what is read there is what the app says. Their code is made out of this file, the arguments of a
    # string by what is put into it: where ours takes nothing in and theirs does, the file keeps theirs, and the app still says ours.
    put_in = lambda one: re.findall(r"%(?:\d+\$)?[@df]", one)
    file = SRC / "Telegram-Mac/en.lproj/Localizable.strings"
    text, changed = file.read_bytes().decode("utf-16"), 0
    for key, two in WORDS.items():
        found = re.search(r'^("%s" = ")((?:[^"\\]|\\.)*)(";)' % re.escape(key), text, re.M)
        if not found:
            continue
        value = found[2].replace("Telegram", "Telenok") if two[1] is None else json.dumps(two[1], ensure_ascii=False)[1:-1]
        if put_in(value) != put_in(found[2]):
            continue
        text, changed = text[:found.start(2)] + value + text[found.end(2):], changed + 1
    if changed < 222:
        sys.exit("%s: %d of our strings" % (file, changed))
    file.write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
    edit("packages/LoomDeveloperBridge/Sources/LoomDeveloperClient/DeveloperMCP.swift",
         ("Telegram for macOS draws its interface from Loom documents. To change how Telegram itself looks", "Telenok draws its interface from Loom documents. To change how Telenok itself looks", 1))
    # The title of a narrow window, the headers of alerts and of notifications.
    edit("packages/TelegramUtils/Sources/TelegramUtils/System.swift",
         ("public let appName = \"Telegram\"\n",
          "public var appName: String {\n"
          "    return appCurrentLanguage.baseLanguageCode.hasPrefix(\"ru\") ? \"Телёнок\" : \"Telenok\"\n}\n", 1))
    # The version people see is Telenok's, the iPhone's number; the build's number is our own and only grows (mac/build).
    version = (HERE / "version").read_text().strip()
    if not re.fullmatch(r"\d+\.\d+(\.\d+)?", version):
        sys.exit("mac/version: %r" % version)
    edit("Telegram.xcodeproj/project.pbxproj", ("MARKETING_VERSION = 13.5.0;", "MARKETING_VERSION = %s;" % version, 4))
    number = (HERE / "build").read_text().strip()
    if not re.fullmatch(r"3\d{5}", number):
        sys.exit("mac/build: %r" % number)
    edit("Telegram.xcodeproj/project.pbxproj", ("CURRENT_PROJECT_VERSION = 278481;", "CURRENT_PROJECT_VERSION = %s;" % number, 4))
    for one in ("Telegram-Mac/Info.plist", "TelegramShare/Info.plist"):
        edit(one, ("\t<string>283726</string>\n", "\t<string>%s</string>\n" % number, 1),
             ("Copyright © 2024 Telegram. All rights reserved.", "© 2026 Telenok", 1))
    # What Telegram shows among the devices: "1.5.2 (300001)", as from the iPhone, without the name of a build's kind.
    edit(IOS + "MtProtoKit/Sources/MTApiEnvironment.m", ("initWithFormat:@\"%@ (%@) %@\", ", "initWithFormat:@\"%@ (%@)\", ", 1),
         ("objectForKey:@\"CFBundleVersion\"], suffix];", "objectForKey:@\"CFBundleVersion\"]];", 1),
         ("            suffix = [NSString stringWithFormat:@\"%@\", value];\n", "", 1),
         ("        if (value != nil) {\n        }\n", "", 1),
         ("NSString *suffix = @\"\";\n#if TARGET_OS_OSX\n        NSString *value = [[[NSBundle mainBundle] infoDictionary] objectForKey:@\"SOURCE\"];\n#endif\n", "", 1))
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
        "".join('"%s" = "%s";\n' % pair for pair in RUSSIAN_INFO.items()), encoding="utf-8")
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
OLD_ASK = '''            showSettingsAskQuestion(for: context.window, completion: { [weak self] result in
                switch result {
                case .basic:
                    _ = showModalProgress(signal: context.engine.peers.supportPeerId(), for: context.window).start(next: { peerId in
                        if let peerId = peerId {
                            confirmLockdownChatNavigation(context: context, peerId: peerId) {
                                if let controller = AppActions.perform(.settingsMakeChatController, context, .peer(peerId)) {
                                    self?.presentController(controller, main: true)
                                }
                            }
                        }
                    })
                case .thrid:
                    AppActions.perform(.settingsOpenFaq, context)
                }
            })
'''
ASK = '''            // Telenok's own support, without Telegram's words about its volunteers.
            let support = context.engine.peers.resolvePeerByName(name: "suptelenokbot", referrer: nil) |> mapToSignal { result -> Signal<PeerId, NoError> in
                guard case let .result(peer) = result, let peer else {
                    return .complete()
                }
                return .single(peer.id)
            } |> deliverOnMainQueue
            _ = showModalProgress(signal: support, for: context.window).start(next: { [weak self] peerId in
                confirmLockdownChatNavigation(context: context, peerId: peerId) {
                    if let controller = AppActions.perform(.settingsMakeChatController, context, .peer(peerId)) {
                        self?.presentController(controller, main: true)
                    }
                }
            })
'''


def help_and_shop():
    """As on the iPhone: nothing is sold and no wallet is offered, help is ours, the version reads 1.5.2 (300001)."""
    ui = "packages/SettingsUI/Sources/SettingsUI/"
    edit(ui + "SettingsRootData.swift", ("    let showsPremium = !context.premiumIsBlocked\n", "    let showsPremium = false  // Telenok sells nothing.\n", 1),
         ("        showsWallet = AppActions.perform(.settingsHasWallet, context) == true && context.appConfiguration.getBoolValue(\"wallet_available\", orElse: false)\n",
          "        showsWallet = false\n", 1))
    edit(ui + "SettingsRootActions.swift",
         ("        case .faq:\n            AppActions.perform(.settingsOpenFaq, context)\n",
          "        case .faq:\n            NSWorkspace.shared.open(URL(string: \"https://telenok.me/support\")!)\n", 1),
         (OLD_ASK, ASK, 1))
    # The same page from the search and from links to the settings.
    edit(ui + "OpenFaq.swift",
         ("""    _ = showModalProgress(signal: cachedFaqInstantPage(context: context) |> take(1) |> deliverOnMainQueue, for: context.window).start(next: { resolvedUrl in
        if case let .instantView(link, webPage, anchor) = resolvedUrl.settingsSearchInAppLink {
            AppActions.perform(.settingsOpenInstantView, context, (link, webPage, anchor))
        } else {
            SettingsHooks.shared.executeInAppLink(resolvedUrl)
        }
    })
""", "    NSWorkspace.shared.open(URL(string: \"https://telenok.me/support\")!)\n", 1))
    edit(ui + "AboutLoomLibrary.swift",
         ("    return \"\\(version.shortVersion ?? \"1\").\\(version.buildNumber ?? \"0\") \\(version.channel)\"\n",
          "    return \"\\(version.shortVersion ?? \"1\") (\\(version.buildNumber ?? \"0\"))\"\n", 1))


SOURCE = "https://github.com/deknowny/telenok-desktop"
LICENSES = """title "Telenok.Licenses"
meta presentation = "modal"
meta width = 420
meta height = 480
meta fixedHeight = 480
meta closeButton = true
meta headerContentInset = 56
meta single = true
meta analytics = "settings.licenses"

import about

state paragraphs = []

Screen {
    VStack(spacing: 10, alignment: .leading) {
        Text(l10n("Telenok.Licenses.Base")).font(size: 13).color(.text).selectable().fillWidth().id("base")
        Text("© 2016–2026 Telegram Messenger").font(size: 13).color(.text).selectable().fillWidth().id("authors")
        Text(l10n("Telenok.Licenses.Terms")).font(size: 13).color(.text).selectable().fillWidth().id("terms")
        Text { Span(l10n("Telenok.Licenses.Source")).link("source") }.font(size: 13).onLink { about.openSource() }.id("source")
    }.padding(h: 24, top: 8, bottom: 20).fillWidth()
    VStack(spacing: 8, alignment: .leading) {
        for paragraph, i in paragraphs key i {
            Text(paragraph).font(size: 11).color(.listGray).selectable().fillWidth()
        }
    }.padding(h: 24).fillWidth()
}
"""


def gpl():
    """Upstream's own LICENSE, its lines joined into paragraphs: the window is narrower than the file. Not a word differs."""
    text = (SRC / "LICENSE").read_text()
    out = []
    for block in re.split(r"\n\s*\n", text.strip("\n")):
        lines = [one.strip() for one in block.splitlines()]
        # The title, the rights to the licence itself and the samples at its end keep their lines.
        kept = len(out) < 2 or (any("How to Apply These Terms" in one for one in out) and block.startswith("    "))
        out.append(("\n" if kept else " ").join(lines))
    if "".join(" ".join(out).split()) != "".join(text.split()) or "Version 2, June 1991" not in out[0] or not 50 < len(out) < 80:
        sys.exit("LICENSE is not the text expected")
    return out


def about():
    """The window about the app says whose app it is; Telegram's rights, the licence and the source are one press away."""
    ui = "packages/SettingsUI/Sources/SettingsUI/"
    edit(ui + "Loom/settings.about.loom",
         ("meta height = 190\n", "meta height = 200\n", 1), ("frame(width: 300, height: 190)", "frame(width: 300, height: 200)", 1),
         ("\"\\(version).\\(build) \\(info.channel)\"", "\"\\(version) (\\(build))\"", 1),
         ("        Span(l10n(\"About.Description\"))", "        Span(l10n(\"Telenok.Unofficial\"))", 1),
         ("    Text(\"Copyright © 2016 - \\(info.year) TELEGRAM MESSENGER\")", "    Text(\"© 2026 \\(info.name)\")", 1),
         (".frame(maxWidth: 260).id(\"copyright\")\n",
          ".frame(maxWidth: 260).id(\"copyright\")\n"
          "    Text { Span(l10n(\"Telenok.Licenses\")).link(\"licenses\") }.font(\"aboutText\").font(size: 13, weight: .regular)"
          ".textAlign(.center).frame(maxWidth: 260).padding(top: 4).onLink { ui.open(\"settings.licenses\") }.id(\"licenses\")\n", 1))
    (SRC / ui / "Loom/settings.licenses.loom").write_text(LICENSES)
    (SRC / ui / "TelenokLicenses.swift").write_text(
        "/// The GNU General Public License, version 2, from the LICENSE of Telegram for macOS. Written by apply.py.\n"
        "enum TelenokLicenses {\n    static let source = \"%s\"\n    static let paragraphs: [String] = [\n%s\n    ]\n}\n"
        % (SOURCE, ",\n".join("        " + json.dumps(one) for one in gpl())))
    edit(ui + "SettingsLoomScreen.swift",
         ("        LoomScreenRegistry.registerScreen(\"settings.about\", bundle: .module) { environment, _ in\n",
          "        LoomScreenRegistry.registerScreen(\"settings.licenses\", bundle: .module) { _, _ in\n"
          "            LoomScreenConfiguration(\n"
          "                state: [\"paragraphs\": .list(TelenokLicenses.paragraphs.map(Value.string))],\n"
          "                libraries: AboutLoomLibrary.make()\n            )\n        }\n"
          "        LoomScreenRegistry.registerScreen(\"settings.about\", bundle: .module) { environment, _ in\n", 1))
    edit(ui + "AboutLoomLibrary.swift",
         ("import Foundation\n", "import AppKit\nimport Foundation\n", 1),
         ("            copyToClipboard(APP_VERSION_STRING)\n        }\n",
          "            copyToClipboard(APP_VERSION_STRING)\n        }\n"
          "        libraries.implementAction(\"about.openSource\") { _, _ in\n"
          "            if let url = URL(string: TelenokLicenses.source) {\n                NSWorkspace.shared.open(url)\n            }\n        }\n", 1))
    copy = "(version, build and channel, as the About modal and Settings show it) to the clipboard. Show the copied notice with ui.toast yourself.\"}\n"
    edit("packages/LoomTelegram/Sources/LoomTelegram/Resources/TelegramLibraries.json",
         (copy, copy[:-1] + ",\n"
          "      {\"name\": \"openSource\",\"kind\": \"action\",\"access\": \"app\",\"summary\": \"Opens the page with the app's source code in the browser.\"}\n", 1))


def accounts():
    """As many accounts as on the iPhone; Telegram's own limit is three, a fourth is for sale."""
    edit("packages/InAppSettings/Sources/InAppSettings/AccountsLimit.swift", ("normalAccountsLimit: Int = 3\n", "normalAccountsLimit: Int = 100\n", 1))
    edit("packages/TelegramUtils/Sources/TelegramUtils/AccountUtils.swift", ("maximumNumberOfAccounts = 3\n", "maximumNumberOfAccounts = 100\n", 1))


def gifts():
    """Nowhere a button to send a gift: that is a sale. What one has got is still seen. The windows stay shut too, should a link ask."""
    edit("packages/PeerInfoUI/Sources/PeerInfoUI/PeerInfoProfileHeader.swift",
         ("                if cachedData.disallowedGifts != .All {\n", "                if !item.context.premiumIsBlocked, cachedData.disallowedGifts != .All {\n", 1),
         ("            if cachedData.flags.contains(.starGiftsAvailable) {\n", "            if !item.context.premiumIsBlocked, cachedData.flags.contains(.starGiftsAvailable) {\n", 1))
    edit("packages/ChatUI/Sources/ChatUI/ChatPresentationInterfaceState.swift",
         ("    public var hasGift: Bool {\n        if let peer, peer.isUser, effectiveInput.inputText.isEmpty {\n"
          "            if let cachedData = cachedData as? CachedUserData, cachedData.flags.contains(.displayGiftButton) {\n                return true\n            }\n"
          "            return peer.id == accountPeer?.id\n        }\n        return false\n    }\n",
          "    public var hasGift: Bool {\n        return false\n    }\n", 1))
    edit("packages/ChatUI/Sources/ChatUI/ChatMessageMenuItems.swift",
         ("        if let action = data.message.media.first as? TelegramMediaAction, case .starGift = action.action {\n            firstBlock",
          "        if !context.premiumIsBlocked, let action = data.message.media.first as? TelegramMediaAction, case .starGift = action.action {\n            firstBlock", 1))
    edit("packages/PeerInfoUI/Sources/PeerInfoUI/PeerInfoLoomRowsRecords.swift",
         ("            if row.gift != nil {\n                button = \"gift\"\n            } else if row.showsCopyButton {\n", "            if row.showsCopyButton {\n", 1))
    edit("packages/ChatUI/Sources/ChatUI/ChatInputAttachView.swift",
         ("                if context.premiumLimits.show_premium_gift_in_attach_menu, ", "                if !context.premiumIsBlocked, context.premiumLimits.show_premium_gift_in_attach_menu, ", 1))
    edit("packages/ChatUI/Sources/ChatUI/ChatPresentationInterfaceState.swift",
         ("                if let cachedData = cachedData as? CachedChannelData, cachedData.flags.contains(.starGiftsAvailable) {\n                    gift = .init(",
          "                if false, let cachedData = cachedData as? CachedChannelData, cachedData.flags.contains(.starGiftsAvailable) {\n                    gift = .init(", 1))
    # "It is a birthday" over the chats is a way to send a gift and nothing else.
    edit("packages/ChatListUI/Sources/ChatListUI/ChatListController.swift",
         ("                if !dismissed.contains(ServerProvidedSuggestion.todayBirthdays.id) {\n",
          "                if !context.premiumIsBlocked, !dismissed.contains(ServerProvidedSuggestion.todayBirthdays.id) {\n", 1))
    guard = "    guard let environment = (context as? LoomUIContextProviding)?.loomUI else { return nil }\n"
    for one in ("GiftingController", "PremiumGiftingController", "PreviewStarGiftController"):
        edit("packages/StarsUI/Sources/StarsUI/%s.swift" % one,
             (guard, guard.replace("guard let", "guard !context.premiumIsBlocked, let"), 1))



def wallet():
    """No wallet anywhere: "send money" in a chat and a profile was left to a word of Telegram's server. The settings' own row: help_and_shop()."""
    word = "getBoolValue(\"wallet_available\", orElse: false)"
    for one in ("ChatUI/Sources/ChatUI/ChatInputAttachView", "ChatUI/Sources/ChatUI/ChatController+MessageBlocksActions", "ChatUI/Sources/ChatUI/ChatMessageMenuItems",
                "ChatUI/Sources/ChatUI/ChatServiceContent+Wallet", "StarsUI/Sources/StarsUI/Star_ListScreenLoomLibrary",
                "PasscodeUI/Sources/PasscodeUI/PasscodeSettingsLoomLibrary", "PeerInfoUI/Sources/PeerInfoUI/PeerInfoProfileHeader"):
        edit("packages/%s.swift" % one, (word, word.replace("wallet_available", "telenok_has_no_wallet"), 1))



def dock_icons():
    """The appearance settings offer no pictures for the Dock: they are all Telegram's own planes."""
    edit("packages/SettingsUI/Sources/SettingsUI/AppAppearanceLoomLibrary.swift",
         ("            #if BETA || STABLE || DEBUG\n            let icons = snapshot.dockIcons.icons\n",
          "            #if false\n            let icons = snapshot.dockIcons.icons\n", 1))



# Telegram's own News: hidden from everybody, as on the iPhone and Android. True gives it back to those Telegram gives it to.
SHOWS_NEWS = False


def news():
    """The tab, the bar under a channel and the loading ask this one place; no link leads there. Without it the app is as Telegram's without Premium."""
    edit("packages/NewsUI/Sources/NewsUI/NewsFeedConfiguration.swift",
         ("    guard apiIsAvailable else {\n", "    guard telenokShowsNews, apiIsAvailable else {\n", 1),
         ("public enum NewsFeedAvailability: Equatable {\n", "private let telenokShowsNews = %s\n\npublic enum NewsFeedAvailability: Equatable {\n" % ("true" if SHOWS_NEWS else "false"), 1))


# TELENOK_OWN_FEED=1: the News tab shows one feed, put together here from the channels the person follows. The screen is Telegram's.
OWN_FEED = os.environ.get("TELENOK_OWN_FEED") == "1"


def own_feed():
    """Telegram's own feed is parked the way upstream parks it: no request for it, no report of what was read. The screen
    keeps its Added half, whose posts come from the followed channels' histories."""
    core = IOS + "TelegramCore/"
    edit(core + "Package.swift", ("                .define(\"TELEGRAM_NEWS_FEED_API\"),\n", "", 2))
    # The parked halves speak the older schema; this one has the feed's fields, and they stay empty.
    engine = core + "Sources/TelegramEngine/"
    edit(engine + "Messages/TelegramEngineMessages.swift",
         ("                seenRangeRatioPermille: Int32((metric.seenRangeRatio * 1000.0).rounded())\n            ))\n",
          "                seenRangeRatioPermille: Int32((metric.seenRangeRatio * 1000.0).rounded()),\n                flags: 0,\n                recommendationId: nil,\n"
          "                recommendationRank: nil,\n                recommendationRole: nil,\n                surface: nil,\n                eventTime: nil\n            ))\n", 1))
    edit(engine + "Peers/JoinChannel.swift", ("channels.joinChannel(channel: inputChannel)", "channels.joinChannel(flags: 0, channel: inputChannel)", 1))
    feed = core + "Sources/TelegramEngine/Feed/"
    for one in ("LocalChannelsFeedContext", "FeedStandaloneFilter", "FeedOlderLoad", "FeedFirstWindowRule", "FeedStoryGrouping"):
        shutil.copy2(HERE / ("feed/%s.swift" % one), SRC / feed)
    edit(feed + "AddedFeedContext.swift",
         ("QueueLocalObject<AddedFeedContextImpl>", "QueueLocalObject<LocalChannelsFeedContextImpl>", 1),
         ("            return AddedFeedContextImpl(queue: queue, services: AddedFeedServices(account: account), filterId: filterId, requestsHeld: requestsHeld)\n",
          "            return LocalChannelsFeedContextImpl(queue: queue, account: account)\n", 1))
    ui = "packages/NewsUI/Sources/NewsUI/"
    shutil.copy2(HERE / "feed/TelenokFeedRows.swift", SRC / ui)
    edit(ui + "NewsFeedConfiguration.swift",
         ("    guard telenokShowsNews, apiIsAvailable else {\n", "    guard !telenokOwnFeed else {\n        return .available\n    }\n    guard telenokShowsNews, apiIsAvailable else {\n", 1),
         ("private let telenokShowsNews = ", "private let telenokOwnFeed = true\nprivate let telenokShowsNews = ", 1))
    # The days in the list of the feed and the edge over it have the colour of the column they lie on; how much is read is told without a line.
    edit(ui + "Loom/news.home.loom",
         (".frame(height: 30).fillWidth().background(.background)\n", ".frame(height: 30).fillWidth().background(\"telenokFeedHead\")\n", 1),
         ("color(.background, opacity: 0.85", "color(\"telenokFeedHead\", opacity: 0.85", 2),
         ('Rect().fill("secondary@0.12").cornerRadius(1.5)', 'Rect().fill("clear").cornerRadius(1.5)', 1))
    edit(ui + "NewsFeedModel.swift", ("            tab: .recommended,\n            modeStage: nil,\n", "            tab: .added,\n            modeStage: nil,\n", 1))
    edit(ui + "NewsController.swift", ("[.int(self.model.currentPage == 1 ? 0 : 1)]", "[.int(1)]", 1))
    edit(ui + "NewsHomeLoomLibrary.swift", ("    static let headerHeight: CGFloat = 136\n", "    static let headerHeight: CGFloat = 50\n", 1))
    # One page: no switch above it and nothing to swipe to.
    path = SRC / (ui + "Loom/news.home.loom")
    text = path.read_text()
    start = text.index("        Pager(selection: page) {\n")
    other = text.index("            NewsFeedPage(tab: 0, ", start)
    mine = text.index("            NewsFeedPage(tab: 1, ", other)
    end = text.index("        }.frame(width: width, height: height).id(\"pager\").disabled(searching || searchShown)\n", mine)
    after = text.index("            .onPage { pos = position }\n", end) + len("            .onPage { pos = position }\n")
    text = (text[:start] + "        ZStack(alignment: .topLeading) {\n" + text[mine:end]
            + "        }.frame(width: width, height: height).id(\"pager\").disabled(searching || searchShown)\n" + text[after:])
    path.write_text(text)
    edit(ui + "Loom/news.home.loom",
         ("            if deferred == 0 {\n            HStack(spacing: 0) {\n                SearchField(", "            if deferred == 0 && wideList() {\n            HStack(spacing: 0) {\n                SearchField(", 1),
         ("            if deferred < 2 {\n            Segments(", "            if deferred < 0 {\n            Segments(", 1),
          ("state headerHeight = 136\n", "state headerHeight = 50\n", 1),
         ("    [\"title\": l10n(\"News.Settings.Title\"), \"id\": \"settings\", \"icon\": \"menu_gear\"]\n", "", 1),
         ("\"id\": \"read\", \"icon\": \"menu_read\"],\n", "\"id\": \"read\", \"icon\": \"menu_read\"]\n", 1),
         ("l10nPlural(\"News.Channels.Posts\", 1)", "l10n(\"Telenok.FeedOnePost\")", 1))
    # The wide window reads in a pane of its own: it starts on the channels' page and has no way to the other one. The search of
    # posts asks Telegram's own feed, so there is none; the field over the list of channels looks through that list.
    path = SRC / (ui + "Loom/news.reader.loom")
    text = path.read_text()
    start = text.rindex("        HStack(", 0, text.index("            Segments(titles: ["))
    end = text.index("        ZStack(alignment: .top) {\n", start)
    text = text[:start] + text[end:]
    path.write_text(text)
    edit(ui + "Loom/news.reader.loom",
         ("state feed = 0\n", "state feed = 1\n", 1), ("state feedPage = 0\n", "state feedPage = 1\n", 1), ("state shownPage = 0\n", "state shownPage = 1\n", 1),
         ("                .onSwipeDrag(leading: true, trailing: true) { emit(\"tabSwipe\", phase, progress, velocity, translation) }\n", "", 1))
    edit(ui + "NewsReaderLoomLibrary.swift",
         ("    private final class Front {\n        var page = 0\n", "    private final class Front {\n        var page = 1\n", 1),
         ("    private var publishedPage = 0\n", "    private var publishedPage = 1\n", 1))
    edit("Telegram-Mac/app/MainViewController.swift",
         ("        tabController.didChangedIndex = { [weak self] index in\n            self?.updateTabNavigation(index)\n",
          "        tabController.didChangedIndex = { [weak self] index in\n            self?.updateTabNavigation(index)\n"
          "            if let self {\n                self.telenokFeedInFront.set(self.tabController.current === self.news)\n            }\n"
          "            if let self, self.telenokOpenedLastTab {\n                TelenokFeedTab.set(self.context.peerId, open: self.tabController.current === self.news)\n            }\n", 1),
         ("    func showChatList() {\n",
          "    /// The start is over: from here on the tab in front is kept for the next one.\n    var telenokOpenedLastTab = false\n\n    let telenokFeedInFront = ValuePromise<Bool>(false, ignoreRepeated: true)\n\n"
          "    var telenokFeedIndex: Int? {\n        return TelenokFeedTab.isOpen(context.peerId) ? tabController.index(of: news) : nil\n    }\n\n"
          "    func telenokStarted() {\n        telenokOpenedLastTab = true\n        TelenokFeedTab.set(context.peerId, open: tabController.current === news)\n    }\n\n    /// The start is to show a chat that was asked for.\n    func telenokChatsAsked() {\n        TelenokFeedTab.set(context.peerId, open: false)\n    }\n\n    func showChatList() {\n", 1))
    # The feed belongs to no folder, so none of them is marked at its side while it is in front.
    edit("Telegram-Mac/packages-integration/bridges/SidebarUIIntegration.swift",
         ("filterData: Signal<FilterData, NoError>, updateFilter: @escaping (_ f: (FilterData) -> FilterData) -> Void) {\n        self.init(",
          "filterData: Signal<FilterData, NoError>, updateFilter: @escaping (_ f: (FilterData) -> FilterData) -> Void, telenokNoneChosen: Signal<Bool, NoError>) {\n"
          "        let telenokFolders = filterData |> distinctUntilChanged(isEqual: { lhs, rhs in lhs.tabs == rhs.tabs && lhs.filter.id == rhs.filter.id })\n"
          "        let telenokState = combineLatest(telenokFolders, telenokNoneChosen) |> map { data, none -> SidebarState in\n"
          "            return SidebarState(tabs: data.tabs, selectedFilterId: none ? Int32.min : data.filter.id)\n        }\n        self.init(", 1),
         ("filterData: filterData |> distinctUntilChanged(isEqual: { lhs, rhs in lhs.tabs == rhs.tabs && lhs.filter.id == rhs.filter.id }) |> map { SidebarState(tabs: $0.tabs, selectedFilterId: $0.filter.id) }, badges:",
          "filterData: telenokState, badges:", 1))
    # Closed on the feed, the app opens on the feed. A chat that a notice or a link asks for stays; after signing in there is no mark yet, so it is the chats.
    edit("Telegram-Mac/app/ApplicationContext.swift",
         ("updateFilter: leftController.chatList.updateFilter)", "updateFilter: leftController.chatList.updateFilter, telenokNoneChosen: leftController.telenokFeedInFront.get())", 1),
         ("        if let navigation = launchSettings.navigation {\n            switch navigation {\n",
          "        let telenokAsked: Bool\n        switch launchSettings.navigation {\n        case .none, .some(.settings):\n            telenokAsked = false\n"
          "        case let .some(.chat(_, necessary)), let .some(.profile(_, necessary)), let .some(.thread(_, _, _, necessary)):\n            telenokAsked = necessary\n"
          "        case .some(.story):\n            telenokAsked = true\n        }\n"
          "        if telenokAsked {\n            leftController.telenokChatsAsked()\n        }\n"
          "        if leftController.telenokFeedIndex == nil, let navigation = launchSettings.navigation {\n            switch navigation {\n", 1),
         # The last thing a start does is to choose the chats, when nothing was asked for: the feed is chosen there, with the window already up.
         ("            self.launchAction = nil\n        } else {\n            leftController.tabController.select(index: leftController.chatIndex)\n        }\n",
          "            self.launchAction = nil\n        } else {\n            leftController.tabController.select(index: leftController.telenokFeedIndex ?? leftController.chatIndex)\n        }\n"
          "        leftController.telenokStarted()\n", 1))
    # A channel is followed in Telegram itself; there is no second list of followed ones on its servers here.
    edit("Telegram-Mac/packages-integration/hooks/ChatInterfaceHooksInstall.swift",
         ("        return newsFeedEnabled(context: context)\n", "        return Signal<Bool, NoError>.single(false)\n", 1))
    # What stands in the feed is told by TelenokFeedRows.swift. Its lines that open more are rows of the empty list without words.
    edit(ui + "NewsFeedState.swift",
         ("    case retryAdded\n\n", "    case retryAdded\n    case openRun(post: String, count: Int)\n    case openStory(posts: [String])\n\n", 1),
         ("        case .refreshForYou:\n            return L.news.controllerRefresh\n",
          "        case .refreshForYou:\n            return L.news.controllerRefresh\n        case .openRun, .openStory:\n            return telenokTitle ?? \"\"\n", 1),
         ("    var hideFromForYou: (NewsPost) -> Void = { _ in }\n", "    var hideFromForYou: (NewsPost) -> Void = { _ in }\n    var telenokHide: (NewsPost) -> Void = { _ in }\n", 1),
         ("    var expandedText = Set<String>()\n", "    var expandedText = Set<String>()\n    var openedRuns = Set<String>()\n    var openedStories = Set<String>()\n"
          "    var hiddenPosts = TelenokFeedHiddenPosts.current\n    var postsOnScreen = Set<String>()\n", 1))
    edit(ui + "NewsFeedEntries.swift",
         ("        case .empty:\n            return \"empty\"\n", "        case let .empty(_, _, action):\n            return action?.telenokStableId ?? \"empty\"\n", 1),
         ("    let status: NewsListStatus\n\n    switch tab {\n", "    let status: NewsListStatus\n    var folded: [String: [NewsEmptyAction]] = [:]\n\n    switch tab {\n", 1),
         ("        items = feed.posts.map { .post($0) }\n",
          "        let layout = telenokFeedLayout(state, posts: feed.posts)\n        items = layout.posts.map { .post($0) }\n        folded = layout.folded\n", 1),
         ("L.news.controllerChannelsEmpty", "translate(key: \"Telenok.FeedEmpty\", [])", 1),
         ("                status = .empty(translate(key: \"Telenok.FeedEmpty\", []), nil)\n            }\n        } else {\n            status = .none\n",
          "                status = .empty(translate(key: \"Telenok.FeedEmpty\", []), nil)\n            }\n        } else {\n            status = feed.state.isLoadingOlder ? .loading : .none\n", 1),
         ("            entries.append(.post(index: index, post: post, isActive: isActive, hidesSeparator: isActive || nextIsActive, feedback: rowFeedback))\n            index += 1\n",
          "            entries.append(.post(index: index, post: post, isActive: isActive, hidesSeparator: isActive || nextIsActive, feedback: rowFeedback))\n            index += 1\n"
          "            for action in folded[post.identity] ?? [] {\n                entries.append(.empty(index: index, text: \"\", action: action))\n                index += 1\n            }\n", 1))
    edit(ui + "NewsInterestsRowItem.swift",
         ("        var height = NewsEmptyRowItem.verticalInset + textHeight + NewsEmptyRowItem.verticalInset\n",
          "        guard !text.isEmpty else {\n            return actionHeight + 24\n        }\n"
          "        var height = NewsEmptyRowItem.verticalInset + textHeight + NewsEmptyRowItem.verticalInset\n", 1))
    edit(ui + "Loom/news.list.loom",
         ("                            Text(row.text).font(.body).color(.secondary).textAlign(.center).id(\"news_row_text_\\(row.key)\")\n",
          "                            if row.text != \"\" {\n                                Text(row.text).font(.body).color(.secondary).textAlign(.center).id(\"news_row_text_\\(row.key)\")\n                            }\n", 1),
         (".onTap { newsList.rowAction(row.key) }.margin(top: 12)\n", ".onTap { newsList.rowAction(row.key) }.margin(top: row.text == \"\" ? 0 : 12)\n", 1),
         (".padding(horizontal: 32, top: 32, bottom: row.action != nil ? 24 : 32)", ".padding(horizontal: 32, top: row.text == \"\" ? 4 : 32, bottom: row.text == \"\" ? 4 : (row.action != nil ? 24 : 32))", 1))
    edit(ui + "NewsFeedModel+Feedback.swift",
         ("        case .retryAdded:\n            addedFeed?.reload()\n",
          "        case .retryAdded:\n            addedFeed?.reload()\n        case .openRun, .openStory:\n            telenokOpen(action)\n", 1))
    edit(ui + "NewsFeedModel.swift",
         ("        let endsReload = replaced || feed.state.hasError\n        updateState { current in\n            var current = current\n",
          "        let endsReload = replaced || feed.state.hasError\n        let onScreen = replaced ? [] : telenokPostsOnScreen()\n        updateState { current in\n            var current = current\n"
          "            current.postsOnScreen = onScreen\n            if !current.openedRuns.isEmpty {\n                current.openedRuns = telenokOpenedRuns(current)\n            }\n", 1))
    edit(ui + "NewsFeedModel+Arguments.swift",
         ("        arguments.hideFromForYou = { [weak self] post in self?.hideFromForYou(post) }\n",
          "        arguments.hideFromForYou = { [weak self] post in self?.hideFromForYou(post) }\n        arguments.telenokHide = { [weak self] post in self?.telenokHide(post) }\n", 1))
    # The person's own word on a channel and on a post, as on the phone. The chosen line has a mark, and choosing it again gives
    # the channel back to the filter. A report and the way out of a channel are Telegram's own screens.
    edit(ui + "NewsPostRowItem.swift",
         ("        if !post.isJoined {\n            items.append(separator)\n",
          "        if post.presentationScope == 1 {\n            let mode = TelenokFeedChannelModes.mode(post.peer.id)\n            items.append(separator)\n"
          "            items.append(item(translate(key: \"Telenok.FeedShow\", []), \"feedShow\", icon: mode == .all ? \"menu_check\" : \"menu_eye\"))\n"
          "            items.append(item(translate(key: \"Telenok.FeedHide\", []), \"feedHide\", icon: mode == .hidden ? \"menu_check\" : \"menu_eye_slash\"))\n"
          "            items.append(item(translate(key: \"Telenok.FeedLess\", []), \"feedLess\", icon: \"menu_hide\"))\n"
          "            items.append(item(translate(key: \"Modal.Report\", []), \"feedReport\", icon: \"menu_report\"))\n"
          "            if let channel = post.peer as? TelegramChannel, !channel.flags.contains(.isCreator), channel.adminRights == nil {\n                items.append(separator)\n"
          "                items.append(item(translate(key: \"PeerInfo.LeaveChannel\", []), \"feedLeave\", icon: \"menu_leave\", destructive: true))\n            }\n        }\n"
          "        if !post.isJoined {\n            items.append(separator)\n", 1),
         ("        case \"hideFromForYou\":\n",
          "        case \"feedShow\", \"feedHide\":\n            let mode: TelenokFeedChannelMode = action == \"feedShow\" ? .all : .hidden\n"
          "            TelenokFeedChannelModes.set(post.peer.id, mode: TelenokFeedChannelModes.mode(post.peer.id) == mode ? .auto : mode)\n"
          "        case \"feedLess\":\n            arguments.telenokHide(post)\n"
          "        case \"feedReport\":\n            AppActions.perform(.telenokFeedReport, context, (post.albumMessages.isEmpty ? [post.messageId] : post.albumMessages.map { $0.id }, translate(key: \"Modal.Report\", []), { arguments.telenokHide(post) }))\n"
          "        case \"feedLeave\":\n            AppActions.perform(.telenokFeedLeave, context, post.peer.id)\n        case \"hideFromForYou\":\n", 1))
    # A post that was reported leaves the feed, as on the phone. Only a report that went through: closing the screen keeps the post.
    # Handed over whole there, by its name: with one more parameter it is another function.
    edit("Telegram-Mac/packages-integration/hooks/PeerInfoUIHooksInstall.swift",
         ("    hooks.reportComplicated = reportComplicated(context:subject:title:)\n",
          "    hooks.reportComplicated = { context, subject, title in\n        reportComplicated(context: context, subject: subject, title: title)\n    }\n", 1))
    edit("packages/ReportUI/Sources/ReportUI/Report.swift",
         ("public func reportComplicated(context: (any AccountContextProtocol), subject: ReportContentSubject, title: String) {\n",
          "public func reportComplicated(context: (any AccountContextProtocol), subject: ReportContentSubject, title: String, telenokReported: (() -> Void)? = nil) {\n", 1),
         ("            showModalText(for: context.window, text: L.chatMessage.sponsoredReportSuccess)\n        case let .options",
          "            showModalText(for: context.window, text: L.chatMessage.sponsoredReportSuccess)\n            telenokReported?()\n        case let .options", 1),
         ("                        showModalText(for: context.window, text: L.chatMessage.sponsoredReportSuccess)\n                        return nil\n",
          "                        showModalText(for: context.window, text: L.chatMessage.sponsoredReportSuccess)\n                        telenokReported?()\n                        return nil\n", 1))
    edit("Telegram-Mac/packages-integration/hooks/AppActionsInstall.swift",
         ("private func installNewsAppActions() {\n",
          "private func installNewsAppActions() {\n    AppActions.register(.telenokFeedReport) { context, input in\n        reportComplicated(context: context, subject: .messages(input.0), title: input.1, telenokReported: input.2)\n    }\n"
          "    AppActions.register(.telenokFeedLeave) { context, peerId in\n        guard let context = context as? AccountContext else { return }\n"
          "        _ = removeChatInteractively(context: context, peerId: peerId).startStandalone()\n    }\n", 1))


def assistant():
    """No Dictator: it is Telegram's own app, which this one would download and put into Applications. An app of the App Store may not."""
    hooks = "Telegram-Mac/packages-integration/hooks/"
    edit(hooks + "LocalAgentHooksInstall.swift",
         ("    AppActions.register(.settingsDictatorStatus) { _, _ in\n        guard DictatorInstaller.runsOnThisMac else {\n",
          "    let telenokHasDictator = false\n    AppActions.register(.settingsDictatorStatus) { _, _ in\n        guard telenokHasDictator, DictatorInstaller.runsOnThisMac else {\n", 1),
         ("    AppActions.register(.settingsDictatorOpen) { context, _ in\n",
          "    AppActions.register(.settingsDictatorOpen) { context, _ in\n        guard telenokHasDictator else {\n            return\n        }\n", 1))
    edit(hooks + "LoomPluginsInstall.swift",
         ("supported: DictatorInstaller.runsOnThisMac,", "supported: false,", 1),
         ("        LoomDeveloperHooks.dictatorAction = { context, window, action in\n            switch action {\n            case \"install\":\n                DictatorInstaller.shared.install(account: context.account, openRelease: { link in\n                    DictatorReleaseLink.open?(context, link)\n                })\n",
          "        LoomDeveloperHooks.dictatorAction = { context, window, action in\n            switch action {\n", 1))
    edit("packages/AIAssistantUI/Sources/AIAssistantUI/AIFloatingAssistant.swift",
         ("static var isAvailable = DictatorInstaller.shared.value.app != nil\n", "static var isAvailable = false\n", 1),
         ("        |> map { $0.app != nil }\n", "        |> map { _ in false }\n", 1))


def folders():
    """The folders stand at the side until a person chooses: Telegram moves them there itself, but only when a fourth one is added,
    and remembers it on that Mac alone, so after a new sign-in they were at the top again. "i" is its own mark of a choice."""
    edit("packages/InAppSettings/Sources/InAppSettings/ChatListFilterPreferences.swift",
         ("return ChatListFoldersSettings(sidebar: false, interacted: false)", "return ChatListFoldersSettings(sidebar: true, interacted: false)", 1),
         ("        self.sidebar = try container.decode(Int32.self, forKey: \"t\") == 1\n"
          "        self.interacted = try container.decodeIfPresent(Int32.self, forKey: \"i\") == 1\n",
          "        let interacted = try container.decodeIfPresent(Int32.self, forKey: \"i\") == 1\n"
          "        self.sidebar = try container.decode(Int32.self, forKey: \"t\") == 1 || !interacted\n"
          "        self.interacted = interacted\n", 1))


def stars():
    """No prices and no sale: who has too few stars is sent to Telegram, where they are bought; gifts one has are still seen."""
    edit("Telegram-Mac/account/AccountContext.swift",
         ("        return self.premiumLimits.premium_purchase_blocked\n", "        return true  // Telenok sells nothing: Telegram's own switch for that.\n", 1))
    edit("packages/StarsUI/Sources/StarsUI/Star_ListScreenLoomLibrary.swift",
         ("            guard let id = args.first?.asString else { return }\n            session.buy(optionId: id, call: call)\n",
          "            telenokOpenTelegramForStars(needed: args.first?.asString.flatMap { Int64($0) } ?? 0)\n", 1),
         ("            session.buyMore(call: call)\n", "            telenokOpenTelegramForStars(needed: 0)\n", 1),
         ("public enum Star_ListScreenLoomLibrary {\n",
          "/// Telegram itself, not this app: both answer to tg://.\n"
          "private func telenokOpenTelegramForStars(needed: Int64) {\n"
          "    let telegram = [\"ru.keepcoder.Telegram\", \"com.tdesktop.Telegram\", \"org.telegram.desktop\"].lazy\n"
          "        .compactMap { NSWorkspace.shared.urlForApplication(withBundleIdentifier: $0) }.first\n"
          "    guard let telegram, let topUp = URL(string: needed > 0 ? \"tg://stars_topup?balance=\\(needed)\" : \"tg://stars\") else {\n"
          "        NSWorkspace.shared.open(URL(string: \"https://telegram.org/apps\")!)\n        return\n    }\n"
          "    if #available(macOS 10.15, *) {\n"
          "        NSWorkspace.shared.open([topUp], withApplicationAt: telegram, configuration: NSWorkspace.OpenConfiguration())\n    } else {\n"
          "        _ = try? NSWorkspace.shared.open([topUp], withApplicationAt: telegram, options: [], configuration: [:])\n    }\n}\n\n"
          "public enum Star_ListScreenLoomLibrary {\n", 1))
    edit("packages/StarsUI/Sources/StarsUI/Loom/stars.list.loom",
         ((HERE / "stars-options.txt").read_text(),
          "                    TextButton(title: l10n(\"Telenok.OpenTelegram\"), size: 13, weight: \"medium\", color: \"accentText\", background: \"accent\", radius: 20, height: 40, scale: 1.03)\n"
          "                        .onTap { starsList.buy(str(data.requested ?? 0)) }.id(\"open-telegram\").padding(h: pageInset)\n", 1),
         ("    let showTopUp = isStars || data.tonTopUpAvailable\n", "    let showTopUp = isStars\n", 1),
         ("    let topUpTitle = l10n(data.currency == \"ton\" || data.canWithdraw ? \"Star.List.TopUp\" : \"Star.List.BuyMoreStars\")\n",
          "    let topUpTitle = l10n(\"Telenok.OpenTelegram\")\n", 1),
         ("            if isStars {\n                Button {\n", "            if false && isStars {\n                Button {\n", 1))
    edit("Telegram-Mac/utils/InAppLinks.swift", (".external(link: \"https://telegram.org/privacy\", true)", ".external(link: \"https://telenok.me/privacy\", true)", 1))
    edit("packages/AuthUI/Sources/AuthUI/Loom/auth.root.loom", ("auth.openExternal(\"https://telegram.org\")", "auth.openExternal(\"https://telenok.me/support\")", 1))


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
    # The window's own title is seen when the data cannot be opened at the start.
    for one in ("Base", "de", "en", "es", "it", "nl", "pt-BR"):
        edit("Telegram-Mac/%s.lproj/MainMenu.xib" % one, ('<window title="Telegram" ', '<window title="Telenok" ', 1))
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


def calls():
    """A call that somebody is added to starts its group with the microphone as it was at that moment: a mute pressed
    before the group has joined was dropped, and the group then switched the microphone on."""
    edit("packages/TelegramCallsCore/Sources/TelegramCallsCore/PresentationGroupCall.swift",
         ("    public func setIsMuted(action: PresentationGroupCallMuteAction) {\n        self.muteActionVersion += 1\n",
          "    public func setIsMuted(action: PresentationGroupCallMuteAction) {\n"
          "        if !self.didApplyInitialOutput {\n"
          "            self.initialOutput.isMuted = action != .unmuted\n        }\n"
          "        self.muteActionVersion += 1\n", 1))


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
         ('Media("lottie:login_airplane")', 'Media("auth:telenok")', 1),
         # The number did not get through, a check of the device included, which no Mac client passes: say what works and
         # keep the QR code at hand, since upstream hides it as soon as a number is typed.
         ('kind == "generic" ? l10n("Login.Error.Undefined")',
          'kind == "generic" ? (data.qrEnabled ? l10n("Telenok.SignInByQR") : l10n("Login.Error.Undefined"))', 1),
         ("                        .onTap { if !data.locked { authPhone.submit() } }\n",
          "                        .onTap { if !data.locked { authPhone.submit() } }\n"
          "                    if data.qrEnabled && data.error != \"\" && errorKind(data.error) == \"generic\" {\n"
          "                        Button {\n"
          "                            Text(l10n(\"Login.QR.Login\")).font(size: 13.5, weight: .medium).color(.accent).lineLimit(1).textAlign(.center)\n"
          "                        }.spacing(0).justify(.center).pixelCenter(\"round\").padding(h: 15).frame(height: 36).margin(top: 42).pressScale(1.03).pressOpacity(1).id(\"qr-after-error\")\n"
          "                            .onTap { authPhone.qr() }\n"
          "                    }\n", 1))
    edit("packages/AuthUI/Sources/AuthUI/AuthPhoneNumberLoomLibrary.swift",
         ("import SwiftSignalKit\n", "import SwiftSignalKit\nimport Localization\n", 1),
         ("            \"appName\": .string(appName),\n",
          "            \"appName\": .string(appCurrentLanguage.baseLanguageCode.hasPrefix(\"ru\") ? \"Телёнок\" : \"Telenok\"),\n", 1))


RUSSIAN_INFO = {
    "CFBundleName": "Телёнок", "CFBundleDisplayName": "Телёнок",
    # What the system says under "Телёнок would like to use ...".
    "NSMicrophoneUsageDescription": "Нужен для голосовых сообщений и звонков.",
    "NSCameraUsageDescription": "Нужна для видеосообщений и видеозвонков.",
    "NSDownloadsFolderUsageDescription": "Сюда сохраняются файлы из чатов.",
    "NSLocationUsageDescription": "Нужна, чтобы отправить геопозицию в чат.",
    "NSLocationWhenInUseUsageDescription": "Нужна, чтобы отправить геопозицию в чат.",
    "NSLocationAlwaysUsageDescription": "Нужна, чтобы отправить геопозицию в чат и включать ночную тему на закате.",
    "NSSpeechRecognitionUsageDescription": "Превращает надиктованное в текст сообщения. Когда это возможно, речь распознаётся на вашем Mac.",
    "NSAudioCaptureUsageDescription": "Записывает звук ваших звонков на этом Mac, когда вы включаете конспект звонка.",
}
# The actions of the Shortcuts app: the system takes English from the code and Russian from ru.lproj.
SHORTCUTS = {
    "Open Telegram Chat": ("Open Chat in Telenok", "Открыть чат в Телёнке"),
    "Draft Telegram Message": ("Draft Message in Telenok", "Подготовить сообщение в Телёнке"),
    "Telegram Unread Count": ("Unread Count in Telenok", "Сколько непрочитанных в Телёнке"),
    "The number of unread Telegram messages.": ("The number of unread messages.", "Число непрочитанных сообщений."),
    "Telegram Unread Chats": ("Unread Chats in Telenok", "Непрочитанные чаты в Телёнке"),
    "Send Telegram Message": ("Send Message in Telenok", "Отправить сообщение в Телёнке"),
    "Send a message to a chat by @username or chat id. Telegram asks you to confirm before it goes out.":
        ("Send a message to a chat by @username or chat id. Telenok asks you to confirm before it goes out.",
         "Отправляет сообщение в чат по @имени или номеру чата. Перед отправкой Телёнок попросит подтвердить."),
}


def elsewhere():
    """Telegram's name and sign outside of its texts: alerts, files, the system's own windows, pictures."""
    # An alert without a title of its own.
    for one in ("packages/AlertsUI/Sources/AlertsUI/Alerts.swift", "packages/BasicAlerts/Sources/BasicAlerts/BasicAlerts.swift"):
        edit(one, ("    header: String? = \"Telegram\",\n", "    header: String? = appName,\n", 1))
    # macOS names the app that a file was downloaded with, when it is opened for the first time.
    edit("packages/MediaFileSaving/Sources/MediaFileSaving/FileQuarantine.swift",
         ("kLSQuarantineAgentNameKey as String: \"Telegram\"", "kLSQuarantineAgentNameKey as String: \"Telenok\"", 1))
    edit("Telegram-Mac/utils/Spotlight.swift",
         ("import TelegramLinks\n", "import TelegramLinks\nimport TelegramUtils\nimport Localization\n", 1),
         ("attributeSet.contentDescription = \"Popular contact in telegram\"\n",
          "attributeSet.contentDescription = appCurrentLanguage.baseLanguageCode.hasPrefix(\"ru\") ? \"Частый собеседник\" : \"Frequent contact\"\n", 1),
         ("attributeSet.creator = \"Telegram\"\n", "attributeSet.creator = appName\n", 1))
    edit("Telegram-Mac/account/AccountManagerSetup.swift",
         ("SecAccessCreate(\"Telegram\" as CFString", "SecAccessCreate(\"Telenok\" as CFString", 1))
    edit("packages/ChatHistoryModel/Sources/ChatHistoryModel/SenderController.swift", ("result = \"Telegram Archive\"\n", "result = \"Archive\"\n", 1))
    # The saved chats: the file, its folder and the title of the page. "Telegram data" in the text is the account's.
    edit("packages/ChatExportUI/Sources/ExportArchive/EncryptedWebExport.swift",
         ("\"Telegram Export.html\"", "\"Telenok Export.html\"", 1), ("namePrefix = \"Telegram Export\"", "namePrefix = \"Telenok Export\"", 1),
         ("\".Telegram Export.\"", "\".Telenok Export.\"", 1))
    edit("packages/ChatExportUI/Sources/ExportArchive/ExportViewerPage.swift", ("page.title || \"Telegram Export\"", "page.title || \"Telenok Export\"", 1))
    edit("packages/ChatExportUI/Sources/ChatExportUI/ChatExportManager.swift", ("title: \"Telegram Data Export\"", "title: \"Data Export\"", 1))
    shortcuts()
    support()
    signs()
    # The system's windows about permissions, in English here and in Russian in InfoPlist.strings.
    edit("Telegram-Mac/Info.plist",
         ("Telegram records the sound of your calls on this Mac when you turn on call summaries for the AI Assistant.",
          "Records the sound of your calls on this Mac when you turn on call summaries.", 1))
    edit("TelegramShare/Info.plist",
         ("\t<key>CFBundleName</key>\n\t<string>$(PRODUCT_NAME)</string>\n", "\t<key>CFBundleName</key>\n\t<string>Telenok</string>\n", 1))


def album():
    """In the list an album is called by its first picture: two photos and a video were "3 Photos". Telegram has words for both."""
    utils = "packages/MessageTextUtils/Sources/MessageTextUtils/"
    both = "%smessageText = mixed ? translate(key: \"Chat.Date.PhotosAndVideos_other\", [messagesCount]) : L.chat.list%s1(messagesCount)\n"
    edit(utils + "PullText.swift",
         ("public func pullText(from message:Message, mediaViewType: MessageTextMediaViewType = .emoji, messagesCount: Int = 1, ",
          "/// Telenok: photos and videos in one album.\n"
          "public func hasPhotosAndVideos(_ messages: [Message]) -> Bool {\n"
          "    let media = messages.flatMap { $0.media }\n"
          "    return media.contains(where: { $0 is TelegramMediaImage }) && media.contains(where: { ($0 as? TelegramMediaFile)?.isVideo == true })\n}\n\n"
          "public func pullText(from message:Message, mediaViewType: MessageTextMediaViewType = .emoji, messagesCount: Int = 1, mixed: Bool = false, ", 1),
         (" " * 20 + "messageText = L.chat.listPhoto1(messagesCount)\n", both % (" " * 20, "Photo"), 1),
         (" " * 28 + "messageText = L.chat.listVideo1(messagesCount)\n", both % (" " * 28, "Video"), 1))
    edit(utils + "ChatListText.swift",
         ("for message:Message?, messagesCount: Int = 1, ", "for message:Message?, messagesCount: Int = 1, mixed: Bool = false, ", 2),
         ("messagesCount: messagesCount, ", "messagesCount: messagesCount, mixed: mixed, ", 2))
    # The list itself is drawn by ChatListRowsLoomLibrary (with a peer and without one), the other two are older rows.
    for one, count in (("ChatListRowItem.swift", 1), ("ChatListLoomLibrary.swift", 1), ("ChatListRowsLoomLibrary.swift", 2)):
        edit("packages/ChatListUI/Sources/ChatListUI/" + one,
             ("messagesCount: messages.count, ", "messagesCount: messages.count, mixed: hasPhotosAndVideos(messages), ", count))


def shortcuts():
    file = SRC / "Telegram-Mac/app/AgentScripting.swift"
    text = file.read_text()
    # Its assistant is not in Telenok (assistant()), a question to it would only fail.
    start = text.find("@available(macOS 13.0, *)\nstruct AskTelegramAgentIntent: AppIntent {\n")
    end = text.find("@available(macOS 13.0, *)\nstruct OpenTelegramChatIntent: AppIntent {\n")
    if not 0 < start < end:
        sys.exit("AgentScripting.swift: no question to the assistant")
    file.write_text(text[:start] + text[end:])
    edit("Telegram-Mac/app/AgentScripting.swift",
         ("        AppShortcut(intent: AskTelegramAgentIntent(), phrases: [\"Ask \\(.applicationName) agent\"])\n", "", 1),
         *[("\"%s\"" % one, "\"%s\"" % ours, 1) for one, (ours, _) in SHORTCUTS.items()])
    words = SRC / "Telegram-Mac/ru.lproj/Localizable.strings"
    text = words.read_text(encoding="utf-16")  # As the project file says about it (fileEncoding = 10).
    words.write_text(text.rstrip("\n") + "\n" + "".join("\"%s\" = \"%s\";\n" % pair for pair in SHORTCUTS.values()), encoding="utf-16")
    print("edited", words.name)


def support():
    """Every way to the support leads to ours: the search over the settings, a link, a screen of the app. Telegram's own are
    its volunteers, who do not know Telenok. The search does not offer the pages of telegram.org about Telegram's app."""
    ui = "packages/SettingsUI/Sources/SettingsUI/"
    edit(ui + "OpenFaq.swift",
         ("public func openFaq(context: any AccountContextProtocol) {\n",
          "public func telenokSupportPeerId(context: any AccountContextProtocol) -> Signal<PeerId?, NoError> {\n"
          "    return context.engine.peers.resolvePeerByName(name: \"suptelenokbot\", referrer: nil) |> mapToSignal { result -> Signal<PeerId?, NoError> in\n"
          "        guard case let .result(peer) = result else {\n            return .complete()\n        }\n"
          "        return .single(peer?.id)\n    } |> deliverOnMainQueue\n}\n\n"
          "public func openFaq(context: any AccountContextProtocol) {\n", 1))
    asks = "context.engine.peers.supportPeerId()"
    edit("Telegram-Mac/utils/InAppLinks.swift", (asks, "telenokSupportPeerId(context: context)", 1))
    edit("Telegram-Mac/packages-integration/hooks/LoomUIInstall.swift", (asks, "telenokSupportPeerId(context: context)", 1))
    opens = ("let _ = (cachedFaqInstantPage(context: context) |> deliverOnMainQueue).start(next: { resolvedUrl in\n"
             "%s    SettingsHooks.shared.executeInAppLink(resolvedUrl)\n%s})\n")
    edit(ui + "SettingsSearchableItems.swift",
         ("                showSettingsAskQuestion(for: context.window, completion: {  result in\n"
          "                    switch result {\n                    case .basic:\n"
          "                        _ = showModalProgress(signal: context.engine.peers.supportPeerId(), for: context.window).start(next: {  peerId in\n"
          "                            if let peerId = peerId {\n"
          "                                confirmLockdownChatNavigation(context: context, peerId: peerId) {\n"
          "                                    present(.push, AppActions.perform(.settingsMakeChatController, context, .peer(peerId)))\n"
          "                                }\n                            }\n                        })\n"
          "                    case .thrid:\n                        " + opens % (" " * 24, " " * 24) +
          "                    }\n                })\n",
          "                _ = showModalProgress(signal: telenokSupportPeerId(context: context), for: context.window).start(next: { peerId in\n"
          "                    if let peerId = peerId {\n"
          "                        confirmLockdownChatNavigation(context: context, peerId: peerId) {\n"
          "                            present(.push, AppActions.perform(.settingsMakeChatController, context, .peer(peerId)))\n"
          "                        }\n                    }\n                })\n", 1),
         ("                " + opens % (" " * 16, " " * 16), "                openFaq(context: context)\n", 1))
    edit(ui + "SettingsSearchLoomLibrary.swift",
         ("combineLatest(searchableItems.get(), faqSearchableItems(context: context))",
          "combineLatest(searchableItems.get(), Signal<[SettingsSearchableItem<Context>], NoError>.single([]))", 1))


def signs():
    """The paper plane. It stays where a person picks a plane for a folder; there the plain one is drawn for both."""
    # The recorder burnt "TELEGRAM" and the plane into the corner of every video message. Nothing instead.
    edit("packages/MediaRecorder/Sources/MediaRecorder/VideoRecorderPipeline.swift",
         ("        let decoration = self.decoration\n"
          "        let deadline = CFAbsoluteTimeGetCurrent() + roundVideoDecorationBudget\n"
          "        roundVideoDecorationQueue.async {\n"
          "            if CFAbsoluteTimeGetCurrent() < deadline, let value = roundVideoDecoration(deadline: deadline) {\n"
          "                _ = decoration.swap(value)\n            }\n        }\n", "", 1))
    # The middle of a QR code: our sign, the menu bar's one, white like the plane was.
    file = SRC / "packages/QrStudioUI/Sources/QrStudioUI/QrStudioExportStickers.swift"
    text = file.read_text()
    start = text.find("    guard pixelSide > 0, let data = NSDataAsset(name: \"PlaneLogoPlain\")?.data else {\n")
    end = text.find("private func qrStudioExportSquared(")
    if not 0 < start < end:
        sys.exit("QrStudioExportStickers.swift: no plane")
    file.write_text(text[:start] +
                    "    // Telenok: a still sign, as large as the plane was in its animation.\n"
                    "    guard pixelSide > 0, let space = CGColorSpace(name: CGColorSpace.sRGB), let context = CGContext(data: nil, width: pixelSide, height: pixelSide, bitsPerComponent: 8, bytesPerRow: 0, space: space, bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue) else {\n"
                    "        return nil\n    }\n"
                    "    let side = CGFloat(pixelSide)\n"
                    "    let place = CGRect(x: side * 0.23, y: side * 0.23, width: side * 0.54, height: side * 0.54)\n"
                    "    var rect = place\n"
                    "    guard let sign = NSImage(named: \"StatusIcon\")?.cgImage(forProposedRect: &rect, context: nil, hints: nil) else {\n"
                    "        return nil\n    }\n"
                    "    context.interpolationQuality = .high\n"
                    "    context.draw(sign, in: place)\n"
                    "    guard let drawn = context.makeImage(), let tinted = qrStudioTinted(drawn, color: .white) else {\n"
                    "        return nil\n    }\n"
                    "    return QrStudioExportSticker(frames: [tinted], period: 0.0)\n}\n\n" + text[end:])
    print("edited", file.name)
    # The plane was in two animations: on the paw of the dog where nobody has gifts, and of the sign-in page. Nothing plays
    # the second one now, but the app still names the file.
    for one in ("packages/QrStudioUI/Sources/QrStudioUI/Resources/QrStudioNoGifts.tgs", "Resources/tgs/login_airplane.tgs"):
        file = SRC / one
        if not file.exists():
            sys.exit("no %s" % file)
        shutil.copy(HERE / "animations" / file.name, file)
        print("animation", file.name)
    # A message this version does not know: a bubble with the plane in it, the same bubble with our sign.
    for one in ("", "@2x"):
        to = SRC / ("Telegram-Mac/Assets.xcassets/Icon_Unsupported_Foreground.imageset/Unsupported Foreground%s.png" % one)
        if not to.exists():
            sys.exit("no %s" % to)
        shutil.copy(HERE / ("unsupported%s.png" % one), to)
    for one in ("RoundVideoCorner.imageset", "PlaneLogoPlain.dataset"):
        shutil.rmtree(SRC / "Telegram-Mac/Assets.xcassets" / one)
    animations()
    drawn = "packages/LocalAnimations/Sources/LocalAnimations/"
    edit(drawn + "FolderEmoticonDrawable.swift", ("                return .menu_folder_telegram\n", "                return .menu_folder_plane\n", 1))
    edit(drawn + "FolderIcons.swift", ("                return \"Icon_Sidebar_Telegram\"\n", "                return \"Icon_Sidebar_Plane\"\n", 1),
         ("                                           FolderIcon(emoticon: .emoji(\"🛫\")),\n", "", 1))


def animations():
    """Telegram's build compares every animation with its list after hours of compiling, and stops where they differ."""
    file = SRC / "packages/LocalAnimations/Sources/LocalAnimations/Resources/remote_animations.json"
    listed = json.loads(file.read_text())
    ours = {"QrStudioNoGifts": "packages/QrStudioUI/Sources/QrStudioUI/Resources/", "login_airplane": "Resources/tgs/"}
    entries = [one for one in listed["entries"] if one["name"] != "PlaneLogoPlain"]
    changed = [one for one in entries if one["name"] in ours]
    if len(entries) != len(listed["entries"]) - 1 or len(changed) != 2 or any(one["remote"] for one in changed):
        sys.exit("remote_animations.json is not the list expected")
    for one in changed:
        data = (SRC / ours[one["name"]] / (one["name"] + ".tgs")).read_bytes()
        mark = hashlib.sha256(data).hexdigest()
        if mark != one["sha256"]:
            one.update(sha256=mark, size=len(data), messageId=0)
    listed["entries"] = entries
    file.write_text(json.dumps(listed, indent=1, sort_keys=True) + "\n")
    print("edited", file.name)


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


def store():
    """Upstream's own variant for the App Store (mac/channel says so): no updater inside, the rest is the same app."""
    shutil.copy2(SRC / "configurations/AppStore.xcconfig", SRC / "Telegram-Mac/Release.xcconfig")
    # It asks the App Store whether Telegram has a newer version, and leads to Telegram's page.
    edit("Telegram-Mac/app/MainViewController.swift",
         ("            checkForAppstoreUpdate { available in\n                subscriber.putNext(available)\n            }\n",
          "            subscriber.putNext(false)\n", 1))
    edit("packages/TelegramUtils/Sources/TelegramUtils/AppConstants.swift",
         ("https://apps.apple.com/us/app/telegram/id747648890", "https://apps.apple.com/app/id6834926316", 1))
    edit("Telegram-Mac/packages-integration/hooks/LoomPluginsInstall.swift",
         ("macappstore://apps.apple.com/app/id747648890", "macappstore://apps.apple.com/app/id6834926316", 1),
         # Telegram's catalogue of plugins has no place in the settings of this variant; a link does not open it either.
         ("        guard url.hasPrefix(\"tg://plugin\"), let service = existing(context) else { return false }\n"
          "        if url.hasPrefix(\"tg://plugins\") { return service.interface.openCatalogLink(url) }\n"
          "        guard url.hasPrefix(\"tg://plugin?\"), let (item, input) = service.runtime.link(url) else { return false }\n"
          "        service.interface.confirmLink(item, context: input)\n        return true\n",
          "        return url.hasPrefix(\"tg://plugin\")\n", 1))
    # Passkeys belong to telegram.org, which does not name our app: the system would only show an error.
    keep = "#if APP_STORE\n        self.updateContext = nil"
    edit("packages/AuthUI/Sources/AuthUI/AuthLoomLibrary.swift",
         (keep, "#if KEEP_STORE\n        self.updateContext = nil", 1), ("#if APP_STORE\n", "#if TELENOK_PASSKEYS\n", 7),
         ("#if KEEP_STORE\n", "#if APP_STORE\n", 1))


def plates():
    """Glass stays as in Telegram. Plates are what a Mac with glass shows once its owner turns the glass off;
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
    """"Message Tails" in Appearance: on at first, as in Telegram; whoever has turned them off keeps them off."""
    edit("packages/TelegramTheme/Sources/TelegramTheme/ChatMessageBubbleImages.swift",
         ("func messageBubbleArguments(",
          "/// Telenok: tails at the messages, until they are turned off in Appearance.\n"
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
         ('state data = ["ready": false, "bubbled": false,', 'state data = ["ready": false, "bubbled": false, "tails": true,', 1))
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
    # Telegram may ask for a check of the device before it sends a code, and no Mac client passes it. Upstream waits for it in
    # silence until the sign-in gives up with "server unavailable". Said at once, the screen can offer the QR code.
    edit(IOS + "MTProtoRustEngine/Sources/MTProtoRustEngine/RustNetworkSession.swift",
         ("        if let signal = signal {\n            pending.verificationDisposable = signal.start(next: { value in\n",
          "        if kind == .recaptcha {\n            fail()\n        } else if let signal = signal {\n"
          "            pending.verificationDisposable = signal.start(next: { value in\n", 1))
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
        help_and_shop()
        about()
        stars()
        accounts()
        gifts()
        wallet()
        dock_icons()
        news()
        if OWN_FEED:
            own_feed()
        assistant()
        folders()
        menu()
        identity()
        calls()
        own_data()
        recovery()
        icon()
        elsewhere()
        album()
        updates()
        if (HERE / "channel").read_text().strip() == "store":
            store()
        plates()
        card()
        circles()
        tails()
        trace()
        long()
        engine()
