// The Half Decent Scale over Bluetooth: its packets and commands, and the last 2 seconds of readings the page judges steadiness
// from (ROADMAP "A kitchen scale that fills in the grams"). tests/data/scale_vectors.json holds the cases; the tests replay them.
//
// From the maker's openscale firmware (include/config.h, include/decent_protocol.h), read 2026-12-09:
// * service FFF0, notifications on FFF4, commands written to 36F5;
// * a weight packet is 7 bytes [model, 0xCE, hi, lo, 0, 0, xor]: a signed 16-bit big-endian number of tenths of a gram;
//   xor is 0x03 ^ bytes 1 to 5. The scale always sends 0xCE, so it says nothing about steadiness: the page decides;
// * the app must send the heartbeat at least every 5 seconds, or the scale drops the connection.
import Foundation

public enum HalfDecentScale {
    public static let service = "FFF0"
    public static let notify = "FFF4"
    public static let write = "36F5"
    /// The scale drops a Bluetooth connection that has not heard the heartbeat for 5 seconds; we send it every 2.
    public static let heartbeatEvery: TimeInterval = 2
    public static let heartbeat: [UInt8] = [0x03, 0x0A, 0x03, 0xFF, 0xFF, 0x00, 0x0A]
    /// Tare, keeping the heartbeat rule (byte 5 = 1).
    public static let tare: [UInt8] = [0x03, 0x0F, 0x00, 0x00, 0x00, 0x01, 0x0D]

    /// The firmware's checksum of a 7-byte packet: 0x03 ^ bytes 1 to 5.
    public static func checksum(_ packet: [UInt8]) -> UInt8 {
        var value: UInt8 = 0x03
        for byte in packet[1..<6] { value ^= byte }
        return value
    }

    /// The grams in a weight packet, to 0.1 g, or nil for any other packet or a damaged one.
    public static func grams(_ packet: [UInt8]) -> Double? {
        guard packet.count == 7, packet[0] == 0x03, packet[1] == 0xCE, packet[6] == checksum(packet) else { return nil }
        let tenths = Int16(bitPattern: UInt16(packet[2]) << 8 | UInt16(packet[3]))
        return Double(tenths) / 10
    }
}

/// The last few seconds of readings, newest last. The page reads `recent` and decides whether the weight is steady.
public struct ScaleReadings {
    public static let keep: TimeInterval = 2
    private var readings: [(at: TimeInterval, grams: Double)] = []

    public init() {}

    public mutating func add(_ grams: Double, at time: TimeInterval) {
        readings.append((time, grams))
        trim(time)
    }

    public mutating func clear() { readings.removeAll() }

    public mutating func trim(_ now: TimeInterval) {
        readings.removeAll { now - $0.at > Self.keep }
    }

    /// `[[age_ms, grams], ...]`, the shape the server's `GET /api/scale` answers.
    public func recent(_ now: TimeInterval) -> [[Double]] {
        readings.filter { now - $0.at <= Self.keep }.map { [(max(0, now - $0.at) * 1000).rounded(), $0.grams] }
    }

    public var latest: Double? { readings.last?.grams }
}
