// circles <png>: which of the eight circles of the list are drawn, + or -, for a window at 220,60.
// A circle's place is compared with the empty strip to the left of it.
import AppKit
guard let data = FileManager.default.contents(atPath: CommandLine.arguments[1]), let image = NSBitmapImageRep(data: data),
      let screen = NSScreen.screens.first?.frame.width else { exit(2) }
let scale = CGFloat(image.pixelsWide) / screen
func color(_ x: CGFloat, _ y: CGFloat) -> [CGFloat] {
    guard let one = image.colorAt(x: Int(x * scale), y: Int(y * scale))?.usingColorSpace(.deviceRGB) else { return [0, 0, 0] }
    return [one.redComponent, one.greenComponent, one.blueComponent]
}
print((0..<8).map { row in
    let y = CGFloat(185 + 70 * row)
    return zip(color(236, y), color(226, y)).map { abs($0 - $1) }.reduce(0, +) > 0.24 ? "+" : "-"
}.joined())
