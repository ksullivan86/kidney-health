// The address of an AI the person runs or pays for, as they typed it in Keys and services (design note 59).
//
// It must be a web address and nothing more: no name or password in it, no question mark part. An address outside the home network
// must be HTTPS, so nobody on the way can read what is sent. At home plain HTTP is allowed, because most AI programs at home offer
// nothing else, but only for the kinds of address that iOS lets an app reach that way (the ATS exceptions in KidneyHealth-Info.plist).
import Foundation
#if canImport(Glibc)
import Glibc
#elseif canImport(Darwin)
import Darwin
#endif

public struct AIAddress: Equatable, Sendable {
    public enum Problem: Error, Equatable, Sendable {
        case unreadable, needsHTTPS
    }

    /// Where the requests go: the typed address with "/chat/completions" after it.
    public let url: URL
    /// The host the page shows, with the port when one was typed.
    public let host: String
    /// On the person's own network, as far as the address says: a private IP address, or a name only a home network uses.
    public let isLocal: Bool

    static let endpoint = "/chat/completions"
    static let maxLength = 300

    public init(_ typed: String) throws(Problem) {
        var text = typed.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty, text.count <= Self.maxLength, text.unicodeScalars.allSatisfy({ (33...126).contains($0.value) }) else { throw .unreadable }
        if !text.contains("://") { // "192.168.1.20:11434": http at home, https anywhere else
            guard let name = URLComponents(string: "https://" + text)?.host else { throw .unreadable }
            text = (Self.allowsPlainHTTP(name) ? "http://" : "https://") + text
        }
        guard var parts = URLComponents(string: text), let scheme = parts.scheme?.lowercased(), ["http", "https"].contains(scheme),
              let name = parts.host?.lowercased(), Self.isPlausible(name),
              parts.user == nil, parts.password == nil, parts.query == nil, parts.fragment == nil,
              parts.port.map({ (1...65_535).contains($0) }) ?? true else { throw .unreadable }
        guard scheme == "https" || Self.allowsPlainHTTP(name) else { throw .needsHTTPS }
        var path = parts.path
        while path.hasSuffix("/") { path.removeLast() }
        if path.hasSuffix(Self.endpoint) { path.removeLast(Self.endpoint.count) }
        guard !path.contains("..") else { throw .unreadable }
        parts.scheme = scheme
        parts.path = (path.isEmpty ? "/v1" : path) + Self.endpoint
        guard let url = parts.url else { throw .unreadable }
        self.url = url
        host = name + (parts.port.map { ":\($0)" } ?? "")
        isLocal = Self.isLocal(name)
    }

    static func bare(_ host: String) -> String { host.trimmingCharacters(in: CharacterSet(charactersIn: "[]")) }

    static func isPlausible(_ host: String) -> Bool {
        if bytes(host, AF_INET) != nil || bytes(host, AF_INET6) != nil { return true }
        let labels = host.split(separator: ".", omittingEmptySubsequences: false)
        let named = labels.allSatisfy { label in
            !label.isEmpty && label.count <= 63 && label.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "-" || $0 == "_") }
        }
        // The last part of a name has a letter in it: "10.1" and "3232235777" are other ways to write an IP address.
        return named && labels.last?.contains(where: \.isLetter) == true && !host.hasPrefix("0x")
    }

    /// The private ranges of RFC 1918, RFC 6598 (a home VPN such as Tailscale) and RFC 4193, and this device itself.
    static func isPrivateIP(_ host: String) -> Bool {
        if let v4 = bytes(host, AF_INET) {
            switch (v4[0], v4[1]) {
            case (10, _), (127, _), (192, 168), (172, 16...31), (100, 64...127): return true
            default: return false
            }
        }
        guard let v6 = bytes(host, AF_INET6) else { return false }
        return v6[0] == 0xfd || v6 == [UInt8](repeating: 0, count: 15) + [1]
    }

    /// What NSAllowsLocalNetworking and the address ranges in KidneyHealth-Info.plist let through.
    static func allowsPlainHTTP(_ host: String) -> Bool {
        let host = host.lowercased()
        return isPrivateIP(host) || (isPlausible(host) && (host.hasSuffix(".local") || (!host.contains(".") && !host.contains(":"))))
    }

    static func isLocal(_ host: String) -> Bool {
        allowsPlainHTTP(host) || [".lan", ".home.arpa", ".internal"].contains { host.hasSuffix($0) }
    }

    /// The bytes of an IP address written the usual way, or nil.
    static func bytes(_ host: String, _ family: Int32) -> [UInt8]? {
        var out = [UInt8](repeating: 0, count: family == AF_INET ? 4 : 16)
        return inet_pton(family, bare(host), &out) == 1 ? out : nil
    }
}
