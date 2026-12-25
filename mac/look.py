#!/usr/bin/env python3
"""After apply.py, for the build of looks only, never for people: colours and sizes come from a file at the start.

    look.py <checkout>

TELENOK_LOOK=<json> is {"light": {role: "#rrggbb[aa]"}, "dark": {...}, "loom": {"light": {token: colour}, "dark": {...}},
"sizes": {name: number}}. Without the file the app is as apply.py left it. The screens themselves come from
TG_LOOM_OVERRIDES=<directory>, which a Debug build of upstream reads already.
"""
import re
import sys

import apply
from apply import SRC, edit

LOOK = """
/// Telenok: the looks laid side by side; their colours and sizes come from a file.
public final class TelenokLook: @unchecked Sendable {
    public static let shared = TelenokLook()
    private let values: [String: Any]
    public let on: Bool

    private init() {
        let path = ProcessInfo.processInfo.environment["TELENOK_LOOK"] ?? ""
        let data = FileManager.default.contents(atPath: path) ?? Data()
        values = ((try? JSONSerialization.jsonObject(with: data)) as? [String: Any]) ?? [:]
        on = !values.isEmpty
        if !path.isEmpty {
            fputs("look \\(path) \\(on ? "read" : "NOT READ")\\n", stderr)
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
    (SRC / path).write_text(text + LOOK)
    edit(path,
         ("            return monochromeGray(isDark ? 0.38 : 0.91)\n        }\n        return accentSelect\n",
          "            return monochromeGray(isDark ? 0.38 : 0.91)\n        }\n"
          "        return TelenokLook.shared.color(\"listSelectionBackground\", dark: isDark) ?? accentSelect\n", 1),
         ("        return parent.isMonochrome ? text : underSelectedColor\n",
          "        return TelenokLook.shared.color(\"listSelectionText\", dark: isDark) ?? (parent.isMonochrome ? text : underSelectedColor)\n", 1),
         ("        return parent.isMonochrome ? darkGrayText : underSelectedColor\n",
          "        return TelenokLook.shared.color(\"listSelectionGrayText\", dark: isDark) ?? (parent.isMonochrome ? darkGrayText : underSelectedColor)\n", 1),
         ("    public var hasSubtleListSelection: Bool {\n        return parent.isMonochrome\n",
          "    public var hasSubtleListSelection: Bool {\n        return parent.isMonochrome || TelenokLook.shared.on\n", 1))


def screens():
    edit("Telegram-Mac/packages-integration/hooks/LoomUIContextExtensions.swift",
         ("        for (k, v) in map { cg[k] = v.cgColor }\n",
          "        for (k, v) in map { cg[k] = v.cgColor }\n"
          "        for (k, v) in TelenokLook.shared.loom(dark: colors.isDark) { cg[k] = v.cgColor }\n", 1))


def chat():
    """One even colour behind the messages; dates in colours of their own."""
    edit("packages/TelegramTheme/Sources/TelegramTheme/TelegramPresentationTheme.swift",
         ("    #if !SHARE\n    var backgroundMode: TableBackgroundMode\n",
          "    #if !SHARE\n    if let even = TelenokLook.shared.color(\"wallpaper\", dark: palette.isDark) {\n"
          "        return .color(color: even)\n    }\n    var backgroundMode: TableBackgroundMode\n", 1),
         ("        if let value = _chatServiceItemColor {\n            return value\n        } else {\n",
          "        if let value = _chatServiceItemColor {\n            return value\n"
          "        } else if let value = TelenokLook.shared.color(\"service\", dark: colors.isDark) {\n            return value\n"
          "        } else {\n", 1),
         ("        if let value = _chatServiceItemTextColor {\n            return value\n        } else {\n",
          "        if let value = _chatServiceItemTextColor {\n            return value\n"
          "        } else if let value = TelenokLook.shared.color(\"serviceText\", dark: colors.isDark) {\n            return value\n"
          "        } else {\n", 1),
         ("    open var hasWallpaper: Bool {\n        if !self.bubbled {\n",
          "    open var hasWallpaper: Bool {\n        if !self.bubbled || TelenokLook.shared.color(\"wallpaper\", dark: colors.isDark) != nil {\n", 1),
         ("open class TelegramPresentationTheme : PresentationTheme {\n",
          "/// Telenok: a size of the look, for the modules that do not see the palette's own.\n"
          "public func telenokLookSize(_ name: String, _ usual: CGFloat) -> CGFloat {\n"
          "    return TelenokLook.shared.size(name, usual)\n}\n\n"
          "open class TelegramPresentationTheme : PresentationTheme {\n", 1))


def rows():
    edit("packages/ChatListUI/Sources/ChatListUI/ChatListRowItem.swift",
         ("        case .chat, .savedMessages:\n            return 70\n        case .topic:\n            return 53 +",
          "        case .chat, .savedMessages:\n            return telenokLookSize(\"row\", 70)\n        case .topic:\n            return 53 +", 1))
    edit("packages/ChatListUI/Sources/ChatListUI/ChatListLoomRowsCache.swift",
         ("    static let rowHeight: CGFloat = 70\n", "    static let rowHeight: CGFloat = telenokLookSize(\"row\", 70)\n", 1))


def column():
    """The list's column: how far from the window's edge, how round, and the system's own see-through sidebar under it."""
    edit("Telegram-Mac/app/ApplicationContext.swift",
         ("            leftController.insets = NSEdgeInsets(top: 8, left: 8, bottom: 8, right: 0)\n",
          "            let edge = telenokLookSize(\"edge\", 8)\n"
          "            leftController.insets = NSEdgeInsets(top: edge, left: edge, bottom: edge, right: 0)\n", 1))
    edit("Telegram-Mac/app/MainViewController.swift",
         ("        let radius = MainShellLoomLibrary.shellCornerRadius(compact: compactCorners)\n",
          "        let usual = MainShellLoomLibrary.shellCornerRadius(compact: compactCorners)\n"
          "        let radius = compactCorners ? usual : telenokLookSize(\"corner\", usual)\n"
          "        telenokSidebar?.maskImage = MainController_View.telenokMask(radius)\n", 1),
         ("    private var backdrop: MainShellBackdrop?\n",
          "    private var backdrop: MainShellBackdrop?\n    private var telenokSidebar: NSVisualEffectView?\n\n"
          "    private static func telenokMask(_ radius: CGFloat) -> NSImage? {\n        guard radius > 0 else {\n            return nil\n        }\n"
          "        let side = radius * 2 + 1\n"
          "        let image = NSImage(size: NSSize(width: side, height: side), flipped: false) { rect in\n"
          "            NSColor.black.setFill()\n            NSBezierPath(roundedRect: rect, xRadius: radius, yRadius: radius).fill()\n"
          "            return true\n        }\n"
          "        image.capInsets = NSEdgeInsets(top: radius, left: radius, bottom: radius, right: radius)\n"
          "        image.resizingMode = .stretch\n        return image\n    }\n", 1),
         ("        self.backdrop = backdrop\n",
          "        self.backdrop = backdrop\n"
          "        if telenokLookSize(\"sidebar\", 0) > 0 {\n"
          "            let sidebar = NSVisualEffectView(frame: bounds)\n            sidebar.material = .sidebar\n"
          "            sidebar.blendingMode = .behindWindow\n            sidebar.state = .active\n"
          "            addSubview(sidebar, positioned: .below, relativeTo: backdrop)\n            telenokSidebar = sidebar\n        }\n", 1),
         ("            transition.updateFrame(view: backdrop, frame: CGRect(origin: .zero, size: size))\n",
          "            transition.updateFrame(view: backdrop, frame: CGRect(origin: .zero, size: size))\n"
          "            telenokSidebar?.frame = CGRect(origin: .zero, size: size)\n", 1))


if __name__ == "__main__":
    palettes()
    screens()
    chat()
    rows()
    column()
