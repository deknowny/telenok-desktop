#!/usr/bin/env python3
"""Telenok's look for Mac, the owner's choice of 25.12: Windows' colours and rows, our bar of calls, chats and the account.

make.py <upstream's screens> <out> [a|b] [20|10] writes out/look.json and out/screens, for a Debug build that reads files (TELENOK_LOOK,
TG_LOOM_OVERRIDES): that is how a change is seen in minutes. look.py puts the same into the app itself.
<upstream's screens> holds chatlist.list.loom, main.tabbar.loom and settings.root.loom of 46a3378ec0.
"""
import json
import os
from pathlib import Path
import re
import sys

COLOURS = {
    "light": {"column": "#f7f7f9", "chat": "#ffffff", "field": "#dfdfe3", "line": "#e6e6eb", "text": "#1f1f24", "grey": "#5a5a64",
              "selected": "#dfdfe3", "selectedGrey": "#55555f", "hover": "#ececef", "badge": "#6a66a0", "muted": "#70707a",
              "accent": "#4f4b7a", "press": "#5b5788", "fill": "#6a66a0", "in": "#e9e9ed", "inGrey": "#5a5a64", "out": "#e4e2f2", "outText": "#1f1f24",
              "outGrey": "#5b5875", "ticks": "#565094", "date": "#f4f4f7", "dateText": "#5f5f69", "pressed": "#d3d0e6",
              "bar": "#dfdfe3", "barLine": "#0000000f", "shadow": "#8d8ba6", "plate": "#dfdfe3", "tab": "#4f4b7a", "online": "#3f9a48", "page": "#efeff3", "track": "#d9d9e1"},
    "dark": {"column": "#1c1c1c", "chat": "#181818", "field": "#2b2b2b", "line": "#272727", "text": "#e4e4e9", "grey": "#9d9da7",
             "selected": "#2b2b2b", "selectedGrey": "#a9a9b3", "hover": "#232323", "badge": "#5f5b8c", "muted": "#3b3b3b",
             "accent": "#b4b0dc", "press": "#8a86c0", "fill": "#67648c", "in": "#2a2a2a", "inGrey": "#a3a3ad", "out": "#353347", "outText": "#ecebf3",
             "outGrey": "#b1afc4", "ticks": "#ffffffe5", "date": "#212121", "dateText": "#a9a9b3", "pressed": "#4a4866",
             "bar": "#2b2b2b", "barLine": "#ffffff1c", "shadow": "#090909", "plate": "#2b2b2b", "tab": "#b4b0dc", "online": "#6fbf73", "page": "#131313", "track": "#484848"}}
