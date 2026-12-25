#!/usr/bin/env python3
"""After apply.py: Telenok's own look for Mac, inside the app.

    look.py <checkout>

The colours belong to Telegram's own light and dark themes as they are at first; another theme, another accent or a
wallpaper of one's own look as in Telegram. TELENOK_LOOK=<json of looks/make.py> puts other colours in their place at
the start, to try them without a build.
"""
import colorsys
import json
import re
import sys

import apply
from apply import HERE, SRC, edit

sys.path.insert(0, str(HERE / "looks"))
import make  # noqa: E402

LOOK = """
/// Telenok: the colours and sizes of our look; a file may stand in for them.
public final class TelenokLook: @unchecked Sendable {
    public static let shared = TelenokLook()
    private let values: [String: Any]

    private init() {
        let path = ProcessInfo.processInfo.environment["TELENOK_LOOK"] ?? ""
        let file = FileManager.default.contents(atPath: path).flatMap { try? JSONSerialization.jsonObject(with: $0) } as? [String: Any]
        let usual = (try? JSONSerialization.jsonObject(with: Data(telenokUsualLook.utf8))) as? [String: Any]
        values = file ?? usual ?? [:]
        if !path.isEmpty {
            fputs("look \\(path) \\(file != nil ? "read" : "NOT READ")\\n", stderr)
        }
    }

    private static func parse(_ text: String) -> NSColor? {
        let digits = text.hasPrefix("#") ? String(text.dropFirst()) : text
        guard digits.count == 6 || digits.count == 8, let value = UInt64(digits, radix: 16) else {
            return nil
        }
        let rgb = digits.count == 8 ? UInt32(value >> 8) : UInt32(value)
        let alpha: CGFloat = digits.count == 8 ? CGFloat(value & 0xff) / 255.0 : 1.0
        return NSColor(rgb, alpha)
    }

    public func color(_ role: String, dark: Bool) -> NSColor? {
        let side = values[dark ? "dark" : "light"] as? [String: Any]
        return (side?[role] as? String).flatMap(TelenokLook.parse)
    }

    public func loom(dark: Bool) -> [String: NSColor] {
        let sides = values["loom"] as? [String: Any]
        let side = sides?[dark ? "dark" : "light"] as? [String: String] ?? [:]
        return side.compactMapValues(TelenokLook.parse)
    }

    public func size(_ name: String, _ usual: CGFloat) -> CGFloat {
        let sizes = values["sizes"] as? [String: Any]
        return (sizes?[name] as? NSNumber).map { CGFloat($0.doubleValue) } ?? usual
    }
}

public extension ColorPalette {
    /// Our look is on: Telegram's own theme with the accent it has at first. A saved palette comes back with rounded colours.
    var telenokOurs: Bool {
        guard parent == .dayClassic || parent == .nightAccent, let usual = TelenokLook.shared.color("accent", dark: isDark),
              let a = accent.usingColorSpace(.sRGB), let b = usual.usingColorSpace(.sRGB) else {
            return false
        }
        return abs(a.redComponent - b.redComponent) < 0.01 && abs(a.greenComponent - b.greenComponent) < 0.01
            && abs(a.blueComponent - b.blueComponent) < 0.01
    }

    func telenokColor(_ role: String) -> NSColor? {
        return telenokOurs ? TelenokLook.shared.color(role, dark: isDark) : nil
    }
}

private func telenokLight(_ role: String, _ usual: NSColor) -> NSColor {
    return TelenokLook.shared.color(role, dark: false) ?? usual
}
private func telenokDark(_ role: String, _ usual: NSColor) -> NSColor {
    return TelenokLook.shared.color(role, dark: true) ?? usual
}
private func telenokLightAll(_ role: String, _ usual: [NSColor]) -> [NSColor] {
    return TelenokLook.shared.color(role, dark: false).map { [$0] } ?? usual
}
private func telenokDarkAll(_ role: String, _ usual: [NSColor]) -> [NSColor] {
    return TelenokLook.shared.color(role, dark: true).map { [$0] } ?? usual
}
"""


