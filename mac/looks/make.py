#!/usr/bin/env python3
"""Telenok's look for Mac, the owner's choice of 25.12: Windows' colours and rows, our bar of calls, chats and the account.

make.py <upstream's screens> <out> writes out/look.json and out/screens, for a Debug build that reads files (TELENOK_LOOK,
TG_LOOM_OVERRIDES): that is how a change is seen in minutes. look.py puts the same into the app itself.
<upstream's screens> holds chatlist.list.loom, main.tabbar.loom and settings.root.loom of 46a3378ec0.
"""
import json
from pathlib import Path
import re
import sys

COLOURS = {
    "light": {"column": "#f7f7f9", "chat": "#ffffff", "field": "#f0f0f4", "line": "#e6e6eb", "text": "#1f1f24", "grey": "#666670",
              "selected": "#e7e7ed", "selectedGrey": "#5f5f69", "hover": "#efeff3", "badge": "#6a66a0", "muted": "#70707a",
              "accent": "#5b5788", "press": "#5b5788", "fill": "#6a66a0", "in": "#f0f0f4", "inGrey": "#666670", "out": "#e4e2f2", "outText": "#1f1f24",
              "outGrey": "#5b5875", "ticks": "#565094", "date": "#f4f4f7", "dateText": "#5f5f69", "pressed": "#d3d0e6",
              "bar": "#ffffff", "barLine": "#44447a29", "shadow": "#44447a", "online": "#3f9a48", "page": "#efeff3", "track": "#d9d9e1"},
    "dark": {"column": "#1c1c20", "chat": "#18181b", "field": "#26262b", "line": "#27272d", "text": "#e4e4e9", "grey": "#9d9da7",
             "selected": "#2b2b32", "selectedGrey": "#a9a9b3", "hover": "#232328", "badge": "#5f5b8c", "muted": "#3b3b44",
             "accent": "#b4b0dc", "press": "#8a86c0", "fill": "#67648c", "in": "#2a2a30", "inGrey": "#a3a3ad", "out": "#353347", "outText": "#ecebf3",
             "outGrey": "#b1afc4", "ticks": "#ffffffe5", "date": "#212126", "dateText": "#a9a9b3", "pressed": "#4a4866",
             "bar": "#26262b", "barLine": "#ffffff0e", "shadow": "#09090f", "online": "#6fbf73", "page": "#131316", "track": "#484852"}}
# The circles with letters, as on Windows, the same in both themes: the dark one's own were too pale for a white letter.
FACES = {"Red": ("#ff845e", "#d45246"), "Orange": ("#febb5b", "#f68136"), "Violet": ("#b694f9", "#6c61df"), "Green": ("#9ad164", "#46ba43"),
         "Cyan": ("#5bcbe3", "#359ad4"), "Blue": ("#5caffa", "#408acf"), "Pink": ("#ff8aac", "#d95574")}