# The iPhone's own colours: its theme "Rum Highlight" and the plates of TelenokStyle (raised 232327, sunken 2c2c31, chip 48484e).
# a: the same, a black list; b: the same shades on a ground a little lighter than black, so that the columns stay apart.
# barLine is the rim of the iPhone's plates, telenokPlateRimColor: a hair of white on dark, half a tone brighter on a black column where the shadow is not seen, of black on light.
RUM = {
    "a": {"dark": {"card": "#1c1c1d", "column": "#121214", "chat": "#000000", "field": "#1c1c1d", "line": "#1c1c1d00", "text": "#ffffff", "grey": "#8d8e93",
                   "selected": "#2c2c31", "selectedGrey": "#8d8e93", "hover": "#242427", "badge": "#67648c", "muted": "#666666", "mutedInk": "#000000",
                   "accent": "#67648c", "press": "#67648c", "fill": "#67648c", "in": "#1a1a1a", "inGrey": "#8c8c8c", "out": "#3f3d55", "outText": "#ffffff",
                   "outGrey": "#9f9eaa", "ticks": "#ffffff", "date": "#1f1f1f", "dateText": "#ffffff", "pressed": "#44415f", "plate": "#2c2c31",
                   "tab": "#67648c", "bar": "#232327", "barLine": "#ffffff00", "shadow": "#000000", "online": "#4cc91f", "page": "#000000", "track": "#39393d",
                   "red": "#eb5545", "search": "#1c1c1d", "strip": "#1c1c1d", "header": "#00000000", "pinned": "#00000000", "pinnedPlate": "#00000000",
                   "rowLine": "#00000000", "rim": "#ffffff00"},
          "light": {"card": "#ffffff", "column": "#f8f8fb", "chat": "#ffffff", "field": "#f0f0f5", "line": "#f2f2f700", "text": "#000000", "grey": "#6d6d75",
                    "selected": "#e4e3ec", "selectedGrey": "#5f5f69", "hover": "#eaeaf0", "badge": "#67648c", "muted": "#85858e", "mutedInk": "#ffffff",
                    "accent": "#67648c", "press": "#67648c", "fill": "#67648c", "in": "#f0f0f5", "inGrey": "#66666f", "out": "#dedbef", "outText": "#000000",
                    "outGrey": "#5f5c7a", "ticks": "#67648c", "date": "#f0f0f5", "dateText": "#66666f", "pressed": "#cfcce4", "plate": "#e6e6ee",
                    "tab": "#67648c", "bar": "#e6e6ee", "barLine": "#00000000", "shadow": "#8d8ba6", "online": "#34a84a", "page": "#f2f2f7", "track": "#d9d9e1",
                    "red": "#e0453a", "search": "#e9e9f0", "strip": "#f2f2f7", "header": "#00000000", "pinned": "#00000000", "pinnedPlate": "#00000000",
                    "rowLine": "#00000000", "rim": "#00000000"}},
    "b": {"dark": {"column": "#121214", "chat": "#0b0b0c", "field": "#1c1c1f", "line": "#29292d", "text": "#ffffff", "grey": "#95969c",
                   "selected": "#2f2e35", "selectedGrey": "#a2a2a9", "hover": "#1d1d20", "badge": "#67648c", "muted": "#48484e",
                   "accent": "#a19dd0", "press": "#6d6a94", "fill": "#67648c", "in": "#202023", "inGrey": "#9c9ca3", "out": "#3f3d55", "outText": "#ffffff",
                   "outGrey": "#b5b4c0", "ticks": "#ffffffe5", "date": "#1c1c1f", "dateText": "#9c9ca3", "pressed": "#44415f", "plate": "#232327",
                   "tab": "#918dc0", "bar": "#232327", "barLine": "#ffffff1c", "shadow": "#08080a", "online": "#4cc91f", "page": "#0b0b0c", "track": "#3e3e44"},
          "light": {"column": "#f8f8fb", "chat": "#ffffff", "field": "#eeeef3", "line": "#e3e3ea", "text": "#111114", "grey": "#666670",
                    "selected": "#e1e0eb", "selectedGrey": "#5a5a66", "hover": "#efeff4", "badge": "#67648c", "muted": "#80808a",
                    "accent": "#57547c", "press": "#67648c", "fill": "#67648c", "in": "#eeeef4", "inGrey": "#62626c", "out": "#dedbef", "outText": "#111114",
                    "outGrey": "#5c5978", "ticks": "#57547c", "date": "#f2f2f6", "dateText": "#62626c", "pressed": "#cfcce4", "plate": "#e6e6ee",
                    "tab": "#57547c", "bar": "#e6e6ee", "barLine": "#0000000f", "shadow": "#8d8ba6", "online": "#34a84a", "page": "#efeff4", "track": "#d6d6df"}}}
# The look the app is built with: "a" is the iPhone's own, "b" the one of 28.12, "" that of 25.12. This line alone changes it.
CHOICE = "a"
# How the list of chats lies in the window, over "a"; no lines anywhere, only fills. inset: the list is a card with this much air around it.
# 1: as it was; 2: the whole list grey; 3: as on the iPhone, grey under the head and the pinned chats; 4: the pinned chats on a plate of their own;
# 5: the whole list as one grey plate on black; 6: all black.
GREY, BLACK, NONE = ("#1c1c1d", "#f2f2f7"), ("#000000", "#ffffff"), ("#00000000", "#00000000")
SUNK, RAISED = ("#0f0f0f", "#e3e3ea"), ("#1c1c1d", "#ededf3")
# Under the chosen tab: the iPhone's own shade, measured there, whatever the bar lies on.
PILL = {"dark": "#26262d", "light": "#dadae5"}
LAYOUTS = {
    "1": {"inset": 8, "bar": RAISED},
    "2": {"inset": 0, "column": GREY, "strip": GREY, "search": SUNK, "bar": SUNK},
    "3": {"inset": 0, "column": BLACK, "strip": GREY, "header": GREY, "pinned": GREY, "search": SUNK, "bar": RAISED},
    "4": {"inset": 8, "column": BLACK, "strip": BLACK, "pinnedPlate": GREY, "search": RAISED, "bar": RAISED},
    "5": {"inset": 8, "column": GREY, "strip": BLACK, "search": SUNK, "bar": SUNK},
    "6": {"inset": 8, "column": BLACK, "strip": BLACK, "search": RAISED, "bar": RAISED}}
