// Tells the person that someone invited them to a household (design note 68).
//
// The server cannot reach this app: that would take Apple's push service and a company account behind it. So the app looks now and then,
// when iOS lets it run in the background: GET /push/v1/api/household/asks/mine on the person's own server. iOS picks the time from how
// often the app is used, so it can be hours, and it never runs after the person swipes the app away. Opening the app always shows the invite.
//
// Only when the app sends to a server both ways and the person allowed notifications. At most once an hour. The words are written here and
// name nobody, so the lock screen shows no names. Each invite is told once: the ids of the ones already told are kept, nothing else is.
import BackgroundTasks
import Foundation
import UserNotifications

@MainActor
final class InviteCheck {
    static let shared = InviteCheck()

    /// In BGTaskSchedulerPermittedIdentifiers (KidneyHealth-Info.plist).
    nonisolated static let taskID = "\(Bundle.main.bundleIdentifier ?? "app").invites"
    static let path = "/push/v1/api/household/asks/mine"
    static let apart: TimeInterval = 3600
    static let title = "Household"
    static let body = "You are invited to join a household. Open the app to answer."
    static let idPrefix = "invite-"
    private static let toldKey = "invites.told"

    private let defaults: UserDefaults
    private var lastCheck = Date.distantPast

    init(defaults: UserDefaults = .standard) { self.defaults = defaults }

    /// Before launch ends, or iOS refuses it (AppDelegate).
    func install() {
        BGTaskScheduler.shared.register(forTaskWithIdentifier: Self.taskID, using: .main) { task in
            MainActor.assumeIsolated {
                InviteCheck.shared.schedule() // the next one
                let work = Task { @MainActor in
                    await InviteCheck.shared.check()
                    task.setTaskCompleted(success: !Task.isCancelled)
                }
                task.expirationHandler = { work.cancel() }
            }
        }
    }

    /// Asks iOS for the next look, as the app leaves the screen. Nothing is asked for without a server.
    func schedule() {
        guard SyncModel.shared.tokenKind == .bothWays else { return }
        let request = BGAppRefreshTaskRequest(identifier: Self.taskID)
        request.earliestBeginDate = Date().addingTimeInterval(Self.apart)
        try? BGTaskScheduler.shared.submit(request) // refused when the person turned Background App Refresh off
    }

    func check() async {
        guard SyncModel.shared.tokenKind == .bothWays, Date().timeIntervalSince(lastCheck) >= Self.apart else { return }
        let center = UNUserNotificationCenter.current()
        guard await center.notificationSettings().authorizationStatus == .authorized else { return }
        lastCheck = Date()
        let answer = await ServerSync.answer("serverApi", ["method": "GET", "path": Self.path])
        guard answer["status"] as? Int == 200, let ids = Self.ids(answer["json"] as? String ?? "") else { return }
        let told = Set(defaults.array(forKey: Self.toldKey) as? [Int] ?? [])
        for id in ids where !told.contains(id) {
            let content = UNMutableNotificationContent()
            content.title = Self.title
            content.body = Self.body
            content.sound = .default
            content.userInfo = ["screen": "today"] // the invite is at the top of Today; LocalReminders opens it
            try? await center.add(UNNotificationRequest(identifier: "\(Self.idPrefix)\(id)", content: content, trigger: nil))
        }
        if Set(ids) != told { defaults.set(ids, forKey: Self.toldKey) }
    }

    /// The ids of the waiting invites in the server's answer, or nil when it is something else.
    nonisolated static func ids(_ json: String) -> [Int]? {
        guard let answer = (try? JSONSerialization.jsonObject(with: Data(json.utf8))) as? [String: Any],
              let asks = answer["asks"] as? [[String: Any]] else { return nil }
        return asks.compactMap { $0["id"] as? Int }
    }
}
