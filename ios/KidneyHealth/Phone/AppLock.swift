// The optional lock (design note 38, step 3, decision D4): Face ID, Touch ID or the phone's passcode before the app shows anything.
// Off by default. When on, the app covers itself as soon as it stops being active (the app switcher's picture shows the cover),
// asks again when it comes back from the background, and covers every screen: the cover is a window of its own above the app,
// its sheets (the app's settings, a server's page, the help pages) and its alerts.
import LocalAuthentication
import UIKit
import SwiftUI

@MainActor
final class AppLock: ObservableObject {
    static let shared = AppLock()

    /// Said when the lock turned itself off because the iPhone no longer has a passcode.
    static let noPasscodeOff = "The lock is off because this iPhone has no passcode. Set a passcode in the iPhone's Settings, then turn the lock on again in Apple Health and server."

    @Published private(set) var enabled: Bool
    /// Asks before the app shows again: set when the app went to the background.
    @Published private(set) var locked: Bool
    /// Covered while the app is not active (the app switcher, Control Center, a call), without asking again when it comes back.
    @Published private(set) var covered = false
    @Published private(set) var problem: String?
    /// The lock turned itself off (no passcode any more): RootView says so once.
    @Published var turnedOff = false
    private let defaults: UserDefaults
    /// One Face ID or passcode question at a time (the start and coming back can both ask).
    private var unlocking = false

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        enabled = defaults.bool(forKey: "lock.enabled")
        locked = defaults.bool(forKey: "lock.enabled")
    }

    /// Whether this phone can lock the app: a passcode is set (Face ID or Touch ID are used when they are set up too).
    var available: Bool {
        LAContext().canEvaluatePolicy(.deviceOwnerAuthentication, error: nil)
    }

    /// Turning the lock on asks once, so a person cannot lock themselves out by mistake.
    func setEnabled(_ on: Bool) async {
        if on {
            guard available else {
                problem = "This iPhone has no passcode, so the app cannot be locked."
                return
            }
            guard await ask("Turn on the lock for Kidney Health") else { return }
        }
        enabled = on
        defaults.set(on, forKey: "lock.enabled")
        problem = nil
        if !on {
            locked = false
            covered = false
        }
        showCover()
    }

    /// The app went to the background: it asks before it shows again.
    func lockIfEnabled() {
        if enabled { locked = true }
        showCover()
    }

    /// The app is no longer active (about to show in the app switcher): covered at once.
    func coverIfEnabled() {
        if enabled { covered = true }
        showCover()
    }

    /// The app is active again: the cover goes unless the app is locked.
    func uncover() {
        covered = false
        showCover()
    }

    func unlock() async {
        guard locked, !unlocking else { return }
        guard available else {
            // The passcode was removed: the lock cannot ask any more, and a lock that cannot be opened would keep the person's own
            // data from them. It turns itself off and says why.
            enabled = false
            defaults.set(false, forKey: "lock.enabled")
            locked = false
            covered = false
            turnedOff = true
            showCover()
            return
        }
        unlocking = true
        defer { unlocking = false }
        if await ask("Unlock Kidney Health") {
            locked = false
            showCover()
        }
    }

    private func ask(_ reason: String) async -> Bool {
        do {
            let ok = try await LAContext().evaluatePolicy(.deviceOwnerAuthentication, localizedReason: reason)
            problem = nil
            return ok
        } catch {
            problem = nil // a cancelled prompt is not a problem worth a sentence; the lock screen stays
            return false
        }
    }

    /// Shows the cover window while the app is locked or covered, and removes it otherwise.
    func showCover() {
        LockCover.shared.update(show: locked || covered, lock: self)
    }
}

/// The cover: a window of its own above everything the app shows, so no sheet or alert is left uncovered.
@MainActor
final class LockCover {
    static let shared = LockCover()
    private var window: UIWindow?

    func update(show: Bool, lock: AppLock) {
        guard show else {
            window?.isHidden = true
            window = nil
            return
        }
        guard window == nil, let scene = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first else { return }
        let cover = UIWindow(windowScene: scene)
        cover.windowLevel = UIWindow.Level(rawValue: UIWindow.Level.alert.rawValue + 1)
        let screen = UIHostingController(rootView: LockScreen(lock: lock))
        screen.view.backgroundColor = .systemBackground
        cover.rootViewController = screen
        cover.isHidden = false // shown, never made key: the app's own screens keep the keyboard and present as before
        window = cover
    }
}

/// What covers the app while it is locked: no health data shows, in the app switcher either.
struct LockScreen: View {
    @ObservedObject var lock: AppLock

    var body: some View {
        VStack(spacing: 16) {
            Image(systemName: "lock.fill").font(.largeTitle)
            Text(lock.locked ? "Kidney Health is locked" : "Kidney Health").font(.headline)
            if lock.locked {
                Button("Unlock") { Task { await lock.unlock() } }
                    .buttonStyle(.borderedProminent)
            }
            if let problem = lock.problem {
                Text(problem).font(.footnote)
            }
        }
        .padding()
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color(.systemBackground))
    }
}
