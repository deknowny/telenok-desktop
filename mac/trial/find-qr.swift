// Is there a sign-in code of Telegram on the screen: exits 0 when there is one. What it says is not printed.
import AppKit
import Vision

let file = NSTemporaryDirectory() + "find-qr.png"
let shot = Process()
shot.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
shot.arguments = ["-x", file]
try shot.run()
shot.waitUntilExit()
guard let image = NSImage(contentsOfFile: file)?.cgImage(forProposedRect: nil, context: nil, hints: nil) else { exit(2) }
let request = VNDetectBarcodesRequest()
request.symbologies = [.qr]
try VNImageRequestHandler(cgImage: image).perform([request])
exit((request.results ?? []).contains { $0.payloadStringValue?.hasPrefix("tg://login") == true } ? 0 : 1)
