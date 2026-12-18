// What the iPhone app may send to Apple Health: food that was eaten, with only the nutrients the person turned on, one switch each
// and all off at first (owner, 2026-12-17). The app (HealthWriter.swift) does the HealthKit part; the rules are here, so they are
// tested on Linux.
//
// Carbs are a switch like the others (owner, 2026-12-17). The screen says that an insulin app reading carbs from Health may count
// them (LoopDocs, Apple Health FAQs: "if another app stores carbs in Health and Loop read them, Loop would dose for those carbs").
import Foundation

public enum HealthWrite {
    /// One nutrient the app can send: the log's key, the HealthKit type, the unit as HealthKit spells it, and its name on screen.
    public struct Kind: Equatable, Sendable {
        public let key: String
        public let type: String
        public let unit: String
        public let label: String
    }

    /// Every nutrient that can be sent, in the order the switches show.
    public static let kinds: [Kind] = [
        Kind(key: "calories_kcal", type: "HKQuantityTypeIdentifierDietaryEnergyConsumed", unit: "kcal", label: "Calories"),
        Kind(key: "protein_g", type: "HKQuantityTypeIdentifierDietaryProtein", unit: "g", label: "Protein"),
        Kind(key: "carbs_g", type: "HKQuantityTypeIdentifierDietaryCarbohydrates", unit: "g", label: "Carbs"),
        Kind(key: "fat_g", type: "HKQuantityTypeIdentifierDietaryFatTotal", unit: "g", label: "Fat"),
        Kind(key: "sat_fat_g", type: "HKQuantityTypeIdentifierDietaryFatSaturated", unit: "g", label: "Saturated fat"),
        Kind(key: "fiber_g", type: "HKQuantityTypeIdentifierDietaryFiber", unit: "g", label: "Fiber"),
        Kind(key: "sugar_g", type: "HKQuantityTypeIdentifierDietarySugar", unit: "g", label: "Sugar"),
        Kind(key: "sodium_mg", type: "HKQuantityTypeIdentifierDietarySodium", unit: "mg", label: "Sodium"),
        Kind(key: "potassium_mg", type: "HKQuantityTypeIdentifierDietaryPotassium", unit: "mg", label: "Potassium"),
        Kind(key: "phosphorus_mg", type: "HKQuantityTypeIdentifierDietaryPhosphorus", unit: "mg", label: "Phosphorus"),
        Kind(key: "calcium_mg", type: "HKQuantityTypeIdentifierDietaryCalcium", unit: "mg", label: "Calcium"),
        Kind(key: "fluid_ml", type: "HKQuantityTypeIdentifierDietaryWater", unit: "mL", label: "Water from drinks"),
    ]

    /// The app keeps Health in step with the log for this many days, today included. Older food in Health is left as it is.
    public static let days = 7

    /// Where a meal sits on its day in Health: the log keeps a meal, not a clock time.
    public static let mealTimes: [String: (hour: Int, minute: Int)] = [
        "breakfast": (8, 0), "lunch": (12, 30), "snack": (15, 30), "dinner": (18, 30),
    ]

    /// The metadata key that holds a food's tag in Health. Apple's own keys start with "HK"; this one must not.
    public static let tagKey = "KidneyHealthEntry"

    /// An eaten row as the page's `KHDevice.eatenEntries` gives it.
    public struct Entry: Decodable, Equatable, Sendable {
        public let id: Int
        public let version: String
        public let date: String
        public let meal: String
        public let food_name: String
        public let nutrients: [String: Double?]
        /// The item the row is part of, such as a shake or a burger (design note 49), or nil.
        public let group_id: String?
        public let group_name: String?

        public init(id: Int, version: String, date: String, meal: String, food_name: String, nutrients: [String: Double?],
                    group_id: String? = nil, group_name: String? = nil) {
            self.id = id
            self.version = version
            self.date = date
            self.meal = meal
            self.food_name = food_name
            self.nutrients = nutrients
            self.group_id = group_id
            self.group_name = group_name
        }
    }

    /// Rows as Health should see them: the rows of one item (design note 49) become one row named after the item, with the
    /// nutrients added up, so Health shows "Protein shake" and not milk, oats and fruit. Its id is its first row's, and its
    /// version names every row and version in it, so a change to any part replaces the item in Health. A nutrient that no row
    /// lists stays unlisted; one that some rows list is the sum of those.
    public static func items(_ entries: [Entry]) -> [Entry] {
        grouped(entries).map(\.item)
    }

    /// ``items`` with, for each item made of several rows, the rows it was made of (empty for a single row). Health gets each
    /// ingredient as its own samples inside the item's food, so it knows a burger's bun, patty and cheese (owner, 2026-12-18:
    /// "I'd like Apple Health to know the ingredients of the burger or shake so it's more complete").
    public static func grouped(_ entries: [Entry]) -> [(item: Entry, parts: [Entry])] {
        var out: [(item: Entry, parts: [Entry])] = []
        var groups: [String: [Entry]] = [:]
        var order: [String] = []
        for entry in entries {
            guard let gid = entry.group_id, let name = entry.group_name, !gid.isEmpty, !name.isEmpty else {
                out.append((entry, []))
                continue
            }
            let key = "\(gid)|\(entry.date)|\(entry.meal)"
            if groups[key] == nil { order.append(key) }
            groups[key, default: []].append(entry)
        }
        for key in order {
            guard let parts = groups[key], let first = parts.first else { continue }
            if parts.count == 1 { out.append((first, [])); continue }
            var sums: [String: Double?] = [:]
            for kind in kinds {
                let listed = parts.compactMap { $0.nutrients[kind.key] ?? nil }
                sums[kind.key] = listed.isEmpty ? nil : listed.reduce(0, +)
            }
            let version = parts.map { "\($0.id)-\($0.version)" }.joined(separator: "+")
            // "i": an item sent with its ingredients, so an item sent before as one sum is replaced once.
            out.append((Entry(id: first.id, version: "i\(stableHash(version))", date: first.date, meal: first.meal,
                              food_name: first.group_name ?? first.food_name, nutrients: sums, group_id: first.group_id,
                              group_name: first.group_name), parts))
        }
        return out
    }

