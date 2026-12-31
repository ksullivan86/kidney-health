// The web app in a web view (design note 38 §5.1 and §5.2). Product-neutral: see WebShellConfig.
//
// * The page loads only the packed files (WebAppSchemeHandler); every other navigation is cancelled, except an https link the
//   person taps, which opens in Safari.
// * Its data is kept in a web data store with a fixed identifier, so the same store comes back after every restart.
// * After each save the page sends the export; it is written to the Documents folder as the safety copy (the Files app shows it),
//   off the main thread, keeping the copy before it, and never over a copy with data by an empty log (SafetyCopy below).
// * "startOver" from the page (Settings → This device → Start over) sets the safety copy aside and tells the app (WebShellConfig).
// * A file the page downloads (Export) is offered with the share sheet, so the person chooses where it goes.
// * A link to the packed help pages (the handbook) opens them in a sheet of their own (HelpPages.swift).
// * "Phone settings" in the page asks the app to show its own settings (Apple Health and the server); "keys" opens them straight
//   at Keys and services.
import SwiftUI
import UIKit
import WebKit

struct WebAppView: UIViewRepresentable {
    let openPhoneSettings: (_ keys: Bool) -> Void

    /// The page Siri started with no screen (WebPage) goes on as this one, so the log is never open in two pages.
    func makeCoordinator() -> Coordinator {
        let coordinator = WebPage.shared.waiting?.coordinator ?? Coordinator()
        coordinator.openPhoneSettings = openPhoneSettings
        return coordinator
    }

    func makeUIView(context: Context) -> WKWebView {
        WebPage.shared.show(context.coordinator)
    }

    func updateUIView(_ view: WKWebView, context: Context) {}

    static func dismantleUIView(_ view: WKWebView, coordinator: Coordinator) {
        view.configuration.userContentController.removeScriptMessageHandler(forName: "safetyCopy", contentWorld: .page)
        view.configuration.userContentController.removeScriptMessageHandler(forName: "phone")
        view.configuration.userContentController.removeScriptMessageHandler(forName: "bridge", contentWorld: .page)
        Task { @MainActor in WebShellConfig.pageGone(view) }
    }

    final class Coordinator: NSObject, WKScriptMessageHandler, WKNavigationDelegate, WKDownloadDelegate {
        var openPhoneSettings: (_ keys: Bool) -> Void = { _ in }
        let bridge: WKScriptMessageHandlerWithReply? = WebShellConfig.bridge()
        private var downloads: [ObjectIdentifier: URL] = [:]

        // MARK: messages from the page

        func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
            // Only the packed page may talk to the app.
            guard message.frameInfo.isMainFrame, message.frameInfo.securityOrigin.protocol == WebShellConfig.scheme,
                  message.frameInfo.securityOrigin.host == WebShellConfig.host else { return }
            guard message.name == "phone" else { return }
            // 'settings', 'keys' (straight to Keys and services), or 'startOver' ({kind: 'startOver'} too) after the page replaced its log with a new one
            let name = (message.body as? String) ?? ((message.body as? [String: Any])?["kind"] as? String)
            if name == "settings" || name == "keys" { openPhoneSettings(name == "keys") }
            if name == "startOver" { MainActor.assumeIsolated { SafetyCopy.startingOver() } } // WebKit calls on the main thread
        }

        // MARK: navigation

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping @MainActor @Sendable (WKNavigationActionPolicy) -> Void) {
            guard let url = action.request.url else { decisionHandler(.cancel); return }
            if action.shouldPerformDownload { // a link with the download attribute: the page's Export
                decisionHandler(.download)
                return
            }
            if HelpPages.relativePath(for: url) != nil { // a help page: shown in its own sheet, so the app keeps its place
                if HelpPages.packed { HelpPages.present(url) }
                decisionHandler(.cancel)
                return
            }
            if WebAppFiles.relativePath(for: url) != nil || url.scheme == "about" {
                decisionHandler(.allow)
                return
            }
            if url.scheme == "https", action.navigationType == .linkActivated {
                UIApplication.shared.open(url) // the handbook and other pages open in Safari, never inside the app
            }
            decisionHandler(.cancel)
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            Task { @MainActor in WebShellConfig.pageLoaded(webView) }
        }

        /// The page's process can be stopped by iOS while the app is in the background: load it again.
        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
            Task { @MainActor in WebShellConfig.pageGone(webView) }
            webView.load(URLRequest(url: WebShellConfig.url(WebShellConfig.startPath)))
        }

        func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
            download.delegate = self
        }

        func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
            download.delegate = self
        }

        // MARK: downloads (Export): a temporary file, then the share sheet

        func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                      completionHandler: @escaping @MainActor @Sendable (URL?) -> Void) {
            let name = (suggestedFilename as NSString).lastPathComponent
            let folder = FileManager.default.temporaryDirectory.appendingPathComponent("exports", isDirectory: true)
            if downloads.isEmpty { try? FileManager.default.removeItem(at: folder) } // an export an earlier run left behind
            try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            let target = folder.appendingPathComponent(name.isEmpty ? "export.json" : name)
            try? FileManager.default.removeItem(at: target)
            downloads[ObjectIdentifier(download)] = target
            completionHandler(target)
        }

        func downloadDidFinish(_ download: WKDownload) {
            guard let file = downloads.removeValue(forKey: ObjectIdentifier(download)) else { return }
            Share.present(file: file)
        }

        func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
            if let file = downloads.removeValue(forKey: ObjectIdentifier(download)) { try? FileManager.default.removeItem(at: file) }
        }
    }
}