# With "b" after the number come the iPhone's own hairlines, one pixel of the screen: the rim of its plates and the line between two chats.
HAIR = {"line": ("#5454588c", "#c8c7cc"), "rowLine": ("#5454588c", "#c8c7cc"), "rim": ("#ffffff12", "#0000000f"), "barLine": ("#ffffff12", "#0000000f")}
LAYOUT = "1a"
# (accent, background, own bubble) of every look a build has been given out with: the app writes its palette down whole, and these give way to today's.
# When "a" changes after a build has gone out, what it was is added here.
EARLIER = {"light": [("#5b5788", "#f7f7f9", "#e4e2f2"), ("#67648c", "#f8f8fb", "#dedbef")],
           "dark": [("#8a86c0", "#1c1c20", "#353347"), ("#8a86c0", "#1c1c1c", "#353347"), ("#c4c4c4", "#1c1c1c", "#3d3d3d"), ("#6d6a94", "#121214", "#3f3d55")]}
# What a mini app is told of the theme and what its window has until the page says otherwise: the iPhone's own, key for key, in "Rum Highlight" and in its day theme.
WEBAPP = {
    "dark": {"webBg": "#000000", "webSecondaryBg": "#000000", "webSectionBg": "#1c1c1d", "webHeaderBg": "#1a1a1a", "webBottomBarBg": "#1d1d1d", "webText": "#ffffff",
             "webHint": "#98989e", "webSubtitle": "#98989e", "webLink": "#67648c", "webButton": "#67648c", "webButtonText": "#ffffff", "webAccentText": "#67648c",
             "webSectionHeader": "#8d8e93", "webSectionSeparator": "#545458", "webDestructive": "#eb5545", "webWindowHeader": "#1c1c1d", "webWindowBg": "#1c1c1d", "webWindowBottomBar": "#1d1d1d"},
    "light": {"webBg": "#ffffff", "webSecondaryBg": "#efeff4", "webSectionBg": "#ffffff", "webHeaderBg": "#f8f8f8", "webBottomBarBg": "#f2f2f2", "webText": "#000000",
              "webHint": "#8e8e93", "webSubtitle": "#8e8e93", "webLink": "#67648c", "webButton": "#67648c", "webButtonText": "#ffffff", "webAccentText": "#67648c",
              "webSectionHeader": "#6d6d72", "webSectionSeparator": "#c8c7cc", "webDestructive": "#ff3b30", "webWindowHeader": "#ffffff", "webWindowBg": "#ffffff", "webWindowBottomBar": "#f2f2f2"}}
# The circles with letters, as on Windows, the same in both themes: the dark one's own were too pale for a white letter.
FACES = {"Red": ("#ff845e", "#d45246"), "Orange": ("#febb5b", "#f68136"), "Violet": ("#b694f9", "#6c61df"), "Green": ("#9ad164", "#46ba43"),
         "Cyan": ("#5bcbe3", "#359ad4"), "Blue": ("#5caffa", "#408acf"), "Pink": ("#ff8aac", "#d95574")}
ROLES = {
    "card": "background grayUI", "chat": "chatBackground wallpaper", "field": "grayBackground", "track": "grayForeground",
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
    "date": "service", "dateText": "serviceText chatDateText", "online": "greenUI", "plate": "telenokPlate", "red": "redUI",
    "search": "telenokSearch", "strip": "telenokStrip", "header": "telenokHeader", "rim": "telenokRim"}
