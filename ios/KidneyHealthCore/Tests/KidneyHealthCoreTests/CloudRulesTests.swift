// Only food, notes and settings go to iCloud, and nothing is overwritten there (design note 58).
import XCTest
@testable import KidneyHealthCore

final class CloudRulesTests: XCTestCase {
    private let id = "0f8fad5b-d9cb-469f-a165-70867728950e"
    private let v1 = "0123456789abcdef"
    private let v2 = "fedcba9876543210"

    private func data(_ row: String, foods: String = "[]") -> String { "{\"v\":1,\"row\":\(row),\"foods\":\(foods)}" }

    func testOnlyFoodKindsHaveAName() {
        for kind in ["food", "meal", "entry", "note", "pantry", "list", "item", "batch", "prep", "cook", "price", "activity"] { XCTAssertTrue(CloudRules.isName("\(kind)-\(id)")) }
        for name in ["weight-\(id)", "reading-\(id)", "lab-\(id)", "symptom-\(id)", "profile-\(id)", "entry-1", "entry-\(id.uppercased())", id, ""] {
            XCTAssertFalse(CloudRules.isName(name), name)
        }
    }

    func testOnlyTheListedSettingsMayGo() {
        func set(_ key: String, _ value: String = "{\"v\":\"kg\",\"at\":\"\"}") -> Bool {
            CloudRules.allows(name: "settings", data: data("{\"set\":{\"\(key)\":\(value)}}"))
        }
        for key in ["user.units.weight", "ui.theme", "like:b1234", "guidance.groups"] { XCTAssertTrue(set(key), key) }
        for key in ["body.weight_alarm", "body.bp_goal", "guidance.hypo_dose_g", "guidance.no_grapefruit", "profile.gout", "guidance", "profile.ckd_stage", "profile.weight_kg", "profile.targets", "ai.key"] {
            XCTAssertFalse(set(key), key)
        }
        XCTAssertTrue(set("ui.theme", "{\"v\":null,\"at\":\"2026-12-24T00:00:00.000Z\"}"))
        XCTAssertFalse(set("ui.theme", "{\"v\":\"dark\",\"at\":\"\",\"kg\":70}"))
        XCTAssertFalse(CloudRules.allows(name: "settings", data: data("{\"set\":{},\"kg\":70}")))
        XCTAssertFalse(CloudRules.allows(name: "note-\(id)", data: data("{\"date\":\"2026-12-24\",\"note\":\"x\",\"symptom\":\"itching\"}")))
    }

    func testAnEntryThatTreatedALowIsRefused() {
        let name = "entry-\(id)"
        XCTAssertTrue(CloudRules.allows(name: name, data: data("{\"date\":\"2026-12-24\",\"food_name\":\"Banana\"}")))
        XCTAssertFalse(CloudRules.allows(name: name, data: data("{\"date\":\"2026-12-24\",\"purpose\":\"hypo\"}")))
        XCTAssertFalse(CloudRules.allows(name: name, data: data("{\"date\":\"2026-12-24\",\"purpose\":null}")))
    }

    func testHealthFieldsAreRefusedWhereverTheyAre() {
        XCTAssertFalse(CloudRules.allows(name: "food-\(id)", data: data("{\"name\":\"x\",\"kg\":70}")))
        XCTAssertTrue(CloudRules.allows(name: "pantry-\(id)", data: data("{\"name\":\"Rice\",\"packs\":1,\"takes\":{}}")))
        XCTAssertFalse(CloudRules.allows(name: "pantry-\(id)", data: data("{\"name\":\"Rice\",\"purpose\":\"hypo\"}")))
        XCTAssertFalse(CloudRules.allows(name: "entry-\(id)", data: data("{}", foods: "[{\"ref\":{},\"food\":{\"systolic\":120}}]")))
        XCTAssertFalse(CloudRules.allows(name: "meal-\(id)", data: "{\"v\":1,\"row\":{},\"foods\":[],\"labs\":[]}"))
        XCTAssertFalse(CloudRules.allows(name: "meal-\(id)", data: "not json"))
    }

    func testChangesAreCheckedAsAWhole() {
        let good: [String: Any] = ["name": "food-\(id)", "base": NSNull(), "version": v1, "data": data("{\"name\":\"Pudding\"}")]
        XCTAssertEqual(CloudRules.changes([good])?.first?.base, nil)
        XCTAssertNil(CloudRules.changes([good, ["name": "weight-\(id)", "version": v1, "data": "{}"]]))
        XCTAssertNil(CloudRules.changes([good, good])) // the same row twice
        XCTAssertNil(CloudRules.changes([]))
        XCTAssertNil(CloudRules.changes([["name": "food-\(id)", "base": "nonsense"]]))
        XCTAssertEqual(CloudRules.changes([["name": "food-\(id)", "base": v1, "version": NSNull(), "data": NSNull()]])?.count, 1)
    }

    func testNothingIsOverwritten() {
        func change(_ base: String?, _ version: String?) -> CloudRules.Change {
            .init(name: "food-\(id)", base: base, version: version, data: version == nil ? nil : "{}")
        }
        XCTAssertEqual(CloudRules.step(change(nil, v1), stored: nil), .save)
        XCTAssertEqual(CloudRules.step(change(v1, v2), stored: nil), .missing)
        XCTAssertEqual(CloudRules.step(change(v1, v2), stored: (v1, false)), .save)
        XCTAssertEqual(CloudRules.step(change(nil, v1), stored: (v1, false)), .done)
        XCTAssertEqual(CloudRules.step(change(nil, v1), stored: (v2, false)), .conflict)
        XCTAssertEqual(CloudRules.step(change(v1, nil), stored: (v2, false)), .conflict)
        XCTAssertEqual(CloudRules.step(change(v1, nil), stored: (v1, false)), .save)
        XCTAssertEqual(CloudRules.step(change(v1, v2), stored: (nil, true)), .gone)
        XCTAssertEqual(CloudRules.step(change("deleted", v2), stored: (nil, true)), .save)
    }
}
