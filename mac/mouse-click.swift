// mouse-click <x> <y>: one click as a mouse makes it, with its count told. Links in the app's screens ask for the count,
// buttons do not, and cliclick's click may come without it.
import AppKit

let point = CGPoint(x: Double(CommandLine.arguments[1])!, y: Double(CommandLine.arguments[2])!)
let source = CGEventSource(stateID: .hidSystemState)
func post(_ type: CGEventType, _ count: Int64) {
    let event = CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: point, mouseButton: .left)!
    event.setIntegerValueField(.mouseEventClickState, value: count)
    event.post(tap: .cghidEventTap)
    usleep(120_000)
}
post(.mouseMoved, 0)
post(.leftMouseDown, 1)
post(.leftMouseUp, 1)
