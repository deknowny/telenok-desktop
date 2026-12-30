#!/usr/bin/env python3
"""After routes.py: what Telenok for iPhone already corrected in the code both programs share.

    messages.py <checkout>

A message that came and was lost is looked for, a sign-in finished twice leaves the account alone, a repeated answer does
not end a call, and the engine alone picks where to connect. The files themselves are in messages/.
"""
import apply
from apply import HERE, IOS, SRC, edit

CORE = IOS + "TelegramCore/Sources/"
RUST = IOS + "MTProtoRustEngine/Sources/MTProtoRustEngine/"


def put(name, folder):
    target = SRC / folder / name
    if target.exists():
        raise SystemExit("%s is there already" % target)
    target.write_text((HERE / "messages" / name).read_text(encoding="utf-8"), encoding="utf-8")
    print("added", folder + name)


def lost():
    """The engine tells of a packet it could not read (event 45), another session of the account may get an update it has
    nobody to hand to, and a loss may show in nothing at all: the account's counters are asked for."""
    put("CatchUpRule.swift", CORE + "State/")
    put("TelenokCatchUp.swift", CORE + "State/")
    put("RustStrayUpdates.swift", RUST)
    edit(CORE + "Network/NetworkEngine.swift",
         ("    /// order. `message` is the value produced by `MTContext.serialization.parseMessage`.\n    func networkSessionDidReceive(message: Any)\n}\n",
          "    /// order. `message` is the value produced by `MTContext.serialization.parseMessage`.\n    func networkSessionDidReceive(message: Any)\n"
          "    /// An update of the account is lost, or came to a session without a receiver: the receiver looks for it.\n"
          "    func networkSessionUpdateCameElsewhere()\n}\n\n"
          "public extension NetworkEngineUpdateSink {\n    func networkSessionUpdateCameElsewhere() {\n    }\n}\n", 1))
    edit(CORE + "Network/RecordingNetworkEngine.swift",
         ("    func networkSessionDidReceive(message: Any) {\n        self.sink.networkSessionDidReceive(message: message)\n    }\n",
          "    func networkSessionDidReceive(message: Any) {\n        self.sink.networkSessionDidReceive(message: message)\n    }\n\n"
          "    func networkSessionUpdateCameElsewhere() {\n        self.sink.networkSessionUpdateCameElsewhere()\n    }\n", 1))
    edit(CORE + "State/UpdateMessageService.swift",
         ("    let pipe: ValuePipe<[UpdateGroup]> = ValuePipe()\n",
          "    let pipe: ValuePipe<[UpdateGroup]> = ValuePipe()\n    /// Set before the service becomes a sink.\n    var updateCameElsewhere: (() -> Void)?\n", 1),
         ("    func putNext(_ groups: [UpdateGroup]) {\n",
          "    func networkSessionUpdateCameElsewhere() {\n        self.updateCameElsewhere?()\n    }\n    \n    func putNext(_ groups: [UpdateGroup]) {\n", 1))
    edit(CORE + "State/AccountStateManager.swift",
         ("        private let updateServiceDisposable = MetaDisposable()\n",
          "        private let updateServiceDisposable = MetaDisposable()\n        private var catchUp: TelenokCatchUp?\n", 1),
         ("                    self.network.addUpdateSink(self.updateService!)\n",
          "                    // A reset is what both paths, the core's and the old one, answer with a getDifference.\n"
          "                    let catchUp = TelenokCatchUp(queue: self.queue, postbox: self.postbox, network: self.network, isForeground: self.shouldKeepOnlinePresence, lost: { [weak self] in\n"
          "                        self?.addUpdateGroups([.reset(.none)])\n                    })\n"
          "                    self.catchUp = catchUp\n"
          "                    self.updateService!.updateCameElsewhere = { [weak catchUp] in\n                        catchUp?.updateCameElsewhere()\n                    }\n"
          "                    self.network.addUpdateSink(self.updateService!)\n", 1))
    edit(RUST + "RustEngineEvent.swift",
         ("    case released = 36\n", "    case released = 36\n"
          "    /// The main session: a part of a packet could not be read, the updates in it are lost.\n    case updatesMissed = 45\n", 1))
    edit(RUST + "RustNetworkSession.swift",
         ("            self?.sinks.append(sink)\n        }\n    }\n",
          "            guard let self else {\n                return\n            }\n            self.sinks.append(sink)\n"
          "            if self.isMain {\n                RustStrayUpdates.shared.register(self, context: self.context)\n            }\n        }\n    }\n\n"
          "    /// An update of the account is lost, or another session of it received one (`RustStrayUpdates`).\n    func strayUpdateArrived() {\n"
          "        self.queue.async { [weak self] in\n            guard let self, !self.isStopped.with({ $0 }) else {\n                return\n            }\n"
          "            for sink in self.sinks {\n                sink.networkSessionUpdateCameElsewhere()\n            }\n        }\n    }\n", 1),
         ("            self.handleUpdate(event, previousWasUpdatesReset: previousKind == .updatesReset)\n",
          "            self.handleUpdate(event, previousWasUpdatesReset: previousKind == .updatesReset)\n        case .updatesMissed:\n"
          "            // Nobody was handed these updates and Telegram will not repeat them. The queued ones stay: a call's signalling\n            // has no counter.\n"
          "            rustEngineImportantLog(\"\\(self.logPrefix) updates were lost in a packet that could not be read\")\n            self.strayUpdateArrived()\n", 1),
         ("        if self.sinks.isEmpty {\n            return\n        }\n        guard let message = self.context.serialization.parseMessage(data) else {\n",
          "        if self.sinks.isEmpty {\n            if !self.isMain && !self.isCdn {\n"
          "                rustEngineImportantLog(\"\\(self.logPrefix) update of \\(data.count) bytes came to a session without a receiver\")\n"
          "                RustStrayUpdates.shared.main(context: self.context)?.strayUpdateArrived()\n            }\n            return\n        }\n"
          "        guard let message = self.context.serialization.parseMessage(data) else {\n", 1))


