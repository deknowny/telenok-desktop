#!/usr/bin/env python3
"""After look.py: one page to choose how Telenok looks, in the settings and in the empty window's first tip.

    appearance.py <checkout>
    appearance.py --try grid|preview <folder of looks/make.py>

The page is upstream's own screen of the settings, drawn anew (appearance/*.loom). The empty window shows the same screen in
place of its card, without the settings below the first three. APPEARANCE_LAYOUT=grid|preview says which of the two layouts goes in.
"""
import json
import os
from pathlib import Path
import sys

from apply import HERE, SRC, edit

SETTINGS, WIDGET = "packages/SettingsUI/Sources/SettingsUI/", "packages/WidgetUI/Sources/WidgetUI/"
LAYOUT = os.environ.get("APPEARANCE_LAYOUT", "grid")

CHOICE = """    /// Telenok: what a tile of the page puts on. The colours the tile is painted with are the palette's own.
    enum TelenokChoice {
        case accent(ColorPalette, PaletteAccentColor)
        case local(ColorPalette)
        case cloud(String)
    }

"""

TILES = """        /// Telenok: a tile is a theme as it is, in its own colours.
        func telenokTile(_ id: String, _ title: String, _ colors: ColorPalette, selected: Bool, more: [String: Value] = [:]) -> Value {
            var fields: [String: Value] = [
                "id": .string(id), "title": .string(title), "selected": .bool(selected), "ready": .bool(true),
                "list": argb(colors.background), "chat": argb(colors.chatBackground), "chosen": argb(colors.listSelectionBackground),
                "in": argb(colors.bubbleBackground_incoming), "out": .list(colors.bubbleBackground_outgoing.map(argb)),
                "text": argb(colors.text), "grey": argb(colors.grayText), "outText": argb(colors.textBubble_outgoing), "accent": argb(colors.accent),
            ]
            for (key, value) in more { fields[key] = value }
            return .record(fields)
        }

        /// The themes of the side that is on, light or dark: ours, the same in other colours, the rest of the app's own, the person's own.
        func telenokTiles(_ snapshot: Snapshot, clouds: [TelegramTheme]) -> [Value] {
            let colors = snapshot.appearance.presentation.colors, current = snapshot.appearance.presentation.cloudTheme
            let base = colors.isDark ? nightAccentPalette : dayClassicPalette
            var choices: [String: TelenokChoice] = ["ours": .accent(base, PaletteAccentColor(base.basicAccent))]
            let ours = current == nil && colors.telenokOurs
            // The column of chats is darker than the cards of the settings, and only in our own look.
            let column = TelenokLook.shared.loom(dark: base.isDark)["telenokColumn"] ?? base.background
            var tiles = [telenokTile("ours", "Rum Highlight", base, selected: ours, more: ["list": argb(column)])]
            var known = ours
            for (i, accent) in base.accentList.enumerated().dropFirst() {
                let palette = base.withAccentColor(accent)
                let selected = !known && current == nil && colors.parent == base.parent && colors.accent.argb == palette.accent.argb
                known = known || selected
                choices["a\\(i)"] = .accent(base, accent)
                tiles.append(telenokTile("a\\(i)", "", palette, selected: selected, more: ["hsb": hsb(accent.accent)]))
            }
            if !known, current == nil, colors.parent == base.parent {
                tiles.insert(telenokTile("own", "", colors, selected: true, more: ["own": .bool(true)]), at: 1)
            }
            for palette in colors.isDark ? [systemPalette, monochromeDarkPalette] : [whitePalette, monochromePalette] {
                var palette = palette
                if let accent = snapshot.settings.accents.first(where: { $0.name == palette.parent && $0.cloud == nil }), accent.color.accent != palette.basicAccent {
                    palette = palette.withAccentColor(accent.color)
                }
                choices[palette.name] = .local(palette)
                tiles.append(telenokTile(palette.name, "", palette, selected: current == nil && colors.parent == palette.parent))
            }
            for cloud in clouds {
                let key = cloudKey(cloud), selected = current?.id == cloud.id
                var palette: ColorPalette?
                if case let .cloud(_, cached)? = thumbnails.installSource(key) { palette = cached?.palette }
                if selected { palette = colors }
                if let palette {
                    guard palette.isDark == colors.isDark else { continue }
                    choices[key] = .cloud(key)
                    tiles.append(telenokTile(key, cloud.title, palette, selected: selected, more: ["cloud": .bool(true), "creator": .bool(cloud.isCreator)]))
                } else if cloud.file != nil || cloud.effectiveSettings(isDark: colors.isDark) != nil {
                    tiles.append(telenokTile(key, cloud.title, colors, selected: false, more: ["cloud": .bool(true), "ready": .bool(false)]))
                }
            }
            holder.telenokChoices = choices
            return tiles
        }

"""

