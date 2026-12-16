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

/// A "QN-KS" Bluetooth kitchen scale: the Arboleaf CK10A, the Yolanda CK10A and the same scale under other names. The same
/// decoding as deploy/esphome/qn_ks.h, which the Wi-Fi bridge uses; the layout is from jaxer/ha-qn-kitchen-scale docs/protocol.md
/// (MIT, read 2026-12-13), captured from a Yolanda CK10A.
/// * service FFF0 (like the Half Decent Scale), notifications on FFF1 about 5 times a second, no command and no heartbeat;
/// * a weight message is 18 bytes: `10 12` header; byte 8 flags (0x08 steady, 0x10 tenths of a gram, low two bits 2 = below
///   zero); bytes 9-10 the weight, big-endian; byte 17 the low byte of the sum of bytes 0 to 16;
/// * the scale's own tare key sends `15 04 01 1A`. The scale takes no tare command, so the app's Zero is worked out in the app.
public enum QnKitchenScale {
    public static let service = "FFF0"
    public static let notify = "FFF1"
    public static let name = "QN-KS"
    static let frameLength = 18
    static let maxGrams = 20_000.0

    /// The grams in one weight message, to 0.1 g, or nil for anything else.
    public static func grams(_ packet: [UInt8]) -> Double? {
        guard packet.count == frameLength, packet[0] == 0x10, packet[1] == 0x12 else { return nil }
        var sum: UInt8 = 0
        for byte in packet[0..<(frameLength - 1)] { sum = sum &+ byte }
        guard sum == packet[frameLength - 1] else { return nil }
        let flags = packet[8]
        var value = Double(UInt16(packet[9]) << 8 | UInt16(packet[10]))
        if flags & 0x10 != 0 { value /= 10 }
        if flags & 0x03 == 0x02 { value = -value }
        guard abs(value) <= maxGrams else { return nil }
        return (value * 10).rounded() / 10
    }

    /// The short message the scale sends when its own tare key is pressed.
    public static func isTareKey(_ packet: [UInt8]) -> Bool {
        packet == [0x15, 0x04, 0x01, 0x1A]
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
