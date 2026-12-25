// What RustStreamHost.swift needs of the rest of its module, so that it alone can be checked in seconds.
import Foundation
import MTProtoEngineFFI
func rustEngineString(_ value: MTString) -> String { return "" }
final class RustEngineRuntime {
    func openStream(_ stream: UInt64, host: String, port: UInt16, serverName: String?, alpn: [String], carrier: Bool) {}
    func writeStream(_ stream: UInt64, data: Data) {}
    func closeStream(_ stream: UInt64) {}
    func resumeStream(_ stream: UInt64) {}
}