def palettes():
    path = "packages/ColorPalette/Sources/ColorPalette/ColorPalette.swift"
    text = (SRC / path).read_text()
    for name, wrap in (("dayClassicPalette", "telenokLight"), ("nightAccentPalette", "telenokDark")):
        start = text.index("public let %s = ColorPalette(" % name)
        end = text.index("\n)\n", start)
        body, one = re.subn(r"(?m)^(\s*)(\w+)\s*: (NSColor\(.*\))(,?)[ \t]*$", r'\1\2: %s("\2", \3)\4' % wrap, text[start:end])
        body, many = re.subn(r"(?m)^(\s*)(\w+)\s*: (\[NSColor\(.*\)\])(,?)[ \t]*$", r'\1\2: %sAll("\2", \3)\4' % wrap, body)
        if one < 100 or many != 1:
            sys.exit("%s: %d colours and %d lists" % (name, one, many))
        text = text[:start] + body + text[end:]
    look = json.dumps(make.look(), separators=(",", ":"))
    (SRC / path).write_text(text + LOOK + "\nprivate let telenokUsualLook = ##\"%s\"##\n" % look)
    edit(path,
         # A quiet plate under the open chat in every theme: the rows are drawn for it.
         ("            return monochromeGray(isDark ? 0.38 : 0.91)\n        }\n        return accentSelect\n",
          "            return monochromeGray(isDark ? 0.38 : 0.91)\n        }\n"
          "        return telenokColor(\"listSelectionBackground\") ?? monochromeGray(isDark ? 0.38 : 0.91)\n", 1),
         ("        return parent.isMonochrome ? text : underSelectedColor\n", "        return telenokColor(\"listSelectionText\") ?? text\n", 1),
         ("        return parent.isMonochrome ? darkGrayText : underSelectedColor\n",
          "        return telenokColor(\"listSelectionGrayText\") ?? darkGrayText\n", 1),
         ("    public var hasSubtleListSelection: Bool {\n        return parent.isMonochrome\n",
          "    public var hasSubtleListSelection: Bool {\n        return true\n", 1))


def screens():
    edit("Telegram-Mac/packages-integration/hooks/LoomUIContextExtensions.swift",
         ("        for (k, v) in map { cg[k] = v.cgColor }\n",
          "        for (k, v) in map { cg[k] = v.cgColor }\n"
          "        let telenok: [String: NSColor] = [\"telenokBar\": colors.background, \"telenokBarLine\": colors.border, "
          "\"telenokAccent\": colors.accent,\n                                          \"telenokShadow\": .black, \"telenokBadge\": colors.badge]\n"
          "        for (k, v) in telenok { cg[k] = v.cgColor }\n"
          "        if colors.telenokOurs {\n"
          "            for (k, v) in TelenokLook.shared.loom(dark: colors.isDark) { cg[k] = v.cgColor }\n        }\n", 1))
    for name, change in make.SCREENS.items():
        package = "SettingsUI" if name.startswith("settings.") else "ChatListUI"
        path = SRC / ("packages/%s/Sources/%s/Loom/%s.loom" % (package, package, name))
        path.write_text(change(path.read_text()))
    # Our grey is dark enough to read, so a slider's empty part looked like its full one.
    edit("packages/LoomNative/Sources/LoomNative/Controls/SelectSizeControl.swift",
         ("colors.grayText.cgColor", "colors.grayText.withAlphaComponent(0.35).cgColor", 2))
    # Calls, chats and the account at first; the switch of the contacts' tab is off until a person turns it on.
    edit("packages/InAppSettings/Sources/InAppSettings/BaseApplicationSettings.swift",
         ("showCallsTab: true, showContactsTab: true,", "showCallsTab: true, showContactsTab: false,", 1),
         ('Int32.self, forKey: "ct") ?? 1) != 0', 'Int32.self, forKey: "ct") ?? 0) != 0', 1))
    # "Online" is green, as on Windows.
    edit("packages/TelegramTheme/Sources/TelegramTheme/Appearance.swift",
         ("generateHitActiveIcon(activeColor: palette.accent, backgroundColor: palette.background)",
          "generateHitActiveIcon(activeColor: palette.greenUI, backgroundColor: palette.background)", 1))
    # The account's own picture on the last tab, with one account too.
    edit("packages/ChatListUI/Sources/ChatListUI/TabBarLoomLibrary.swift",
         ("        let avatar = tab.hasMultipleAccounts\n", "        let avatar = true\n", 1))


