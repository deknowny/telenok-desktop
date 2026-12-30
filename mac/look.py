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
        guard parent == .dayClassic || parent == .nightAccent, let usual = TelenokLook.shared.color("accent", dark: isDark) else {
            return false
        }
        return telenokNear(accent, usual)
    }

    /// The app writes its palette down whole, so the look of an earlier build would stay for good. That look, as we gave it out, gives way to today's;
    /// another theme, an accent of one's own and a theme from the cloud stay as the person chose them.
    func telenokRenewed(cloud: Bool) -> ColorPalette {
        guard !cloud, parent == .dayClassic || parent == .nightAccent, let own = bubbleBackground_outgoing.first,
              telenokEarlierLooks[isDark ? "dark"  : "light"]?.contains(where: { telenokNear(accent, $0[0]) && telenokNear(background, $0[1]) && telenokNear(own, $0[2]) }) == true else {
            return self
        }
        return parent.palette
    }

    func telenokColor(_ role: String) -> NSColor? {
        return telenokOurs ? TelenokLook.shared.color(role, dark: isDark) : nil
    }
}

/// The accent of today's look for the accent of an earlier one: what a person chose beside it, a wallpaper, is looked up by it.
public func telenokRenewedAccent(_ accent: UInt32, parent: TelegramBuiltinTheme) -> UInt32 {
    guard parent == .dayClassic || parent == .nightAccent, let usual = TelenokLook.shared.color("accent", dark: parent == .nightAccent),
          telenokEarlierLooks[parent == .nightAccent ? "dark" : "light"]?.contains(where: { telenokNear(NSColor(argb: accent), $0[0]) }) == true else {
        return accent
    }
    return usual.argb
}

