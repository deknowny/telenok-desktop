import Foundation
import SwiftSignalKit

/// Asks until there is an answer: `ask` says true for one and false when it ended with none.
public func telenokAskAgain(_ ask: Signal<Bool, NoError>, after seconds: Double) -> Signal<Bool, NoError> {
    return ask
    |> mapToSignal { answered -> Signal<Bool, NoError> in
        if answered {
            return .single(true)
        }
        return telenokAskAgain(ask, after: seconds) |> delay(seconds, queue: Queue.concurrentDefaultQueue())
    }
}
