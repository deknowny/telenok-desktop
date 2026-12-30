import CoreGraphics
import Foundation

// scroll <steps>: turns the wheel where the pointer is, a little at a time.
let steps = Int(CommandLine.arguments[1])!
for _ in 0..<abs(steps) {
    CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 1, wheel1: steps > 0 ? 40 : -40, wheel2: 0, wheel3: 0)!.post(tap: .cghidEventTap)
    usleep(16000)
}