def calls():
    """Telegram's blues that no theme rules: the call's background, the group call's button."""
    screen = False

    def quiet(found):
        red, green, blue = (int(found[2][i:i + 2], 16) / 255 for i in (0, 2, 4))
        hue, deep, bright = colorsys.rgb_to_hsv(red, green, blue)
        if screen and 236 < hue * 360 <= 290 and deep > 0.4:  # The violets beside them, as calm as the rest.
            return found[1] + "".join("%02X" % round(255 * one) for one in colorsys.hsv_to_rgb(hue, deep * 0.6, bright * 0.62))
        if not (180 <= hue * 360 <= 236 and deep > 0.4):
            return found[0]
        return found[1] + "".join("%02X" % round(255 * one) for one in colorsys.hsv_to_rgb(245 / 360, deep * 0.55, bright * (0.62 if screen else 0.85)))
    for path, count in (("packages/CallVideoLayer/Sources/CallBackgroundLayer.swift", 7), ("packages/PrivateCallScreen/Sources/PeerCallBackdrop.swift", 7),
                        ("packages/PrivateCallScreen/Sources/Loom/call.peer.loom", 4), ("packages/GroupCallScreenUI/Sources/GroupCallScreenUI/Loom/calls.groupcall.loom", 4),
                        ("packages/ChatUI/Sources/ChatUI/Loom/chat.header.part.panels.loom", 2)):
        text, screen = (SRC / path).read_text(), path.endswith(("CallBackgroundLayer.swift", "PeerCallBackdrop.swift"))
        new = re.sub(r"(#|0x)([0-9a-fA-F]{6})\b", quiet, text)
        changed = sum(a != b for a, b in zip(re.findall(r"(?:#|0x)[0-9a-fA-F]{6}\b", text), re.findall(r"(?:#|0x)[0-9a-fA-F]{6}\b", new)))
        if changed < count:
            sys.exit("%s: %d blues, expected %d" % (path, changed, count))
        (SRC / path).write_text(new)
        print("quiet", path, changed)
    # The system's own blur turns into flat light grey where there is little transparency, and a white picture is lost on it.
    edit("packages/PrivateCallScreen/Sources/Loom/call.peer.loom",
         ('.backdrop(material: "light").cornerRadius(25, curve: active ? "circular" : "continuous")',
          '.background("#000000@0.24").cornerRadius(25, curve: active ? "circular" : "continuous")', 1))
    # The letter was as small as in the list, in a circle three times wider.
    edit("packages/PrivateCallScreen/Sources/PeerCallAvatarImages.swift",
         ("placeholderFont: { _ in .avatar(17) }", "placeholderFont: { _ in .avatar(46) }", 1))


