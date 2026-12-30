import Foundation

/// From macOS 26 the system's TLS 1.3 begins with 1.5 KB, longer than one segment, and Russian networks drop such
/// connections without a word. TLS 1.2 begins with a couple of hundred bytes. So the engine's streams to our names, to the
/// spare address of its list of routes and to the public WEB relays of the kept list open with TLS 1.2 at most, as in
/// Telenok for iPhone. Every other name goes with the system's own.
enum TelenokSmallHello {
    /// It takes TLS 1.2 only.
    private static let listSpare = "s3.twcstorage.ru"
    private static let lock = NSLock()
    private static var known: (list: Data, relays: Set<String>)?

    static func contains(_ serverName: String) -> Bool {
        let name = serverName.lowercased()
        return name == "telenok.me" || name.hasSuffix(".telenok.me") || name == listSpare || relays().contains(name)
    }

    /// The engine keeps the list in the group, "Share" reads the same one.
    private static func relays() -> Set<String> {
        guard let list = UserDefaults(suiteName: "TQ9W23PU82.me.telenok.app")?.data(forKey: "telenok.connectivityConfig.v1") else {
            return []
        }
        lock.lock()
        defer { lock.unlock() }
        if let known, known.list == list {
            return known.relays
        }
        let found = relays(list: list)
        known = (list, found)
        return found
    }

    /// The names of the `"kind":"web"` routes of a signed list (`{"payload":"{\"routes\":[…]}",…}`), whose `host` is `name`
    /// or `name/path`. The signature is the engine's to check: a damaged copy only changes the size of a first packet.
    static func relays(list: Data) -> Set<String> {
        guard let envelope = try? JSONSerialization.jsonObject(with: list) as? [String: Any],
              let payload = envelope["payload"] as? String,
              let object = try? JSONSerialization.jsonObject(with: Data(payload.utf8)) as? [String: Any],
              let routes = object["routes"] as? [Any] else {
            return []
        }
        return Set(routes.compactMap { route -> String? in
            guard let route = route as? [String: Any], route["kind"] as? String == "web", let relay = route["host"] as? String,
                  let host = relay.split(separator: "/", omittingEmptySubsequences: false).first, !host.isEmpty else {
                return nil
            }
            return host.lowercased()
        })
    }
}