# Names of our own for the screens below.
TOKENS = {"telenokColumn": "column", "telenokBar": "bar", "telenokBarLine": "barLine", "telenokAccent": "tab", "telenokPill": "pill", "telenokShadow": "shadow", "telenokBadge": "badge", "telenokHead": "head",
          "telenokMutedInk": "mutedInk", "telenokPinned": "pinned", "telenokPinnedPlate": "pinnedPlate", "telenokRowLine": "rowLine", "telenokPinnedEdge": "pinnedEdge"}


def replace(text, *pairs):
    for old, new, count in pairs:
        found = text.count(old)
        if found != count:
            sys.exit("expected %d of %r, found %d" % (count, old[:80], found))
        text = text.replace(old, new)
    return text


GROUND = '''component TelenokGround(first, last) {
    ZStack(alignment: .topLeading) {
    Rect().fillWidth().fillHeight().background("telenokPinned").accessibility(role: "none")
    Rect().fillWidth().fillHeight().background("telenokPinnedPlate").cornerRadius(first || last ? 14 : 0, curve: "continuous").margin(leading: 3, trailing: 4).accessibility(role: "none")
    if first != last {
        VStack(spacing: 0) {
            if first { Spacer() }
            Rect().fillWidth().frame(height: 35).background("telenokPinnedPlate").margin(leading: 3, trailing: 4)
            if last { Spacer() }
        }.fillWidth().fillHeight().accessibility(role: "none")
    }
    }.fillWidth().fillHeight()
}

component TelenokLine(leading, end = false) {
    VStack(spacing: 0) { Spacer(); Rect().fillWidth().frame(height: smoothText ? 1 : 0.5).background(end ? "telenokPinnedEdge" : "telenokRowLine") }.padding(leading: leading, trailing: LINE_END).fillWidth().fillHeight()
}

component TelenokOnline(active, lit, pinned, menu) {
    ZStack(alignment: .topLeading) {
        Rect().frame(width: 12, height: 12).cornerRadius(6).background("telenokColumn")
        if pinned {
            Rect().frame(width: 12, height: 12).cornerRadius(6).background("telenokPinned")
            Rect().frame(width: 12, height: 12).cornerRadius(6).background("telenokPinnedPlate")
        }
        if active || lit || menu { Rect().frame(width: 12, height: 12).cornerRadius(6).background(rowPlateFill(active, lit)) }
        Rect().frame(width: 8, height: 8).cornerRadius(4).background("green").margin(leading: 2, top: 2)
    }.frame(width: 12, height: 12).accessibility(role: "none")
}

func archiveShown() = any(rows.head, row => row.kind == "archive" && !row.collapsed)
func firstPinned(id) = count(rows.pinned) > 0 && rows.pinned[0].id == id && !archiveShown()
func lastPinned(id) = count(rows.pinned) > 0 && rows.pinned[count(rows.pinned) - 1].id == id

'''


def line_end(kind=None):
    """Where the pinned chats lie on a plate, the line between two chats ends with the plate."""
    return 4 if (layout_of(kind) or " ")[0] == "4" else 0


def layout_of(kind=None):
    """The layout of the list a look has: its own name, the chosen one for "a", none for the rest."""
    kind = CHOICE if kind is None else kind
    return kind if kind[:1] in LAYOUTS and kind else LAYOUT if kind == "a" else ""