def chat():
    """One even colour behind the messages until a person chooses a wallpaper; dates in colours of their own."""
    edit("packages/TelegramTheme/Sources/TelegramTheme/TelegramPresentationTheme.swift",
         ("    public static func defaultBackground(_ palette: ColorPalette)-> TableBackgroundMode {\n",
          "    public static func defaultBackground(_ palette: ColorPalette)-> TableBackgroundMode {\n"
          "        if let even = palette.telenokColor(\"wallpaper\") {\n            return .color(color: even)\n        }\n", 1),
         ("        if let value = _chatServiceItemColor {\n            return value\n        } else {\n",
          "        if let value = _chatServiceItemColor {\n            return value\n"
          "        } else if telenokPlainChat, let value = colors.telenokColor(\"service\") {\n            return value\n"
          "        } else {\n", 1),
         ("        if let value = _chatServiceItemTextColor {\n            return value\n        } else {\n",
          "        if let value = _chatServiceItemTextColor {\n            return value\n"
          "        } else if telenokPlainChat, let value = colors.telenokColor(\"serviceText\") {\n            return value\n"
          "        } else {\n", 1),
         # The dark theme has no wallpaper at first: the list's grey would stand behind the messages.
         ("    case .none:\n        backgroundMode = .color(color: palette.listBackground)\n",
          "    case .none:\n        backgroundMode = .color(color: palette.telenokColor(\"wallpaper\") ?? palette.listBackground)\n", 1),
         ("    private var _chatServiceItemColor: NSColor?\n",
          "    /// Telenok: nobody has chosen a wallpaper; the light theme calls that .builtin, the dark one .none.\n"
          "    private var telenokPlainChat: Bool {\n        switch wallpaper.wallpaper {\n        case .builtin, .none:\n            return true\n"
          "        default:\n            return false\n        }\n    }\n    private var _chatServiceItemColor: NSColor?\n", 1),
         ("            case .builtin:\n                return true\n            case .none:\n                return false\n",
          "            case .builtin:\n                return !colors.telenokOurs\n            case .none:\n                return false\n", 1),
         ("open class TelegramPresentationTheme : PresentationTheme {\n",
          "/// Telenok: a size of the look, for the modules that do not see the palette's own.\n"
          "public func telenokLookSize(_ name: String, _ usual: CGFloat) -> CGFloat {\n"
          "    return TelenokLook.shared.size(name, usual)\n}\n\n"
          "public func telenokLookGrey(_ colors: ColorPalette) -> NSColor? {\n"
          "    return colors.telenokColor(\"listSelectionBackground\")\n}\n\n"
          "open class TelegramPresentationTheme : PresentationTheme {\n", 1))


def rows():
    edit("packages/ChatListUI/Sources/ChatListUI/ChatListRowItem.swift",
         ("        case .chat, .savedMessages:\n            return 70\n        case .topic:\n            return 53 +",
          "        case .chat, .savedMessages:\n            return telenokLookSize(\"row\", 70)\n        case .topic:\n            return 53 +", 1))
    edit("packages/ChatListUI/Sources/ChatListUI/ChatListLoomRowsCache.swift",
         ("    static let rowHeight: CGFloat = 70\n", "    static let rowHeight: CGFloat = telenokLookSize(\"row\", 70)\n", 1))


def plates():
    """One flat grey, that of the open chat in the list, wherever Telegram has glass: the owner's word of 25.12.

    TELENOK_GLASS=1 brings the glass back, to lay the two side by side."""
    edit("packages/LoomNative/Sources/LoomNative/Support/System.swift",
         ("ProcessInfo.processInfo.environment[\"TELENOK_PLATES\"] != nil\n", "ProcessInfo.processInfo.environment[\"TELENOK_GLASS\"] == nil\n", 1))
    edit("packages/LoomNative/Sources/LoomNative/Controls/LiquidGlassView.swift",
         ("        return colors.background.blended(", "        if let grey = colors.telenokColor(\"listSelectionBackground\") {\n            return grey\n        }\n"
          "        return colors.background.blended(", 1),
         # Telegram lays the background's colour over its glass, and the grey would be another one on every plate.
         # The chat's header asks for a light or a dark plate by name and got Telegram's spare palette, white in place of our grey.
         ("            solid.layer?.backgroundColor = LiquidGlassView.plate(palette).cgColor\n            applyTintOverlay(host: solid)\n",
          "            let own = theme.colors.isDark == palette.isDark ? theme.colors : palette\n"
          "            solid.layer?.backgroundColor = LiquidGlassView.plate(own).cgColor\n            applyTintOverlay(host: solid, over: own)\n", 1),
         ("    private func applyTintOverlay(host: NSView) {\n        guard let tint = customTint else {\n",
          "    private static func veils(_ tint: NSColor, _ palette: ColorPalette?) -> Bool {\n"
          "        guard tint.alphaComponent < 0.99, let a = tint.usingColorSpace(.sRGB), let b = palette?.background.usingColorSpace(.sRGB) else {\n"
          "            return false\n        }\n"
          "        return abs(a.redComponent - b.redComponent) < 0.01 && abs(a.greenComponent - b.greenComponent) < 0.01\n"
          "            && abs(a.blueComponent - b.blueComponent) < 0.01\n    }\n\n"
          "    private func applyTintOverlay(host: NSView, over palette: ColorPalette? = nil) {\n"
          "        guard let tint = customTint, !LiquidGlassView.veils(tint, palette) else {\n", 1),
         # Flat, as the row is: no line around it.
         ("        if hasBorder {\n            let borderColor", "        if hasBorder, forceBlur || !System.telenokPlates {\n            let borderColor", 1))
    # "Online" in the header is on the grey now: the text's accent there, the buttons' own was too dark in the dark theme.
    edit("packages/ChatUI/Sources/ChatUI/ChatHeaderBubblesView.swift",
         ("statusColor: theme.colors.grayText, highlightColor: theme.colors.accent)", "statusColor: theme.colors.grayText, highlightColor: theme.colors.link)", 1),
         ("            let textColor = theme.colors.accent\n            activities.update(with: inputActivities, for: width, theme: theme.activity(key: 4,",
          "            let textColor = theme.colors.link\n            activities.update(with: inputActivities, for: width, theme: theme.activity(key: 2474,", 1))
    edit("packages/ChatListUI/Sources/ChatListUI/PeersListController.swift",
         ("        searchView.searchTheme = .init(theme.colors.background, theme.search.searchImage",
          "        let telenokGrey = telenokLookGrey(theme.colors)\n"
          "        searchView.searchTheme = .init(telenokGrey ?? theme.colors.background, theme.search.searchImage", 1),
         ("        searchView.setBorder(color: theme.colors.border.withAlphaComponent(0.75), width: 1)\n",
          "        searchView.setBorder(color: telenokGrey ?? theme.colors.border.withAlphaComponent(0.75), width: 1)\n", 1))


