// One sync of the iOS app (design note 15 §4.2): new samples from Health, checked and sent to POST /push/v1/body in requests of at
// most 50 rows. HealthKit, the Keychain and the network are behind the protocols below, so the rules are tested on Linux.
import Foundation

/// A weight as Health holds it: when it was taken, in which time zone, the number in its unit, and the app or device it came from.
public struct WeightSample: Equatable, Sendable {
    public enum Unit: String, Sendable { case kg, lb }

    public let start: Date
    public let zone: TimeZone
    public let value: Double
    public let unit: Unit
    public let source: String

    public init(start: Date, zone: TimeZone, value: Double, unit: Unit, source: String) {
        self.start = start; self.zone = zone; self.value = value; self.unit = unit; self.source = source
    }

    /// The row the request sends. A value the server would not take as text becomes an empty text, which the check refuses.
    public var row: Push.Weight {
        Push.Weight(at: Push.at(start, in: zone), value: Push.valueText(value) ?? "", unit: unit.rawValue, source: source)
    }
}

/// A blood pressure reading as Health holds it: the two numbers of one correlation, in mmHg.
public struct ReadingSample: Equatable, Sendable {
    public let start: Date
    public let zone: TimeZone
    public let systolic: Double
    public let diastolic: Double
    public let source: String

    public init(start: Date, zone: TimeZone, systolic: Double, diastolic: Double, source: String) {
        self.start = start; self.zone = zone; self.systolic = systolic; self.diastolic = diastolic; self.source = source
    }

    /// The row the request sends, with the numbers rounded half up to whole numbers. A number that is not finite becomes -1,
    /// which the check refuses.
    public var row: Push.Reading {
        Push.Reading(at: Push.at(start, in: zone), systolic: Push.wholeMmHg(systolic) ?? -1, diastolic: Push.wholeMmHg(diastolic) ?? -1,
                     source: source)
    }
}

/// What Health has that is new since the last anchor, and the anchor to keep once all of it reached the server.
public struct SampleBatch: Sendable {
    public let weights: [WeightSample]
    public let readings: [ReadingSample]
    /// Opaque to the sync: the app's encoded HealthKit anchors.
    public let anchor: Data?

    public init(weights: [WeightSample], readings: [ReadingSample], anchor: Data?) {
        self.weights = weights; self.readings = readings; self.anchor = anchor
    }
}

/// The answer of one HTTP request.
public struct HTTPReply: Sendable {
    public let status: Int
    public let headers: [String: String]
    public let body: Data

    public init(status: Int, headers: [String: String] = [:], body: Data = Data()) {
        self.status = status; self.headers = headers; self.body = body
    }

    /// A header by name, in any letter case.
    public func header(_ name: String) -> String? {
        headers.first { $0.key.caseInsensitiveCompare(name) == .orderedSame }?.value
    }
}

/// Talks to the server. Implementations send `Authorization: Bearer <token>` and throw only when the server could not be reached.
public protocol PushTransport: Sendable {
    /// Posts a JSON request body.
    func post(_ body: Data, to url: URL, token: String) async throws -> HTTPReply
    /// A GET with no body (the token check).
    func get(_ url: URL, token: String) async throws -> HTTPReply
}

/// The server's answer to an accepted request: counts only (app/push.py).
public struct PushResult: Codable, Equatable, Sendable {
    public struct Kinds: Codable, Equatable, Sendable {
        public let weights: Int
        public let readings: Int
    }

    public struct Refused: Codable, Equatable, Sendable {
        public let watch: Int
    }

    public let added: Kinds
    public let alreadyThere: Kinds
    public let refused: Refused

    enum CodingKeys: String, CodingKey {
        case added, refused
        case alreadyThere = "already_there"
    }
}

/// What one sync did, and whether the app may keep the new anchor.
public struct SyncOutcome: Equatable, Sendable {
    public enum State: Equatable, Sendable {
        /// Every request was accepted (or there was nothing to send).
        case done
        /// The server answered 401: the token was revoked, mistyped or the phone switch is off. Sync stops until a new token.
        case needsNewToken
        /// The server answered 429: try again after this many seconds.
        case wait(seconds: Int)
        /// The server answered 400 or 413 with this text. The app's check and the server disagree; the app needs an update.
        case refused(String)
        /// The server answered with another error status.
        case serverError(Int)
        /// The server could not be reached.
        case offline
    }

    public var state: State
    public var addedWeights = 0
    public var addedReadings = 0
    public var alreadyThere = 0
    /// Readings from a watch: left out by the app, or counted and not stored by the server.
    public var watchReadings = 0
    /// Rows the app left out because the server would refuse them.
    public var leftOut = 0
    /// The anchor to keep: set only when every request was accepted, so nothing new is ever skipped.
    public var anchorToKeep: Data?

