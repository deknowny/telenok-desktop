import Foundation
import MTProtoEngineFFI

/// Servers other than Telegram's own wait for the person's consent. The engine is told right after it is made; the
/// person's own proxy is not touched. The answer is one for the device, whatever the account.
public enum TelenokOtherRoutes {
    /// AccountManagerSetup.swift writes it too, on the first start.
    private static let key = "telenok.otherRoutes"
    /// In the group: "Share" is a process of its own and must see the same answer. No answer is a "no".
    private static let defaults = UserDefaults(suiteName: "TQ9W23PU82.me.telenok.app") ?? .standard
    private static let lock = NSLock()
    /// The engine lives as long as the program.
    private static var engine: OpaquePointer?
    /// On the stand: how Telegram's own addresses do, without closing them.
    private static let pretended: Int32? = ProcessInfo.processInfo.environment["TELENOK_DIRECT_ROUTE"].flatMap { Int32($0) }

    public static var isAllowed: Bool {
        return defaults.bool(forKey: key)
    }

    public static func setAllowed(_ allowed: Bool) {
        lock.lock()
        defer { lock.unlock() }
        defaults.set(allowed, forKey: key)
        if let engine {
            mt_engine_set_other_routes_allowed(engine, allowed ? 1 : 0)
        }
    }

    /// How Telegram's own addresses do while the consent is missing: 0 not known yet, 1 refused, 2 silent, 3 answered,
    /// 4 the Mac has no network.
    public static var directRoute: Int32 {
        if let pretended {
            return pretended
        }
        lock.lock()
        defer { lock.unlock() }
        return engine.map { Int32(mt_engine_direct_route($0)) } ?? 0
    }

    static func apply(to engine: OpaquePointer) {
        lock.lock()
        defer { lock.unlock() }
        self.engine = engine
        mt_engine_set_other_routes_allowed(engine, isAllowed ? 1 : 0)
    }
}