ACTIONS = """        /// Telenok: the theme goes on at once. The side does not change, so the choice of the system's own time stays as it was.
        func telenokNight(_ palette: ColorPalette, cloud: DefaultCloudTheme? = nil) {
            guard palette.isDark else { return }
            _ = updateAutoNightSettingsInteractively(accountManager: accountManager) {
                $0.withUpdatedTheme(DefaultTheme(local: palette.parent, cloud: cloud))
            }.start()
        }

        libraries.implementAction("appearance.pickLook") { args, _ in
            guard let id = args.first?.text, let choice = holder.telenokChoices[id] else { return }
            switch choice {
            case let .accent(base, accent):
                telenokNight(base)
                updateTheme { settings in
                    var settings = settings
                    if settings.palette.parent != base.parent || settings.cloudTheme != nil {
                        settings = settings.withUpdatedPalette(base).withUpdatedCloudTheme(nil).installDefaultWallpaper()
                    }
                    return settings.withUpdatedAccentColor(accent).withUpdatedDefaultIsDark(base.isDark).withSavedAssociatedTheme()
                }
            case let .local(palette):
                if palette.parent.isMonochrome {
                    MonochromeThemeIntroStore.markTried()
                }
                telenokNight(palette)
                apply(.local(palette))
            case let .cloud(key):
                guard let source = thumbnails.installSource(key) else { return }
                if case let .cloud(theme, cached?) = source {
                    telenokNight(cached.palette, cloud: DefaultCloudTheme(cloud: theme, palette: cached.palette, wallpaper: AssociatedWallpaper(cloud: cached.cloudWallpaper, wallpaper: cached.wallpaper)))
                }
                apply(source)
            }
        }

        libraries.implementAction("appearance.mode") { args, _ in
            let mode = args.first?.text ?? ""
            guard ["system", "dark", "light"].contains(mode) else { return }
            if mode == "system" {
                sendThemeModeSystem()
            } else if theme.colors.isDark != (mode == "dark") {
                applyDarkModeToggle(context: context, disableAutoNight: true)
                return
            }
            _ = updateAutoNightSettingsInteractively(accountManager: accountManager) {
                $0.withUpdatedSchedule(nil).withUpdatedSystemBased(mode == "system")
            }.start()
        }

"""


# How high and how wide the first tip is; the sizes of the look's file may say otherwise, to try it without a build.
TIP = {"grid": (404, 600), "preview": (460, 620)}
PLACE = """    private var controller: ViewController?

    /// Telenok: the tip that is the page of the settings; the others are cards of 320.
    var telenokPage: ViewController?

    /// The tips stand in the middle of the window, under its round button, and theirs stay in one place whatever the tip.
    private func telenokRoom() -> NSRect {
        let under: CGFloat = 12 + 32 + 12
        let height = min(TelenokLook.shared.size("tipHeight", %d), max(320, frame.height - 56 - under))
        let free = max(0, frame.height - height - under)
        return NSMakeRect(0, max(min(56, free), floor(free / 2)), frame.width, height)
    }

    private func place(_ controller: ViewController) {
        let room = telenokRoom()
        let size = controller === telenokPage ? NSMakeSize(min(TelenokLook.shared.size("tipWidth", %d), max(320, room.width - 24)), room.height) : NSMakeSize(320, 320)
        controller.view.frame = NSMakeRect(floor((room.width - size.width) / 2), floor((room.height - size.height) / 2), size.width, size.height)
    }
""" % TIP[LAYOUT]