def rows(text, kind=None):
    """Telegram's own rows in our colours: a quiet plate under the open one, and the line between two chats only where the look has it.

    The height and every place in a row stay Telegram's. Rows of 54 points were tried: the archive, the bots' button, topics,
    tags, stories and the found chats are laid out for 70 in this file, in the search and in the app, and ran over the edge."""
    # The plate under the open chat is quiet, so its icons are the ordinary ones.
    text, icons = re.subn(r'Image\(active \? "(icon\.\w+?)Active" : "\1"\)', r'Image("\1")', text)
    if icons != 9:
        sys.exit("the row's icons: %d" % icons)
    return replace(
        text,
        ("Image(active ? chat.state + \"Active\" : chat.state)", "Image(chat.state)", 1),
        # The rim of the green point is the ground it lies on, whatever row that is: the icon has one grey for all of them, and it was seen.
        ('            let onlineIcon = active ? "icon.chatListOnlineActive" : "icon.chatListOnline"\n'
         '            Image(!peek && (full || chat.badge == "") ? onlineIcon : "").margin(leading: 45, top: 48)',
         '            if !peek && (full || chat.badge == "") { TelenokOnline(active: active, lit: lit, pinned: chat.pinned, menu: menuHighlighted(chat)).margin(leading: 45, top: 48)', 1),
        ('.margin(leading: 45, top: 48).id("folder-drag-mark-online-" + chat.id)', '.margin(leading: 45, top: 48).id("folder-drag-mark-online-" + chat.id) }', 1),
        ('Image("icon.chatListOnline").margin(leading: 42, top: 45)',
         'TelenokOnline(active: active, lit: lit, pinned: chat.pinned, menu: menuHighlighted(chat)).margin(leading: 42, top: 45)', 1),
        ("VStack(spacing: 0) { Spacer(); Divider() }.padding(leading: chat.inset, trailing: 1).fillWidth().fillHeight()", "TelenokLine(leading: chat.inset, end: chat.pinned && lastPinned(chat.id))", 1),
        ("VStack(spacing: 0) { Spacer(); Divider() }.padding(leading: 70, trailing: 1).fillWidth().fillHeight()", "TelenokLine(leading: 70)", 1),
        # The archive as one narrow line has no frame, as on the iPhone.
        (".background(\"card@0.4\").border(.separator, 1).cornerRadius(10).margin(leading: 5, top: 5, trailing: 6)",
         ".cornerRadius(10).margin(leading: 5, top: 5, trailing: 6)", 1),
        (".background(\"card@0.4\").border(.separator, 1).cornerRadius(10, curve: \"continuous\")", ".background(\"card@0.4\").cornerRadius(10, curve: \"continuous\")", 1),
        # The ring of stories as on the iPhone: there is air between it and the picture. look.py's rings() draws it so.
        (".frame(width: 44, height: 44).margin(leading: 3, top: 3)", ".frame(width: 41, height: 41).margin(leading: 4.5, top: 4.5)", 2),
        # The ground under the archive and the pinned chats.
        ("component ChatRow(", GROUND.replace("LINE_END", str(line_end(kind))) + "component ChatRow(", 1),
        ("    ZStack(alignment: .topLeading) {\n        if chat.card {",
         "    ZStack(alignment: .topLeading) {\n        if chat.pinned { TelenokGround(first: firstPinned(chat.id), last: lastPinned(chat.id)) }\n        if chat.card {", 1),
        ("    ZStack(alignment: .topLeading) {\n        if row.collapsed {\n            ArchiveCollapsed(title: title)",
         "    ZStack(alignment: .topLeading) {\n        if row.collapsed { Rect().fillWidth().fillHeight().background(\"telenokPinned\").accessibility(role: \"none\") }\n"
         "        else { TelenokGround(first: true, last: count(rows.pinned) == 0) }\n        if row.collapsed {\n            ArchiveCollapsed(title: title)", 1),
        ("Text(text).font(size: 11, weight: .medium).smoothFonts(smoothText).color(ink)",
         "Text(text).font(size: 11, weight: .bold).color(fill == \"chatBadgeMuted\" ? \"telenokMutedInk\" : \"white\")", 1),
        ("Text(text).font(size: 11, weight: .medium).color(ink)",
         "Text(text).font(size: 11, weight: .bold).color(fill == \"chatBadgeMuted\" ? \"telenokMutedInk\" : \"white\")", 1))


