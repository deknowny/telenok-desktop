import XCTest
import AppKit
import Colors
@testable import ColorPalette

/// A palette as an earlier build wrote it down: the accent, the ground and one's own bubble of that look over the rest.
private func written(_ base: ColorPalette, _ accent: UInt32, _ ground: UInt32, _ own: UInt32) -> ColorPalette {
    return base.written(NSColor(accent), NSColor(ground), NSColor(own))
}

private func hex(_ color: NSColor?) -> String {
    guard let color = color?.usingColorSpace(.sRGB) else { return "none" }
    return String(format: "#%02x%02x%02x", Int(round(color.redComponent * 255)), Int(round(color.greenComponent * 255)), Int(round(color.blueComponent * 255)))
}

final class TelenokLookTests: XCTestCase {
    func testTheDarkLookIsTheIPhones() {
        let night = nightAccentPalette
        XCTAssertTrue(night.telenokOurs)
        XCTAssertEqual([night.accent, night.link, night.accentIcon, night.badge].map(hex), Array(repeating: "#67648c", count: 4))
        XCTAssertEqual(hex(night.chatBackground), "#000000")
        XCTAssertEqual(hex(night.bubbleBackground_outgoing.first), "#3f3d55")
        XCTAssertEqual(hex(night.badgeMuted), "#666666")
        XCTAssertEqual(night.border.alphaComponent, 0)
    }

    func testEveryEarlierLookGivesWayToTodays() {
        for (accent, ground, own) in [(0x8a86c0, 0x1c1c20, 0x353347), (0x8a86c0, 0x1c1c1c, 0x353347), (0xc4c4c4, 0x1c1c1c, 0x3d3d3d), (0x6d6a94, 0x121214, 0x3f3d55)] as [(UInt32, UInt32, UInt32)] {
            let old = written(nightAccentPalette, accent, ground, own)
            XCTAssertEqual(hex(old.background), hex(NSColor(ground)))
            XCTAssertEqual(old.telenokRenewed(cloud: false), nightAccentPalette)
            XCTAssertEqual(old.telenokRenewed(cloud: true), old)
            XCTAssertEqual(telenokRenewedAccent(NSColor(accent).argb, parent: .nightAccent), nightAccentPalette.accent.argb)
        }
        for (accent, ground, own) in [(0x5b5788, 0xf7f7f9, 0xe4e2f2), (0x67648c, 0xf8f8fb, 0xdedbef)] as [(UInt32, UInt32, UInt32)] {
            XCTAssertEqual(written(dayClassicPalette, accent, ground, own).telenokRenewed(cloud: false), dayClassicPalette)
        }
    }

    func testAThemeOfOnesOwnStays() {
        XCTAssertEqual(nightAccentPalette.telenokRenewed(cloud: false), nightAccentPalette)
        for theirs in [whitePalette, darkPalette, systemPalette, monochromePalette, monochromeDarkPalette] {
            XCTAssertEqual(theirs.telenokRenewed(cloud: false), theirs)
        }
        // Our night with an accent the person has chosen, and our accent over a ground of theirs.
        for (accent, ground, own) in [(0xf83b4c, 0x1c1c1c, 0x353347), (0x8a86c0, 0x203040, 0x353347), (0x6d6a94, 0x121214, 0x115533)] as [(UInt32, UInt32, UInt32)] {
            let theirs = written(nightAccentPalette, accent, ground, own)
            XCTAssertEqual(theirs.telenokRenewed(cloud: false), theirs)
        }
        XCTAssertEqual(telenokRenewedAccent(0xfff83b4c, parent: .nightAccent), 0xfff83b4c)
        XCTAssertEqual(telenokRenewedAccent(0xff8a86c0, parent: .dark), 0xff8a86c0)
    }

    /// The iPhone's theme parameters in "Rum Highlight", key for key.
    func testAMiniAppIsToldTheIPhonesColours() {
        let phone = ["webBg": "#000000", "webSecondaryBg": "#000000", "webSectionBg": "#1c1c1d", "webHeaderBg": "#1a1a1a", "webBottomBarBg": "#1d1d1d", "webText": "#ffffff",
                     "webHint": "#98989e", "webSubtitle": "#98989e", "webLink": "#67648c", "webButton": "#67648c", "webButtonText": "#ffffff", "webAccentText": "#67648c",
                     "webSectionHeader": "#8d8e93", "webSectionSeparator": "#545458", "webDestructive": "#eb5545"]
        for (role, value) in phone {
            XCTAssertEqual(hex(nightAccentPalette.telenokColor(role)), value, role)
            XCTAssertNil(darkPalette.telenokColor(role), role)
        }
    }
}
