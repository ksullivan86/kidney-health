// Kidney Health for iPhone. The whole app runs inside it with no server (design note 38): the packed web app in a web view
// (WebShell/). Its own settings, Apple Health and the person's server, open from the web app's Settings (design note 15).
import SwiftUI
import UIKit

@main
struct KidneyHealthApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var model = SyncModel.shared

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
        }
    }
}

/// Health wakes the app in the background when a new sample is saved. The observer queries must be set up at every launch,
/// including a launch in the background, or the wake-up is lost.
final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        // First, before anything reads the Keychain: a reinstall starts without the old install's token and keys. Only once the
        // phone was unlocked, as UserDefaults and the Keychain cannot be read before that.
        MainActor.assumeIsolated { if application.isProtectedDataAvailable { FreshInstall.check() } }
        // Before launch ends, so a tapped reminder that opened the app is not lost (Phone/LocalReminders.swift).
        MainActor.assumeIsolated { LocalReminders.shared.install() }
        MainActor.assumeIsolated { InviteCheck.shared.install() } // also before launch ends (Phone/InviteCheck.swift)
        Task { @MainActor in
            SyncModel.shared.startObserving()
            QuickActions.install()
        }
        return true
    }

    /// The Home Screen shortcuts reach the app through the scene (Phone/QuickActions.swift).
    func application(_ application: UIApplication, configurationForConnecting session: UISceneSession,
                     options: UIScene.ConnectionOptions) -> UISceneConfiguration {
        let configuration = UISceneConfiguration(name: nil, sessionRole: session.role)
        configuration.delegateClass = SceneDelegate.self
        return configuration
    }
}

/// The web app, full screen. Its Settings → This device → "Apple Health and server" opens the app's own settings as a sheet;
/// so does a pairing link from the Camera, which the sheet then asks about. The lock's cover is a window of its own (AppLock).
struct RootView: View {
    @EnvironmentObject private var model: SyncModel
    @ObservedObject private var lock = AppLock.shared
    @Environment(\.scenePhase) private var scenePhase
    @State private var showSettings = false
    @State private var openedURL: URL?
    @State private var openAtKeys = false

    var body: some View {
        WebAppView(openPhoneSettings: { keys in openAtKeys = keys; showSettings = true })
            .ignoresSafeArea()
            .task {
                lock.showCover() // locked at the start: the cover is up before anything shows
                if lock.locked { await lock.unlock() }
            }
            .onChange(of: scenePhase) { _, phase in
                switch phase {
                // In the background iOS pauses the app, so its timers stop and it could hold the scale's only Bluetooth
                // link. Let go now, so someone else in the family can use the scale; the open scale panel reconnects on return.
                case .background: lock.lockIfEnabled(); KitchenScale.shared.stop(); InviteCheck.shared.schedule()
                    Task { await VoiceNames.refresh() } // the foods Siri can hear in one sentence
                case .inactive: lock.coverIfEnabled() // before iOS takes the app switcher's picture
                case .active:
                    lock.uncover()
                    Task {
                        if lock.locked { await lock.unlock() }
                        await model.syncToPhone()
                        await HealthWriter.shared.send()
                    }
                @unknown default: break
                }
            }
            .alert("The lock is off", isPresented: $lock.turnedOff) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(AppLock.noPasscodeOff)
            }
            .alert("Remove your keys too?", isPresented: $model.askToRemoveKeys) {
                Button("Remove them", role: .destructive) { Task { await model.removeEveryKey() } }
                Button("Keep them", role: .cancel) {}
            } message: {
                Text(SyncModel.removeKeysQuestion)
            }
            .onOpenURL { url in
                openedURL = url
                openAtKeys = false
                showSettings = true
            }
            .sheet(isPresented: $showSettings, onDismiss: { openedURL = nil }) {
                ContentView(openedURL: openedURL, path: openAtKeys ? [.keys] : [])
                    .environmentObject(model)
            }
    }
}