BUTTONS = ("""        if let prev = prev {
            prev.setFrameOrigin(NSMakePoint(controller.frame.minX, documentView.frame.maxY + 10))
        }
        if let next = next {
            next.setFrameOrigin(NSMakePoint(controller.frame.maxX - next.frame.width, documentView.frame.maxY + 10))
        }
""", """        let wide = (prev?.frame.width ?? 0) + 8 + (next?.frame.width ?? 0)
        let left = floor((frame.width - wide) / 2)
        if let prev = prev {
            prev.setFrameOrigin(NSMakePoint(left, documentView.frame.maxY + 12))
        }
        if let next = next {
            next.setFrameOrigin(NSMakePoint(left + wide - next.frame.width, documentView.frame.maxY + 12))
        }
""")


def library():
    """What the page asks of the app: the tiles, the choice of one, the light or dark side."""
    edit("packages/LoomTelegram/Sources/LoomTelegram/Resources/TelegramLibraries.json",
         ('      {"name": "bubbles","parameters": ["on"],"kind": "action","access": "app","summary": "Sets the bubbles chat mode."},\n',
          '      {"name": "bubbles","parameters": ["on"],"kind": "action","access": "app","summary": "Sets the bubbles chat mode."},\n'
          '      {"name": "pickLook","parameters": ["id"],"kind": "action","access": "app","summary": "Puts on the theme of a tile, on the side that is on."},\n'
          '      {"name": "mode","parameters": ["mode"],"kind": "action","access": "app","summary": "Turns to the light side, the dark one, or the system\'s own (light, dark or system)."},\n', 1))
    edit(SETTINGS + "AppAppearanceLoomLibrary.swift",
         ("    private final class Holder {\n", CHOICE + "    private final class Holder {\n        var telenokChoices: [String: TelenokChoice] = [:]\n", 1),
         ("        func record(_ snapshot: Snapshot) -> Value {\n", TILES + "        func record(_ snapshot: Snapshot) -> Value {\n", 1),
         ("            thumbnails.update(sources, presentation: presentation)\n",
          "            for cloud in cloudThemes where cloud.settings != nil {\n                sources.append((cloudKey(cloud), .cloud(cloud)))\n                clouds[cloudKey(cloud)] = cloud\n            }\n"
          "            thumbnails.update(sources, presentation: presentation)\n            let painted = telenokTiles(snapshot, clouds: cloudThemes)\n", 1),
         ('                "preview": .int(holder.previewRevision),\n',
          '                "preview": .int(holder.previewRevision),\n                "tiles": .list(painted),\n'
          '                "look": telenokTile("look", "", colors, selected: true),\n', 1),
         ('        libraries.implementAction("appearance.toggleDark") {', ACTIONS + '        libraries.implementAction("appearance.toggleDark") {', 1))
    edit(SETTINGS + "AppAppearanceViewController.swift",
         ("focusOnItemTag: ThemeSettingsEntryTag? = nil) -> ViewController? {", "focusOnItemTag: ThemeSettingsEntryTag? = nil, tip: Bool = false) -> ViewController? {", 1),
         ('state: ["focus": .string(focusOnItemTag?.rawValue ?? "")]', 'state: ["focus": .string(focusOnItemTag?.rawValue ?? ""), "tip": .bool(tip)]', 1),
         ("    return LoomScreens.make(settingsLoomScreen", "    let controller = LoomScreens.make(settingsLoomScreen", 1),
         ("images: library.images)\n", "images: library.images)\n    if tip {\n        (controller as? LoomScreenController)?.isEmbeddedPage = true\n    }\n    return controller\n", 1),
         ("import LoomCore\n", "import LoomCore\nimport LoomUI\n", 1))


