import Foundation

/// The account's update counters, as the client holds them and as the server names them.
struct CatchUpState: Equatable {
    let pts: Int32
    let qts: Int32
    let seq: Int32

    func isBehind(_ other: CatchUpState) -> Bool {
        return self.pts < other.pts || self.qts < other.qts || self.seq < other.seq
    }
}

/// When to ask Telegram for the account's counters (`updates.getState`) although nothing says an update is missing. A
/// gap is noticed only when the next personal update arrives, so a single lost message stayed unseen until the next
/// start (26.12: a message did not show in an open chat for 2.5 minutes, the connection alive all along).
///
/// `now` is a clock that also runs while the Mac sleeps.
struct CatchUpRule {
    /// The longest time without a sign that nothing is missing, on the screen and off it.
    static let quietOnScreen: Double = 60.0
    static let quiet: Double = 15.0 * 60.0
    /// After a break, the return from the background or an update in another session: at once, but not more often than
    /// this. Doubled, up to `quietOnScreen`, while the answers find nothing.
    static let spacing: Double = 10.0
    /// How long an answer may take on a live connection.
    static let answerLimit: Double = 60.0
    /// How long the client may still be behind the answer: the updates it names are on their way.
    static let settling: Double = 2.0

    private(set) var isConnected = false
    private var isForeground: Bool?
    private var isWanted = false
    private var isAsking = false
    private var askedOnDemand = false
    /// Questions in a row that a break, a return or another session asked for and that found nothing.
    private var fruitless = 0
    private var askedAt = -Double.infinity
    private var heldBackUntil = -Double.infinity
    private var knownGoodAt: Double
    private var suspect: (state: CatchUpState, since: Double)?
    private var polledFor: CatchUpState?

    init(now: Double) {
        self.knownGoodAt = now
    }

    mutating func connection(_ isConnected: Bool) {
        if self.isConnected && !isConnected {
            self.isWanted = true
        }
        self.isConnected = isConnected
    }

    mutating func foreground(_ isForeground: Bool) {
        if self.isForeground == false && isForeground {
            self.isWanted = true
            self.fruitless = 0
        }
        self.isForeground = isForeground
    }

    /// An update came to a session that has nobody to hand it to.
    mutating func strayUpdate() {
        self.isWanted = true
    }

    /// A personal update continued the counters, or a getDifference ended: nothing was missing up to now. A question
    /// asked for by a break stays: the update may have come before it.
    mutating func upToDate(now: Double) {
        self.knownGoodAt = now
    }

    func shouldAsk(now: Double) -> Bool {
        guard self.isConnected, !self.isAsking, self.suspect == nil, now >= self.heldBackUntil else {
            return false
        }
        if self.isWanted {
            return now - self.askedAt >= min(CatchUpRule.quietOnScreen, CatchUpRule.spacing * Double(1 << min(self.fruitless, 3)))
        }
        return now - max(self.knownGoodAt, self.askedAt) >= (self.isForeground == true ? CatchUpRule.quietOnScreen : CatchUpRule.quiet)
    }

    mutating func asked(now: Double) {
        self.isAsking = true
        self.askedOnDemand = self.isWanted
        if !self.isWanted {
            // A regular question comes only after a quiet minute.
            self.fruitless = 0
        }
        self.isWanted = false
        self.askedAt = now
    }

    /// The answer, against the counters the client holds when it arrives.
    mutating func answered(_ server: CatchUpState, local: CatchUpState?, now: Double) {
        self.isAsking = false
        if let local, local.isBehind(server), self.polledFor != server {
            self.suspect = (server, now)
        } else if self.askedOnDemand {
            self.fruitless += 1
        }
    }

    /// The question failed; `wait` is the server's FLOOD_WAIT, 0 for another error. The next regular one comes later.
    mutating func failed(wait: Double, now: Double) {
        self.isAsking = false
        self.heldBackUntil = max(self.heldBackUntil, now + wait)
    }

    /// The answer is not coming though the connection is there: give the question up.
    func isOverdue(now: Double) -> Bool {
        return self.isAsking && self.isConnected && now - self.askedAt >= CatchUpRule.answerLimit
    }

    /// Whether there is an answer to compare the client's counters with again.
    func isSettled(now: Double) -> Bool {
        return self.suspect.map { now - $0.since >= CatchUpRule.settling } ?? false
    }

    /// True: the client is still behind, get the difference. Counters a difference did not close are not asked for
    /// twice.
    mutating func confirmGap(local: CatchUpState) -> Bool {
        guard let suspect = self.suspect else {
            return false
        }
        self.suspect = nil
        if !local.isBehind(suspect.state) {
            self.fruitless += self.askedOnDemand ? 1 : 0
            return false
        }
        self.fruitless = 0
        self.polledFor = suspect.state
        return true
    }
}
