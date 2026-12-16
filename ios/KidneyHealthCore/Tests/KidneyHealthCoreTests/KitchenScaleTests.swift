// The Half Decent Scale's Bluetooth packets (KitchenScale.swift). The cases follow the maker's firmware (include/decent_protocol.h).
import Foundation
import XCTest
@testable import KidneyHealthCore

final class KitchenScaleTests: XCTestCase {
    func testWeightPackets() {
        XCTAssertEqual(HalfDecentScale.grams([0x03, 0xCE, 0x07, 0x94, 0x00, 0x00, 0x5E]), 194.0)
        XCTAssertEqual(HalfDecentScale.grams([0x03, 0xCE, 0xFF, 0xE2, 0x00, 0x00, 0xD0]), -3.0)
        XCTAssertEqual(HalfDecentScale.grams([0x03, 0xCE, 0x00, 0x00, 0x00, 0x00, 0xCD]), 0.0)
        XCTAssertEqual(HalfDecentScale.grams([0x03, 0xCE, 0x00, 0x7B, 0x00, 0x00, 0xB6]), 12.3)
    }

    func testOtherAndDamagedPacketsAreNotReadings() {
        XCTAssertNil(HalfDecentScale.grams([0x03, 0xCE, 0x07, 0x94, 0x00, 0x00, 0x5F]))  // checksum off by one
        XCTAssertNil(HalfDecentScale.grams([0x03, 0xAA, 0x01, 0x01, 0x00, 0x00, 0xA9]))  // a button, checksum right
        XCTAssertNil(HalfDecentScale.grams([0x03, 0x22, 0x00, 0x29, 0x00, 0x00, 0x08]))  // battery voltage
        XCTAssertNil(HalfDecentScale.grams([0x03, 0xCE, 0x07, 0x94, 0x00, 0x00]))  // too short
        XCTAssertNil(HalfDecentScale.grams([0x03, 0xCE, 0x07, 0x94, 0x00, 0x00, 0x5E, 0x00]))  // too long
        XCTAssertNil(HalfDecentScale.grams([0x04, 0xCE, 0x07, 0x94, 0x00, 0x00, 0x5E]))
        XCTAssertNil(HalfDecentScale.grams([]))
    }

    func testCommandsCarryTheirChecksum() {
        XCTAssertEqual(HalfDecentScale.checksum(HalfDecentScale.tare), HalfDecentScale.tare[6])
        XCTAssertEqual(HalfDecentScale.checksum(HalfDecentScale.heartbeat), HalfDecentScale.heartbeat[6])
        XCTAssertEqual(HalfDecentScale.tare, [0x03, 0x0F, 0x00, 0x00, 0x00, 0x01, 0x0D])
        XCTAssertLessThan(HalfDecentScale.heartbeatEvery, 5)
    }

    // QN-KS (Arboleaf CK10A): the same cases as tests/test_scale_bridge.py, which checks the bridge's qn_ks.h.
    func testQnWeightMessages() {
        // From jaxer/ha-qn-kitchen-scale: a Yolanda CK10A showing 652.5 g, steady.
        XCTAssertEqual(QnKitchenScale.grams([0x10, 0x12, 0x00, 0x4C, 0x01, 0x02, 0x05, 0x01, 0xB9, 0x19, 0x7D, 0x7E, 0x1F, 0x02,
                                             0x58, 0x02, 0x01, 0xC0]), 652.5)
        XCTAssertEqual(QnKitchenScale.grams([0x10, 0x12, 0x00, 0x4C, 0x01, 0x02, 0x05, 0x01, 0xA0, 0x06, 0x41, 0x3E, 0x1F, 0x02,
                                             0x58, 0x02, 0x00, 0x17]), 1601)  // whole grams at 1 kg and over
        XCTAssertEqual(QnKitchenScale.grams([0x10, 0x12, 0x00, 0x4C, 0x01, 0x02, 0x05, 0x01, 0xB0, 0x00, 0x7B, 0x7E, 0x1F, 0x02,
                                             0x58, 0x02, 0x01, 0x9C]), 12.3)
        XCTAssertEqual(QnKitchenScale.grams([0x10, 0x12, 0x00, 0x4C, 0x01, 0x02, 0x05, 0x01, 0xB2, 0x00, 0xFA, 0x7E, 0x1F, 0x02,
                                             0x58, 0x02, 0x01, 0x1D]), -25)  // below the scale's own zero
    }

    func testQnOtherMessagesAreNotReadings() {
        let real: [UInt8] = [0x10, 0x12, 0x00, 0x4C, 0x01, 0x02, 0x05, 0x01, 0xB9, 0x19, 0x7D, 0x7E, 0x1F, 0x02, 0x58, 0x02, 0x01, 0xC0]
        var badSum = real
        badSum[17] = 0xC1
        XCTAssertNil(QnKitchenScale.grams(badSum))
        XCTAssertNil(QnKitchenScale.grams(Array(real.dropLast())))
        XCTAssertNil(QnKitchenScale.grams(real + [0x00]))
        XCTAssertNil(QnKitchenScale.grams([0x10, 0x12, 0x00, 0x4C, 0x01, 0x02, 0x05, 0x01, 0xA8, 0xFF, 0xFF, 0x3E, 0x1F, 0x02, 0x58,
                                           0x02, 0x00, 0xD6]))  // 65535 g is not a reading
        XCTAssertNil(QnKitchenScale.grams([0x15, 0x04, 0x01, 0x1A]))
        XCTAssertTrue(QnKitchenScale.isTareKey([0x15, 0x04, 0x01, 0x1A]))
        XCTAssertFalse(QnKitchenScale.isTareKey(real))
    }

    func testRecentKeepsTwoSecondsNewestLast() {
        var readings = ScaleReadings()
        readings.add(10.0, at: 100.0)
        readings.add(10.1, at: 101.0)
        readings.add(10.2, at: 102.5)
        XCTAssertEqual(readings.recent(102.5), [[1500, 10.1], [0, 10.2]])
        XCTAssertEqual(readings.latest, 10.2)
        XCTAssertEqual(readings.recent(105), [])
        readings.clear()
        XCTAssertNil(readings.latest)
    }
}
