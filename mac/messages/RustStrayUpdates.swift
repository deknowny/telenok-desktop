import Foundation

/// The main session of every account, for an update that Telegram pushes to another session of the same account (they
/// ask with `invokeWithoutUpdates`, so none is expected): that session has nobody to hand it to, and it is already
/// acknowledged, so Telegram never repeats it. The main session's receiver then looks for it.
final class RustStrayUpdates {
    static let shared = RustStrayUpdates()

    private struct Main {
        weak var session: RustNetworkSession?
    }

    private let lock = NSLock()
    private var mains: [ObjectIdentifier: Main] = [:]

    func register(_ session: RustNetworkSession, context: AnyObject) {
        self.lock.lock()
        defer { self.lock.unlock() }
        self.mains = self.mains.filter { $0.value.session != nil }
        self.mains[ObjectIdentifier(context)] = Main(session: session)
    }

    func main(context: AnyObject) -> RustNetworkSession? {
        self.lock.lock()
        defer { self.lock.unlock() }
        return self.mains[ObjectIdentifier(context)]?.session
    }
}
