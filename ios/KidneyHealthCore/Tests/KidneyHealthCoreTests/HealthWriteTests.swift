// Sending eaten food to Apple Health (HealthWrite): only the chosen nutrients, food types only, and only real changes.
import XCTest
@testable import KidneyHealthCore

final class HealthWriteTests: XCTestCase {
    let zone = TimeZone(identifier: "America/Los_Angeles")!

    func toast(id: Int = 1, version: String = "v1", date: String = "2026-12-17", meal: String = "breakfast") -> HealthWrite.Entry {
        HealthWrite.Entry(id: id, version: version, date: date, meal: meal, food_name: "Toast",
                          nutrients: ["calories_kcal": 160, "protein_g": 6, "carbs_g": 30, "sodium_mg": nil, "fat_g": 0])
    }

    func testOnlyFoodTypesCanBeSent() {
        for kind in HealthWrite.kinds {
            XCTAssertTrue(kind.type.hasPrefix("HKQuantityTypeIdentifierDietary"), kind.type)
            for word in ["Glucose", "Insulin", "Medication"] {
                XCTAssertFalse(kind.type.localizedCaseInsensitiveContains(word), kind.type)
            }
        }
        XCTAssertEqual(HealthWrite.allowed(["carbs_g", "protein_g", "nonsense"]), ["carbs_g", "protein_g"])
        let carbs = HealthWrite.foods([toast()], on: ["carbs_g"], zone: zone)
        XCTAssertEqual(carbs.first?.values, [HealthWrite.Value(type: "HKQuantityTypeIdentifierDietaryCarbohydrates", unit: "g", amount: 30)])
    }

    func testNothingIsSentUntilASwitchIsOn() {
        XCTAssertEqual(HealthWrite.foods([toast()], on: [], zone: zone), [])
    }

    func testOnlyTheChosenNutrientsAboveZeroAreSent() {
        let foods = HealthWrite.foods([toast()], on: ["calories_kcal", "sodium_mg", "fat_g"], zone: zone)
        XCTAssertEqual(foods.count, 1)
        XCTAssertEqual(foods[0].values, [HealthWrite.Value(type: "HKQuantityTypeIdentifierDietaryEnergyConsumed", unit: "kcal", amount: 160)])
        XCTAssertEqual(foods[0].name, "Toast")
        XCTAssertEqual(foods[0].tag, "1.v1.calories_kcal,fat_g,sodium_mg")
        XCTAssertEqual(HealthWrite.foods([toast()], on: ["sodium_mg"], zone: zone), [], "no value: nothing to send")
    }

    func testTheFoodSitsAtItsMealTimeOnItsDay() {
        let food = HealthWrite.foods([toast(meal: "dinner")], on: ["protein_g"], zone: zone)[0]
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        let parts = calendar.dateComponents([.year, .month, .day, .hour, .minute], from: food.start)
        XCTAssertEqual([parts.year, parts.month, parts.day, parts.hour, parts.minute], [2026, 12, 17, 18, 30])
        XCTAssertNil(HealthWrite.time(of: toast(date: "2026-02-30"), zone: zone))
        XCTAssertNil(HealthWrite.time(of: toast(date: "yesterday"), zone: zone))
    }

    func testOnlyRealChangesAreMade() {
        let now = HealthWrite.foods([toast(id: 1), toast(id: 2, version: "v2")], on: ["protein_g"], zone: zone)
        // Health holds row 1 as it is now and row 2 as it was: row 2 is replaced, row 1 is left alone.
        let first = HealthWrite.changes(wanted: now, written: ["1.v1.protein_g", "2.v1.protein_g"], sent: [])
        XCTAssertEqual(first.save.map(\.tag), ["2.v2.protein_g"])
        XCTAssertEqual(first.remove, ["2.v1.protein_g"])
        // A food the person deleted in Health is not saved again.
        let deleted = HealthWrite.changes(wanted: now, written: ["2.v2.protein_g"], sent: ["1.v1.protein_g", "2.v2.protein_g"])
        XCTAssertEqual(deleted.save, [])
        XCTAssertEqual(deleted.remove, [])
        // A row deleted in the log comes out of Health.
        let gone = HealthWrite.changes(wanted: [], written: ["1.v1.protein_g"], sent: ["1.v1.protein_g"])
        XCTAssertEqual(gone.remove, ["1.v1.protein_g"])
    }

    func testTheRowsDecodeAsThePageSendsThem() throws {
        let json = #"[{"id":7,"version":"ab12","date":"2026-12-17","meal":"lunch","food_name":"Soup","nutrients":{"calories_kcal":210.5,"protein_g":null}}]"#
        let rows = try JSONDecoder().decode([HealthWrite.Entry].self, from: Data(json.utf8))
        XCTAssertEqual(rows[0].nutrients["calories_kcal"], 210.5)
        XCTAssertEqual(rows[0].nutrients["protein_g"], .some(nil))
    }
}
