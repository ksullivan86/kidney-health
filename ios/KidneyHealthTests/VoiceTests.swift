// Siri's actions against the real page in the simulator (design note 67): what is said, what is saved, and that it works with no
// screen and in the background. Siri hearing a voice cannot be tested here.
import AppIntents
@testable import KidneyHealth
import WebKit
import XCTest

@MainActor
final class VoiceTests: XCTestCase {
    private var lastStart = 0.0

    private func js(_ script: String) async throws -> String? {
        try await XCTUnwrap(PageBridge.shared.webView).callAsyncJavaScript(script, arguments: [:], in: nil, contentWorld: .page) as? String
    }

    /// Waits until a page answers, and returns the seconds it took. The first page on a new
    /// simulator can take minutes on GitHub's Macs, so the wait is long. A page that never comes says what it was doing.
    @discardableResult
    private func ready(_ which: String, _ view: WKWebView? = nil) async throws -> Double {
        let start = Date()
        while !PageBridge.shared.ready, Date().timeIntervalSince(start) < 480 { try await Task.sleep(nanoseconds: 100_000_000) }
        let took = Date().timeIntervalSince(start)
        guard PageBridge.shared.ready else {
            let pages = ([view].compactMap { $0 } + onScreen()).map { "loading \($0.isLoading), progress \($0.estimatedProgress), \($0.url?.absoluteString ?? "no address")" }
            let app = ["active", "inactive", "background"][UIApplication.shared.applicationState.rawValue]
            XCTFail("\(which) did not start in \(Int(took)) s. The app is \(app), the page before took \(Int(lastStart)) s. Pages: \(pages)")
            throw CancellationError()
        }
        lastStart = took
        for _ in 0..<100 { // the log is read after the page has loaded
            if try await js("return String(!!(window.KHDevice && KHDevice.voice && KH.mock.local.on()));") == "true" { break }
            try await Task.sleep(nanoseconds: 100_000_000)
        }
        _ = try await js("await KH.request('PUT', '/api/device/setup', { done: true }); await KH.mock.local.flush(); return 'ok';")
        return took
    }

    /// Takes a page out of use. In the app only one page has the log, but here the old one stays open and saves for some seconds after its
    /// start. The new page would then find the log changed by another page and refuse to save. So the old page saves what it has, and
    /// nothing after that.
    private func retire(_ page: WKWebView) async throws {
        _ = try await page.callAsyncJavaScript("""
            await KH.mock.local.flush();
            IDBObjectStore.prototype.put = () => { throw new Error('This page is not in use any more.'); };
            return 'ok';
            """, arguments: [:], in: nil, contentWorld: .page)
        PageBridge.shared.pageGone(page)
    }

    private func onScreen() -> [WKWebView] {
        func pages(_ view: UIView) -> [WKWebView] { (view as? WKWebView).map { [$0] } ?? view.subviews.flatMap(pages) }
        return UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.flatMap(\.windows).flatMap(pages)
    }

    private func talk(_ op: String, _ fields: [String: String] = [:], yes: Bool = true) async throws -> String {
        try await VoiceTalk.run(op, fields, pick: { _, names in names[0] }, confirm: { _ in yes }, words: { _ in "1 cup" })
    }

    /// A page with no screen, as when Siri starts the app: it loads, saves and takes the log back, also in the background.
    func testItLogsWithNoScreenAndInTheBackground() async throws {
        try await ready("the app's own page")
        let page = WebPage() // not in any window
        let own = try XCTUnwrap(PageBridge.shared.webView)
        PageBridge.shared.pageGone(WKWebView())
        XCTAssertTrue(PageBridge.shared.ready, "another page that went changes nothing")
        try await retire(own)
        page.start()
        let inFront = try await ready("a page with no screen", page.waiting?.view)
        XCTAssertTrue(PageBridge.shared.webView === page.waiting?.view)
        XCTAssertNil(page.waiting?.view.window)

        let said = try await talk("log", ["text": "two slices of white bread for lunch"])
        XCTAssertEqual(said, "Logged for lunch: Bread, white, 2 slices.")
        let left = try await talk("left", ["topic": "all"])
        XCTAssertFalse(left.isEmpty)
        let undone = try await talk("undo")
        XCTAssertEqual(undone, "Done. I took off Bread, white from lunch.")

        // another app in front: this one is in the background
        let time = BackgroundTime.begin("test")
        defer { time.end() }
        _ = await UIApplication.shared.open(URL(string: "https://localhost/")!)
        let leaving = Date() // Safari's first start takes long on a busy Mac, and this app is only "inactive" until it shows
        while UIApplication.shared.applicationState != .background, Date().timeIntervalSince(leaving) < 90 { try await Task.sleep(nanoseconds: 100_000_000) }
        XCTAssertEqual(UIApplication.shared.applicationState, .background, "the app must really be in the background here, or this proves nothing")
        let water = try await talk("water", ["item": "glass"])
        XCTAssertEqual(water, "Logged 8 fluid ounces of water, 237 milliliters.")

        // and a page started while the app is in the background, as Siri does it
        try await retire(try XCTUnwrap(PageBridge.shared.webView))
        let second = WebPage()
        second.start()
        let behind = try await ready("a page started in the background", second.waiting?.view)
        XCTAssertLessThan(behind, max(20, inFront * 4), "iOS lets a page start in the background about as fast as in front (\(inFront) s)")
        let undoneThere = try await talk("undo")
        XCTAssertEqual(undoneThere, "Done. I took off 8 fluid ounces of water.")
    }

    func testEveryWordSiriKnowsIsOneThePageKnows() throws {
        XCTAssertLessThanOrEqual(FoodShortcuts.appShortcuts.count, 10, "Apple's limit")
        XCTAssertEqual(LogFoodIntent.authenticationPolicy, .alwaysAllowed)
        XCTAssertEqual(LeftTodayIntent.authenticationPolicy, .requiresAuthentication) // reading the log needs the phone unlocked
        XCTAssertEqual(UndoVoiceIntent.authenticationPolicy, .requiresAuthentication)
        XCTAssertFalse(LogFoodIntent.openAppWhenRun)
        let name = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String
        XCTAssertEqual(name, Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String, "Siri knows the app by its name")
    }

    func testANameSiriHeardComesBackAsTheSameFood() async throws {
        let query = FoodNameQuery()
        let words = try await query.entities(for: ["say:two eggs"])
        XCTAssertEqual(words.first?.name, "two eggs")
        let found = try await query.entities(matching: "zzyzx")
        XCTAssertEqual(found.last?.id, "say:zzyzx")
    }
}
