#!/usr/bin/env python3
"""put.py <telegram-macos checkout>: lay the test of our look beside upstream's own, with a way to make a palette as an earlier build wrote it down."""
import pathlib, sys

package = pathlib.Path(sys.argv[1]) / "packages/ColorPalette"
text = (package / "Sources/ColorPalette/ColorPalette.swift").read_text()
head = "    public func withUpdatedWallpaper(_ wallpaper: PaletteWallpaper) -> ColorPalette {\n"
assert text.count(head) == 1
body = text[text.index(head) + len(head):]
body = body[:body.index("\n    }\n")]
for name, value in (("wallpaper", "self.wallpaper"), ("background", "ground"), ("accent", "shade"), ("bubbleBackground_outgoing", "[own]")):
    old = "\n                            %s: %s," % (name, name)
    assert body.count(old) == 1, name
    body = body.replace(old, "\n                            %s: %s," % (name, value))
tests = package / "Tests/ColorPaletteTests"
(tests / "TelenokWritten.swift").write_text("import AppKit\nimport Colors\n@testable import ColorPalette\n\nextension ColorPalette {\n"
                                            "    func written(_ shade: NSColor, _ ground: NSColor, _ own: NSColor) -> ColorPalette {\n" + body + "\n    }\n}\n")
(tests / "TelenokLookTests.swift").write_text((pathlib.Path(__file__).parent / "TelenokLookTests.swift").read_text())
