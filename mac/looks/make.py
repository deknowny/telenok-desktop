#!/usr/bin/env python3
"""The looks laid side by side: make.py <upstream's screens> <out> writes out/<look>/look.json and out/<look>/screens.

calm: Windows' colours and rows, our bar of tabs. warm: the same in cream and brown. bold: the system's see-through
sidebar up to the window's edge, a flat header, own messages in full violet.
<upstream's screens> holds chatlist.list.loom, main.tabbar.loom, main.shell.loom and chat.header.stack.loom of 46a3378ec0.
"""
import json
from pathlib import Path
import re
import sys

COOL = {
    "light": {"column": "#f7f7f9", "chat": "#ffffff", "field": "#f0f0f4", "line": "#e6e6eb", "text": "#1f1f24", "grey": "#666670",
              "selected": "#e7e7ed", "selectedGrey": "#5f5f69", "hover": "#efeff3", "badge": "#6a66a0", "muted": "#70707a",
              "accent": "#5b5788", "fill": "#6a66a0", "in": "#f0f0f4", "inGrey": "#666670", "out": "#e4e2f2", "outText": "#1f1f24",
              "outGrey": "#5b5875", "ticks": "#565094", "date": "#f4f4f7", "dateText": "#5f5f69", "pressed": "#d3d0e6",
              "bar": "#ffffff", "barLine": "#44447a29", "shadow": "#44447a", "online": "#3f9a48"},
    "dark": {"column": "#1c1c20", "chat": "#18181b", "field": "#26262b", "line": "#27272d", "text": "#e4e4e9", "grey": "#9d9da7",
             "selected": "#2b2b32", "selectedGrey": "#a9a9b3", "hover": "#232328", "badge": "#5f5b8c", "muted": "#3b3b44",
             "accent": "#b4b0dc", "fill": "#67648c", "in": "#2a2a30", "inGrey": "#a3a3ad", "out": "#353347", "outText": "#ecebf3",
             "outGrey": "#b1afc4", "ticks": "#ffffffe5", "date": "#212126", "dateText": "#a9a9b3", "pressed": "#4a4866",
             "bar": "#26262b", "barLine": "#ffffff0e", "shadow": "#09090f", "online": "#6fbf73"}}
WARM = {
    "light": {**COOL["light"], "column": "#f6f1ea", "chat": "#fffdf9", "field": "#f3ede4", "line": "#e8e0d4", "text": "#2a231c",
              "grey": "#75695c", "selected": "#e9dfd1", "selectedGrey": "#655a4e", "hover": "#f0e9df", "badge": "#a5583a", "muted": "#85786a",
              "accent": "#98502f", "fill": "#a5583a", "in": "#f3ede4", "inGrey": "#75695c", "out": "#f3dccb", "outText": "#2a231c",
              "outGrey": "#7d5b47", "ticks": "#98502f", "date": "#f6f1ea", "dateText": "#655a4e", "pressed": "#ecd0bb",
              "bar": "#fffdf9", "barLine": "#5a3a2229", "shadow": "#5a3a22"},
    "dark": {**COOL["dark"], "column": "#221e1a", "chat": "#1c1916", "field": "#2e2924", "line": "#2f2a25", "text": "#ece5dc",
             "grey": "#a99d90", "selected": "#342e28", "selectedGrey": "#b8ac9f", "hover": "#2a2520", "badge": "#a5603f", "muted": "#4a423a",
             "accent": "#e3a584", "fill": "#a5603f", "in": "#302b26", "inGrey": "#a99d90", "out": "#4b3428", "outText": "#f5ebe2",
             "outGrey": "#c9ae9d", "ticks": "#e3a584", "date": "#26221e", "dateText": "#b8ac9f", "pressed": "#5c4334",
             "bar": "#2e2924", "shadow": "#140d08"}}
# Greys a step stronger than on an even column: the wallpaper shows through under them.
BOLD = {
    "light": {**COOL["light"], "grey": "#4b4b54", "selectedGrey": "#45454e", "selected": "#dcdce5", "out": "#6a66a0", "outText": "#ffffff",
              "outGrey": "#e9e7f5", "ticks": "#ffffff"},
    "dark": {**COOL["dark"], "grey": "#b9b9c3", "selectedGrey": "#c4c4cd", "selected": "#34343d", "out": "#5f5b8c", "outText": "#ffffff",
             "outGrey": "#dedcee", "ticks": "#ffffff"}}
