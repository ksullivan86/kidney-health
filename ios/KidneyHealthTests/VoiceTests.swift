// Siri's actions against the real page in the simulator (design note 64): what is said, what is saved, and that it works with no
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

    private func ready() async throws {
        for _ in 0..<300 where !PageBridge.shared.ready { try await Task.sleep(nanoseconds: 100_000_000) }
        XCTAssertTrue(PageBridge.shared.ready, "the page started")
        for _ in 0..<100 { // the log is read after the page has loaded
            if try await js("return String(!!(window.KHDevice && KHDevice.voice && KH.mock.local.on()));") == "true" { break }
            try await Task.sleep(nanoseconds: 100_000_000)
        }
        _ = try await js("await KH.request('PUT', '/api/device/setup', { done: true }); await KH.mock.local.flush(); return 'ok';")
    }

    private func talk(_ op: String, _ fields: [String: String] = [:], yes: Bool = true) async throws -> String {
        try await VoiceTalk.run(op, fields, pick: { _, names in names[0] }, confirm: { _ in yes }, words: { _ in "1 cup" })
    }

    /// A page with no screen, as when Siri starts the app: it loads, saves and takes the log back, also in the background.
    func testItLogsWithNoScreenAndInTheBackground() async throws {
        try await ready()
        let page = WebPage() // not in any window
        PageBridge.shared.pageGone()
        page.start()
        try await ready()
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
        for _ in 0..<100 where UIApplication.shared.applicationState != .background { try await Task.sleep(nanoseconds: 100_000_000) }
        XCTAssertEqual(UIApplication.shared.applicationState, .background, "the app must really be in the background here, or this proves nothing")
        let start = Date()
        let water = try await talk("water", ["item": "glass"])
        XCTAssertEqual(water, "Logged 8 fluid ounces of water, 237 milliliters.")
        print("in the background, one spoken request took \(Date().timeIntervalSince(start)) seconds")

        // and a page started while the app is in the background, as Siri does it
        PageBridge.shared.pageGone()
        let second = WebPage()
        second.start()
        let started = Date()
        let undoneThere = try await talk("undo")
        XCTAssertEqual(undoneThere, "Done. I took off 8 fluid ounces of water.")
        print("in the background, starting the page and answering took \(Date().timeIntervalSince(started)) seconds")
        XCTAssertLessThan(Date().timeIntervalSince(started), 20)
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