CAPSULE = '''        HStack(spacing: 0) {
            ZStack(alignment: .topLeading) {
                Rect().frame(width: slotW(shown()), height: 40).cornerRadius(20).background("telenokPill")
                    .margin(leading: slotX(shown()), top: 4).opacity(shown() >= 0 && shown() < count(tabs) ? 1 : 0).id("tabs.pill").accessibility(role: "none")
                for i in range(0, count(tabs)) key tabs[i].key {
                    HStack(spacing: tight(i) ? 4 : 6, alignment: .center) {
                        ZStack(alignment: .topLeading) {
                            if tabs[i].icon == "avatar" {
                                ZStack {
                                    Rect().frame(width: 30, height: 30).cornerRadius(15).border("telenokAccent", 1.5)
                                        .opacity(i == shown() ? 1 : 0).scale(i == shown() ? 1 : 0.5)
                                    Image(tabs[i].avatar).frame(width: 30, height: 30).cornerRadius(15).scale(i == shown() ? 0.8 : 1)
                                }.frame(width: 30, height: 30)
                            } else if tabs[i].icon == "lottie" {
                                Media(tabs[i].lottie).frame(width: 48, height: 48).margin(leading: -9, top: -9, bottom: -9, trailing: -9).color(i == shown() ? "telenokAccent" : "text")
                            } else {
                                ZStack { Image(i == shown() ? tabs[i].selectedImage : tabs[i].image).frame(width: tabs[i].iconWidth, height: tabs[i].iconHeight) }.frame(width: 30, height: 30)
                            }
                            if tabs[i].badge != "" && !named(i) {
                                HStack(spacing: 0) { Text(tabs[i].badge).font(size: 11, weight: .bold).color("white").lineLimit(1) }
                                    .justify(.center).padding(h: 5).frame(minWidth: 18, height: 18).background("telenokBadge").cornerRadius(9)
                                    .margin(leading: min(17, 43 - counterW(i)), top: -4, trailing: 30 - min(17, 43 - counterW(i)) - counterW(i)).id("tabs.badge." + tabs[i].key).transition(.fade)
                            }
                        }.frame(width: 30, height: 30)
                        if named(i) { Text(tabs[i].title).font(size: tight(i) ? 12 : 14, weight: .semibold).color("telenokAccent").lineLimit(1).transition(.fade) }
                        if named(i) && tabs[i].badge != "" {
                            HStack(spacing: 0) { Text(tabs[i].badge).font(size: 11, weight: .bold).color("white").lineLimit(1) }
                                .justify(.center).padding(h: 5).frame(minWidth: 18, height: 18).background("telenokBadge").cornerRadius(9).transition(.fade)
                        }
                    }.justify(.center).frame(width: slotW(i), height: 40).margin(leading: slotX(i), top: 4).background("#00000000")
                        .id("tabs.item." + tabs[i].key).tooltip(tabs[i].title)
                        .onHover { emit("hoverTab", tabs[i].key, hovering) }
                        .onMenu { emit("longHoverTab", tabs[i].key) }
                        .onTap {
                            if i == group.selected { emit("repeatTab", i) } else {
                                emit("play", lottieOf(i))
                                withAnimation(0.3) {
                                    preview = -1
                                    group = withSelected(i)
                                }
                                mainTabBar.selectKey(keyAt(i))
                            }
                        }
                        .accessibility(tabs[i].title, role: "radioButton", value: i == group.selected)
                }
            }.id("tabs").frame(width: capsuleWidth(), height: 48).background("telenokBar").cornerRadius(24)
                .border("telenokBarLine", 1 / scale).shadow(color: "telenokShadow", radius: 10, x: 0, y: -6, opacity: 0.2, path: true)
                .accessibility(l10n("VoiceOver.Common.Tabs"), role: "tabGroup")
        }.fillWidth().pixelCenter().justify(.center).padding(top: capsuleTop())
'''


