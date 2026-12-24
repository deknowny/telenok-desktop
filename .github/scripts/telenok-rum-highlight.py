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
OUT = "3f3d55"  # The outgoing bubble.
IN = "1d1d1d"
BAR = "1a1a1a"  # iOS's bars over black.
BLOCK = "1c1c1d"
GREY = "8d8e93"

# Colours of people, files and warnings stay as they are.
KEPT = re.compile(r"historyPeer\d|msgFile\d|mediaviewFile\w+CornerFg|youtubePlay|titleButtonClose\w*Bg\w*Over")

COLORS = {
    # The window and its lists.
    "windowBg": "000000", "windowFg": "ffffff", "windowFgOver": "ffffff",
    "windowBgOver": "232325", "windowBgRipple": "313135",
    "windowSubTextFg": "98989e", "windowSubTextFgOver": "a5a5ab",
    "windowBoldFg": "ffffff", "windowBoldFgOver": "ffffff",
    "windowBgActive": ACCENT, "windowActiveTextFg": ACCENT, "windowShadowFgFallback": "000000",
    "boxBg": BLOCK, "boxSearchBg": BLOCK, "boxTitleFg": "ffffff", "boxDividerBg": "0f0f0f",
    "boxTextFgGood": "30cf30", "boxTextFgError": "eb5545",
    "contactsBg": BLOCK, "contactsBgOver": "313135", "contactsStatusFgOnline": ACCENT,
    "lightButtonBg": BLOCK, "lightButtonBgOver": "2a2a2c", "lightButtonBgRipple": "313135",
    "attentionButtonFg": "eb5545", "attentionButtonFgOver": "eb5545",
    "menuBg": "252525", "menuBgOver": "39393b", "menuBgRipple": "434346", "menuSeparatorFg": "3a3a3c",
    "menuIconFg": GREY, "menuIconFgOver": "ffffff", "menuFgDisabled": "666666",
    "placeholderFg": "8f8f8f", "placeholderFgActive": "666666",
    "filterInputInactiveBg": BLOCK, "filterInputActiveBg": BLOCK, "filterInputBorderFg": BLOCK,
    "tooltipBg": "252525", "tooltipFg": "ffffff", "tooltipBorderFg": "252525",
    "titleBg": "000000", "titleBgActive": "000000", "titleButtonBgActive": "000000",
    "titleButtonCloseBgActive": "000000",
    "introTitleFg": "ffffff", "introDescriptionFg": "98989e", "introErrorFg": "eb5545",
    "introCoverTopBg": BLOCK, "introCoverBottomBg": BLOCK, "introCoverIconsFg": "313135",
    "introCoverPlaneTrace": "313135",
    "sideBarBg": BAR, "sideBarBgActive": "2a2a2c", "sideBarBgRipple": "313135",
    "sideBarTextFg": "828282", "sideBarIconFg": "828282", "sideBarBadgeBgMuted": "666666",
    # The list of chats.
    "dialogsNameFg": "ffffff", "dialogsDateFg": GREY, "dialogsDateFgOver": GREY,
    "dialogsTextFg": GREY, "dialogsTextFgOver": GREY,
    "dialogsTextFgService": "ffffff", "dialogsTextFgServiceOver": "ffffff", "dialogsDraftFg": "dd4b39",
    "dialogsVerifiedIconFg": "ffffff", "dialogsSendingIconFg": "ffffff",
    "dialogsUnreadBgMuted": "666666", "dialogsUnreadBgMutedOver": "666666",
    "dialogsOnlineBadgeFg": "4cc91f", "dialogsMentionIconFg": ACCENT,
    "dialogsBgOver": "191919", "dialogsRippleBg": "232325",
    "dialogsBgActive": OUT, "dialogsRippleBgActive": "4a4764", "dialogsDraftFgActive": "ffffffcc",
    "dialogsUnreadFgActive": OUT, "dialogsUnreadBgMutedActive": "a2a1b0",
    "searchedBarBg": BLOCK, "searchedBarFg": "ffffff",
    # A chat.
    "topBarBg": BAR, "historyComposeAreaBg": BAR, "historyPinnedBg": BAR, "reportSpamBg": BAR,
    "historyComposeButtonBgOver": "232325", "historyComposeButtonBgRipple": "313135",
    "historyUnreadBarBg": "1b1b1b", "historyUnreadBarBorder": "1b1b1b00",
    "historyToDownBg": BLOCK, "historyToDownBgOver": "2a2a2c", "historyToDownBgRipple": "313135",
    "historyToDownFg": "ffffff",
    "msgInBg": IN, "msgOutBg": OUT, "msgInBgSelected": "4a4866", "msgOutBgSelected": "5a5779",
    "msgInShadow": "00000000", "msgInShadowSelected": "00000000", "msgOutShadowSelected": "00000000",
    "msgInDateFg": "ffffff7f", "msgInDateFgSelected": "ffffff7f",
    "msgOutDateFg": "ffffff7f", "msgOutDateFgSelected": "ffffff7f",
    "msgServiceBg": "1f1f1f", "msgServiceBgSelected": ACCENT, "historySendingInIconFg": "ffffff7f",
    "historyLinkInFgSelected": "ffffff",
    "msgInMonoFg": "ffffffcc", "msgInMonoFgSelected": "ffffff",
    "msgOutMonoFg": "ffffffcc", "msgOutMonoFgSelected": "ffffff",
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


def black(side=64):
    """The wallpaper."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", binascii.crc32(kind + data))
    rows = zlib.compress((b"\0" + b"\0" * 3 * side) * side, 9)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", rows) + chunk(b"IEND", b""))


def files():
    return {"colors.tdesktop-theme": palette().encode(), "background.png": black()}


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
