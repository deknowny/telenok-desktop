#!/usr/bin/env python3
"""Makes Telegram/Resources/rum-highlight.tdesktop-theme: the owner's «Rum Highlight» for Desktop (OD-426).

The cloud theme has a file for iOS only, so its colours are here by hand, under Desktop's names. The rest comes from the
night base: its blue greys become plain greys, its blue accents become the theme's accent.

    telenok-rum-highlight.py          writes the theme
    telenok-rum-highlight.py --check  fails when the file is not what this script writes
"""
import binascii
import colorsys
import io
import pathlib
import re
import struct
import sys
import zipfile
import zlib

RESOURCES = pathlib.Path(__file__).resolve().parents[2] / "Telegram/Resources"
BASE, THEME = RESOURCES / "night-custom-base.tdesktop-theme", RESOURCES / "rum-highlight.tdesktop-theme"

ACCENT = "67648c"
LINK = "b4b0dc"  # The accent as a text: ACCENT itself is too dark to read.
OUT = "353347"  # The outgoing bubble.
IN = "2a2a30"
CHAT = "18181b"  # A soft dark, not black: the list and the bars are almost the same.
BAR = "1c1c20"
FIELD = "26262b"
BLOCK = "212126"
TEXT = "e4e4e9"
GREY = "9d9da7"
CHOSEN = "2b2b32"  # The open chat.
BADGE = "5f5b8c"

# Colours of people, files and warnings stay as they are.
KEPT = re.compile(r"historyPeer\d|msgFile\d|mediaviewFile\w+CornerFg|youtubePlay|titleButtonClose\w*Bg\w*Over")