def tip():
    """The empty window's first tip is that page itself; the cards beside it lose their rims."""
    edit(WIDGET + "WidgetLoomScreens.swift",
         ("public extension AppAction where Input == (Bool, ColorPalette, ThemeSource)",
          "public extension AppAction where Input == Void, Output == ViewController? {\n"
          '    static var telenokAppearanceTip: Self { .init("telenok.appearanceTip") }\n}\n\n'
          "public extension AppAction where Input == (Bool, ColorPalette, ThemeSource)", 1))
    edit("Telegram-Mac/packages-integration/hooks/AppActionsInstall.swift",
         ("    AppActions.register(.widgetOpenAppearance) { context, _ in\n",
          "    AppActions.register(.telenokAppearanceTip) { context, _ in\n        AppAppearanceViewController(context: context, tip: true)\n    }\n"
          "    AppActions.register(.widgetOpenAppearance) { context, _ in\n", 1))
    # The first tip takes the room the window has, the others stay as large as they were.
    edit(WIDGET + "WidgetController.swift",
         ("        if let appearance = WidgetAppearanceController(context) {\n",
          "        if let appearance = AppActions.perform(.telenokAppearanceTip, context) ?? nil {\n", 1),
         ("            controllers.append(appearance)\n", "            controllers.append(appearance)\n            genericView.telenokPage = appearance\n", 1),
         ("    private var controller: ViewController?\n", PLACE, 1),
         # The next tip chose Telegram's own planes for the Dock; the settings offer none either (dock_icons in apply.py).
         ("        #if BETA || STABLE\n        if let appIcon = WidgetAppIconController(context) {\n", "        #if false\n        if let appIcon = WidgetAppIconController(context) {\n", 1),
         ("controller.view.centerX(y: 0)", "place(controller)", 2),
         ("        documentView.frame = NSMakeRect(0, 0, frame.width, 320)\n", "        documentView.frame = telenokRoom()\n", 1),
         (BUTTONS[0], BUTTONS[1], 1),
         ("cornerRadius: 20, hasShadow: true, hasBorder: true, tintAlpha: 0.4)", "cornerRadius: 20, hasShadow: false, hasBorder: false, tintAlpha: 0.4)", 1),
         ("import Localization\n", "import Localization\nimport ColorPalette\n", 1))
    edit(WIDGET + "Loom/widget.emptychat.loom",
         ('Media("widgetEmptyChat:carousel").id("tipsCarousel").frame(height: 370).fillWidth()', 'Media("widgetEmptyChat:carousel").id("tipsCarousel").fillWidth().fillHeight()', 1))
    # The other tips are chosen from in the same way: a fill, no rim and no picture beside the word.
    plate = '.background("telenokTip").cornerRadius(20, curve: "continuous")'
    edit(WIDGET + "Loom/widget.stickers.loom",
         (".glass(radius: 20, shadow: true, border: true, tintAlpha: 1, forceBlur: true)", plate, 1),
         ('            Image("widgetStickers." + icon + (selected ? ".active" : ""))\n', "", 1),
         ('.color(selected ? "accent" : "text")', '.color(selected ? "accentText" : "text")', 1),
         ('.background(.surface).cornerRadius(15).border(selected ? "accent" : "separator", selected ? 1.66 : 1)', '.background(selected ? "accentSelect" : "secondary@0.14").cornerRadius(15)', 1))
    edit(WIDGET + "Loom/widget.recentpeers.loom",
         (".glass(radius: 20, tintAlpha: 1, shadow: true, border: true, forceBlur: true)", plate, 1),
         ('        Image("icon.widgetPeers." + tab.id + (selected ? ".active" : "")).frame(width: 20, height: 20)\n', "", 1),
         ('.color(selected ? "accent" : "text")', '.color(selected ? "accentText" : "text")', 1),
         ('    .background(data.monochrome && selected ? "track" : "surface")\n', '    .background(selected ? "accentSelect" : "secondary@0.14")\n', 1),
         ('    .border(selected ? "accent" : "separator", selected ? (data.monochrome ? 1.5 : 1.66) : (data.bubbled ? 0 : 1), opacity: data.monochrome && selected ? 0.65 : 1)\n', "", 1))


