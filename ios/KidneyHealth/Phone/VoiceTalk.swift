// Siri's side of a talk with the log (owner, 2026-12-26: "yes i want hands free shortcuts"; design note 67).
//
// The rules are the page's (js/mock/voice.js): which food is meant, when to ask, what is saved and what is said. This file only
// carries the words: it sends the request, asks what the page asks, and says what the page says. It keeps no health data.
import AppIntents
import UIKit

/// The page's answer.
struct VoiceReply: Decodable {
    struct Option: Decodable { let id: String; let name: String }
    struct Name: Codable, Equatable { let id: String; let name: String; let full: String }
    let state: String // done, ask or stop
    var say: String?
    var changed: Bool?
    var slot: String?
    var how: String? // pick, confirm or text
    var ask: String?
    var options: [Option]?
    var names: [Name]?
}

@MainActor
enum VoiceTalk {
    typealias Pick = (_ ask: String, _ names: [String]) async throws -> String
    typealias Confirm = (_ ask: String) async throws -> Bool
    typealias Words = (_ ask: String) async throws -> String

    static let noAnswer = "Your log did not open, so nothing was saved. Open the app once, then try again."
    static let unsure = "I can't tell if that was saved. Check Today in the app before you say it again."

    /// Nothing in the log is read out while the phone is locked, or when the person turned on the app's own lock.
    static var locked: Bool { AppLock.shared.enabled || !UIApplication.shared.isProtectedDataAvailable }

    /// Sends one request, asks what the page asks, and returns what to say.
    static func run(_ op: String, _ fields: [String: String], pick: Pick, confirm: Confirm, words: Words) async throws -> String {
        let time = BackgroundTime.begin("Siri")
        defer { time.end() }
        let key = UUID().uuidString // the page never saves one key twice
        var answers: [String: Any] = [:]
        for _ in 0..<24 {
            var request: [String: Any] = fields
            request["op"] = op
            request["key"] = key
            request["locked"] = locked
            request["answers"] = answers
            guard let reply = await send(request) else { return op == "left" ? noAnswer : unsure }
            guard reply.state == "ask", let slot = reply.slot, let ask = reply.ask else {
                if reply.changed == true { settle() }
                return reply.say ?? unsure
            }
            switch reply.how {
            case "pick":
                let options = reply.options ?? []
                let name = try await pick(ask, options.map(\.name))
                answers[slot] = options.first { $0.name == name }?.id ?? "none"
            case "confirm": answers[slot] = try await confirm(ask)
            default: answers[slot] = try await words(ask)
            }
        }
        return noAnswer
    }

    /// Asked once more when no answer came: the page may have been stopped by iOS and starts again. The key keeps it from saving twice.
    static func send(_ request: [String: Any]) async -> VoiceReply? {
        guard let data = try? JSONSerialization.data(withJSONObject: request) else { return nil }
        let text = String(decoding: data, as: UTF8.self)
        for seconds in [14.0, 10.0] {
            if let answer = try? await PageBridge.shared.voice(text, seconds: seconds) {
                return try? JSONDecoder().decode(VoiceReply.self, from: answer)
            }
        }
        return nil
    }

    /// After a save: a few seconds more for the safety copy, the person's server and Apple Health.
    private static func settle() {
        let time = BackgroundTime.begin("Siri saved")
        Task { @MainActor in
            await VoiceNames.refresh()
            try? await Task.sleep(nanoseconds: 8_000_000_000)
            time.end()
        }
    }
}

/// The names Siri may hear in one sentence ("Log coffee in …"): the foods and meals the person logs most. Kept on this device for Siri,
/// written only when they change, and removed while the app's lock is on.
@MainActor
enum VoiceNames {
    static let key = "voice.names"

    static func refresh() async {
        guard PageBridge.shared.ready else { return } // never starts the page only for this
        let time = BackgroundTime.begin("Siri names")
        defer { time.end() }
        let request: [String: Any] = ["op": "names", "key": UUID().uuidString, "locked": AppLock.shared.enabled]
        guard let names = await VoiceTalk.send(request)?.names, names != saved(), let data = try? JSONEncoder().encode(names) else { return }
        UserDefaults.standard.set(data, forKey: key)
        FoodShortcuts.updateAppShortcutParameters()
    }

    nonisolated static func saved() -> [VoiceReply.Name] {
        guard let data = UserDefaults.standard.data(forKey: "voice.names") else { return [] }
        return (try? JSONDecoder().decode([VoiceReply.Name].self, from: data)) ?? []
    }
}
