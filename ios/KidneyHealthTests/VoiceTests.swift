// Siri's actions against the real page in the simulator (design note 67): what is said, what is saved, and that it works with no
// screen and in the background. Siri hearing a voice cannot be tested here.
import AppIntents
@testable import KidneyHealth
import WebKit
import XCTest

@MainActor
final class VoiceTests: XCTestCase {
    private func js(_ script: String) async throws -> String? {
        try await XCTUnwrap(PageBridge.shared.webView).callAsyncJavaScript(script, arguments: [:], in: nil, contentWorld: .page) as? String
    }

    /// Waits until a page answers, and returns the seconds it took. GitHub's Macs can be ten times slower than a phone, so the wait is long.
    @discardableResult
    private func ready(_ which: String, _ view: WKWebView? = nil) async throws -> Double {
        let start = Date()
        while !PageBridge.shared.ready, Date().timeIntervalSince(start) < 180 { try await Task.sleep(nanoseconds: 100_000_000) }
        let took = Date().timeIntervalSince(start)
        guard PageBridge.shared.ready else {
            XCTFail("\(which) did not start in \(Int(took)) s: loading \(String(describing: view?.isLoading)), progress \(view?.estimatedProgress ?? -1)")
            throw CancellationError()
        }
        for _ in 0..<100 { // the log is read after the page has loaded
            if try await js("return String(!!(window.KHDevice && KHDevice.voice && KH.mock.local.on()));") == "true" { break }
            try await Task.sleep(nanoseconds: 100_000_000)
        }
        _ = try await js("await KH.request('PUT', '/api/device/setup', { done: true }); await KH.mock.local.flush(); return 'ok';")
        return took
    }

    private func talk(_ op: String, _ fields: [String: String] = [:], yes: Bool = true) async throws -> String {
        try await VoiceTalk.run(op, fields, pick: { _, names in names[0] }, confirm: { _ in yes }, words: { _ in "1 cup" })
    }

    /// A page with no screen, as when Siri starts the app: it loads, saves and takes the log back, also in the background.
    func testItLogsWithNoScreenAndInTheBackground() async throws {
        try await ready("the app's own page")
        let page = WebPage() // not in any window
        PageBridge.shared.pageGone()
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
        PageBridge.shared.pageGone()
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