def signed_in_twice():
    """The second finish of a sign-in wrote the account's empty first state under the account at work, and the next answer
    unwrapped a state that was not there."""
    edit(CORE + "Authorization.swift",
         ("transaction.setState(state)\n", "storeFirstAccountState(transaction: transaction, state)\n", 6))
    path = SRC / CORE / "Authorization.swift"
    path.write_text(path.read_text(encoding="utf-8").rstrip("\n") + """

/// The state a finished sign-in starts the account with: no inner state, the account's first poll asks for it. A sign-in
/// finished twice finds the account at work: its state stays, or the poll would lose its place, and with it the messages
/// that came meanwhile.
private func storeFirstAccountState(transaction: Transaction, _ state: AuthorizedAccountState) {
    if let current = transaction.getState() as? AuthorizedAccountState, current.peerId == state.peerId, current.state != nil {
        return
    }
    transaction.setState(state)
}
""", encoding="utf-8")
    has = ("    return postbox.transaction { transaction -> AccountMutableState? in\n"
           "        guard let accountState = transaction.getState() as? AuthorizedAccountState, accountState.state != nil else {\n            return nil\n        }\n")
    edit(CORE + "State/Sync/SyncSnapshot.swift",
         ("AccountInitialState(state: (transaction.getState() as? AuthorizedAccountState)!.state!, ", "AccountInitialState(state: innerState, ", 1),
         ("    var state = AccountMutableState(initialState: ",
          "    // The callers that apply updates to the account's state ask for it first; a channel reset does not touch it.\n"
          "    let innerState = (transaction.getState() as? AuthorizedAccountState)?.state ?? AuthorizedAccountState.State(pts: 0, qts: 0, date: 0, seq: 0)\n"
          "    var state = AccountMutableState(initialState: ", 1),
         ("func initialStateWithUpdateGroups(postbox: Postbox, groups: [UpdateGroup]) -> Signal<AccountMutableState, NoError> {\n"
          "    return postbox.transaction { transaction -> AccountMutableState in\n",
          "/// nil when the account has no inner state: there is nothing to apply the updates to.\n"
          "func initialStateWithUpdateGroups(postbox: Postbox, groups: [UpdateGroup]) -> Signal<AccountMutableState?, NoError> {\n" + has, 1),
         ("func initialStateWithDifference(postbox: Postbox, difference: Api.updates.Difference) -> Signal<AccountMutableState, NoError> {\n"
          "    return postbox.transaction { transaction -> AccountMutableState in\n",
          "/// nil when the account has no inner state any more: it was reset after the request was made.\n"
          "func initialStateWithDifference(postbox: Postbox, difference: Api.updates.Difference) -> Signal<AccountMutableState?, NoError> {\n" + has, 1))
    edit(CORE + "State/Sync/DifferencePolicy.swift",
         ("        |> mapToSignal { state -> Signal<DifferenceOutcome, NoError> in\n            if state.initialState.state != authorizedState {\n",
          "        |> mapToSignal { state -> Signal<DifferenceOutcome, NoError> in\n            guard let state else {\n"
          "                Logger.shared.log(\"State\", \"the stored state is gone, the answer is dropped\")\n                return .single(.stateChangedMeanwhile)\n            }\n"
          "            if state.initialState.state != authorizedState {\n", 1))
    edit(CORE + "State/AccountStateManager+ProcessBatch.swift",
         ("        |> mapToSignal { [weak self] state -> Signal<(AccountReplayedFinalState?, AccountFinalState), NoError> in\n",
          "        |> mapToSignal { [weak self] state -> Signal<(AccountReplayedFinalState?, AccountFinalState)?, NoError> in\n"
          "            guard let state else {\n                return .single(nil)\n                |> deliverOn(queue)\n            }\n", 1),
         ("                |> map({ ($0, finalState) })\n",
          "                |> map({ replayedState -> (AccountReplayedFinalState?, AccountFinalState)? in (replayedState, finalState) })\n", 1),
         ("        let _ = signal.start(next: { [weak self] replayedState, finalState in\n", "        let _ = signal.start(next: { [weak self] result in\n", 1),
         ("                if strongSelf.operations.popProcessBatch() {\n",
          "                if strongSelf.operations.popProcessBatch() {\n                    guard let (replayedState, finalState) = result else {\n"
          "                        // The account has no inner state: the poll asks for it and brings what the batch held.\n"
          "                        strongSelf.replaceOperations(with: .fetchDifference(strongSelf.getNextId(), AccountFinalStateEvents()))\n"
          "                        strongSelf.startFirstOperation()\n                        return\n                    }\n", 1))


    # The core that plans the account's updates has an answer of its own for a state that is not there.
    core = CORE + "State/Core/"
    gone = ("            guard let snapshot else {\n"
            "                Logger.shared.log(\"State\", \"SyncCoreHost: the stored state is gone, the answer is dropped\")\n"
            "                return .single(.rejected(found: nil))\n            }\n")
    batch = "        |> mapToSignal { [weak self] snapshot -> Signal<SyncCoreCommitResult, NoError> in\n"
    guarded, asked = "            if let guardState = guardState, snapshot.state != guardState {\n", "            if snapshot.initialState.state != requestedFrom {\n"
    edit(core + "SyncCoreExecutors.swift", (batch + guarded, batch + gone + guarded, 1), (batch + asked, batch + gone + asked, 1))
    # Telegram's scripts/telegram-ios-macos.patch is laid after these edits and leans on "var state = snapshot": the line stays.
    edit(core + "SyncCoreChannelExecutors.swift",
         ("                state.mergeChats(chats)\n                state.mergeUsers(users)\n"
          "                return finalStateWithUpdates(accountPeerId: accountPeerId, postbox: postbox, network: network, state: state, ",
          "                state?.mergeChats(chats)\n                state?.mergeUsers(users)\n"
          "                guard let merged = state else {\n                    return .single(nil)\n                }\n"
          "                return finalStateWithUpdates(accountPeerId: accountPeerId, postbox: postbox, network: network, state: merged, ", 1))


