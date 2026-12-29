#!/usr/bin/env python3
"""Makes Telegram/Resources/rum-highlight.tdesktop-theme: the «Rum Highlight» look for Desktop,
and rum-highlight-day.tdesktop-theme, the same look for the day.

The cloud theme has a file for iOS only, so its colours are here by hand, under Desktop's names. The rest comes from the
night base: its blue greys become plain greys, its blue accents become the theme's accent.

    telenok-rum-highlight.py          writes the themes
    telenok-rum-highlight.py --check  fails when a file is not what this script writes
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

ACCENT = "67648c"
LINK = "b4b0dc"  # The accent as a text: ACCENT itself is too dark to read.
OUT = "353347"  # The outgoing bubble.
IN = "2a2a2a"
CHAT = "181818"  # A soft dark, not black: the list and the bars are almost the same.
BAR = "1c1c1c"
FIELD = "2b2b2b"
BLOCK = "212121"
TEXT = "e4e4e9"
GREY = "9d9da7"
CHOSEN = "2b2b2b"  # The open chat.
BADGE = "5f5b8c"

# Colours of people, files and warnings stay as they are.
KEPT = re.compile(r"historyPeer\d|msgFile\d|mediaviewFile\w+CornerFg|youtubePlay|titleButtonClose\w*Bg\w*Over")

COLORS = {
    # The window and its lists. Rows of a box are painted by windowBg, so boxBg is the same.
    "windowBg": BAR, "windowFg": TEXT, "windowFgOver": TEXT,
    "windowBgOver": FIELD, "windowBgRipple": "313131",
    "windowSubTextFg": GREY, "windowSubTextFgOver": GREY,
    "windowBoldFg": TEXT, "windowBoldFgOver": TEXT,
    "windowBgActive": ACCENT, "windowActiveTextFg": LINK, "windowShadowFgFallback": "000000",
    "boxBg": BAR, "boxSearchBg": BAR, "boxTitleFg": TEXT, "boxDividerBg": CHAT,
    "boxTextFgGood": "30cf30", "boxTextFgError": "eb5545",
    "contactsBg": BAR, "contactsBgOver": "313131", "contactsStatusFgOnline": LINK,
    "lightButtonBg": BAR, "lightButtonBgOver": "2a2a2a", "lightButtonBgRipple": "313131",
    "attentionButtonFg": "eb5545", "attentionButtonFgOver": "eb5545",
    "menuBg": "252525", "menuBgOver": "393939", "menuBgRipple": "434343", "menuSeparatorFg": "3a3a3a",
    "menuIconFg": GREY, "menuIconFgOver": TEXT, "menuFgDisabled": "666666",
    "placeholderFg": GREY, "placeholderFgActive": GREY,
    "filterInputInactiveBg": FIELD, "filterInputActiveBg": FIELD, "filterInputBorderFg": FIELD,
    "tooltipBg": "252525", "tooltipFg": TEXT, "tooltipBorderFg": "252525",
    "titleBg": BAR, "titleBgActive": BAR, "titleButtonBgActive": BAR,
    "titleButtonCloseBgActive": BAR,
    "introTitleFg": TEXT, "introDescriptionFg": GREY, "introErrorFg": "eb5545",
    "introCoverTopBg": BLOCK, "introCoverBottomBg": BLOCK, "introCoverIconsFg": "313131",
    "introCoverPlaneTrace": "313131",
    "sideBarBg": BAR, "sideBarBgActive": "2a2a2a", "sideBarBgRipple": "313131",
    "sideBarTextFg": GREY, "sideBarIconFg": GREY, "sideBarBadgeBgMuted": "3b3b3b",
    # The list of chats.
    "dialogsNameFg": TEXT, "dialogsDateFg": GREY, "dialogsDateFgOver": GREY,
    "dialogsTextFg": GREY, "dialogsTextFgOver": GREY,
    "dialogsTextFgService": TEXT, "dialogsTextFgServiceOver": TEXT, "dialogsDraftFg": "dd4b39",
    "dialogsVerifiedIconFg": TEXT, "dialogsSendingIconFg": TEXT,
    "dialogsUnreadBgMuted": "3b3b3b", "dialogsUnreadBgMutedOver": "3b3b3b",
    "dialogsOnlineBadgeFg": "6fbf73", "dialogsOnlineBadgeFgActive": "6fbf73",
    "dialogsMentionIconFg": LINK,
    "dialogsBgOver": "232323", "dialogsRippleBg": "2b2b2b",
    "dialogsBgActive": CHOSEN, "dialogsRippleBgActive": "343434", "dialogsDraftFgActive": "dd6b5d",
    "dialogsUnreadFgActive": "f1f0f7", "dialogsUnreadBgMutedActive": "3b3b3b",
    "searchedBarBg": BLOCK, "searchedBarFg": TEXT,
    # A chat.
    "topBarBg": BAR, "historyComposeAreaBg": BAR, "historyPinnedBg": BAR, "reportSpamBg": BAR,
    "historyComposeButtonBgOver": "232323", "historyComposeButtonBgRipple": "313131",
    "historyUnreadBarBg": BLOCK, "historyUnreadBarFg": GREY, "historyUnreadBarBorder": BLOCK + "00",
    "historyToDownBg": BLOCK, "historyToDownBgOver": "2a2a2a", "historyToDownBgRipple": "313131",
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
    "botKbBg": "313131", "botKbDownBg": "3a3a3a",
    "botKbPrimaryBg": ACCENT + "cc", "botKbInlinePrimaryBg": ACCENT + "b3",
    "emojiPanBg": BLOCK, "emojiPanCategories": BLOCK, "emojiPanHeaderBg": BLOCK + "f2", "emojiIconFg": GREY,
    "notificationBg": BLOCK, "mediaPlayerBg": BAR, "currencyFg": ACCENT,
    "mainMenuCoverBg": BLOCK, "mainMenuCloudBg": "313131",
    # Calls.
    "callBg": BLOCK + "f5", "callBgOpaque": BLOCK, "callBgButton": BLOCK + "7f",
    "callAnswerBg": "08a723", "callAnswerRipple": "0bb82a", "callAnswerBgOuter": "08a72326",
    "groupCallBg": BLOCK, "groupCallMembersBg": "272727", "groupCallMembersBgOver": "313131",
    "groupCallMembersBgRipple": "393939", "groupCallMenuBg": "252525", "groupCallMenuBgOver": "313131",
    "groupCallMenuBgRipple": "393939",
    # What the base has brighter than the rest of this theme.
    "shadowFg": "272727ff", "titleFg": GREY, "titleFgActive": TEXT,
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


# The day. Its accent is darker, to be read as a text over white.
DAY_ACCENT = "4f4b7a"
DAY_CHAT = "ffffff"
DAY_LIST = "f7f7f9"
DAY_FIELD = "dfdfe3"
DAY_TEXT = "1f1f24"
DAY_GREY = "5a5a64"
DAY_CHOSEN = "dfdfe3"
DAY_LINE = "e6e6eb"
DAY_IN = "e9e9ed"
DAY_OUT = "e4e2f2"
DAY_BADGE = "6a66a0"

DAY_COLORS = {
    # The window and its lists. Rows of a box are painted by windowBg, so boxBg is the same.
    "windowFg": DAY_TEXT, "windowFgOver": DAY_TEXT, "windowBoldFg": DAY_TEXT, "windowBoldFgOver": DAY_TEXT,
    "windowSubTextFg": DAY_GREY, "windowSubTextFgOver": DAY_GREY, "windowActiveTextFg": DAY_ACCENT,
    "windowBgActive": DAY_BADGE, "windowBgOver": "ececef", "windowBgRipple": DAY_LINE, "shadowFg": DAY_LINE,
    "titleBg": DAY_LIST, "titleBgActive": DAY_LIST, "titleButtonBgActive": DAY_LIST,
    "titleButtonCloseBgActive": DAY_LIST, "titleFg": DAY_GREY, "titleFgActive": DAY_TEXT,
    "boxTitleFg": DAY_TEXT, "boxTitleAdditionalFg": DAY_GREY, "boxDividerBg": DAY_LIST,
    "menuIconFg": DAY_GREY, "menuIconFgOver": DAY_TEXT, "emojiIconFg": DAY_GREY, "emojiPanCategories": DAY_LIST,
    "placeholderFg": DAY_GREY, "placeholderFgActive": DAY_GREY,
    "filterInputInactiveBg": DAY_FIELD, "filterInputActiveBg": DAY_FIELD, "filterInputBorderFg": DAY_FIELD,
    "contactsStatusFg": DAY_GREY, "contactsStatusFgOver": DAY_GREY, "contactsStatusFgOnline": DAY_ACCENT,
    "sideBarBg": "ededf1", "sideBarBgActive": "dfdfe6", "sideBarBgRipple": "d5d5dd",
    "sideBarTextFg": DAY_GREY, "sideBarIconFg": DAY_GREY,
    "sideBarTextFgActive": DAY_ACCENT, "sideBarIconFgActive": DAY_ACCENT,
    "sideBarBadgeBg": DAY_BADGE, "sideBarBadgeBgMuted": "70707a",
    # The list of chats.
    "dialogsBg": DAY_LIST, "dialogsBgOver": "ececef", "dialogsRippleBg": DAY_LINE,
    "dialogsBgActive": DAY_CHOSEN, "dialogsRippleBgActive": "d3d3d9",
    "dialogsNameFg": DAY_TEXT, "dialogsNameFgOver": DAY_TEXT, "dialogsNameFgActive": DAY_TEXT,
    "dialogsTextFg": DAY_GREY, "dialogsTextFgOver": DAY_GREY, "dialogsTextFgActive": "55555f",
    "dialogsDateFg": DAY_GREY, "dialogsDateFgOver": DAY_GREY, "dialogsDateFgActive": "55555f",
    "dialogsTextFgService": DAY_ACCENT, "dialogsTextFgServiceOver": DAY_ACCENT,
    "dialogsTextFgServiceActive": DAY_ACCENT, "dialogsArchiveFg": DAY_GREY, "dialogsArchiveFgOver": DAY_GREY,
    "dialogsDraftFg": "c23b2b", "dialogsDraftFgActive": "b93628",
    "dialogsMenuIconFg": DAY_GREY, "dialogsMenuIconFgOver": DAY_TEXT,
    "dialogsUnreadBg": DAY_BADGE, "dialogsUnreadBgOver": DAY_BADGE, "dialogsUnreadBgActive": DAY_BADGE,
    # One color of the text is for both badges, so the muted one can't be light.
    "dialogsUnreadBgMuted": "70707a", "dialogsUnreadBgMutedOver": "70707a", "dialogsUnreadBgMutedActive": "70707a",
    "dialogsUnreadFg": "ffffff", "dialogsUnreadFgOver": "ffffff", "dialogsUnreadFgActive": "ffffff",
    "dialogsSentIconFg": DAY_ACCENT, "dialogsSentIconFgOver": DAY_ACCENT, "dialogsSentIconFgActive": DAY_ACCENT,
    "dialogsSendingIconFg": DAY_GREY, "dialogsSendingIconFgActive": DAY_GREY,
    "dialogsOnlineBadgeFg": "3f9a48", "dialogsOnlineBadgeFgActive": "3f9a48",
    "dialogsVerifiedIconBgActive": DAY_BADGE, "dialogsVerifiedIconFgActive": "ffffff",
    # A chat.
    "historyTextInFg": DAY_TEXT, "historyTextOutFg": DAY_TEXT,
    "msgInBg": DAY_IN, "msgInBgSelected": "d3d0e6", "msgOutBg": DAY_OUT, "msgOutBgSelected": "ccc8e4",
    "msgInShadow": "00000000", "msgInShadowSelected": "00000000",
    "msgOutShadow": "00000000", "msgOutShadowSelected": "00000000",
    "msgInDateFg": DAY_GREY, "msgInDateFgSelected": DAY_TEXT,
    "msgOutDateFg": "5b5875", "msgOutDateFgSelected": DAY_TEXT,
    "msgServiceBg": "f4f4f7", "msgServiceFg": "5f5f69", "msgServiceBgSelected": "d3d0e6",
    "historyLinkInFg": DAY_ACCENT, "historyLinkOutFg": DAY_ACCENT,
    "historyUnreadBarBg": DAY_LIST, "historyUnreadBarFg": DAY_GREY,
    "historyScrollBarBg": "00000040", "historyScrollBarBgOver": "0000005c",
    "historyScrollBg": "0000000f", "historyScrollBgOver": "00000018",
}


def day(name, value):
    """A colour of the day base in this theme: blue and the green of what is sent become the accent."""
    if not value.startswith("#") or KEPT.match(name) or name.startswith(("mediaview", "call", "groupCall")):
        return value
    hue, light, saturation = colorsys.rgb_to_hls(*(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    sent = 60 <= hue * 360 < 170 and ("Out" in name or name.startswith("history"))
    if saturation < 0.05 or not (sent or 185 <= hue * 360 <= 225):
        return value
    accent = colorsys.rgb_to_hls(*(int(DAY_ACCENT[i:i + 2], 16) / 255 for i in (0, 2, 4)))
    red, green, blue = colorsys.hls_to_rgb(accent[0], max(light - 0.06, accent[1]), min(saturation, 0.3))
    return "#%02x%02x%02x" % tuple(round(one * 255) for one in (red, green, blue)) + value[7:]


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


def palette(base_name, colors, mapped):
    with zipfile.ZipFile(RESOURCES / base_name) as base:
        text = base.read("colors.tdesktop-theme").decode()
    left = dict(colors)
    lines = ["// Rum Highlight. Made by .github/scripts/telenok-rum-highlight.py, not by hand."]
    for name, value in re.findall(r"^(\w+): ([^;]+);", text, re.M):
        lines.append("%s: %s;" % (name, "#" + left.pop(name) if name in left else mapped(name, value)))
    # Names the base leaves to the defaults.
    lines += ["%s: #%s;" % one for one in left.items()]
    return "\n".join(lines) + "\n"


def plain(color, side=64):
    """The wallpaper: one colour."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", binascii.crc32(kind + data))
    rows = zlib.compress((b"\0" + bytes.fromhex(color) * side) * side, 9)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", rows) + chunk(b"IEND", b""))


THEMES = {
    "rum-highlight.tdesktop-theme": ("night-custom-base.tdesktop-theme", COLORS, mapped, CHAT),
    "rum-highlight-day.tdesktop-theme": ("day-custom-base.tdesktop-theme", DAY_COLORS, day, DAY_CHAT),
}


def files(name):
    base, colors, mapper, chat = THEMES[name]
    return {"colors.tdesktop-theme": palette(base, colors, mapper).encode(), "background.png": plain(chat)}


def write(name):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as theme:
        for one, content in files(name).items():
            theme.writestr(zipfile.ZipInfo(one, (2026, 12, 24, 0, 0, 0)), content, zipfile.ZIP_DEFLATED)
    (RESOURCES / name).write_bytes(data.getvalue())


for name in THEMES:
    if sys.argv[1:] == ["--check"]:
        with zipfile.ZipFile(RESOURCES / name) as theme:
            if {one: theme.read(one) for one in theme.namelist()} != files(name):
                sys.exit(name + " is not what telenok-rum-highlight.py writes")
    else:
        write(name)