def tabs(text, side=20):
    """Telegram's own bar for its size and place, 48 points high and 16 above the edge, drawn as on our iPhone.

    The chosen tab has a pill with its name. Every tab takes the same room when it is chosen, so the choice moves two
    neighbours and nothing else, and it moves: only a choice is animated, never the window's size or a count.
    That room is enough for the longest name with "99+" beside it; where the bar is too narrow for it the letters are
    smaller, and where even they do not fit the tab keeps its picture and its count, never a cut name.
    The count at a picture's corner goes over the picture's edge: kept inside it, 24 was read as 2.
    side: 20 is Telegram's; 10 lines the bar up with the search above."""
    text = replace(text, ('meta tabGroup = "tabs"\nmeta tabGroupState = "group"\n', "", 1),
                   ("min(500, viewport.width - 40)", "min(500, viewport.width - %d)" % (side * 2), 1),
                   ("func fadeTop() = max(0, capsuleTop() - 24)\n",
                    "func wide() = count(tabs) > 1 && capsuleWidth() >= 230\n"
                    "func titled(i) = tabs[i].titleWidth ?? 77\n"
                    "func counterW(i) = tabs[i].badge == \"\" ? 0 : (tabs[i].unreadCount < 10 ? 18 : (tabs[i].unreadCount < 100 ? 25 : (tabs[i].globalBadge && tabs[i].unreadCount > 999 ? 37 : 33)))\n"
                    "func chosenW() = wide() ? min(capsuleWidth() - 8 - (count(tabs) > 3 ? 36 : 40) * (count(tabs) - 1), reduce(range(0, count(tabs)), 136, (acc, i) => max(acc, titled(i) + 84))) : slotWidth(0)\n"
                    "func tight(i) = titled(i) + counterW(i) + (counterW(i) > 0 ? 50 : 44) > chosenW()\n"
                    "func named(i) = i == shown() && wide() && tabs[i].title != \"\" && titled(i) * 0.88 + counterW(i) + (counterW(i) > 0 ? 41 : 37) <= chosenW()\n"
                    "func otherW() = wide() ? px((capsuleWidth() - 8 - chosenW()) / (count(tabs) - 1)) : slotWidth(0)\n"
                    "func slotW(i) = i == shown() ? chosenW() : otherW()\n"
                    "func slotX(i) = 4 + otherW() * max(0, i) + (shown() >= 0 && i > shown() ? chosenW() - otherW() : 0)\n"
                    "func fadeTop() = max(0, viewport.height - 104)\n", 1),
                   # The rows go softly into the background under the bar, down to the window's edge: the owner's own choice.
                   (".gradient(colors: fadeColors(), angle: 270, stops: fadeStops())",
                    ".gradient(colors: [\"telenokColumn@0\", \"telenokColumn@0.34\", \"telenokColumn@0.78\", \"telenokColumn@0.92\", "
                    "\"telenokColumn@0.94\"], angle: 90, stops: [0, 0.26, 0.5, 0.72, 1])", 1),
                   # A choice made elsewhere, by a key or by the app, moves the same way.
                   ("        if loomCapsule {\n            group = withSelected(positionIn(tabs, key))\n",
                    "        if loomCapsule {\n            withAnimation(0.3) { group = withSelected(positionIn(tabs, key)) }\n", 1))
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


def stories(text):
    """The circle under a picture is the ground it lies on."""
    return replace(text, ("Circle().fill(.card)", 'Circle().fill("telenokHead")', 1))


def contacts(text):
    """The chosen person as the open chat: a quiet plate, not the accent."""
    return replace(text, (".pixelCenter().background(.accent)", '.pixelCenter().background("listSelection")', 1), ('let suffix = selected ? ":selected" : ""', 'let suffix = ""', 1),
                   ('.color(selected ? "accentText" : "text")', '.color("text")', 1), ('.color(selected ? "accentText" : (online', '.color(selected ? "listSelectionGray" : (online', 1))


def shell(text):
    """What the list lies on: one fill, no glass and no rim around it."""
    return replace(text, ('    Rect().background(.card).cornerRadius', '    Rect().background("telenokColumn").cornerRadius', 1),
                   ('    Rect().fillWidth().fillHeight().glass(radius: radius, tint: "card", tintAlpha: 0, customTint: true, forceBlur: true).id("glass").disabled(true).accessibility(role: "none")\n', "", 1))


SCREENS = {"chatlist.list": rows, "main.tabbar": tabs, "settings.root": settings, "main.shell": shell, "chatlist.stories-strip": stories, "contacts.list": contacts}