def letters():
    """The letters on the avatars in the face of the names beside them: Telegram draws them bold and rounded."""
    edit("packages/LoomNative/Sources/LoomNative/Presentation/ThemeFonts.swift",
         ("        case .avatar:\n"
          "            if #available(macOS 10.15, *), let descriptor = NSFont.boldSystemFont(ofSize: size).fontDescriptor.withDesign(.rounded), "
          "let font = NSFont(descriptor: descriptor, size: size) {\n                return font\n            }\n"
          "            return NSFont(name: \".SFCompactRounded-Semibold\", size: size) ?? .systemFont(ofSize: size, weight: .heavy)\n",
          "        case .avatar:  // A step smaller: this face is wider to the eye.\n"
          "            return .systemFont(ofSize: (size * 1.8).rounded() / 2, weight: .semibold)\n", 1))


def bar():
    """Where the bar of tabs is, for clicks and for the list's end: on the line of the chat's field, 40 points high.

    In a window of one column the list has no margin of its own, so the bar is lifted by the same 8 points."""
    edit("packages/ChatListUI/Sources/ChatListUI/TabBarLoomLibrary.swift",
         ("    public static let height: CGFloat = 48\n    public static let bottomGap: CGFloat = 16\n    public static let sideInset: CGFloat = 20\n"
          "    public static let contentBottomInset: CGFloat = height + bottomGap\n",
          "    public static let height: CGFloat = 40\n    public static var telenokLift: CGFloat = 0\n"
          "    public static var bottomGap: CGFloat {\n        return 4 + telenokLift\n    }\n    public static let sideInset: CGFloat = 10\n"
          "    public static var contentBottomInset: CGFloat {\n        return height + bottomGap + 12\n    }\n", 1),
         ("            .double(Double(size.height)),\n            .bool(model.container?.tabBarHidden ?? true),\n",
          "            .double(Double(max(0, size.height - MainTabBarGeometry.telenokLift))),\n            .bool(model.container?.tabBarHidden ?? true),\n", 1))
    edit("packages/ChatListUI/Sources/ChatListUI/MainTabContainerHost.swift",
         ("    static let barInset: CGFloat = 64\n", "    static var barInset: CGFloat {\n        return MainTabBarGeometry.contentBottomInset\n    }\n", 1))
    edit("Telegram-Mac/app/ApplicationContext.swift",
         ("        if state == .single {\n            leftController.insets = hasFolders ?",
          "        MainTabBarGeometry.telenokLift = state == .single && !hasFolders ? 8 : 0\n"
          "        if state == .single {\n            leftController.insets = hasFolders ?", 1))


if __name__ == "__main__":
    palettes()
    screens()
    calls()
    chat()
    rows()
    plates()
    bar()
    letters()