    public init(state: State, addedWeights: Int = 0, addedReadings: Int = 0, alreadyThere: Int = 0, watchReadings: Int = 0,
                leftOut: Int = 0, anchorToKeep: Data? = nil) {
        self.state = state
        self.addedWeights = addedWeights
        self.addedReadings = addedReadings
        self.alreadyThere = alreadyThere
        self.watchReadings = watchReadings
        self.leftOut = leftOut
        self.anchorToKeep = anchorToKeep
    }
}

public enum Sync {
    /// The seconds to wait after a 429 without a usable `Retry-After`.
    public static let defaultWait = 3600

    /// Checks the batch, sends it in requests of at most 50 rows, and stops at the first request the server does not accept.
    /// Rows already sent are safe to send again: the server counts them as already there.
    /// `since` (`YYYY-MM-DD`) leaves out older samples: the first sync starts at `Push.defaultSince(today)`, so years of Health
    /// data do not run into the server's limit of 60 requests an hour.
    public static func run(_ batch: SampleBatch, to url: URL, token: String, today: String, since: String? = nil,
                           transport: PushTransport) async -> SyncOutcome {
        let recent: (String) -> Bool = { at in since.map { (Push.moment(at)?.date ?? "") >= $0 } ?? true }
        let plan = Push.plan(weights: batch.weights.map(\.row).filter { recent($0.at) },
                             readings: batch.readings.map(\.row).filter { recent($0.at) }, today: today)
        var outcome = SyncOutcome(state: .done)
        outcome.leftOut = plan.refused.values.reduce(0, +)
        outcome.watchReadings = plan.watchReadings
        for request in plan.requests {
            let reply: HTTPReply
            do {
                reply = try await transport.post(try Push.encode(request), to: url, token: token)
            } catch {
                outcome.state = .offline
                return outcome
            }
            switch reply.status {
            case 200:
                guard let result = try? JSONDecoder().decode(PushResult.self, from: reply.body) else {
                    outcome.state = .serverError(200)
                    return outcome
                }
                outcome.addedWeights += result.added.weights
                outcome.addedReadings += result.added.readings
                outcome.alreadyThere += result.alreadyThere.weights + result.alreadyThere.readings
                outcome.watchReadings += result.refused.watch
            case 401:
                outcome.state = .needsNewToken
                return outcome
            case 429:
                let seconds = reply.header("Retry-After").flatMap { Int($0.trimmingCharacters(in: .whitespaces)) }
                outcome.state = .wait(seconds: seconds.map { max(1, min($0, 86_400)) } ?? defaultWait)
                return outcome
            case 400, 413:
                outcome.state = .refused(detail(reply.body))
                return outcome
            default:
                outcome.state = .serverError(reply.status)
                return outcome
            }
        }
        outcome.anchorToKeep = batch.anchor
        return outcome
    }