/// The one page that holds the log. The screen shows it, and an action with no screen (Siri) can start it in the background.
@MainActor
final class WebPage {
    static let shared = WebPage()
    /// A page started with no screen, until the screen takes it.
    private(set) var waiting: (view: WKWebView, coordinator: WebAppView.Coordinator)?
    /// The page a screen shows.
    private weak var shown: WKWebView?

    /// Starts the page when there is none. It is ready once WebShellConfig.pageLoaded was called.
    func start() {
        guard shown == nil, waiting == nil else { return }
        let coordinator = WebAppView.Coordinator()
        waiting = (Self.make(coordinator), coordinator)
    }

    /// The page for the screen: the one already started, or a new one.
    fileprivate func show(_ coordinator: WebAppView.Coordinator) -> WKWebView {
        let view: WKWebView
        if let ready = waiting, ready.coordinator === coordinator { view = ready.view } else { view = Self.make(coordinator) }
        waiting = nil
        shown = view
        return view
    }

    private static func make(_ coordinator: WebAppView.Coordinator) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = WKWebsiteDataStore(forIdentifier: WebShellConfig.storeID)
        configuration.setURLSchemeHandler(WebAppSchemeHandler(), forURLScheme: WebShellConfig.scheme)
        // with a reply, so the page can say when a copy could not be saved
        configuration.userContentController.addScriptMessageHandler(SafetyCopyHandler(), contentWorld: .page, name: "safetyCopy")
        configuration.userContentController.add(coordinator, name: "phone")
        if let bridge = coordinator.bridge { // the app's own services for the page (WebShellConfig.bridge)
            configuration.userContentController.addScriptMessageHandler(bridge, contentWorld: .page, name: "bridge")
        }
        configuration.allowsInlineMediaPlayback = true // the barcode scanner's camera preview
        configuration.preferences.inactiveSchedulingPolicy = .none // iOS may pause a page that is in no window, and Siri's page is in none
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = coordinator
        view.allowsBackForwardNavigationGestures = false
        view.isOpaque = false
        view.backgroundColor = .systemBackground
        view.load(URLRequest(url: WebShellConfig.url(WebShellConfig.startPath)))
        return view
    }
}

/// The page's "safetyCopy" handler: answers once the copy is written, only to the app's own page.
final class SafetyCopyHandler: NSObject, WKScriptMessageHandlerWithReply {
    @MainActor
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) async -> (Any?, String?) {
        guard message.frameInfo.isMainFrame, message.frameInfo.securityOrigin.protocol == WebShellConfig.scheme,
              message.frameInfo.securityOrigin.host == WebShellConfig.host else { return (nil, "refused") }
        let answer = await SafetyCopy.save(message.body)
        HealthWriter.shared.soon() // the log changed: Apple Health follows, when the person turned that on
        return (answer, nil)
    }
}

/// The export the page sends after each save, kept in Documents so the person can find it in the Files app and import it again.
///
/// * Written on a queue of its own (a copy of years of data takes a moment), in one step, protected while the phone is locked.
/// * The copy before stays as "<name> (previous).json" (a hard link, so a large file is not written twice).
/// * A copy with data is never replaced by an empty log (Start over, or a web data store that came back empty): it is set
///   aside under a dated name first ("<name> before start over 2026-12-07 1430.json"). The person deletes those in Files.
/// * A copy that is not an export, too large, or could not be written leaves the old one as it is; the page hears why, and the
///   app's own settings say so until a copy is saved again.
enum SafetyCopy {
    enum Outcome: Equatable, Sendable {
        case written
        case refused(String) // not_export, too_large or write_failed
    }

    static let queue = DispatchQueue(label: "safety-copy", qos: .utility)
    static let problemKey = "safetyCopy.problem"

