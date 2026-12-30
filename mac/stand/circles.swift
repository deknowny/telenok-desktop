// circles <png> [first] [step]: which of the eight circles of the list are drawn, + or -, for a window at 220,60.
// A circle is compared with the gap under it: the list may be a card, so what is to the left of a circle says nothing.
// Under a strip (13.3.0 on the stand) the list starts a row lower, and the first sign is "-".
import AppKit
guard let data = FileManager.default.contents(atPath: CommandLine.arguments[1]), let image = NSBitmapImageRep(data: data),
      let screen = NSScreen.screens.first?.frame.width else { exit(2) }
let scale = CGFloat(image.pixelsWide) / screen
let place = CommandLine.arguments.dropFirst(2).compactMap { Double($0) }
let first = CGFloat(place.first ?? 189), step = CGFloat(place.count > 1 ? place[1] : 70)
func color(_ x: CGFloat, _ y: CGFloat) -> [CGFloat] {
    guard let one = image.colorAt(x: Int(x * scale), y: Int(y * scale))?.usingColorSpace(.deviceRGB) else { return [0, 0, 0] }
    return [one.redComponent, one.greenComponent, one.blueComponent]
}
print((0..<8).map { row in
    let y = first + step * CGFloat(row)
    return zip(color(242, y), color(242, y + step / 2)).map { abs($0 - $1) }.reduce(0, +) > 0.24 ? "+" : "-"
}.joined())