    /// The `detail` text of an error answer, or a plain fallback.
    static func detail(_ body: Data) -> String {
        let object = try? JSONSerialization.jsonObject(with: body) as? [String: Any]
        let text = (object?["detail"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        return text.isEmpty ? "The server did not accept the request." : String(text.prefix(300))
    }

    /// The status line shown after a sync, in plain words.
    public static func describe(_ outcome: SyncOutcome) -> String {
        var lines: [String] = []
        switch outcome.state {
        case .done:
            if outcome.addedWeights + outcome.addedReadings == 0 {
                lines.append("Nothing new to send.")
            } else {
                let kinds = [(outcome.addedWeights, "weight"), (outcome.addedReadings, "reading")].filter { $0.0 > 0 }
                lines.append("Sent " + kinds.map { count($0.0, $0.1) }.joined(separator: " and ") + ".")
            }
            if outcome.alreadyThere > 0 {
                lines.append("\(outcome.alreadyThere) \(outcome.alreadyThere == 1 ? "was" : "were") already on the server.")
            }
        case .needsNewToken:
            lines.append("The server did not accept the token. Make a new one in Settings → Account → Your data → Phone shortcuts and paste it here.")
        case .wait:
            lines.append("The server asked the app to wait. It will try again later.")
        case .refused(let detail):
            lines.append("The server refused a reading: \(detail) Nothing from that request was saved. Check for an update to the app.")
        case .serverError(let status):
            lines.append("The server had a problem (error \(status)). The app will try again later.")
        case .offline:
            lines.append("The server could not be reached. The app will try again later.")
        }
        if outcome.watchReadings > 0 {
            lines.append("\(count(outcome.watchReadings, "blood pressure reading")) from a watch left out. A cuff is needed for these.")
        }
        if outcome.leftOut > 0 {
            lines.append("\(count(outcome.leftOut, "reading")) left out because the server would not accept them.")
        }
        return lines.joined(separator: " ")
    }

    /// The status line of a sync into the log on this phone (design note 38, step 3). Only a sync that went through says "Up to
    /// date": a page that refused the rows (not ready yet, storage full, the save failed) says so, and the rows are added later.
    public static func describePhone(_ outcome: SyncOutcome) -> String {
        switch outcome.state {
        case .done:
            let added = outcome.addedWeights + outcome.addedReadings
            return added == 0 ? "Up to date with Health."
                : "Added \(outcome.addedWeights) weights and \(outcome.addedReadings) readings from Health."
        case .offline:
            return "New readings are added when the app is open."
        case .refused(let detail):
            return "Some readings were not added: \(detail) The app tries again when you open it."
        case .needsNewToken, .wait, .serverError:
            return "New readings could not be added just now. The app tries again when you open it."
        }
    }

    private static func count(_ n: Int, _ word: String) -> String { "\(n) \(word)\(n == 1 ? "" : "s")" }
}

/// The answer of **Test connection** (`GET /push/v1/check`): does the token work at this server?
public enum ConnectionCheck: Equatable, Sendable {
    /// The token works: the app can send.
    case ok
    /// 401: the token is wrong, revoked or expired, or phone shortcuts are switched off on the server.
    case badToken
    /// 429: the token's 60 requests an hour are used up.
    case wait(seconds: Int)
    /// The address answers, but not as a Kidney Health server that offers the check (an older version, or another site).
    case notThisApp
    /// Another error status.
    case serverError(Int)
    /// The server could not be reached.
    case offline

    /// Asks the server whether the token works. Nothing is sent but the token.
    public static func run(_ url: URL, token: String, transport: PushTransport) async -> ConnectionCheck {
        let reply: HTTPReply
        do {
            reply = try await transport.get(url, token: token)
        } catch {
            return .offline
        }
        switch reply.status {
        case 200:
            let object = try? JSONSerialization.jsonObject(with: reply.body) as? [String: Any]
            return object?["ok"] as? Bool == true ? .ok : .notThisApp
        case 401:
            return .badToken
        case 429:
            let seconds = reply.header("Retry-After").flatMap { Int($0.trimmingCharacters(in: .whitespaces)) }
            return .wait(seconds: seconds.map { max(1, min($0, 86_400)) } ?? Sync.defaultWait)
        case 404, 405:
            return .notThisApp
        default:
            return .serverError(reply.status)
        }
    }

    /// What the person reads under the button.
    public var text: String {
        switch self {
        case .ok:
            return "Connected. The server took the token."
        case .badToken:
            return "The server did not accept the token. Make a new one in Settings → Account → Your data → Phone shortcuts. If that does not help, ask the "
                + "person who runs the server whether phone shortcuts are on."
        case .wait:
            return "The token was used many times this hour. Try again later."
        case .notThisApp:
            return "That address does not answer like a Kidney Health server, or the server is too old for this test. Check the address."
        case .serverError(let status):
            return "The server had a problem (error \(status)). Try again later."
        case .offline:
            return "The server could not be reached. Check the address and that this phone can reach it. If the server is on this Wi-Fi, "
                + "also open the Settings app, tap Apps, tap this app, and turn on Local Network."
        }
    }
}

/// The server address a person types, and the device token they paste.
public enum Settings {
    /// The URL of `POST /push/v1/body` for an address such as `https://kidney.example.org`, or nil. HTTPS only, no user name or
    /// password in it, no query or fragment. A path is kept, for a server behind a path prefix.
    public static func pushURL(_ address: String) -> URL? {
        let text = address.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let parts = URLComponents(string: text), parts.scheme?.lowercased() == "https",
              let host = parts.host, !host.isEmpty, parts.user == nil, parts.password == nil,
              parts.query == nil, parts.fragment == nil else { return nil }
        var path = parts.path
        while path.hasSuffix("/") { path.removeLast() }
        var url = URLComponents()
        url.scheme = "https"
        url.host = host
        url.port = parts.port
        url.path = path + Push.path
        return url.url
    }

    /// The URL of `GET /push/v1/check` for the same address.
    public static func checkURL(_ address: String) -> URL? {
        guard let push = pushURL(address) else { return nil }
        return push.deletingLastPathComponent().appendingPathComponent("check")
    }

    /// The URL of `POST /push/v1/sync` (the rows the person adds on the phone, design note 38 step 4), from the same text.
    public static func syncURL(_ address: String) -> URL? {
        guard let push = pushURL(address) else { return nil }
        return push.deletingLastPathComponent().appendingPathComponent("sync")
    }

    /// The address to open the web app, from the same text.
    public static func appURL(_ address: String) -> URL? {
        guard let push = pushURL(address) else { return nil }
        var parts = URLComponents(url: push, resolvingAgainstBaseURL: false)
        parts?.path = String(push.path.dropLast(Push.path.count)) + "/"
        return parts?.url
    }

    /// True for a device token as Settings → Account → Your data → Phone shortcuts makes it: `khd_` and 43 base64url characters.
    public static func isDeviceToken(_ token: String) -> Bool {
        let text = token.trimmingCharacters(in: .whitespacesAndNewlines)
        guard text.hasPrefix("khd_") else { return false }
        let rest = text.dropFirst(4).utf8
        return rest.count == 43 && rest.allSatisfy { byte in
            (byte >= 0x41 && byte <= 0x5a) || (byte >= 0x61 && byte <= 0x7a) || (byte >= 0x30 && byte <= 0x39) || byte == 0x2d || byte == 0x5f
        }
    }
}
