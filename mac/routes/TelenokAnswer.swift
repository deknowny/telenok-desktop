import Foundation
import SwiftSignalKit
internal import TelegramApi
import MtProtoKit

/// Fires once Telegram itself has answered through this network, before a sign-in too. The status of the connection says
/// less: a server in between may take the connection and carry nothing after that.
public func telenokTelegramAnswered(network: Network) -> Signal<Bool, NoError> {
    let ask = network.request(Api.functions.help.getNearestDc())
    |> map { _ -> Bool in
        return true
    }
    |> `catch` { error -> Signal<Bool, NoError> in
        // Telegram's refusal is an answer; 500 is also what the app says by itself.
        return .single(error.errorCode >= 300 && error.errorCode < 500)
    }
    // Soon: the sheet waits for 15 seconds in all.
    return telenokAskAgain(ask, after: 2.0)
}
