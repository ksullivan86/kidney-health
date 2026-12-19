// Home Screen shortcuts (owner, 2026-11-21: make the most-used parts quicker; 2026-12-19: the camera's choices too). Touch and
// hold the app's icon: Scan food, Add a receipt, Scan a recipe, Add to the pantry. Siri and the Shortcuts app run the same
// actions (Phone/AppShortcuts.swift). Each one only opens that screen in the web app (KH.quickAction in js/main.js); nothing is
// saved without the person. A shortcut chosen while the app was closed waits until the page has started.
import UIKit
import WebKit

enum QuickAction: String, CaseIterable {
    case scan
    case meal
    case receipt
    case recipe
    case pantry
    case add
    case quick

    var title: String {
        switch self {
        case .scan: "Scan food"
        case .meal: "Photo of my meal"
        case .receipt: "Add a receipt"
        case .recipe: "Scan a recipe"
        case .pantry: "Add to the pantry"
        case .add: "Add food"
        case .quick: "New food"
        }
    }

    var symbol: String {
        switch self {
        case .scan: "camera.viewfinder"
        case .meal: "fork.knife"
        case .receipt: "doc.text.viewfinder"
        case .recipe: "book"
        case .pantry: "archivebox"
        case .add: "magnifyingglass"
        case .quick: "square.and.pencil"
        }
    }

    /// The four on the Home Screen icon (iOS shows four). The others run from Siri and the Shortcuts app.
    static let onIcon: [QuickAction] = [.scan, .receipt, .recipe, .pantry]

    static let typePrefix = "io.github.ksullivan86.kidneyhealth."

    init?(_ item: UIApplicationShortcutItem) {
        guard item.type.hasPrefix(Self.typePrefix) else { return nil }
        self.init(rawValue: String(item.type.dropFirst(Self.typePrefix.count)))
    }

    var item: UIApplicationShortcutItem {
        UIApplicationShortcutItem(type: Self.typePrefix + rawValue, localizedTitle: title, localizedSubtitle: nil,
                                  icon: UIApplicationShortcutIcon(systemImageName: symbol))
    }
}

/// Holds the shortcut until the page can take it.
@MainActor
final class QuickActions {
    static let shared = QuickActions()
    private var pending: QuickAction?

    /// The shortcuts on the Home Screen icon. Set at every launch, so they appear after the app has been opened once.
    static func install() {
        UIApplication.shared.shortcutItems = QuickAction.onIcon.map(\.item)
    }

    func handle(_ action: QuickAction) {
        pending = action
        run()
    }

    /// Called when the page has loaded, and when a shortcut arrives.
    func run() {
        guard let action = pending, PageBridge.shared.ready, let view = PageBridge.shared.webView else { return }
        pending = nil
        Task {
            _ = try? await view.callAsyncJavaScript("return await window.KH.quickAction(name);", arguments: ["name": action.rawValue],
                                                    in: nil, contentWorld: .page)
        }
    }
}

/// The scene's delegate: a shortcut chosen while the app runs, or the one that opened it.
@MainActor
final class SceneDelegate: NSObject, UIWindowSceneDelegate {
    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options connectionOptions: UIScene.ConnectionOptions) {
        if let item = connectionOptions.shortcutItem, let action = QuickAction(item) {
            QuickActions.shared.handle(action)
        }
    }

    func windowScene(_ windowScene: UIWindowScene, performActionFor shortcutItem: UIApplicationShortcutItem,
                     completionHandler: @escaping (Bool) -> Void) {
        guard let action = QuickAction(shortcutItem) else { completionHandler(false); return }
        QuickActions.shared.handle(action)
        completionHandler(true)
    }
}