def laid(layout):
    """"a" with the list laid out as said: 1a ... 6b."""
    colours = {side: dict(one) for side, one in RUM["a"].items()}
    changed = {**LAYOUTS[layout[0]], **(HAIR if layout[1:] == "b" else {})}
    for key, value in changed.items():
        if key != "inset":
            colours["dark"][key], colours["light"][key] = value
    for one in colours.values():  # Where the ground under the pinned chats ends, it is the end itself that is seen.
        one["pinnedEdge"] = "#00000000" if layout[0] in "34" else one["rowLine"]
        one["head"] = one["column"] if one["header"] == "#00000000" else one["header"]
    for side, one in colours.items():
        one["pill"] = PILL[side]
    return colours


def look(kind=None):
    """kind: CHOICE when it is not said; 1a ... 6b is "a" with the list laid out so."""
    kind = CHOICE if kind is None else kind
    layout = layout_of(kind)
    base = RUM[kind] if kind in RUM else COLOURS
    colours = laid(layout) if layout else {side: {**{key: one["column"] if key in ("strip", "search") else "#00000000" for key in
                                                    ("search", "strip", "header", "pinned", "pinnedPlate", "pinnedEdge", "rowLine", "rim")},
                                                 "red": RUM["a"][side]["red"], "mutedInk": "#ffffff", "card": one["column"], "head": one["column"], "pill": one["fill"] + "24", **one} for side, one in base.items()}
    values = {side: {role: one[key] for key, roles in ROLES.items() for role in roles.split()} for side, one in colours.items()}
    for side in colours:
        for name, (top, bottom) in FACES.items():
            values[side].update({"peerAvatar%sTop" % name: top, "peerAvatar%sBottom" % name: bottom})
    for side in colours:
        values[side].update(WEBAPP[side])
    values["sizes"] = {"listInset": LAYOUTS[layout[0]]["inset"] if layout else 8}
    values["loom"] = {side: {token: one[key] for token, key in TOKENS.items()} for side, one in colours.items()}
    # A window over the page, as on the iPhone: its ground, its rows and the fields on them. On light the page's own colours are the iPhone's too.
    values["loom"]["dark"].update({"telenokWindow": "#1c1c1d", "telenokWindowRow": "#2c2c2e", "telenokWindowField": "#39393d"})
    return values


def trial(kind, screens):
    """For a build made before the layouts: the card's edges and the grey under the head, which the app itself draws in a newer one; the rest is looks/trial.m."""
    colours, inset = laid(kind)["dark"], LAYOUTS[kind[0]]["inset"]
    path = screens / "main.shell.loom"
    text = path.read_text()
    if not inset:
        text = replace(text, (".cornerRadius(radius, curve: \"continuous\")", "", 1))
    if colours["header"] != "#00000000":
        text = replace(text, ("}.fillWidth().fillHeight()", "    Rect().fillWidth().frame(height: 97).background(\"%s\")\n    Rect().fillHeight().frame(width: 8).background(\"%s\")\n}.fillWidth().fillHeight()"
                              % (colours["header"], colours["strip"]), 1))
    path.write_text(text)
    return "%s %s %s %d %s" % (colours["strip"], colours["search"], colours["rim"], inset, colours["plate"])


def main(screens, out, kind=None, side="20"):
    folder = out / "screens"
    folder.mkdir(parents=True, exist_ok=True)
    (out / "look.json").write_text(json.dumps(look(kind), indent=1))
    for name, change in SCREENS.items():
        text = (screens / (name + ".loom")).read_text()
        text = tabs(text, int(side)) if name == "main.tabbar" else rows(text, kind) if name == "chatlist.list" else change(text)
        if name == "main.tabbar" and os.environ.get("TABS_COUNT"):  # Pictures of the bar with a big count, for the width.
            text = replace(text, ("let shownItems = shownTabs(map(items, tab =>", "let shownItems = shownTabs(map(map(filter(items, one => one.id != \"news\" && one.key != \"news\"), one => [...one, \"unreadCount\": %d, \"globalBadge\": false]), tab =>" % int(os.environ["TABS_COUNT"]), 1))
        (folder / (name + ".loom")).write_text(text)
    if os.environ.get("TRIAL"):
        data = look(kind)
        for one in ("dark", "light"):  # That build takes no clear colour for a line.
            data[one]["border"] = laid(kind)[one]["head"]
        (out / "look.json").write_text(json.dumps(data, indent=1))
        (out / "trial").write_text(trial(kind, folder))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:5])
