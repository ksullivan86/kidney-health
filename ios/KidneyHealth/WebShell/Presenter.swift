// Showing a native screen over the web app, and asking iOS for time to finish work in the background. Product-neutral.
//
// UIKit refuses to present while another screen is still on its way out (a sheet being dismissed), and says so only in the
// console: the page would wait forever for an answer. Presenter waits a moment for that screen to go, presents on the top screen,
// and answers whether the new screen really showed, so the caller can answer "busy" instead.
import UIKit

@MainActor
enum Presenter {
    /// How long to wait for a screen that is closing, and for the new one to show.
    static let settleSeconds: Double = 2
    static let showSeconds: Double = 3

    /// The top screen of the app's window, or nil.
    static func top() -> UIViewController? {
        guard let scene = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first,
              var top = scene.keyWindow?.rootViewController else { return nil }
        while let next = top.presentedViewController { top = next }
        return top
    }

    /// Whether a screen of the chain is still coming or going: presenting now would fail.
    static func moving(_ top: UIViewController) -> Bool {
        var screen: UIViewController? = top
        while let current = screen {
            if current.isBeingDismissed || current.isBeingPresented { return true }
            screen = current.presentingViewController
        }
        return false
    }

    /// Presents `controller` on the top screen once nothing is moving. True when it showed; false when there was nowhere to show
    /// it or it did not show in time.
    static func present(_ controller: UIViewController) async -> Bool {
        var candidate = Self.top()
        var waited = 0.0
        while let current = candidate, moving(current), waited < settleSeconds {
            try? await Task.sleep(nanoseconds: 100_000_000)
            waited += 0.1
            candidate = Self.top()
        }
        guard let top = candidate, !moving(top) else { return false }
        return await withCheckedContinuation { (next: CheckedContinuation<Bool, Never>) in
            let shown = Shown(next)
            top.present(controller, animated: true) { shown.answer(controller.presentingViewController != nil) }
            Task { @MainActor in // UIKit does not call back when it refused to present
                try? await Task.sleep(nanoseconds: UInt64(showSeconds * 1_000_000_000))
                shown.answer(controller.presentingViewController != nil)
            }
        }
    }
}

/// Answers once, whichever comes first: the presentation's end or the time limit.
@MainActor
private final class Shown {
    private var next: CheckedContinuation<Bool, Never>?

    init(_ next: CheckedContinuation<Bool, Never>) { self.next = next }

    func answer(_ shown: Bool) {
        next?.resume(returning: shown)
        next = nil
    }
}

/// Time to finish work after the app left the screen or was woken in the background (a sync, a file being written). iOS ends it
/// when the time is up; `end()` gives it back as soon as the work is done.
@MainActor
final class BackgroundTime {
    private var id: UIBackgroundTaskIdentifier = .invalid

    static func begin(_ name: String) -> BackgroundTime {
        let time = BackgroundTime()
        time.id = UIApplication.shared.beginBackgroundTask(withName: name) { [weak time] in
            MainActor.assumeIsolated { time?.end() }
        }
        return time
    }

    func end() {
        guard id != .invalid else { return }
        UIApplication.shared.endBackgroundTask(id)
        id = .invalid
    }
}
