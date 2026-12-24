// What the page may put into an Ask request to the person's own AI (design note 59): the conversation, the person block and today's
// date. The rules, the tools and every other word come from the app's own ai-prompts.json, so the page can never replace them.
import Foundation

public enum AskRequest {
    /// Twenty messages of the conversation, two for each of six look-ups, and two when a reply has to be put right.
    public static let maxMessages = 34
    public static let maxPerson = 6_000

    /// The conversation: "user" and "assistant" in turn, the person's message first and a "user" message last. Nil when it is anything
    /// else, so the page cannot send a "system" message.
    public static func messages(_ value: Any?, maxText: Int) -> [[String: String]]? {
        guard let list = value as? [Any], (1...maxMessages).contains(list.count), list.count % 2 == 1 else { return nil }
        var out: [[String: String]] = []
        var size = 0
        for (index, item) in list.enumerated() {
            guard let message = item as? [String: Any], message.count == 2, let role = message["role"] as? String,
                  role == (index % 2 == 0 ? "user" : "assistant"), let content = message["content"] as? String, !content.isEmpty else { return nil }
            size += content.count
            guard size <= maxText else { return nil }
            out.append(["role": role, "content": content])
        }
        return out
    }

    /// The server's Ask rules with the four places filled in. `condition` must be one of the server's own wordings, which the caller
    /// checks. `person` is the page's JSON, already escaped as the server escapes it, so it cannot close the data block.
    public static func system(_ template: String, condition: String, person: String, date: String) -> String? {
        guard person.count <= maxPerson, !person.contains("<"),
              (try? JSONSerialization.jsonObject(with: Data(person.utf8))) is [String: Any],
              let day = day(date), let before = calendar.date(byAdding: .day, value: -1, to: day) else { return nil }
        let weekdays = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
        let places = [("[[CONDITION]]", condition), ("{today}", date), ("{weekday}", weekdays[calendar.component(.weekday, from: day) - 1]),
                      ("{yesterday}", text(before)), ("{person}", person)] // the person's own words last, so nothing in them is filled in
        var out = template
        for (place, value) in places {
            guard out.components(separatedBy: place).count == 2 else { return nil }
            out = out.replacingOccurrences(of: place, with: value)
        }
        return out
    }

    private static let calendar: Calendar = {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(secondsFromGMT: 0) ?? .current
        return calendar
    }()

    private static func text(_ day: Date) -> String {
        let parts = calendar.dateComponents([.year, .month, .day], from: day)
        return String(format: "%04d-%02d-%02d", parts.year ?? 0, parts.month ?? 0, parts.day ?? 0)
    }

    /// A real day written YYYY-MM-DD, or nil.
    private static func day(_ date: String) -> Date? {
        let parts = date.split(separator: "-", omittingEmptySubsequences: false).compactMap { Int($0) }
        guard date.count == 10, parts.count == 3,
              let day = calendar.date(from: DateComponents(year: parts[0], month: parts[1], day: parts[2])), text(day) == date else { return nil }
        return day
    }
}