private func telenokNear(_ one: NSColor, _ other: NSColor) -> Bool {
    guard let a = one.usingColorSpace(.sRGB), let b = other.usingColorSpace(.sRGB) else {
        return false
    }
    return abs(a.redComponent - b.redComponent) < 0.01 && abs(a.greenComponent - b.greenComponent) < 0.01 && abs(a.blueComponent - b.blueComponent) < 0.01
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

MENU = "packages/Loom/Sources/LoomUI/Menu.swift"

# Drawn again for every screen it is on, so it is sharp on both kinds; a template, so the system colours it in a light bar, a dark one and when pressed.
STATUS = """private func generateStatusBarIcon(_ unreadCount: Int, color: NSColor) -> NSImage {
    let mark = TelegramThemeHooks.shared.image(.statusIcon)
    let side: CGFloat = 18
    let font = NSFont.monospacedDigitSystemFont(ofSize: 12, weight: .semibold)
    let count = NSAttributedString(string: unreadCount > 99 ? "99+" : "\\(unreadCount)", attributes: [.font: font, .foregroundColor: NSColor.black])
    let wide = unreadCount > 0 ? 3 + ceil(count.size().width) : 0
    let image = NSImage(size: NSMakeSize(side + wide, side), flipped: false) { _ in
        mark.draw(in: NSMakeRect(0, 0, side, side))
        if wide > 0 {
            count.draw(at: NSMakePoint(side + 3, (side - font.capHeight) / 2 + font.descender))
        }
        return true
    }
    image.isTemplate = true
    return image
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
    earlier = ",\n    ".join('"%s": [%s]' % (side, ", ".join("[%s]" % ", ".join("NSColor(0x%s)" % one[1:] for one in three) for three in all_)) for side, all_ in make.EARLIER.items())
    (SRC / path).write_text(text + LOOK + "\nprivate let telenokUsualLook = ##\"%s\"##\nprivate let telenokEarlierLooks: [String: [[NSColor]]] = [\n    %s]\n" % (look, earlier))
    edit(path,
         # No line at all may be asked for: the palette made every colour at least 0.6 thick.
         ("        self._border = border.withAlphaComponent(max(0.6, border.alpha))\n",
          "        self._border = border.alpha == 0 ? border : border.withAlphaComponent(max(0.6, border.alpha))\n", 1),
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
          "\"telenokAccent\": colors.accent, \"telenokPill\": colors.accent.withAlphaComponent(0.14),\n                                          \"telenokShadow\": .black, \"telenokColumn\": colors.background, \"telenokBadge\": colors.badge,\n"
          "                                          \"telenokMutedInk\": colors.background, \"telenokPinned\": .clear, \"telenokPinnedPlate\": .clear, \"telenokPinnedEdge\": colors.border, "
          "\"telenokRowLine\": colors.border, \"telenokHead\": colors.background, \"telenokStories\": colors.background, \"telenokFeedHead\": colors.listBackground]\n"
          "        for (k, v) in telenok { cg[k] = v.cgColor }\n"
          "        if colors.telenokOurs {\n"
          "            for (k, v) in TelenokLook.shared.loom(dark: colors.isDark) { cg[k] = v.cgColor }\n"
          "            for (k, v) in [\"telenokPage\": \"background\", \"telenokCard\": \"card\", \"telenokField\": \"surface\", \"telenokStories\": \"background\", \"telenokFeedHead\": \"telenokColumn\"] { cg[k] = cg[v] }\n        }\n", 1),
         # A row that answers a press without being chosen, the archive's, flashed in the accent.
         ("\"focus\": colors.focusAnimationColor,", "\"focus\": colors.listSelectionBackground,", 1))
    # The page of one's own stories is black as every other page, not of the card's colour.
    edit("packages/StoriesUI/Sources/StoriesUI/Loom/stories.media.grid.loom",
         ('(data.standalone ? "card" : "background")', '(data.standalone ? "telenokStories" : "background")', 1))
    # The row chosen by the keys in the quick switcher is as quiet as the open chat.
    edit("packages/QuickSwitcher/Sources/QuickSwitcher/Loom/quick.switcher.loom",
         ('selected ? "accentSelect" : "card"', 'selected ? "listSelection" : "card"', 2), ('selected ? "accent" : "card"', 'selected ? "listSelection" : "card"', 1),
         ('Media(selected ? "\\(item.leftMark):selected" : item.leftMark)', "Media(item.leftMark)", 1), ('Media(selected ? "\\(item.mark):selected" : item.mark)', "Media(item.mark)", 1),
         ('selected ? "accentText" : (item.secret', 'selected && !item.secret ? "text" : (item.secret', 1), ('selected ? "accentText" : "accentIcon"', '"accentIcon"', 1),
         ('selected ? "accentText" : "text"', '"text"', 1), ('selected ? "icon.quickSwitcherAddAccountActive" : "icon.quickSwitcherAddAccount"', '"icon.quickSwitcherAddAccount"', 1))
    for name, change in make.SCREENS.items():
        package = "SettingsUI" if name.startswith("settings.") else "ChatListUI"
        path = SRC / ("packages/%s/Sources/%s/Loom/%s.loom" % (package, package, name))
        path.write_text(change(path.read_text()))
    # Our grey is dark enough to read, so a slider's empty part looked like its full one. The grey lies over the accent, which
    # is drawn along the whole line first: it has to be solid. The knob is white on a white card and had only its line, clear here.
    edit("packages/LoomNative/Sources/LoomNative/Controls/SelectSizeControl.swift",
         ("colors.grayText.cgColor", "(colors.background.blended(withFraction: 0.35, of: colors.grayText) ?? colors.grayText).cgColor", 2),
         ("thumbView.layer?.borderColor = model.colors.border.cgColor",
          "thumbView.layer?.borderColor = (model.colors.border.alphaComponent == 0 ? NSColor.black.withAlphaComponent(0.15) : model.colors.border).cgColor", 1))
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
         ("        let avatar = tab.hasMultipleAccounts\n", "        let avatar = true\n", 1),
         # How wide the name is, so that the bar gives it and its count enough room.
         ("            \"title\": tab.accessibilityTitle.map(Value.string) ?? .null,\n",
          "            \"title\": tab.accessibilityTitle.map(Value.string) ?? .null,\n"
          "            \"titleWidth\": .double(Double(ceil(NSAttributedString(string: tab.accessibilityTitle ?? \"\", attributes: [.font: NSFont.systemFont(ofSize: 14, weight: .semibold)]).size().width))),\n", 1))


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
          "public func telenokLookGrey(_ colors: ColorPalette) -> NSColor? {\n"
          "    return colors.telenokColor(\"telenokPlate\")\n}\n\n"
          "/// Telenok: a colour of our look by its name, nil in any other theme; a size of it, the same in all.\n"
          "public func telenokLookColor(_ colors: ColorPalette, _ role: String) -> NSColor? {\n    return colors.telenokColor(role)\n}\n\n"
          "public func telenokLookSize(_ name: String, _ usual: CGFloat) -> CGFloat {\n    return TelenokLook.shared.size(name, usual)\n}\n\n"
          "open class TelegramPresentationTheme : PresentationTheme {\n", 1))


def plates():
    """One flat grey, that of the open chat in the list, wherever Telegram has glass: the owner's word of 25.12.

    TELENOK_GLASS=1 brings the glass back, to lay the two side by side."""
    edit("packages/LoomNative/Sources/LoomNative/Support/System.swift",
         ("ProcessInfo.processInfo.environment[\"TELENOK_PLATES\"] != nil\n", "ProcessInfo.processInfo.environment[\"TELENOK_GLASS\"] == nil\n", 1))
    edit("packages/LoomNative/Sources/LoomNative/Controls/LiquidGlassView.swift",
         ("        return colors.background.blended(", "        if let grey = colors.telenokColor(\"telenokPlate\") {\n            return grey\n        }\n"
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
         # Flat, as the row is: no line around it, or the iPhone's own hairline where the look has it.
         ("        if hasBorder {\n            let borderColor",
          "        if hasBorder, let rim = presentation.colors.telenokColor(\"telenokRim\") {\n"
          "            effectView.layer?.borderColor = rim.cgColor\n            effectView.layer?.borderWidth = rim.alphaComponent > 0 ? System.pixel : 0\n"
          "        } else if hasBorder, forceBlur || !System.telenokPlates {\n            let borderColor", 1))
    # "Online" in the header is on the grey now: the text's accent there, the buttons' own was too dark in the dark theme.
    edit("packages/ChatUI/Sources/ChatUI/ChatHeaderBubblesView.swift",
         ("statusColor: theme.colors.grayText, highlightColor: theme.colors.accent)", "statusColor: theme.colors.grayText, highlightColor: theme.colors.link)", 1),
         ("            let textColor = theme.colors.accent\n            activities.update(with: inputActivities, for: width, theme: theme.activity(key: 4,",
          "            let textColor = theme.colors.link\n            activities.update(with: inputActivities, for: width, theme: theme.activity(key: 2474,", 1))
    edit("packages/ChatListUI/Sources/ChatListUI/PeersListController.swift",
         ("        searchView.searchTheme = .init(theme.colors.background, theme.search.searchImage",
          "        let telenokGrey = telenokLookColor(theme.colors, \"telenokSearch\")\n"
          "        searchView.searchTheme = .init(telenokGrey ?? theme.colors.background, theme.search.searchImage", 1),
         ("        searchView.setBorder(color: theme.colors.border.withAlphaComponent(0.75), width: 1)\n",
          "        searchView.setBorder(color: telenokGrey ?? theme.colors.border.withAlphaComponent(0.75), width: 1)\n", 1),
         # The line under the search is gone, and the head has a ground of its own when the look gives it one.
         ("        borderView.backgroundColor = theme.colors.border\n",
          "        borderView.backgroundColor = telenokLookColor(theme.colors, \"telenokSearch\") == nil ? theme.colors.border : .clear\n"
          "        telenokHeadView.backgroundColor = telenokLookColor(theme.colors, \"telenokHeader\") ?? .clear\n", 1),
         ("    private let forumSeparatorView = View()\n", "    private let forumSeparatorView = View()\n    private let telenokHeadView = View()\n", 1),
         ("        addSubview(backgroundView)\n        addSubview(containerView)\n", "        addSubview(backgroundView)\n        addSubview(telenokHeadView)\n        addSubview(containerView)\n", 1),
         ("        transition.updateAlpha(view: borderView, alpha: state.searchState == .Focus ? 0 : 1)\n",
          "        transition.updateAlpha(view: borderView, alpha: state.searchState == .Focus ? 0 : 1)\n"
          "        transition.updateFrame(view: telenokHeadView, frame: CGRect(origin: .zero, size: CGSize(width: size.width, height: navigationHeight_)))\n", 1))
    lines()


def lines():
    """No light lines: the parts of the window differ by their fill. What does not follow the palette's own line is here."""
    thin = make.look()["dark"]["telenokRim"] != "#ffffff00"
    edit("packages/SidebarUI/Sources/SidebarUI/LeftSidebarController.swift",
         ("        super.updateLocalizationAndTheme(theme: theme)\n        let theme = theme as! TelegramPresentationTheme\n        edit.set(image",
          "        customTint = telenokLookColor((theme as! TelegramPresentationTheme).colors, \"telenokStrip\")\n"
          "        super.updateLocalizationAndTheme(theme: theme)\n        let theme = theme as! TelegramPresentationTheme\n        edit.set(image", 1),
         ("        edit.borderColor = theme.colors.grayIcon.withAlphaComponent(0.1)\n",
          "        edit.borderColor = telenokLookColor(theme.colors, \"telenokRim\") ?? theme.colors.grayIcon.withAlphaComponent(0.1)\n", 1))
    edit("packages/ChatUI/Sources/ChatUI/ChatHeaderController.swift",
         ("        let separatorColor = theme.colors.text.withAlphaComponent(0.05)\n",
          "        let separatorColor = telenokLookColor(theme.colors, \"border\") ?? theme.colors.text.withAlphaComponent(0.05)\n", 1))
    edit("packages/TGUIKit/Sources/Modal.swift",
         ("controller.modalTheme.grayText.withAlphaComponent(0.1).cgColor", "(controller.modalTheme.border.alphaComponent == 0 ? NSColor.clear : controller.modalTheme.grayText.withAlphaComponent(0.1)).cgColor", 1),
         ("        let border = controller.hasBorder && controller.containerBackground != .clear\n",
          "        let border = controller.hasBorder && controller.containerBackground != .clear && controller.modalTheme.border.alphaComponent > 0\n", 1))
    # The list lies flush in the window or as a card with air around it.
    edit("Telegram-Mac/app/ApplicationContext.swift",
         ("            leftController.insets = NSEdgeInsets(top: 8, left: 8, bottom: 8, right: 0)\n",
          "            let air = telenokLookSize(\"listInset\", 8)\n            leftController.insets = NSEdgeInsets(top: air, left: air, bottom: air, right: 0)\n", 1))
    edit("Telegram-Mac/app/MainViewController.swift",
         ("        let radius = MainShellLoomLibrary.shellCornerRadius(compact: compactCorners)\n",
          "        let radius = telenokLookSize(\"listInset\", 8) == 0 ? 0 : MainShellLoomLibrary.shellCornerRadius(compact: compactCorners)\n", 1))
    # A menu: Telegram draws a white line and a black one around it.
    edit(MENU, ("CGColor(gray: 1, alpha: dark ? 0.1 : 0.5)", "CGColor(gray: 1, alpha: dark ? %s : 0)" % ("0.07" if thin else "0"), 1),
         ("CGColor(gray: 0, alpha: dark ? 0.85 : 0.2)", "CGColor(gray: 0, alpha: dark ? 0 : %s)" % ("0.06" if thin else "0"), 1))
    if thin:
        return
    # White lines and rims that no theme rules: in a group call, on a call's card, on a coloured profile, around the small windows of the light theme.
    edit("packages/GroupCallScreenUI/Sources/GroupCallScreenUI/Loom/calls.groupcall.loom",
         ('Rect().background("#ffffff26").frame(height: 0.5)', 'Rect().background("#ffffff00").frame(height: 0.5)', 1), ('.border("#ffffff@0.16", 1)', '.border("#ffffff@0.16", 0)', 1))
    edit("packages/PrivateCallScreen/Sources/Loom/call.peer.loom", ('.border("#ffffff@0.12", 1)', '.border("#ffffff@0.12", 0)', 1))
    edit("packages/PeerInfoUI/Sources/PeerInfoUI/PeerInfoCardAppearance.swift", ("let separator = NSColor.white.withAlphaComponent(0.15)", "let separator = NSColor.clear", 1))
    edit("packages/TGUIKit/Sources/ProgressModal.swift", ("overlay.layer?.borderWidth = colors.isDark ? 0 : System.pixel", "overlay.layer?.borderWidth = 0", 1))
    for name, count in (("AlertsUI/Sources/AlertsUI/Loom/alerts.progress_modal", 2), ("NoticeModals/Sources/NoticeModals/Loom/alerts.call_text_notice", 1), ("NoticeModals/Sources/NoticeModals/Loom/alerts.story_quality_notice", 1)):
        edit("packages/%s.loom" % name, (".border(data.rim, data.isDark ? 0 : data.hairline)", ".border(data.rim, 0)", count))


def rings():
    """The ring of stories as on the iPhone: thicker, with as much air to the picture as the ring is thick, and round ends that leave the same between its parts."""
    edit("packages/AvatarUI/Sources/AvatarUI/AvatarStoryIndicatorComponent.swift",
         ("presentation: PresentationTheme, active: Bool = false, isRoundedRect: Bool? = nil) {\n", "presentation: PresentationTheme, active: Bool = false, isRoundedRect: Bool? = nil, line: CGFloat = 2.0, seenLine: CGFloat = 1.0) {\n", 1),
         ("presentation: PresentationTheme, activeColors: ActiveColors = .default, isRoundedRect: Bool = false) {\n        let hasUnseen = stats.unseenCount > 0\n",
          "presentation: PresentationTheme, activeColors: ActiveColors = .default, isRoundedRect: Bool = false, line: CGFloat = 2.0, seenLine: CGFloat = 1.0) {\n        let hasUnseen = stats.unseenCount > 0\n", 1),
         ("theme: presentation, activeLineWidth: 2.0, inactiveLineWidth: 1.0, counters: .init(totalCount: story.storyCount", "theme: presentation, activeLineWidth: line, inactiveLineWidth: seenLine, counters: .init(totalCount: story.storyCount", 1),
         ("theme: presentation, activeLineWidth: 2.0, inactiveLineWidth: 1.0, counters: .init(totalCount: stats.totalCount", "theme: presentation, activeLineWidth: line, inactiveLineWidth: seenLine, counters: .init(totalCount: stats.totalCount", 1),
         ("                    let spacing: CGFloat = 3.0 * progress\n", "                    let spacing: CGFloat = component.activeLineWidth * 2.0 * progress\n", 1))
    edit("packages/ChatListUI/Sources/ChatListUI/ChatListLoomRowsImages.swift",
         ("AvatarStoryIndicatorComponent(stats: stats, presentation: theme, isRoundedRect: roundedRect)", "AvatarStoryIndicatorComponent(stats: stats, presentation: theme, isRoundedRect: roundedRect, line: 2.33, seenLine: 1.33)", 1))
    edit("packages/ChatListUI/Sources/ChatListUI/ChatListStoriesStrip.swift",
         ("        let side = frame.width - 6 + (1 - progress) * (System.backingScale == 1 ? 2 : 1)\n"
          "        return CGRect(x: floorToScreenPixels((frame.width - side) / 2), y: floorToScreenPixels(3 - (1 - progress) * 0.5), width: side, height: side)\n",
          "        let air = 3 + 1.5 * progress\n        let side = frame.width - air * 2\n"
          "        return CGRect(x: floorToScreenPixels((frame.width - side) / 2), y: floorToScreenPixels(air), width: side, height: side)\n", 1),
         ("            let border = entry.story.hasUnseen ? 1.0 : 1.5\n", "            let border = Double(3 + 1.5 * progress) - (entry.story.hasUnseen ? 1.6 + 0.73 * Double(progress) : 1.33)\n", 1),
         ("avatar.maxY + 3 + 4 * progress", "avatar.maxY + 3 + 5.5 * progress", 1),
         (".init(story: story, presentation: presentation, isRoundedRect: false)", ".init(story: story, presentation: presentation, isRoundedRect: false, line: 1.6 + 0.73 * revealProgress, seenLine: 1.33)", 1),
         ("avatarScale: 44 / StoryComposePullLayer.avatarDiameter", "avatarScale: 41 / StoryComposePullLayer.avatarDiameter", 2),
         ("captionCenterY: avatar.maxY + 13,", "captionCenterY: avatar.maxY + 14.5,", 1))


def saved():
    """What an earlier build wrote down of our own look gives way to today's; a person's own choice stays."""
    edit("packages/ThemeSettings/Sources/ThemeSettings/ThemeSettings.swift",
         ("ColorPaletteNativeCodable.self, forKey: \"palette\")?.value ?? defautlPalette\n",
          "ColorPaletteNativeCodable.self, forKey: \"palette\")?.value.telenokRenewed(cloud: cloudTheme != nil) ?? defautlPalette\n", 1),
         ("        self.wallpapers = try container.decode([LocalWallapper].self, forKey: \"local_wallpapers\")\n",
          "        self.wallpapers = try container.decode([LocalWallapper].self, forKey: \"local_wallpapers\").map { one in\n"
          "            one.cloud != nil ? one : LocalWallapper(name: one.name, accentColor: telenokRenewedAccent(one.accentColor, parent: one.name), wallpaper: one.wallpaper, associated: one.associated, cloud: nil)\n        }\n", 1))


PARAMS = """public func generateWebAppThemeParams(_ presentationTheme: PresentationTheme) -> [String: Any] {
    var params = telegramWebAppThemeParams(presentationTheme)
    let ours = [
        "bg_color": "webBg", "secondary_bg_color": "webSecondaryBg", "section_bg_color": "webSectionBg",
        "header_bg_color": "webHeaderBg", "bottom_bar_bg_color": "webBottomBarBg", "text_color": "webText",
        "hint_color": "webHint", "subtitle_text_color": "webSubtitle", "link_color": "webLink",
        "button_color": "webButton", "button_text_color": "webButtonText", "accent_text_color": "webAccentText",
        "section_header_text_color": "webSectionHeader", "section_separator_color": "webSectionSeparator",
        "destructive_text_color": "webDestructive",
    ]
    for (key, role) in ours {
        if let color = presentationTheme.colors.telenokColor(role) {
            params[key] = Int32(bitPattern: color.rgb)
        }
    }
    return params
}

private func telegramWebAppThemeParams(_ presentationTheme: PresentationTheme) -> [String: Any] {
"""


def windows():
    """A window over the page is one step lighter than the page, as on our iPhone: on black a black window has no edge. Other themes stay as Telegram has them."""
    screen = "packages/InputDataUI/Sources/InputDataUI/LoomScreenController.swift"
    edit(screen,
         ("    private func viewContext(_ base: LoomUIContext) -> LoomUIContext {\n",
          "    /// The colours of a screen that lies in a window over the page. A window of the card's own colour keeps it, and so does a screen with colours of its own, as in a group call.\n"
          "    func telenokRaised(_ base: LoomUIContext) -> LoomUIContext {\n"
          "        let colors = base.theme.colors\n"
          "        guard isModalScreen || hostModal != nil, let field = colors[\"telenokWindowField\"], colors[\"surface\"] == colors[\"telenokField\"],\n"
          "              colors[\"card\"] == colors[\"telenokCard\"], colors[\"background\"] == colors[\"telenokPage\"] else { return base }\n"
          "        var context = base\n"
          "        context.theme.colors[\"surface\"] = field\n"
          "        if (meta[\"modalBackground\"]?.asString ?? \"background\") == \"background\", let ground = colors[\"telenokWindow\"], let row = colors[\"telenokWindowRow\"] {\n"
          "            context.theme.colors[\"background\"] = ground\n"
          "            context.theme.colors[\"groupedBackground\"] = ground\n"
          "            context.theme.colors[\"card\"] = row\n"
          "        }\n"
          "        return context\n"
          "    }\n\n"
          "    private func viewContext(_ base: LoomUIContext) -> LoomUIContext {\n", 1),
         ("        var context = base\n        if let libraries {", "        var context = telenokRaised(base)\n        if let libraries {", 1),
         ("            loomView?.update(theme: environment.refreshTheme())\n", "            loomView?.update(theme: telenokRaised(environment.refreshTheme()))\n", 1))
    edit("packages/InputDataUI/Sources/InputDataUI/LoomModalController.swift",
         ("        var context = chromeScreen.environment.context\n", "        var context = chromeScreen.telenokRaised(chromeScreen.environment.context)\n", 1),
         ("        context.theme.colors[\"background\"] = colors.listBackground.cgColor\n",
          "        if context.theme.colors[\"background\"] == chromeScreen.environment.context.theme.colors[\"background\"] {\n            context.theme.colors[\"background\"] = colors.listBackground.cgColor\n        }\n", 1),
         ("        chromeScreen.environment.context.theme.colors[chromeMeta", "        chromeScreen.telenokRaised(chromeScreen.environment.context).theme.colors[chromeMeta", 1))


def webapp():
    """Mini apps in our theme get the colours of our iPhone, key for key; other themes stay as Telegram has them."""
    edit("packages/WebAppUI/Sources/WebAppUI/WebAppAppearance.swift",
         ("public func generateWebAppThemeParams(_ presentationTheme: PresentationTheme) -> [String: Any] {\n", PARAMS, 1))
    edit("packages/WebAppUI/Sources/WebAppUI/WebpageModalLoomLibrary.swift",
         # The window behind the page.
         ("        let resolvedBackground = state.backgroundColor ?? theme.colors.background\n",
          "        let resolvedBackground = state.backgroundColor ?? theme.colors.telenokColor(\"webWindowBg\") ?? theme.colors.background\n", 1),
         ("        let backgroundToken: String = state.backgroundColor.map(loomHexColor) ?? \"card\"\n",
          "        let backgroundToken: String = state.backgroundColor.map(loomHexColor)\n"
          "            ?? theme.colors.telenokColor(\"webWindowBg\").map(loomHexColor) ?? \"card\"\n", 1),
         # The header by the page's key: the theme's colour, as on the iPhone, not the page's own background.
         ("            if key == \"bg_color\" {\n",
          "            if key == \"bg_color\", let ours = theme.colors.telenokColor(\"webBg\") {\n"
          "                headerColor = ours\n"
          "                headerBackgroundToken = loomHexColor(ours)\n"
          "            } else if key == \"bg_color\" {\n", 1),
         ("                headerColor = theme.colors.listBackground\n                headerBackgroundToken = \"background\"\n",
          "                headerColor = theme.colors.telenokColor(\"webSecondaryBg\") ?? theme.colors.listBackground\n"
          "                headerBackgroundToken = theme.colors.telenokColor(\"webSecondaryBg\").map(loomHexColor) ?? \"background\"\n", 1),
         # The header nobody has coloured: the page's background if it has set one, else ours.
         ("        } else {\n            headerColor = resolvedBackground\n            headerBackgroundToken = state.backgroundColor.map(loomHexColor) ?? \"card\"\n",
          "        } else {\n            headerColor = state.backgroundColor ?? theme.colors.telenokColor(\"webWindowHeader\") ?? theme.colors.background\n"
          "            headerBackgroundToken = state.backgroundColor.map(loomHexColor)\n"
          "                ?? theme.colors.telenokColor(\"webWindowHeader\").map(loomHexColor) ?? \"card\"\n", 1),
         ("        let bottomBarToken: String = state.bottomBarColor.map(loomHexColor) ?? \"track\"\n",
          "        let bottomBarToken: String = state.bottomBarColor.map(loomHexColor)\n"
          "            ?? theme.colors.telenokColor(\"webWindowBottomBar\").map(loomHexColor) ?? \"track\"\n", 1))


def letters():
    """The letters on the avatars in the face of the names beside them: Telegram draws them bold and rounded."""
    edit("packages/LoomNative/Sources/LoomNative/Presentation/ThemeFonts.swift",
         ("        case .avatar:\n"
          "            if #available(macOS 10.15, *), let descriptor = NSFont.boldSystemFont(ofSize: size).fontDescriptor.withDesign(.rounded), "
          "let font = NSFont(descriptor: descriptor, size: size) {\n                return font\n            }\n"
          "            return NSFont(name: \".SFCompactRounded-Semibold\", size: size) ?? .systemFont(ofSize: size, weight: .heavy)\n",
          "        case .avatar:  // A step smaller: this face is wider to the eye.\n"
          "            return .systemFont(ofSize: (size * 1.8).rounded() / 2, weight: .semibold)\n", 1))


def status():
    """The mark in the menu bar is whole, and the count stands beside it: Telegram lays its count over the mark."""
    path = SRC / "packages/ChatListUI/Sources/ChatListUI/GlobalBadgeNode.swift"
    text = path.read_text()
    start = text.index("private func generateStatusBarIcon(_ unreadCount: Int, color: NSColor) -> NSImage {\n")
    if text[start:].count("\n}\n") != 1:
        sys.exit("GlobalBadgeNode.swift: something follows the menu bar's icon")
    path.write_text(text[:start] + STATUS)
    print("edited", path.name)


if __name__ == "__main__":
    palettes()
    screens()
    calls()
    chat()
    plates()
    rings()
    saved()
    windows()
    webapp()
    status()
    letters()
