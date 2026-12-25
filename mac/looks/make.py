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
    "light": {"column": "#f7f7f9", "chat": "#ffffff", "field": "#dfdfe3", "line": "#e6e6eb", "text": "#1f1f24", "grey": "#5a5a64",
              "selected": "#dfdfe3", "selectedGrey": "#55555f", "hover": "#ececef", "badge": "#6a66a0", "muted": "#70707a",
              "accent": "#4f4b7a", "press": "#5b5788", "fill": "#6a66a0", "in": "#e9e9ed", "inGrey": "#5a5a64", "out": "#e4e2f2", "outText": "#1f1f24",
              "outGrey": "#5b5875", "ticks": "#565094", "date": "#f4f4f7", "dateText": "#5f5f69", "pressed": "#d3d0e6",
              "bar": "#dfdfe3", "barLine": "#dfdfe3", "shadow": "#c9c9d4", "online": "#3f9a48", "page": "#efeff3", "track": "#d9d9e1"},
    "dark": {"column": "#1c1c1c", "chat": "#181818", "field": "#2b2b2b", "line": "#272727", "text": "#e4e4e9", "grey": "#9d9da7",
             "selected": "#2b2b2b", "selectedGrey": "#a9a9b3", "hover": "#232323", "badge": "#5f5b8c", "muted": "#3b3b3b",
             "accent": "#b4b0dc", "press": "#8a86c0", "fill": "#67648c", "in": "#2a2a2a", "inGrey": "#a3a3ad", "out": "#353347", "outText": "#ecebf3",
             "outGrey": "#b1afc4", "ticks": "#ffffffe5", "date": "#212121", "dateText": "#a9a9b3", "pressed": "#4a4866",
             "bar": "#2b2b2b", "barLine": "#2b2b2b", "shadow": "#090909", "online": "#6fbf73", "page": "#131313", "track": "#484848"}}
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
            HStack(spacing: 0, alignment: .center) {
                for i in barTabs() key tabs[i].key {
                    HStack(spacing: 0, alignment: .center) {
                        HStack(spacing: 6, alignment: .center) {
                            if tabs[i].icon == "avatar" {
                                ZStack {
                                    if i == shown() { Rect().frame(width: 30, height: 30).cornerRadius(15).border("telenokAccent", 1.5) }
                                    Image(tabs[i].avatar).frame(width: i == shown() ? 24 : 26, height: i == shown() ? 24 : 26).cornerRadius(13)
                                }.frame(width: 30, height: 30)
                            } else if tabs[i].icon == "lottie" {
                                Media(tabs[i].lottie).frame(width: 40, height: 40).margin(leading: -9, top: -4, bottom: -4, trailing: -9).color(i == shown() ? "telenokAccent" : "text")
                            } else {
                                Image(i == shown() ? tabs[i].selectedImage : tabs[i].image).frame(width: 22, height: 22)
                            }
                            if named(i) { Text(tabs[i].title).font(size: 13, weight: .semibold).color("telenokAccent").lineLimit(1) }
                            if tabs[i].badge != "" {
                                HStack(spacing: 0) { Text(tabs[i].badge).font(size: 11, weight: .bold).color("white").lineLimit(1) }
                                    .justify(.center).padding(h: 5).frame(minWidth: 18, height: 18).background("telenokBadge").cornerRadius(9)
                            }
                        }.justify(.center).padding(h: named(i) ? 12 : 0).frame(height: 32).background(named(i) ? "telenokAccent@0.11" : "#00000000").cornerRadius(16)
                    }.justify(.center).frame(width: placeWidth(i), height: 40).background("#00000000")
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
            }.id("tabs").justify(.center).frame(width: capsuleWidth(), height: 40).background("telenokBar").cornerRadius(20)
                .accessibility(l10n("VoiceOver.Common.Tabs"), role: "tabGroup")
        }.fillWidth().pixelCenter().justify(.center).padding(top: capsuleTop())
'''


def tabs(text):
    """Calls, chats and the account, as on Windows; the contacts come when their switch in the settings is on.

    The bar stands on the line of the chat's field, as high as it, from edge to edge of the search above; look.py's bar()
    tells the app the same place. Nothing fades: rows go under it, and a strip of the column's colour hides what is below."""
    text = replace(text, ('meta tabGroup = "tabs"\nmeta tabGroupState = "group"\n', "", 1),
                   ("min(500, viewport.width - 40)", "min(500, viewport.width - 20)", 1), ("max(0, viewport.height - 64)", "max(0, viewport.height - 44)", 1),
                   ("func fadeTop() = max(0, capsuleTop() - 24)\n", "func barTabs() = range(0, count(tabs))\n"
                    "func wide() = shown() >= 0 && shown() < count(tabs) && tabs[shown()].icon != \"avatar\" && tabs[shown()].title != \"\" && capsuleWidth() >= 230\n"
                    "func named(i) = i == shown() && wide()\n"
                    "func placeWidth(i) = named(i) ? 132 : floor((capsuleWidth() - 8 - (wide() ? 132 : 0)) / max(1, count(tabs) - (wide() ? 1 : 0)))\n"
                    "func fadeTop() = capsuleTop() + 20\n", 1),
                   ("func fadeHeight() = viewport.height - fadeTop()\n", "func fadeHeight() = 32\n", 1),
                   (".gradient(colors: fadeColors(), angle: 270, stops: fadeStops())", ".background(\"card\")", 1))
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