def colours():
    # In Telegram's own dark themes the field has nearly the colour of the chat under it: there the cards of the empty window are those of the settings.
    edit("Telegram-Mac/packages-integration/hooks/LoomUIContextExtensions.swift",
         ("] { cg[k] = cg[v] }\n        }\n", '] { cg[k] = cg[v] }\n        }\n        cg["telenokTip"] = cg[colors.isDark ? "card" : "surface"]\n', 1))
    # A switch took the accent once, when its page opened, and kept it after another theme was chosen on that very page.
    edit("Telegram-Mac/packages-integration/hooks/LoomUIInstall.swift",
         ("            if switchView.presentation != appearance { switchView.presentation = appearance }\n        }\n        let on = style.value != 0\n",
          "            if switchView.presentation != appearance { switchView.presentation = appearance }\n"
          "        } else if switchView.presentation != SwitchViewAppearance(theme: presentation) {\n"
          "            switchView.presentation = SwitchViewAppearance(theme: presentation)\n        }\n        let on = style.value != 0\n", 1))


def page(layout):
    return "".join((HERE / "appearance" / (one + ".loom")).read_text() for one in ("head", layout, "tail"))


def tried(layout, folder):
    """A layout put into a folder made by looks/make.py, for a Debug build that reads files."""
    look = json.loads((folder / "look.json").read_text())
    text = page(layout)
    # What the stored build does not have yet and the next one does: some words, and the colours of our column and of the green theme's messages.
    words, column = json.loads((HERE / "words.json").read_text()), look["loom"]
    russian = 'l10n("Telenok.Look.Pink") == "%s"' % words["Telenok.Look.Pink"][0]
    for old, new in (("Out(colors: t.out,", 'Out(colors: t.id == "a1" && !data.dark ? [%d] : t.out,' % 0xFFDCF8C6),
                     ('l10n("Telenok.Look." + hueName(t.hsb))', "(%s l10n(\"Telenok.Look.\" + hueName(t.hsb)))" % "".join(
                         'hueName(t.hsb) == "%s" ? (%s ? "%s" : "%s") :' % (one, russian, *words["Telenok.Look." + one]) for one in ("Emerald", "Raspberry"))),
                     ("background(rgba(t.list))", 'background(t.id == "ours" ? (data.dark ? "%s" : "%s") : rgba(t.list))' % (column["dark"]["telenokColumn"], column["light"]["telenokColumn"]))):
        if text.count(old) != (2 if "t.out" in old else 1):
            sys.exit("%s: %d in the page" % (old, text.count(old)))
        text = text.replace(old, new)
    new = json.loads((HERE / "words-new.json").read_text())
    for key, two in (words | {key: (one, None) for key, one in new.items()}).items():
        if key.startswith(("Appearance.Settings.Font", "Appearance.Settings.Monochrome")):
            text = text.replace('l10n("%s")' % key, '(%s ? "%s" : %s)' % (russian, two[0], 'l10n("%s")' % key if two[1] is None else '"%s"' % two[1]))
    (folder / "screens/settings.appearance.loom").write_text(text)
    look["sizes"].update(zip(("tipHeight", "tipWidth"), TIP[layout]))
    (folder / "look.json").write_text(json.dumps(look, indent=1))


def screens():
    (SRC / (SETTINGS + "Loom/settings.appearance.loom")).write_text(page(LAYOUT))
    # Upstream's own checks of the page it had.
    for name in ("test.loom", "mock.json"):
        (SRC / (SETTINGS + "Loom/settings.appearance." + name)).unlink()


if __name__ == "__main__":
    if LAYOUT not in ("grid", "preview"):
        sys.exit("APPEARANCE_LAYOUT is grid or preview")
    if sys.argv[1] == "--try":
        tried(sys.argv[2], Path(sys.argv[3]))
        sys.exit()
    library()
    tip()
    colours()
    screens()
