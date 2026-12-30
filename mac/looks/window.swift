// The number of the largest window of a process: window <pid>. `screencapture -o -l` then takes it alone, its corners clear.
import Cocoa
let pid = Int(CommandLine.arguments[1])!
let all = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []
func area(_ one: [String: Any]) -> Double {
    let bounds = one[kCGWindowBounds as String] as? [String: Double] ?? [:]
    return (bounds["Width"] ?? 0) * (bounds["Height"] ?? 0)
}
let mine = all.filter { $0[kCGWindowOwnerPID as String] as? Int == pid && $0[kCGWindowLayer as String] as? Int == 0 }
if let one = mine.max(by: { area($0) < area($1) }) { print(one[kCGWindowNumber as String] as? Int ?? 0) }
