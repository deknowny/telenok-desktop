import AppKit

// menubar <ours.svg> <Telegram's picture> <directory>: our mark in the real menu bar beside Telegram's own way to draw it, and the same
// at the pixels of a Retina screen. The drawing of ours is look.py's STATUS, put into status.swift by shots.sh.
enum Hooks { static var mark = NSImage() }
let arguments = CommandLine.arguments
let ours = NSImage(contentsOfFile: arguments[1])!, telegram = NSImage(contentsOfFile: arguments[2])!, out = arguments[3]
Hooks.mark = ours
if telegram.size.width > 24 { telegram.size = NSMakeSize(telegram.size.width / 2, telegram.size.height / 2) }

/// As upstream's generateStatusBarIcon: 24 by 20, the count in a pill over the corner of the mark.
func over(_ count: Int, _ mark: NSImage) -> NSImage {
    let image = NSImage(size: NSMakeSize(24, 20), flipped: false) { _ in
        mark.draw(in: NSMakeRect((24 - mark.size.width) / 2, 2, mark.size.width, mark.size.height))
        guard count > 0, let context = NSGraphicsContext.current?.cgContext else { return true }
        let text = NSAttributedString(string: "\(count)", attributes: [.font: NSFont.systemFont(ofSize: 8, weight: .medium), .foregroundColor: NSColor.black])
        let size = NSMakeSize(max(text.size().width + 4, 12), 12), pill = NSMakeRect(24 - size.width, 0, size.width, size.height)
        context.setBlendMode(.clear)
        context.addPath(CGPath(roundedRect: pill.insetBy(dx: -1, dy: -1).intersection(NSMakeRect(0, 0, 24, 20)), cornerWidth: 6, cornerHeight: 6, transform: nil)); context.fillPath()
        context.setBlendMode(.normal)
        context.addPath(CGPath(roundedRect: pill, cornerWidth: 6, cornerHeight: 6, transform: nil)); context.fillPath()
        context.setBlendMode(.clear)
        text.draw(at: NSMakePoint(pill.minX + (pill.width - text.size().width) / 2, 1))
        context.setBlendMode(.normal)
        return true
    }
    image.isTemplate = true
    return image
}

let counts = [0, 1, 12, 340]
let row: [NSImage] = counts.map { generateStatusBarIcon($0, color: .black) } + counts.map { over($0, telegram) }

/// The row on a light bar, a dark one and under a press, pixel by pixel.
func sheet(scale: Int, zoom: Int) {
    let bars: [(NSColor, NSColor)] = [(NSColor(white: 0.93, alpha: 1), .black), (NSColor(white: 0.12, alpha: 1), .white), (NSColor(red: 0.1, green: 0.4, blue: 0.9, alpha: 1), .white)]
    let wide = Int(row.reduce(0) { $0 + $1.size.width + 18 }) + 18
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: wide * scale, pixelsHigh: 24 * bars.count * scale, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    rep.size = NSMakeSize(CGFloat(wide), CGFloat(24 * bars.count))
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    for (line, (back, ink)) in bars.enumerated() {
        let bottom = CGFloat(24 * (bars.count - 1 - line))
        back.setFill(); NSMakeRect(0, bottom, CGFloat(wide), 24).fill()
        var x: CGFloat = 18
        for one in row {
            let place = NSMakeRect(x, bottom + (24 - one.size.height) / 2, one.size.width, one.size.height)
            let tinted = NSImage(size: one.size, flipped: false) { rect in
                one.draw(in: rect); ink.set(); rect.fill(using: .sourceAtop); return true
            }
            tinted.draw(in: place)
            x += one.size.width + 18
        }
    }
    NSGraphicsContext.current = nil
    let big = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: rep.pixelsWide * zoom, pixelsHigh: rep.pixelsHigh * zoom, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    let context = NSGraphicsContext(bitmapImageRep: big)!
    context.cgContext.interpolationQuality = .none
    context.cgContext.draw(rep.cgImage!, in: CGRect(x: 0, y: 0, width: big.pixelsWide, height: big.pixelsHigh))
    try! big.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: out + "/menubar-\(scale)x-big.png"))
}
sheet(scale: 1, zoom: 6)
sheet(scale: 2, zoom: 3)

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
var items: [NSStatusItem] = []
for one in row.reversed() {
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    item.button?.image = one
    items.append(item)
}
app.run()