ROW, FACE = 54, 40
ROLES = {
    "column": "background grayUI", "chat": "chatBackground wallpaper", "field": "grayBackground", "track": "grayForeground",
    "line": "border", "text": "text indicatorColor listSelectionText textBubble_incoming chatReplyTextEnabled chatReplyTextEnabledBubble_incoming "
    "monospacedPre monospacedCode monospacedPreBubble_incoming monospacedCodeBubble_incoming",
    "grey": "grayText darkGrayText grayIcon listGrayText chatReplyTextDisabled waveformBackground", "selected": "listSelectionBackground",
    "selectedGrey": "listSelectionGrayText", "page": "listBackground", "hover": "grayHighlight selectMessage selectMessageBubble", "badge": "badge", "muted": "badgeMuted",
    "press": "accent basicAccent",
    "accent": "link accentIcon linkBubble_incoming webPreviewActivity webPreviewActivityBubble_incoming chatReplyTitle "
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
# Names of our own for the screens below.
TOKENS = {"telenokBar": "bar", "telenokBarLine": "barLine", "telenokAccent": "accent", "telenokShadow": "shadow", "telenokBadge": "badge"}


def replace(text, *pairs):
    for old, new, count in pairs:
        found = text.count(old)
        if found != count:
            sys.exit("expected %d of %r, found %d" % (count, old[:80], found))
        text = text.replace(old, new)
    return text


def rows(text, high=ROW, face=FACE):
    """Rows as high as on Windows: one line of text, no lines between the chats, a quiet plate under the open one."""
    side, top, back = 10 + face + 12, (high - face) // 2, 70 - (10 + face + 12)
    # The plate under the open chat is quiet, so its icons are the ordinary ones.
    text, icons = re.subn(r'Image\(active \? "(icon\.\w+?)Active" : "\1"\)', r'Image("\1")', text)
    if icons != 9:
        sys.exit("the row's icons: %d" % icons)
    plate = ("else if active || lit || menuHighlighted(chat) {\n            HStack(spacing: 0) { Spacer() }.frame(height: %d).fillWidth()"
             ".background(rowPlateFill(active, lit)).cornerRadius(9, curve: \"continuous\").margin(leading: 6, top: 2, trailing: 6).transition(\"none\")\n        }"
             % (high - 4))
    return replace(
        text,
        ("else if active || lit || menuHighlighted(chat) { ChatListRowHighlight(fill: rowPlateFill(active, lit)) }", plate, 1),
        ("            else { Image(chat.avatar).frame(width: 50, height: 50).margin(leading: 10, top: 10).id(\"avatar-\" + chat.id) }",
         "            else { Image(chat.avatar).frame(width: %d, height: %d).margin(leading: %d, top: %d).id(\"avatar-\" + chat.id) }"
         % (face, face, 10, top), 1),
        ("Image(active ? chat.state + \"Active\" : chat.state)", "Image(chat.state)", 1),
        ('let onlineIcon = active ? "icon.chatListOnlineActive" : "icon.chatListOnline"', 'let onlineIcon = "icon.chatListOnline"', 1),
        (".margin(leading: 45, top: 48).id(\"folder-drag-mark-online-\"",
         ".margin(leading: %d, top: %d).id(\"folder-drag-mark-online-\"" % (face - 3, top + face - 13), 1),
        ("lines: hasSender ? 1 : 2)", "lines: 1)", 1), ("        if hasTags {\n            HStack(spacing: 3,", "        if hasTags || hasSender {\n            HStack(spacing: 3,", 1),
        ("                }.frame(height: 32).fillWidth()\n            }.padding(leading: chat.inset, top: 8, trailing: 7)",
         "                }.frame(height: 18).fillWidth()\n            }.padding(leading: chat.inset - %d, top: %d, trailing: 10)"
         % (back, (high - 37) // 2), 1),
        ("if !active && !lit && !edge && !selectedRow && chat.id != revealing {", "if false && chat.id != revealing {", 1),
        ("            ChatFocusPulse(height: 70).fillWidth()", "            ChatFocusPulse(height: %d).fillWidth()" % high, 1),
        ("    }.frame(height: 70).fillWidth()\n", "    }.frame(height: %d).fillWidth()\n" % high, 1),
        ("Text(text).font(size: 11, weight: .medium).smoothFonts(smoothText).color(ink)", "Text(text).font(size: 11, weight: .bold).color(\"white\")", 1),
        (".pixelCenter(\"round\").frame(minWidth: 20, height: 20).background(fill).cornerRadius(10, curve: \"drawn\")",
         ".pixelCenter(\"round\").frame(minWidth: 18, height: 18).background(fill).cornerRadius(9)", 1))


CAPSULE = '''        HStack(spacing: 0) {
            HStack(spacing: 4, alignment: .center) {
                for i in barTabs() key tabs[i].key {
                    HStack(spacing: 6, alignment: .center) {
                        if tabs[i].icon == "avatar" {
                            ZStack {
                                if i == shown() { Rect().frame(width: 32, height: 32).cornerRadius(16).border("telenokAccent", 1.5) }
                                Image(tabs[i].avatar).frame(width: i == shown() ? 26 : 28, height: i == shown() ? 26 : 28).cornerRadius(14)
                            }.frame(width: 32, height: 32)
                        } else if tabs[i].icon == "lottie" {
                            Media(tabs[i].lottie).frame(width: 40, height: 40).margin(leading: -9, trailing: -9).color(i == shown() ? "telenokAccent" : "text")
                        } else {
                            Image(i == shown() ? tabs[i].selectedImage : tabs[i].image).frame(width: 22, height: 22)
                        }
                        if named(i) { Text(tabs[i].title).font(size: 13, weight: .semibold).color("telenokAccent").lineLimit(1) }
                        if tabs[i].badge != "" {
                            HStack(spacing: 0) { Text(tabs[i].badge).font(size: 11, weight: .bold).color("white").lineLimit(1) }
                                .justify(.center).padding(h: 5).frame(minWidth: 18, height: 18).background("telenokBadge").cornerRadius(9)
                        }
                    }.justify(.center).padding(h: named(i) ? 12 : 6).frame(minWidth: 44, height: 36).background(named(i) ? "telenokAccent@0.11" : "#00000000").cornerRadius(18)
                        .id("tabs.item." + tabs[i].key).tooltip(tabs[i].title)
                        .onHover { emit("hoverTab", tabs[i].key, hovering) }
                        .onMenu { emit("longHoverTab", tabs[i].key) }
                        .onTap {
                            if i == group.selected { emit("repeatTab", i) } else {
                                preview = -1
                                emit("play", lottieOf(i))
                                group = withSelected(i)
                                mainTabBar.selectKey(keyAt(i))
                            }
                        }
                        .accessibility(tabs[i].title, role: "radioButton", value: i == group.selected)
                }
            }.id("tabs").padding(h: 4).frame(height: 44).background("telenokBar").cornerRadius(22).border("telenokBarLine", 0.5)
                .shadow(color: "telenokShadow", radius: 10, x: 0, y: -6, opacity: 0.2, path: true)
                .accessibility(l10n("VoiceOver.Common.Tabs"), role: "tabGroup")
        }.fillWidth().pixelCenter().justify(.center).padding(top: max(0, viewport.height - 54))
'''


def tabs(text):
    """Calls, chats and the account, as on Windows; the contacts are behind the new chat's button."""
    text = replace(text, ('meta tabGroup = "tabs"\nmeta tabGroupState = "group"\n', "", 1),
                   ("func fadeTop() = max(0, capsuleTop() - 24)\n", "func barTabs() = filter(range(0, count(tabs)), i => tabs[i].id != \"contacts\" || i == group.selected)\n"
                    "func named(i) = i == shown() && tabs[i].icon != \"avatar\" && tabs[i].title != \"\"\n"
                    "func fadeTop() = max(0, viewport.height - 104)\n", 1),
                   (".gradient(colors: fadeColors(), angle: 270, stops: fadeStops())",
                    ".gradient(colors: [color(.background, opacity: 0), color(.background, opacity: 0.34), color(.background, opacity: 0.78), "
                    "color(.background, opacity: 0.95), color(.background, opacity: 1), color(.background, opacity: 1)], angle: 90, stops: [0, 0.26, 0.5, 0.72, 0.92, 1])", 1))
    start = text.index("    } else if !viewport.hidden {\n        HStack(spacing: 0) {\n") + len("    } else if !viewport.hidden {\n")
    end = text.index("        }.fillWidth().pixelCenter().padding(top: capsuleTop())\n", start)
    return text[:start] + CAPSULE + text[end + len("        }.fillWidth().pixelCenter().padding(top: capsuleTop())\n"):]


def settings(text):
    """The open item has the same quiet plate as the open chat; its picture and words stay as they were."""
    return replace(
        text, ('icon(selected == id && active != "" ? active : image)', "icon(image)", 1), ('selected == id ? "accentText" : color', "color", 2),
        ('.background(selected == id ? "accent" : "#00000000").cornerRadius(20).pressColor(selected == id ? "accent" : "highlight")',
         '.background(selected == id ? "listSelection" : "#00000000").cornerRadius(12).pressColor(selected == id ? "listSelection" : "highlight")', 1),
        ('active ? "accentText" : "text"', '"text"', 1), ('active ? "accentText" : "secondary"', '"secondary"', 1),
        ('active ? header.mark + ":selected" : header.mark', "header.mark", 1),
        ('.background(active ? "accentSelect" : "card")', '.background(active ? "listSelection" : "card")', 1))


SCREENS = {"chatlist.list": rows, "main.tabbar": tabs, "settings.root": settings}


def look():
    values = {side: {role: one[key] for key, roles in ROLES.items() for role in roles.split()} for side, one in COLOURS.items()}
    for side in COLOURS:
        for name, (top, bottom) in FACES.items():
            values[side].update({"peerAvatar%sTop" % name: top, "peerAvatar%sBottom" % name: bottom})
    values["loom"] = {side: {token: one[key] for token, key in TOKENS.items()} for side, one in COLOURS.items()}
    values["sizes"] = {"row": ROW}
    return values


def main(screens, out):
    folder = out / "screens"
    folder.mkdir(parents=True, exist_ok=True)
    (out / "look.json").write_text(json.dumps(look(), indent=1))
    for name, change in SCREENS.items():
        (folder / (name + ".loom")).write_text(change((screens / (name + ".loom")).read_text()))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
