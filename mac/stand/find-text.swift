// The middle of a text on the screen, in points: find-text <text> [<text>…]. Prints "x y" of the first found.
import AppKit
import Vision

let file = NSTemporaryDirectory() + "find-text.png"
let shot = Process()
shot.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
shot.arguments = ["-x", file]
try shot.run()
shot.waitUntilExit()
guard let image = NSImage(contentsOfFile: file)?.cgImage(forProposedRect: nil, context: nil, hints: nil),
      let screen = NSScreen.screens.first?.frame.size else { exit(2) }
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = ["ru-RU", "en-US"]
try VNImageRequestHandler(cgImage: image).perform([request])
for wanted in CommandLine.arguments.dropFirst() {
    for one in request.results ?? [] where one.topCandidates(1).first?.string.trimmingCharacters(in: .whitespaces) == wanted {
        print(Int(one.boundingBox.midX * screen.width), Int((1 - one.boundingBox.midY) * screen.height))
        exit(0)
    }
}
exit(1)
