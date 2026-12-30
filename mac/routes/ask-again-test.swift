import Foundation
import SwiftSignalKit

func check(_ right: Bool, _ what: String) {
    if !right {
        print("FAILED: " + what)
        exit(1)
    }
}

let lock = NSLock()
var asked = 0
/// The first try ends with no answer, the second one has it.
let ask = Signal<Bool, NoError> { subscriber in
    lock.lock()
    asked += 1
    let answered = asked > 1
    lock.unlock()
    subscriber.putNext(answered)
    subscriber.putCompletion()
    return EmptyDisposable
}

let done = DispatchSemaphore(value: 0)
var answers = 0
let first = telenokAskAgain(ask, after: 0.2).start(next: { _ in
    answers += 1
    done.signal()
})
check(asked == 1 && answers == 0, "no answer yet")
check(done.wait(timeout: .now() + 5.0) == .success, "the second try answers")
Thread.sleep(forTimeInterval: 0.6)
check(asked == 2 && answers == 1, "nobody asks after the answer")
first.dispose()

asked = -100
let closed = telenokAskAgain(ask, after: 0.2).start(next: { _ in })
closed.dispose()
let before = asked
Thread.sleep(forTimeInterval: 0.6)
check(asked == before, "nobody asks once the sheet is gone")
print("ask again: right")