COLORS = {
    # The window and its lists.
    "windowBg": BAR, "windowFg": TEXT, "windowFgOver": TEXT,
    "windowBgOver": FIELD, "windowBgRipple": "313135",
    "windowSubTextFg": GREY, "windowSubTextFgOver": GREY,
    "windowBoldFg": TEXT, "windowBoldFgOver": TEXT,
    "windowBgActive": ACCENT, "windowActiveTextFg": LINK, "windowShadowFgFallback": "000000",
    "boxBg": BLOCK, "boxSearchBg": BLOCK, "boxTitleFg": TEXT, "boxDividerBg": CHAT,
    "boxTextFgGood": "30cf30", "boxTextFgError": "eb5545",
    "contactsBg": BLOCK, "contactsBgOver": "313135", "contactsStatusFgOnline": LINK,
    "lightButtonBg": BLOCK, "lightButtonBgOver": "2a2a2c", "lightButtonBgRipple": "313135",
    "attentionButtonFg": "eb5545", "attentionButtonFgOver": "eb5545",
    "menuBg": "252525", "menuBgOver": "39393b", "menuBgRipple": "434346", "menuSeparatorFg": "3a3a3c",
    "menuIconFg": GREY, "menuIconFgOver": TEXT, "menuFgDisabled": "666666",
    "placeholderFg": GREY, "placeholderFgActive": GREY,
    "filterInputInactiveBg": FIELD, "filterInputActiveBg": FIELD, "filterInputBorderFg": FIELD,
    "tooltipBg": "252525", "tooltipFg": TEXT, "tooltipBorderFg": "252525",
    "titleBg": BAR, "titleBgActive": BAR, "titleButtonBgActive": BAR,
    "titleButtonCloseBgActive": BAR,
    "introTitleFg": TEXT, "introDescriptionFg": GREY, "introErrorFg": "eb5545",
    "introCoverTopBg": BLOCK, "introCoverBottomBg": BLOCK, "introCoverIconsFg": "313135",
    "introCoverPlaneTrace": "313135",
    "sideBarBg": BAR, "sideBarBgActive": "2a2a2c", "sideBarBgRipple": "313135",
    "sideBarTextFg": GREY, "sideBarIconFg": GREY, "sideBarBadgeBgMuted": "3b3b44",
    # The list of chats.
    "dialogsNameFg": TEXT, "dialogsDateFg": GREY, "dialogsDateFgOver": GREY,
    "dialogsTextFg": GREY, "dialogsTextFgOver": GREY,
    "dialogsTextFgService": TEXT, "dialogsTextFgServiceOver": TEXT, "dialogsDraftFg": "dd4b39",
    "dialogsVerifiedIconFg": TEXT, "dialogsSendingIconFg": TEXT,
    "dialogsUnreadBgMuted": "3b3b44", "dialogsUnreadBgMutedOver": "3b3b44",
    "dialogsOnlineBadgeFg": "6fbf73", "dialogsMentionIconFg": LINK,
    "dialogsBgOver": "232328", "dialogsRippleBg": "2b2b31",
    "dialogsBgActive": CHOSEN, "dialogsRippleBgActive": "34343c", "dialogsDraftFgActive": "dd6b5d",
    "dialogsUnreadFgActive": "f1f0f7", "dialogsUnreadBgMutedActive": "3b3b44",
    "searchedBarBg": BLOCK, "searchedBarFg": TEXT,
    # A chat.
    "topBarBg": BAR, "historyComposeAreaBg": BAR, "historyPinnedBg": BAR, "reportSpamBg": BAR,
    "historyComposeButtonBgOver": "232325", "historyComposeButtonBgRipple": "313135",
    "historyUnreadBarBg": BLOCK, "historyUnreadBarFg": GREY, "historyUnreadBarBorder": BLOCK + "00",
    "historyToDownBg": BLOCK, "historyToDownBgOver": "2a2a2c", "historyToDownBgRipple": "313135",
    "historyToDownFg": TEXT,
    "msgInBg": IN, "msgOutBg": OUT, "msgInBgSelected": "4a4866", "msgOutBgSelected": "5a5779",
    "msgInShadow": "00000000", "msgInShadowSelected": "00000000", "msgOutShadowSelected": "00000000",
    "msgInDateFg": "a3a3ad", "msgInDateFgSelected": TEXT,
    "msgOutDateFg": "b1afc4", "msgOutDateFgSelected": TEXT,
    "msgServiceBg": BLOCK, "msgServiceBgSelected": ACCENT, "historySendingInIconFg": "a3a3ad",
    "historyLinkInFgSelected": TEXT,
    "msgInMonoFg": "ffffffcc", "msgInMonoFgSelected": TEXT,
    "msgOutMonoFg": "ffffffcc", "msgOutMonoFgSelected": TEXT,
    "msgFileInBgSelected": "7c79a3",
    "historyFileOutIconFg": OUT, "historyFileOutRadialFg": OUT,
    "historyFileOutIconFgSelected": OUT, "historyFileOutRadialFgSelected": OUT,
    "msgWaveformInInactive": ACCENT + "66", "msgWaveformInInactiveSelected": "ffffff66",
    "msgWaveformOutInactive": "ffffff7f", "msgWaveformOutInactiveSelected": "ffffff7f",
    "msgBotKbOverBgAdd": "ffffff0f", "msgBotKbRippleBg": "ffffff14", "mediaInFg": "ffffff7f",
    "botKbBg": "313135", "botKbDownBg": "3a3a3d",
    "botKbPrimaryBg": ACCENT + "cc", "botKbInlinePrimaryBg": ACCENT + "b3",
    "emojiPanBg": BLOCK, "emojiPanCategories": BLOCK, "emojiPanHeaderBg": BLOCK + "f2", "emojiIconFg": GREY,
    "notificationBg": BLOCK, "mediaPlayerBg": BAR, "currencyFg": ACCENT,
    "mainMenuCoverBg": BLOCK, "mainMenuCloudBg": "313135",
    # Calls.
    "callBg": BLOCK + "f5", "callBgOpaque": BLOCK, "callBgButton": BLOCK + "7f",
    "callAnswerBg": "08a723", "callAnswerRipple": "0bb82a", "callAnswerBgOuter": "08a72326",
    "groupCallBg": BLOCK, "groupCallMembersBg": "272728", "groupCallMembersBgOver": "313135",
    "groupCallMembersBgRipple": "39393d", "groupCallMenuBg": "252525", "groupCallMenuBgOver": "313135",
    "groupCallMenuBgRipple": "39393d",
    # What the base has brighter than the rest of this theme.
    "shadowFg": "27272dff", "titleFg": GREY, "titleFgActive": TEXT,
    "lightButtonFg": LINK, "historyLinkInFg": LINK, "historyLinkOutFg": LINK,
    "msgInServiceFg": LINK, "msgInReplyBarColor": LINK,
    "historyTextInFg": TEXT, "historyTextOutFg": "ecebf3", "msgServiceFg": "a9a9b3",
    "dialogsUnreadBg": BADGE, "dialogsUnreadBgOver": BADGE, "dialogsUnreadBgActive": BADGE,
    "dialogsUnreadFg": "f1f0f7", "dialogsSentIconFg": LINK, "dialogsSentIconFgOver": LINK,
    "dialogsNameFgActive": "ececf1", "dialogsTextFgActive": "a9a9b3", "dialogsDateFgActive": "a9a9b3",
    "dialogsTextFgServiceActive": "ececf1", "dialogsSentIconFgActive": LINK, "dialogsSendingIconFgActive": "a9a9b3",
    "dialogsMenuIconFg": GREY, "dialogsMenuIconFgOver": TEXT, "membersAboutLimitFg": GREY,
    "contactsStatusFg": GREY, "contactsStatusFgOver": GREY, "profileStatusFgOver": GREY,
}


