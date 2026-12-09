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
