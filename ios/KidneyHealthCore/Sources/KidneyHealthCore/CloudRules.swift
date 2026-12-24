// What may go to the person's iCloud (design note 58). The page builds each record (js/mock/icloud_sync.js) and holds the same
// rules; the app checks them again before anything leaves. Apple's developer agreement and App Review Guideline 5.1.3 forbid
// keeping health information in iCloud, so only the person's own foods, saved meals and recipes, and the food log may go. An entry
// that treated a low is health information too, and is refused.
import Foundation

public enum CloudRules {
    /// The kinds of row that may go. Nothing else is ever saved.
    public static let kinds: Set<String> = ["food", "meal", "entry"]
    public static let maxChanges = 100
    public static let maxData = 200 * 1024
    /// The fields a row of each kind may hold. A field that is not listed is refused with its row.
    static let fields: [String: Set<String>] = [
        "food": foodFields,
        "meal": ["name", "note", "meal_hint", "servings_made", "steps", "source_url", "created_at", "updated_at", "items"],
        "entry": ["date", "meal", "food_name", "servings", "grams", "note", "status", "nutrients", "created_at", "updated_at", "food",
                  "group_id", "group_name"],
    ]
    static let foodFields: Set<String> = ["name", "brand", "category", "source", "fdc_id", "serving_desc", "serving_g", "nutrients", "flags",
                                          "kidney_notes", "hidden", "gtin", "source_url", "source_license", "ingredients_text"]

    /// One change of the page: a row to save (`data`), or to take out (`data` nil). `base` is the version it was made on.
    public struct Change: Equatable, Sendable {
        public let name: String
        public let base: String?
        public let version: String?
        public let data: String?
    }

    /// "<kind>-<UUID>" of a kind that may go.
    public static func isName(_ name: String) -> Bool {
        guard let dash = name.firstIndex(of: "-"), kinds.contains(String(name[..<dash])) else { return false }
        let id = String(name[name.index(after: dash)...])
        return id.count == 36 && UUID(uuidString: id) != nil && id == id.lowercased()
    }

    static func isVersion(_ text: String) -> Bool {
        text.utf8.count == 16 && text.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    /// The changes of one icloudSave message, or nil when any of them is not one the page may send.
    public static func changes(_ list: Any?) -> [Change]? {
        guard let list = list as? [[String: Any]], !list.isEmpty, list.count <= maxChanges else { return nil }
        var out: [Change] = []
        for item in list {
            guard let name = item["name"] as? String, isName(name) else { return nil }
            let base = item["base"] as? String
            if let base, base != "deleted", !isVersion(base) { return nil }
            let version = item["version"] as? String
            let data = item["data"] as? String
            if let data {
                guard let version, isVersion(version), allows(name: name, data: data) else { return nil }
            } else if version != nil {
                return nil
            }
            out.append(Change(name: name, base: base, version: version, data: data))
        }
        return Set(out.map(\.name)).count == out.count ? out : nil
    }

    /// Whether a record's text holds only what may go.
    public static func allows(name: String, data: String) -> Bool {
        guard isName(name), data.utf8.count <= maxData,
              let object = (try? JSONSerialization.jsonObject(with: Data(data.utf8))) as? [String: Any],
              Set(object.keys) == ["v", "row", "foods"],
              let row = object["row"] as? [String: Any], let foods = object["foods"] as? [[String: Any]],
              let known = fields[String(name.prefix { $0 != "-" })], Set(row.keys).isSubset(of: known) else { return false }
        return foods.allSatisfy { item in
            guard Set(item.keys) == ["ref", "food"], let food = item["food"] as? [String: Any] else { return false }
            return Set(food.keys).isSubset(of: foodFields)
        }
    }

    public enum Step: Equatable, Sendable { case save, done, conflict, gone, missing }

    /// What to do with a change, given what iCloud holds now: `stored` nil when it has no such record, `deleted` when it was taken out.
    public static func step(_ change: Change, stored: (version: String?, deleted: Bool)?) -> Step {
        guard let stored else { return change.base == nil || change.base == "deleted" ? .save : .missing }
        if stored.deleted { return change.base == "deleted" && change.data != nil ? .save : .gone }
        if change.data != nil, stored.version == change.version { return .done }
        return stored.version != nil && stored.version == change.base ? .save : .conflict
    }
}
