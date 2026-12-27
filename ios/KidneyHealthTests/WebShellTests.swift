// The web shell (design note 38, step 1): the packed web app is served only from its folder, under the app's own scheme, and
// the safety copy lands in Documents.
@testable import KidneyHealth
import XCTest

final class WebShellTests: XCTestCase {
    private func url(_ text: String) throws -> URL { try XCTUnwrap(URL(string: text)) }

    func testItServesFilesInsideTheFolder() throws {
        XCTAssertEqual(WebAppFiles.relativePath(for: WebShellConfig.url("/index.html")), "index.html")
        XCTAssertEqual(WebAppFiles.relativePath(for: WebShellConfig.url("/js/views/settings.js")), "js/views/settings.js")
        XCTAssertEqual(WebAppFiles.relativePath(for: WebShellConfig.url("/css/base.css")), "css/base.css")
    }

    func testItRefusesEverythingElse() throws {
        for text in ["kidneyhealth-app://app/../Info.plist", "kidneyhealth-app://app/js/../../KidneyHealth", "kidneyhealth-app://app/.hidden.js",
                     "kidneyhealth-app://app/", "kidneyhealth-app://app/index.html?x=1", "kidneyhealth-app://app/index.html#top",
                     "kidneyhealth-app://local/index.html", "https://app/index.html", "kidneyhealth-app://app/KidneyHealth",
                     "kidneyhealth-app://app/js//core.js", "kidneyhealth-app://app/Info.plist"] {
            XCTAssertNil(WebAppFiles.relativePath(for: try url(text)), text)
        }
    }

    func testAResolvedPathStaysInsideTheRoot() throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("webshell-root", isDirectory: true)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        let inside = try XCTUnwrap(WebAppFiles.fileURL(for: WebShellConfig.url("/js/core.js"), root: root))
        XCTAssertTrue(inside.path.hasSuffix("/webshell-root/js/core.js"))
        XCTAssertNil(WebAppFiles.fileURL(for: try url("kidneyhealth-app://app/%2E%2E/secret.js"), root: root))
    }

    func testThePackedWebAppIsInTheBundle() throws {
        let root = try XCTUnwrap(WebAppFiles.bundleRoot, "ios/WebApp: run scripts/build_preview.py --device ios/WebApp before building")
        let index = try String(contentsOf: root.appendingPathComponent("index.html"), encoding: .utf8)
        XCTAssertTrue(index.contains("device-flag.js"))
        let flag = try String(contentsOf: root.appendingPathComponent("device-flag.js"), encoding: .utf8)
        XCTAssertTrue(flag.contains("window.KDL_DEVICE = true;"))
    }

    func testTheSafetyCopyIsWrittenToDocuments() throws {
        // On the queue the app writes its copies on: the page of the app under test can save its own copy to the same file.
        try SafetyCopy.queue.sync { try checkTheSafetyCopy() }
    }

    private func checkTheSafetyCopy() throws {
        let manager = FileManager.default
        let aside = { try manager.contentsOfDirectory(atPath: SafetyCopy.folder.path).filter { $0.contains(" before ") } }
        let clean = {
            for name in (try? aside()) ?? [] { try? manager.removeItem(at: SafetyCopy.folder.appendingPathComponent(name)) }
            try? manager.removeItem(at: SafetyCopy.fileURL)
            try? manager.removeItem(at: SafetyCopy.previousURL)
        }
        clean()
        let full = Data(#"{"format":"kidney-health-export","weights":[{"kg":70}]}"#.utf8)
        let more = Data(#"{"format":"kidney-health-export","weights":[{"kg":70},{"kg":71}]}"#.utf8)
        let empty = Data(#"{"format":"kidney-health-export","weights":[]}"#.utf8)
        XCTAssertEqual(SafetyCopy.store(full, startOver: false, now: Date()), .written)
        XCTAssertEqual(try Data(contentsOf: SafetyCopy.fileURL), full)
        XCTAssertEqual(SafetyCopy.store(Data(), startOver: false, now: Date()), .refused("not_export")) // never replaces a good copy
        XCTAssertEqual(SafetyCopy.store(Data("not json".utf8), startOver: false, now: Date()), .refused("not_export"))
        XCTAssertEqual(try Data(contentsOf: SafetyCopy.fileURL), full)
        // the copy before stays as the previous copy
        XCTAssertEqual(SafetyCopy.store(more, startOver: false, now: Date()), .written)
        XCTAssertEqual(try Data(contentsOf: SafetyCopy.fileURL), more)
        XCTAssertEqual(try Data(contentsOf: SafetyCopy.previousURL), full)
        // an empty log never takes the place of a copy with data: that copy is set aside under a dated name first
        XCTAssertEqual(SafetyCopy.store(empty, startOver: true, now: Date()), .written)
        XCTAssertEqual(try Data(contentsOf: SafetyCopy.fileURL), empty)
        let kept = try aside()
        XCTAssertEqual(kept.count, 1)
        XCTAssertTrue(kept[0].contains("before start over"))
        XCTAssertEqual(try Data(contentsOf: SafetyCopy.folder.appendingPathComponent(kept[0])), more)
        clean()
    }
}