def mapped(name, value):
    """A colour of the night base in this theme: no blue left."""
    if not value.startswith("#") or KEPT.match(name):
        return value
    red, green, blue = (int(value[i:i + 2], 16) for i in (1, 3, 5))
    alpha = value[7:]
    hue, saturation, bright = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
    if saturation < 0.04 or not 180 <= hue * 360 <= 235:
        return value
    if saturation < 0.45 or bright < 0.35:
        return "#" + "%02x" % round(0.299 * red + 0.587 * green + 0.114 * blue) * 3 + alpha
    accent = [int(ACCENT[i:i + 2], 16) for i in (0, 2, 4)]
    more = 1.18 if "Ripple" in name else 1.09 if "BgOver" in name else 1
    return "#" + "".join("%02x" % min(255, round(one * more)) for one in accent) + alpha


def palette():
    with zipfile.ZipFile(BASE) as base:
        text = base.read("colors.tdesktop-theme").decode()
    left = dict(COLORS)
    lines = ["// Rum Highlight. Made by .github/scripts/telenok-rum-highlight.py, not by hand."]
    for name, value in re.findall(r"^(\w+): ([^;]+);", text, re.M):
        lines.append("%s: %s;" % (name, "#" + left.pop(name) if name in left else mapped(name, value)))
    # Names the base leaves to the defaults.
    lines += ["%s: #%s;" % one for one in left.items()]
    return "\n".join(lines) + "\n"


def plain(side=64):
    """The wallpaper: one colour."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", binascii.crc32(kind + data))
    rows = zlib.compress((b"\0" + bytes.fromhex(CHAT) * side) * side, 9)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", rows) + chunk(b"IEND", b""))


def files():
    return {"colors.tdesktop-theme": palette().encode(), "background.png": plain()}


def write():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as theme:
        for name, content in files().items():
            theme.writestr(zipfile.ZipInfo(name, (2026, 12, 24, 0, 0, 0)), content, zipfile.ZIP_DEFLATED)
    THEME.write_bytes(data.getvalue())


if sys.argv[1:] == ["--check"]:
    with zipfile.ZipFile(THEME) as theme:
        if {name: theme.read(name) for name in theme.namelist()} != files():
            sys.exit("rum-highlight.tdesktop-theme is not what telenok-rum-highlight.py writes")
else:
    write()
