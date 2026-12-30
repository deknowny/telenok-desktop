import Foundation
import Postbox
import SwiftSignalKit
internal import TelegramApi
import MtProtoKit

private typealias SignalKitTimer = SwiftSignalKit.Timer

/// Runs on while the Mac sleeps, unlike `systemUptime`.
private func catchUpNow() -> Double {
    return Double(clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)) / 1_000_000_000.0
}

/// Looks for an update that was lost without a sign (`CatchUpRule`): asks for the account's counters beside everything
/// else, so nothing waits for the answer, and says `lost` only when the program stays behind them. Lives on `queue`.
final class TelenokCatchUp {
    private let queue: Queue
    private let postbox: Postbox
    private let network: Network
    private let lost: () -> Void
    private var rule = CatchUpRule(now: catchUpNow())
    private var timer: SignalKitTimer?
    private let statusDisposable = MetaDisposable()
    private let answerDisposable = MetaDisposable()

    init(queue: Queue, postbox: Postbox, network: Network, isForeground: Signal<Bool, NoError>, lost: @escaping () -> Void) {
        assert(queue.isCurrent())
        self.queue = queue
        self.postbox = postbox
        self.network = network
        self.lost = lost
        self.statusDisposable.set(combineLatest(queue: queue, network.connectionStatus, isForeground).start(next: { [weak self] status, isForeground in
            guard let self else {
                return
            }
            switch status {
            case .online, .updating:
                self.rule.connection(true)
            case .waitingForNetwork, .connecting:
                self.rule.connection(false)
            }
            self.rule.foreground(isForeground)
            self.step()
        }))
        let timer = SignalKitTimer(timeout: 5.0, repeat: true, completion: { [weak self] in
            self?.step()
        }, queue: queue)
        self.timer = timer
        timer.start()
    }

    deinit {
        self.statusDisposable.dispose()
        self.answerDisposable.dispose()
        self.timer?.invalidate()
    }

    /// An update of the account is lost for sure, or came to a session that has nobody to hand it to.
    func updateCameElsewhere() {
        self.queue.async { [weak self] in
            self?.rule.strayUpdate()
            self?.step()
        }
    }

    private func step() {
        let now = catchUpNow()
        if self.rule.isOverdue(now: now) {
            self.answerDisposable.set(nil)
            self.rule.failed(wait: 0.0, now: now)
        }
        if self.rule.isSettled(now: now) {
            self.compareWithSettled()
        } else if self.rule.shouldAsk(now: now) {
            self.askForCounters(now: now)
        }
    }

    private func localCounters() -> Signal<CatchUpState?, NoError> {
        return self.postbox.transaction { transaction -> CatchUpState? in
            return (transaction.getState() as? AuthorizedAccountState)?.state.map { CatchUpState(pts: $0.pts, qts: $0.qts, seq: $0.seq) }
        }
    }

    private func askForCounters(now: Double) {
        self.rule.asked(now: now)
        let floodWait = Atomic<Double>(value: 0.0)
        let answer = self.network.request(Api.functions.updates.getState(), automaticFloodWait: false, onFloodWaitError: { text in
            let _ = floodWait.swap(text.split(separator: "_").last.flatMap { Double($0) } ?? CatchUpRule.quiet)
        })
        let localCounters = self.localCounters()
        self.answerDisposable.set((answer
        |> mapToSignal { state -> Signal<(CatchUpState, CatchUpState?), MTRpcError> in
            let server: CatchUpState
            switch state {
            case let .state(stateData):
                server = CatchUpState(pts: stateData.pts, qts: stateData.qts, seq: stateData.seq)
            }
            return localCounters
            |> castError(MTRpcError.self)
            |> map { (server, $0) }
        }
        |> deliverOn(self.queue)).start(next: { [weak self] server, local in
            // Looked at again once settled, by the timer.
            self?.rule.answered(server, local: local, now: catchUpNow())
        }, error: { [weak self] _ in
            self?.rule.failed(wait: floodWait.with { $0 }, now: catchUpNow())
        }))
    }

    private func compareWithSettled() {
        self.answerDisposable.set((self.localCounters()
        |> deliverOn(self.queue)).start(next: { [weak self] local in
            guard let self, let local else {
                return
            }
            if self.rule.confirmGap(local: local) {
                Logger.shared.log("State", "catch up: an update was lost, pts \(local.pts)")
                self.lost()
            }
        }))
    }
}