LOOKS = {"calm": (COOL, {"row": 54, "avatar": 40}), "warm": (WARM, {"row": 60, "avatar": 44}),
         "bold": (BOLD, {"row": 60, "avatar": 44, "edge": 0, "corner": 0, "sidebar": 1})}
ROLES = {
    "column": "background grayUI", "chat": "chatBackground wallpaper", "field": "grayBackground grayForeground",
    "line": "border", "text": "text indicatorColor listSelectionText textBubble_incoming chatReplyTextEnabled chatReplyTextEnabledBubble_incoming "
    "monospacedPre monospacedCode monospacedPreBubble_incoming monospacedCodeBubble_incoming",
    "grey": "grayText darkGrayText grayIcon listGrayText chatReplyTextDisabled waveformBackground", "selected": "listSelectionBackground",
    "selectedGrey": "listSelectionGrayText", "hover": "grayHighlight listBackground selectMessage selectMessageBubble", "badge": "badge", "muted": "badgeMuted",
    "accent": "link accent basicAccent accentIcon linkBubble_incoming webPreviewActivity webPreviewActivityBubble_incoming chatReplyTitle "
    "chatReplyTitleBubble_incoming waveformForeground waveformForegroundBubble_incoming focusAnimationColor premium",
    "fill": "accentSelect fileActivityBackground fileActivityBackgroundBubble_incoming revealAction_accent_background revealAction_neutral1_background",
    "in": "bubbleBackground_incoming bubbleBorder_incoming", "out": "bubbleBackground_outgoing bubbleBorder_outgoing fileActivityForegroundBubble_outgoing",
    "inGrey": "grayTextBubble_incoming grayIconBubble_incoming accentIconBubble_incoming chatReplyTextDisabledBubble_incoming waveformBackgroundBubble_incoming",
    "outText": "textBubble_outgoing chatReplyTextEnabledBubble_outgoing monospacedPreBubble_outgoing monospacedCodeBubble_outgoing",
    "outGrey": "grayTextBubble_outgoing grayIconBubble_outgoing chatReplyTextDisabledBubble_outgoing waveformBackgroundBubble_outgoing",
    "ticks": "accentIconBubble_outgoing linkBubble_outgoing chatReplyTitleBubble_outgoing webPreviewActivityBubble_outgoing "
    "fileActivityBackgroundBubble_outgoing waveformForegroundBubble_outgoing",
    "pressed": "selectText selectTextBubble_incoming selectTextBubble_outgoing bubbleBackgroundHighlight_incoming bubbleBackgroundHighlight_outgoing",
    "date": "service", "dateText": "serviceText chatDateText", "online": "greenUI"}
# Tokens for the screens below, under names that nothing on these screens uses.
TOKENS = {"column": "background", "chat": "chartLightBlue", "bar": "chartBlue", "barLine": "chartGreen", "accent": "indigo", "shadow": "teal",
          "badge": "chatBadgeSelected"}


def replace(text, *pairs):
    for old, new, count in pairs:
        found = text.count(old)
        if found != count:
            sys.exit("expected %d of %r, found %d" % (count, old[:80], found))
        text = text.replace(old, new)
    return text


