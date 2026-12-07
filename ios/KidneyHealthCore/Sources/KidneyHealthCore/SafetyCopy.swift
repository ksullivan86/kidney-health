// The safety copy's rules (design note 38 §5.2): after each change the page hands the app its export, and the app keeps it in the
// Files app. The copy is there for the day the web data store is lost, so a new copy must never wipe out an older one with data:
// an empty log (after Start over, or a store that came back empty) sets the older copy aside under a dated name first.
import Foundation

public enum SafetyCopyRules {
    /// The largest copy the app writes. A larger one is refused and the copy before it stays.
    public static let maxBytes = 256 * 1024 * 1024
    /// A copy larger than this holds rows: it is not read to count them.
    public static let countLimit = 4 * 1024 * 1024
    /// The lists of the export (`GET /api/me/export.json`) that hold the person's own data. The activity list, the built-in foods
    /// and the settings are left out: an empty log has them too.
    public static let dataKeys = ["log_entries", "custom_foods", "linked_foods", "meal_templates", "lab_results", "symptoms",
                                  "weights", "blood_pressures", "food_preferences", "activity_days", "activity_workouts",
                                  "care_suggestions", "reminders", "care_notes"]

    public enum Content: Equatable, Sendable {
        /// An export with no rows of the person's data.
        case empty
        /// An export with rows (or one too large to count).
        case hasData
        /// Not an export.
        case unreadable
    }

    /// What a copy holds.
    public static func content(_ data: Data) -> Content {
        if data.count > countLimit { return .hasData }
        guard let document = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              document["format"] is String else { return .unreadable }
        for key in dataKeys {
            if let rows = document[key] as? [Any], !rows.isEmpty { return .hasData }
        }
        return .empty
    }

    public enum Step: Equatable, Sendable {
        /// Write the new copy (the one before it becomes the previous copy).
        case write
        /// Set the copy with data aside under a dated name, then write the new one.
        case setAsideThenWrite
        /// Do not write: the copy before stays. The reason is the page's error code.
        case refuse(String)
    }

    /// What to do with a new copy of `bytes` bytes, given what it holds and what the copy on the phone holds (nil: there is none).
    public static func plan(new: Content, bytes: Int, old: Content?) -> Step {
        if bytes == 0 || new == .unreadable { return .refuse("not_export") }
        if bytes > maxBytes { return .refuse("too_large") }
        if new == .empty, old == .hasData { return .setAsideThenWrite }
        return .write
    }

    /// The name of a copy set aside: "<base> before start over 2026-12-07 1430.json". `stamp` is the phone's date and time.
    public static func asideName(base: String, startOver: Bool, stamp: String) -> String {
        "\(base) \(startOver ? "before start over" : "before an empty log") \(stamp).json"
    }
}
