#!/usr/bin/env python3
"""mock.py <out.json>: made-up themes for `loom shot` of the page, in the colours the app's own themes have."""
import colorsys
import json
import sys


def argb(text):
    return 0xFF000000 | int(text.lstrip("#"), 16)


def tinted(accent, share, bright):
    red, green, blue = (int(accent[i:i + 2], 16) / 255 for i in (1, 3, 5))
    hue, deep, high = colorsys.rgb_to_hsv(red, green, blue)
    return "#%02x%02x%02x" % tuple(round(255 * one) for one in colorsys.hsv_to_rgb(min(1, hue * 1.024), deep * share, high * bright))


def hsb(accent):
    red, green, blue = (int(accent[i:i + 2], 16) / 255 for i in (1, 3, 5))
    hue, deep, high = colorsys.rgb_to_hsv(red, green, blue)
    return {"hue": hue * 360, "saturation": deep, "brightness": high}


def tile(name, title, colours, **more):
    listed, chat, chosen, incoming, out, text, grey, out_text, accent = colours
    return {"id": name, "title": title, "selected": False, "ready": True, "list": argb(listed), "chat": argb(chat), "chosen": argb(chosen), "in": argb(incoming),
            "out": [argb(one) for one in out], "text": argb(text), "grey": argb(grey), "outText": argb(out_text), "accent": argb(accent), **more}


RUM = {True: ("#121214", "#000000", "#2c2c31", "#1a1a1a", ["#3f3d55"], "#ffffff", "#8d8e93", "#ffffff", "#67648c"),
       False: ("#f8f8fb", "#ffffff", "#e4e3ec", "#f0f0f5", ["#dedbef"], "#000000", "#6d6d75", "#000000", "#67648c")}
DARK = ["#f83b4c", "#ff7519", "#eba239", "#29b327", "#00c2ed", "#7748ff", "#ff5da2"]
LIGHT = [("#5a9e29", "#dcf8c6"), ("#f55783", "#d6f5ff"), ("#7e5fe5", "#f5e2ff"), ("#ff5fa9", "#fff4d7"), ("#199972", "#fffec7"), ("#009eee", "#94fff9")]


def tiles(dark, chosen):
    all_of = [tile("ours", "Rum Highlight", RUM[dark])]
    if dark:
        for i, one in enumerate(DARK, 1):
            all_of.append(tile("a%d" % i, "", (tinted(one, .585, .25), tinted(one, .57, .14), "#616161", tinted(one, .573, .28), [tinted(one, .8, .6)], "#ffffff", "#9a9aa4", "#ffffff", one), hsb=hsb(one)))
        all_of += [tile("system", "", ("#292a2f", "#1e1f24", "#616161", "#3a3b40", ["#0067d9"], "#ffffff", "#8b8c92", "#ffffff", "#3ea6ff")),
                   tile("monochromeDark", "", ("#1c1c1e", "#161617", "#616161", "#2a2a2c", ["#e6e6e6"], "#ffffff", "#8e8e93", "#000000", "#e6e6e6"))]
    else:
        for i, (one, out) in enumerate(LIGHT, 1):
            all_of.append(tile("a%d" % i, "", ("#ffffff", "#ffffff", "#e8e8e8", "#f0f0f5", [out], "#000000", "#999999", "#000000", one), hsb=hsb(one)))
        all_of += [tile("day", "", ("#ffffff", "#ffffff", "#e8e8e8", "#f5f5f5", ["#5ca7dd", "#3f8fcf"], "#000000", "#999999", "#ffffff", "#2481cc")),
                   tile("monochrome", "", ("#ffffff", "#f3f3f3", "#e8e8e8", "#ffffff", ["#dcdcdc"], "#000000", "#8e8e93", "#000000", "#1c1c1e"))]
    for one in all_of:
        one["selected"] = one["id"] == chosen
    return all_of


def data(dark, chosen="ours", bubbled=True, system=False, **more):
    all_of = tiles(dark, chosen) + more.pop("extra", [])
    look = next(one for one in all_of if one["id"] == chosen)
    return {"ready": True, "bubbled": bubbled, "tails": False, "dark": dark, "nameColor": "", "tiles": all_of, "look": look, "systemBased": system, "scheduled": False, "activeParent": "nightAccent" if dark else "dayClassic",
            "parent": chosen if chosen.startswith("monochrome") else "nightAccent" if dark else "dayClassic", "activeCloud": None, "customAccent": False, "families": ["system", "rounded"], "fontFamily": "system", "fontSize": 13,
            "backdrop": look["chat"], "preview": 1, "saturation": 1, "tint": None, **more}


cloud = [tile("c1", "Evening in the mountains", ("#1b2430", "#101820", "#33415a", "#223040", ["#355c7d", "#6c5b7b"], "#ffffff", "#8fa0b3", "#ffffff", "#f67280"), cloud=True, creator=True),
         tile("c2", "Loading", RUM[True], cloud=True, ready=False)]
json.dump({"width": 640, "height": 900, "state": {"data": data(True), "tip": False}, "scenarios": {
    "light": {"state": {"data": data(False), "tip": False}},
    "tip": {"height": 460, "state": {"data": data(True), "tip": True}},
    "tiplight": {"height": 460, "state": {"data": data(False, system=True), "tip": True}},
    "lines": {"height": 460, "state": {"data": data(True, chosen="system", bubbled=False), "tip": True}},
    "cloud": {"state": {"data": data(True, chosen="monochromeDark", extra=cloud), "tip": False}},
    "narrow": {"width": 400, "state": {"data": data(True, chosen="a5"), "tip": True}},
    "loading": {"state": {"data": {**data(True), "ready": False, "tiles": None, "look": None}, "tip": False}}}}, open(sys.argv[1], "w"), indent=1)