def rows(text, high, face, strip):
    """Rows as high as on Windows: one line of text, no lines between the chats, a quiet plate under the open one."""
    side, top, back = 10 + face + 12, (high - face) // 2, 70 - (10 + face + 12)
    # The plate under the open chat is quiet, so its icons are the ordinary ones.
    text, icons = re.subn(r'Image\(active \? "(icon\.\w+?)Active" : "\1"\)', r'Image("\1")', text)
    if icons != 9:
        sys.exit("the row's icons: %d" % icons)
    plate = ("else if active || lit || menuHighlighted(chat) {\n            HStack(spacing: 0) { Spacer() }.frame(height: %d).fillWidth()"
             ".background(rowPlateFill(active, lit)).cornerRadius(9, curve: \"continuous\").margin(leading: 6, top: 2, trailing: 6).transition(\"none\")\n        }"
             % (high - 4))
    if strip:
        plate += ('\n        if active && full { Rect().frame(width: 3, height: %d).background("indigo").cornerRadius(1.5).margin(leading: 6, top: 16)'
                  '.accessibility(role: "none") }' % (high - 32))
    return replace(
        text,
        ("else if active || lit || menuHighlighted(chat) { ChatListRowHighlight(fill: rowPlateFill(active, lit)) }", plate, 1),
        ("            else { Image(chat.avatar).frame(width: 50, height: 50).margin(leading: 10, top: 10).id(\"avatar-\" + chat.id) }",
         "            else { Image(chat.avatar).frame(width: %d, height: %d).margin(leading: %d, top: %d).id(\"avatar-\" + chat.id) }"
         % (face, face, 14 if strip else 10, top), 1),
        ("Image(active ? chat.state + \"Active\" : chat.state)", "Image(chat.state)", 1),
        ('let onlineIcon = active ? "icon.chatListOnlineActive" : "icon.chatListOnline"', 'let onlineIcon = "icon.chatListOnline"', 1),
        (".margin(leading: 45, top: 48).id(\"folder-drag-mark-online-\"",
         ".margin(leading: %d, top: %d).id(\"folder-drag-mark-online-\"" % (face - 3 + (4 if strip else 0), top + face - 13), 1),
        ("lines: hasSender ? 1 : 2)", "lines: 1)", 1), ("        if hasTags {\n            HStack(spacing: 3,", "        if hasTags || hasSender {\n            HStack(spacing: 3,", 1),
        ("                }.frame(height: 32).fillWidth()\n            }.padding(leading: chat.inset, top: 8, trailing: 7)",
         "                }.frame(height: 18).fillWidth()\n            }.padding(leading: chat.inset - %d, top: %d, trailing: 10)"
         % (back - (4 if strip else 0), (high - 37) // 2), 1),
        ("if !active && !lit && !edge && !selectedRow && chat.id != revealing {", "if false && chat.id != revealing {", 1),
        ("            ChatFocusPulse(height: 70).fillWidth()", "            ChatFocusPulse(height: %d).fillWidth()" % high, 1),
        ("    }.frame(height: 70).fillWidth()\n", "    }.frame(height: %d).fillWidth()\n" % high, 1),
        ("Text(text).font(size: 11, weight: .medium).smoothFonts(smoothText).color(ink)", "Text(text).font(size: 11, weight: .bold).color(\"white\")", 1),
        (".pixelCenter(\"round\").frame(minWidth: 20, height: 20).background(fill).cornerRadius(10, curve: \"drawn\")",
         ".pixelCenter(\"round\").frame(minWidth: 18, height: 18).background(fill).cornerRadius(9)", 1))


CAPSULE = '''        HStack(spacing: 0) {
            HStack(spacing: 4, alignment: .center) {
                for i in barTabs() key tabs[i].key {
                    if i == count(tabs) - 2 {
                        HStack(spacing: 6, alignment: .center) {
                            if tabs[i].icon == "lottie" {
                                Media(tabs[i].lottie).frame(width: 34, height: 34).margin(leading: -7, trailing: -7).color("indigo")
                            } else { Image(tabs[i].selectedImage).frame(width: 22, height: 22) }
                            Text(tabs[i].title).font(size: 13, weight: .semibold).color("indigo").lineLimit(1)
                            if tabs[i].badge != "" {
                                HStack(spacing: 0) { Text(tabs[i].badge).font(size: 11, weight: .bold).color("white").lineLimit(1) }
                                    .justify(.center).padding(h: 5).frame(minWidth: 18, height: 18).background("chatBadgeSelected").cornerRadius(9)
                            }
                        }.padding(h: 12).frame(height: 36).background("indigo@0.11").cornerRadius(18)
                            .id("tabs.item." + tabs[i].key).onTap { emit("tabRepeat", i) }.accessibility(tabs[i].title, role: "radioButton")
                    } else if i == count(tabs) - 1 {
                        ZStack {
                            Rect().frame(width: 28, height: 28).gradient(colors: [color("#8a7dff"), color("#6a5be8")], angle: 90).cornerRadius(14)
                            Text("В").font(size: 12, weight: .semibold).color("white")
                        }.frame(width: 44, height: 36).id("tabs.item." + tabs[i].key).onTap { emit("tabRepeat", i) }.accessibility(tabs[i].title, role: "radioButton")
                    } else {
                        ZStack { Image(tabs[i].image).frame(width: tabs[i].iconWidth, height: tabs[i].iconHeight).scale(0.86) }
                            .frame(width: 44, height: 36).id("tabs.item." + tabs[i].key).onTap { emit("tabRepeat", i) }.accessibility(tabs[i].title, role: "radioButton")
                    }
                }
            }.padding(h: 4).frame(height: 44).background("chartBlue").cornerRadius(22).border("chartGreen", 0.5)
                .shadow(color: "teal", radius: 10, x: 0, y: -6, opacity: 0.2, path: true).id("tabs")
        }.fillWidth().pixelCenter().justify(.center).padding(top: max(0, viewport.height - 54))
'''


def tabs(text):
    """Calls, chats and the account's own circle, as on Windows. The letter is the stand's person."""
    text = replace(text, ('meta tabGroup = "tabs"\nmeta tabGroupState = "group"\n', "", 1),
                   ("func fadeTop() = max(0, capsuleTop() - 24)\n", "func barTabs() = count(tabs) < 3 ? [] : [count(tabs) - 3, count(tabs) - 2, count(tabs) - 1]\n"
                    "func fadeTop() = max(0, viewport.height - 104)\n", 1),
                   (".gradient(colors: fadeColors(), angle: 270, stops: fadeStops())",
                    ".gradient(colors: [color(.background, opacity: 0), color(.background, opacity: 0.34), color(.background, opacity: 0.78), "
                    "color(.background, opacity: 0.95), color(.background, opacity: 1), color(.background, opacity: 1)], angle: 90, stops: [0, 0.26, 0.5, 0.72, 0.92, 1])", 1))
    start = text.index("    } else if !viewport.hidden {\n        HStack(spacing: 0) {\n") + len("    } else if !viewport.hidden {\n")
    end = text.index("        }.fillWidth().pixelCenter().padding(top: capsuleTop())\n", start)
    return text[:start] + CAPSULE + text[end + len("        }.fillWidth().pixelCenter().padding(top: capsuleTop())\n"):]


def shell(text):
    """The column over the system's sidebar: thick enough for small grey text on any wallpaper, a hairline at the chat."""
    start = text.index("ZStack(alignment: .topLeading) {")
    return text[:start] + '''ZStack(alignment: .topTrailing) {
    Rect().background("card@0.72").cornerRadius(radius, curve: "continuous").fillWidth().fillHeight().id("background")
    Rect().frame(width: 1).fillHeight().background(.separator).id("edge").accessibility(role: "none")
}.fillWidth().fillHeight()
'''


def header(text):
    """The name and the buttons on one even bar with a hairline, no plates of their own."""
    glass = "                    .glass(radius: 20, tint: doc.tint, appearance: doc.appearance, shadow: true, border: true, interactive: true)\n"
    for name in ("cluster", "pill"):
        text = replace(text, (glass + "                    .margin(leading: doc.%s.x" % name, "                    .margin(leading: doc.%s.x" % name, 1))
    return replace(text, ("    if doc.on {\n        ZStack(alignment: .topLeading) {\n",
                          "    if doc.on {\n        Rect().frame(width: width, height: 60).background(\"chartLightBlue\").accessibility(role: \"none\")\n"
                          "        Rect().frame(width: width, height: 1).background(.separator).margin(top: 60).accessibility(role: \"none\")\n"
                          "        ZStack(alignment: .topLeading) {\n", 1))


def main(screens, out):
    for name, (colours, sizes) in LOOKS.items():
        folder = out / name / "screens"
        folder.mkdir(parents=True, exist_ok=True)
        look = {side: {role: one[key] for key, roles in ROLES.items() for role in roles.split()} for side, one in colours.items()}
        look["loom"] = {side: {token: one[key] for key, token in TOKENS.items()} for side, one in colours.items()}
        look["sizes"] = {key: value for key, value in sizes.items() if key != "avatar"}
        (out / name / "look.json").write_text(json.dumps(look, indent=1))
        take = lambda one: (screens / one).read_text()
        bold = name == "bold"
        (folder / "chatlist.list.loom").write_text(rows(take("chatlist.list.loom"), sizes["row"], sizes["avatar"], bold))
        (folder / "main.tabbar.loom").write_text(tabs(take("main.tabbar.loom")))
        if bold:
            (folder / "main.shell.loom").write_text(shell(take("main.shell.loom")))
            (folder / "chat.header.stack.loom").write_text(header(take("chat.header.stack.loom")))
        print(name, sizes, sorted(one.name for one in folder.iterdir()))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
