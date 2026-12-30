import CoreGraphics
import Foundation

// Writes the code of every key pressed on this machine; only for a runner of CI.
setvbuf(stdout, nil, _IOLBF, 0)
let tap = CGEvent.tapCreate(tap: .cgSessionEventTap, place: .tailAppendEventTap, options: .listenOnly, eventsOfInterest: 1 << CGEventType.keyDown.rawValue, callback: { _, _, event, _ in
    print("key", event.getIntegerValueField(.keyboardEventKeycode))
    return Unmanaged.passUnretained(event)
}, userInfo: nil)
guard let tap else { print("no ears"); exit(1) }
CFRunLoopAddSource(CFRunLoopGetCurrent(), CFMachPortCreateRunLoopSource(nil, tap, 0), .commonModes)
CFRunLoopRun()
