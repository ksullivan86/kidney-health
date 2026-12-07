// The safety copy never wipes out an older copy with data, and refuses what is not an export.
import Foundation
import XCTest
@testable import KidneyHealthCore

final class SafetyCopyTests: XCTestCase {
    private func export(_ extra: String = "") -> Data {
        Data(#"{"format": "kidney-health-export", "version": 1, "activity": [{"id": 1}], "builtin_foods": [{"id": 2}], "log_entries": []\#(extra)}"#.utf8)
    }

    func testAnExportWithoutRowsIsEmpty() {
        XCTAssertEqual(SafetyCopyRules.content(export()), .empty)
        XCTAssertEqual(SafetyCopyRules.content(export(#", "weights": [{"kg": 70}]"#)), .hasData)
        XCTAssertEqual(SafetyCopyRules.content(export(#", "reminders": [{"id": 3}]"#)), .hasData)
        XCTAssertEqual(SafetyCopyRules.content(Data("not json".utf8)), .unreadable)
        XCTAssertEqual(SafetyCopyRules.content(Data(#"{"weights": [1]}"#.utf8)), .unreadable) // no format: not an export
        XCTAssertEqual(SafetyCopyRules.content(Data(count: SafetyCopyRules.countLimit + 1)), .hasData) // too large to count
    }

    func testAnEmptyLogSetsTheCopyWithDataAside() {
        XCTAssertEqual(SafetyCopyRules.plan(new: .empty, bytes: 10, old: .hasData), .setAsideThenWrite)
        XCTAssertEqual(SafetyCopyRules.plan(new: .empty, bytes: 10, old: .empty), .write)
        XCTAssertEqual(SafetyCopyRules.plan(new: .empty, bytes: 10, old: nil), .write)
        XCTAssertEqual(SafetyCopyRules.plan(new: .hasData, bytes: 10, old: .hasData), .write)
        XCTAssertEqual(SafetyCopyRules.plan(new: .hasData, bytes: 10, old: .unreadable), .write)
    }

    func testWhatIsNotAnExportOrTooLargeIsRefused() {
        XCTAssertEqual(SafetyCopyRules.plan(new: .empty, bytes: 0, old: nil), .refuse("not_export"))
        XCTAssertEqual(SafetyCopyRules.plan(new: .unreadable, bytes: 10, old: .hasData), .refuse("not_export"))
        XCTAssertEqual(SafetyCopyRules.plan(new: .hasData, bytes: SafetyCopyRules.maxBytes + 1, old: .hasData), .refuse("too_large"))
    }

    func testACopySetAsideSaysWhy() {
        XCTAssertEqual(SafetyCopyRules.asideName(base: "Kidney Health safety copy", startOver: true, stamp: "2026-12-07 1430"),
                       "Kidney Health safety copy before start over 2026-12-07 1430.json")
        XCTAssertEqual(SafetyCopyRules.asideName(base: "Copy", startOver: false, stamp: "2026-12-07 1430"),
                       "Copy before an empty log 2026-12-07 1430.json")
    }
}