    /// FNV-1a, 64 bit, as 16 hex digits: the same text gives the same tag on every start (Swift's own hash changes each run).
    static func stableHash(_ text: String) -> String {
        var digest: UInt64 = 0xcbf2_9ce4_8422_2325
        for byte in text.utf8 {
            digest = (digest ^ UInt64(byte)) &* 0x0000_0100_0000_01b3
        }
        let hex = String(digest, radix: 16)
        return String(repeating: "0", count: 16 - hex.count) + hex
    }

    public struct Value: Equatable, Sendable {
        public let type: String
        public let unit: String
        public let amount: Double
    }

    /// One ingredient of an item: its name and its own values.
    public struct Part: Equatable, Sendable {
        public let name: String
        public let values: [Value]
    }

    /// One food to save in Health: a food correlation, named, at the meal's time. `values` are the totals. `parts` are the
    /// ingredients of an item made of several foods, each with its own values that add up to the totals; empty for one food.
    /// Health then holds the ingredients' samples (each named) instead of one sample per nutrient.
    public struct Food: Equatable, Sendable {
        public let tag: String
        public let name: String
        public let start: Date
        public let values: [Value]
        public let parts: [Part]

        public init(tag: String, name: String, start: Date, values: [Value], parts: [Part] = []) {
            self.tag = tag
            self.name = name
            self.start = start
            self.values = values
            self.parts = parts
        }
    }

    /// The keys that may be sent, from what the person turned on: unknown keys are dropped.
    public static func allowed(_ on: Set<String>) -> Set<String> {
        on.intersection(kinds.map(\.key))
    }

    /// The foods Health should hold for these rows. A row with none of the chosen nutrients above zero is not sent. The tag names
    /// the row, its version and the chosen nutrients, so a changed row or a changed choice replaces the food in Health.
    public static func foods(_ entries: [Entry], on: Set<String>, zone: TimeZone) -> [Food] {
        let keys = allowed(on)
        guard !keys.isEmpty else { return [] }
        let choice = keys.sorted().joined(separator: ",")
        func values(_ entry: Entry) -> [Value] {
            kinds.filter { keys.contains($0.key) }.compactMap { kind -> Value? in
                guard let amount = entry.nutrients[kind.key] ?? nil, amount.isFinite, amount > 0 else { return nil }
                return Value(type: kind.type, unit: kind.unit, amount: amount)
            }
        }
        func named(_ text: String) -> String {
            let name = text.trimmingCharacters(in: .whitespacesAndNewlines)
            return name.isEmpty ? "Food" : name
        }
        return grouped(entries).compactMap { entry, rows in
            guard let start = time(of: entry, zone: zone) else { return nil }
            let totals = values(entry)
            guard !totals.isEmpty else { return nil }
            let parts = rows.compactMap { row -> Part? in
                let own = values(row)
                return own.isEmpty ? nil : Part(name: named(row.food_name), values: own)
            }
            return Food(tag: "\(entry.id).\(entry.version).\(choice)", name: named(entry.food_name), start: start, values: totals,
                        parts: parts)
        }
    }

    /// The meal's time on the row's day, in the phone's time zone; nil for a date that cannot be read.
    public static func time(of entry: Entry, zone: TimeZone) -> Date? {
        let parts = entry.date.split(separator: "-").compactMap { Int($0) }
        guard parts.count == 3 else { return nil }
        let at = mealTimes[entry.meal] ?? (12, 0)
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        let wanted = DateComponents(year: parts[0], month: parts[1], day: parts[2], hour: at.hour, minute: at.minute)
        guard let date = calendar.date(from: wanted) else { return nil }
        let back = calendar.dateComponents([.year, .month, .day], from: date)
        guard back.year == parts[0], back.month == parts[1], back.day == parts[2] else { return nil } // not "2026-02-30"
        return date
    }

    /// What to change in Health. `written` are the tags of the app's own foods in Health over the same days; `sent` are the tags
    /// the app saved before. A food the person deleted in Health is not saved again (its tag was sent), until the row changes.
    public static func changes(wanted: [Food], written: [String], sent: Set<String>) -> (save: [Food], remove: Set<String>) {
        let wantedTags = Set(wanted.map(\.tag))
        let there = Set(written)
        let remove = there.subtracting(wantedTags)
        var seen = Set<String>()
        let save = wanted.filter { food in
            guard !there.contains(food.tag), !sent.contains(food.tag), !seen.contains(food.tag) else { return false }
            seen.insert(food.tag)
            return true
        }
        return (save, remove)
    }
}