    static var folder: URL { FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0] }
    static var fileURL: URL { folder.appendingPathComponent(WebShellConfig.safetyCopyName) }
    static var baseName: String { (WebShellConfig.safetyCopyName as NSString).deletingPathExtension }
    static var previousURL: URL { folder.appendingPathComponent("\(baseName) (previous).json") }

    /// Why the last copy was not saved, in plain words, or nil.
    static var problem: String? { UserDefaults.standard.string(forKey: problemKey) }

    /// The page's message: the export's text, or { text, reason: "start_over" }. Answers { ok: true } once the file is written, or
    /// { ok: false, error, message }.
    @MainActor static func save(_ body: Any) async -> [String: Any] {
        let object = body as? [String: Any]
        let startOver = object?["reason"] as? String == "start_over"
        guard let text = (body as? String) ?? (object?["text"] as? String) else { return answer(.refused("not_export")) }
        let time = BackgroundTime.begin("Safety copy") // the copy made as the app leaves the screen is finished
        let outcome = await withCheckedContinuation { (next: CheckedContinuation<Outcome, Never>) in
            queue.async { next.resume(returning: store(Data(text.utf8), startOver: startOver, now: Date())) }
        }
        time.end()
        return answer(outcome)
    }

    @MainActor private static func answer(_ outcome: Outcome) -> [String: Any] {
        guard case .refused(let code) = outcome else {
            UserDefaults.standard.removeObject(forKey: problemKey)
            return ["ok": true]
        }
        let message: String
        switch code {
        case "too_large": message = "Your data is too large for the safety copy. The copy before it is kept. Export your data now and then instead."
        case "write_failed": message = "The safety copy could not be saved. This iPhone may be full. The copy before it is kept."
        default: message = "The app could not read the safety copy it was given. The copy before it is kept."
        }
        UserDefaults.standard.set(message, forKey: problemKey)
        return ["ok": false, "error": code, "message": message]
    }

    /// The page is starting over: a copy with data is set aside as "<name> before start over <date>.json", in order with the copies.
    @MainActor static func startingOver() {
        queue.async {
            guard FileManager.default.fileExists(atPath: fileURL.path), oldContent() == .hasData else { return }
            _ = setAside(startOver: true, now: Date())
        }
        WebShellConfig.startedOver()
    }

    /// Writes one copy (on `queue`; the tests call it directly).
    static func store(_ data: Data, startOver: Bool, now: Date) -> Outcome {
        let old: WebShellConfig.CopyRules.Content? = FileManager.default.fileExists(atPath: fileURL.path) ? oldContent() : nil
        switch WebShellConfig.CopyRules.plan(new: WebShellConfig.CopyRules.content(data), bytes: data.count, old: old) {
        case .refuse(let code):
            return .refused(code)
        case .setAsideThenWrite:
            guard setAside(startOver: startOver, now: now) else { return .refused("write_failed") }
        case .write:
            keepPrevious()
        }
        do {
            try data.write(to: fileURL, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
            return .written
        } catch {
            return .refused("write_failed")
        }
    }

    /// What the copy on the phone holds. A large one is not read: it has data.
    private static func oldContent() -> WebShellConfig.CopyRules.Content {
        let attributes = try? FileManager.default.attributesOfItem(atPath: fileURL.path)
        let size = (attributes?[.size] as? NSNumber)?.intValue ?? 0
        if size > WebShellConfig.CopyRules.countLimit { return .hasData }
        guard let data = try? Data(contentsOf: fileURL) else { return .unreadable }
        return WebShellConfig.CopyRules.content(data)
    }

    /// The copy on the phone becomes the previous copy before the new one is written.
    private static func keepPrevious() {
        let manager = FileManager.default
        guard manager.fileExists(atPath: fileURL.path) else { return }
        try? manager.removeItem(at: previousURL)
        do {
            try manager.linkItem(at: fileURL, to: previousURL)
        } catch {
            try? manager.copyItem(at: fileURL, to: previousURL)
        }
    }

    /// Moves the copy on the phone to a dated name. False when it could not be moved (then nothing is written over it).
    static func setAside(startOver: Bool, now: Date) -> Bool {
        let manager = FileManager.default
        guard manager.fileExists(atPath: fileURL.path) else { return true }
        let format = DateFormatter()
        format.locale = Locale(identifier: "en_US_POSIX")
        format.dateFormat = "yyyy-MM-dd HHmm"
        let stamp = format.string(from: now)
        var target = folder.appendingPathComponent(WebShellConfig.CopyRules.asideName(base: baseName, startOver: startOver, stamp: stamp))
        var n = 2
        while manager.fileExists(atPath: target.path) {
            target = folder.appendingPathComponent(WebShellConfig.CopyRules.asideName(base: baseName, startOver: startOver, stamp: "\(stamp) \(n)"))
            n += 1
        }
        do {
            try manager.moveItem(at: fileURL, to: target)
            return true
        } catch {
            return false
        }
    }
}

enum Share {
    /// Offers the file with the share sheet. The temporary file is deleted once the sheet closes (or could not show), so no copy
    /// of the person's data stays behind in the app's temporary folder.
    @MainActor static func present(file: URL) {
        let sheet = UIActivityViewController(activityItems: [file], applicationActivities: nil)
        sheet.popoverPresentationController?.sourceView = Presenter.top()?.view
        sheet.completionWithItemsHandler = { _, _, _, _ in try? FileManager.default.removeItem(at: file) }
        Task { @MainActor in
            if !(await Presenter.present(sheet)) { try? FileManager.default.removeItem(at: file) }
        }
    }
}