def one_way_out():
    """After 20 seconds without an answer the program went round the engine: it asked an open DNS for Telegram's spare
    addresses, whatever the person had said about other servers. The engine has its own list and asks for the consent."""
    edit(CORE + "Network/Network.swift",
         ("                context.setDiscoverBackupAddressListSignal(MTBackupAddressSignals.fetchBackupIps(testingEnvironment, currentContext: context, "
          "additionalSource: wrappedAdditionalSource, phoneNumber: phoneNumber, mainDatacenterId: datacenterId))\n", "", 1),
         ("            var wrappedAdditionalSource: MTSignal?\n            #if os(iOS)\n", "            #if os(iOS)\n            var wrappedAdditionalSource: MTSignal?\n", 1))
    path = SRC / RUST / "RustNetworkSession.swift"
    text = path.read_text(encoding="utf-8")
    start = text.index("    private func resetConnectionWatchdogBackoff() {\n")
    end = text.index("    private func reportConnectionState() {\n", start)
    path.write_text(text[:start] + """    /// The engine alone decides where and when to reconnect: the program keeps no timer of its own that marks Telegram's
    /// addresses failed and wakes a search for others.
    private func updateConnectionWatchdog() {
        self.connectionProblemsReported = false
        self.connectionWatchdog?.invalidate()
        self.connectionWatchdog = nil
    }

""" + text[end:], encoding="utf-8")
    edit(RUST + "RustNetworkSession.swift",
         ("    private var connectionWatchdogDelay: Double = RustNetworkSession.connectionWatchdogInitialDelay\n", "", 1),
         ("    private static let connectionWatchdogInitialDelay: Double = 20.0\n    private static let connectionWatchdogMaxDelay: Double = 320.0\n", "", 1),
         ("                self.resetConnectionWatchdogBackoff()\n", "", 1),
         ("        var preferredIndex: Int?\n        if let preferred = context.chooseTransportSchemeForConnection(toDatacenterId: datacenterId, schemes: schemes) {\n"
          "            preferredIndex = schemes.firstIndex(where: { $0 === preferred || $0.isEqual(to: preferred) })\n        }\n"
          "        var allowIpv6 = false\n        let ipv6Schemes = schemes.filter { $0.address.isIpv6() }\n        if !ipv6Schemes.isEmpty {\n"
          "            allowIpv6 = context.chooseTransportSchemeForConnection(toDatacenterId: datacenterId, schemes: ipv6Schemes) != nil\n        }\n"
          "        return rustEngineAddressOrder(isIpv6: isIpv6, preferredIndex: preferredIndex, allowIpv6: allowIpv6).map { schemes[$0] }\n",
          "        // The datacenter's own order, IPv4 first: the engine orders and remembers what works, not the program.\n"
          "        return rustEngineAddressOrder(isIpv6: isIpv6, preferredIndex: nil, allowIpv6: false).map { schemes[$0] }\n", 1))



def one_answer():
    """Telegram may repeat the answer to a call once the connection is back: the keys are taken from the first one."""
    edit(CORE + "State/CallSessionManager.swift",
         ("                                    self.contextUpdated(internalId: internalId)\n                                }\n"
          "                            default:\n                                self.drop(internalId: internalId, reason: .disconnect, debugLog: .single(nil))\n",
          "                                    self.contextUpdated(internalId: internalId)\n                                }\n"
          "                            case .confirming, .active, .switchedToConference, .dropping, .terminated:\n"
          "                                // A repeated answer: the call goes on with the keys it has.\n                                break\n"
          "                            default:\n                                self.drop(internalId: internalId, reason: .disconnect, debugLog: .single(nil))\n", 1))


if __name__ == "__main__":
    lost()
    signed_in_twice()
    one_way_out()
    one_answer()
