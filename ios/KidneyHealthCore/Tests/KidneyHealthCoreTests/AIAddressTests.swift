// The typed AI address (design note 59): what is accepted, where it goes, and that plain HTTP stays at home.
import Foundation
import XCTest
@testable import KidneyHealthCore

final class AIAddressTests: XCTestCase {
    private func problem(_ typed: String) -> AIAddress.Problem? {
        do { _ = try AIAddress(typed); return nil } catch { return error }
    }

    func testAnAddressAtHome() throws {
        for (typed, url, host) in [
            ("192.168.1.20:11434", "http://192.168.1.20:11434/v1/chat/completions", "192.168.1.20:11434"),
            ("http://10.0.0.5:8080/v1/", "http://10.0.0.5:8080/v1/chat/completions", "10.0.0.5:8080"),
            (" http://Mac.local:1234/v1/chat/completions ", "http://mac.local:1234/v1/chat/completions", "mac.local:1234"),
            ("http://nas/openai/v1", "http://nas/openai/v1/chat/completions", "nas"),
            ("localhost:11434", "http://localhost:11434/v1/chat/completions", "localhost:11434"),
            ("https://ai.home.arpa", "https://ai.home.arpa/v1/chat/completions", "ai.home.arpa"),
            ("ai.lan:8443", "https://ai.lan:8443/v1/chat/completions", "ai.lan:8443"),
            ("http://100.100.1.2:11434", "http://100.100.1.2:11434/v1/chat/completions", "100.100.1.2:11434"),
        ] {
            let address = try AIAddress(typed)
            XCTAssertEqual(address.url.absoluteString.lowercased(), url, typed)
            XCTAssertEqual(address.host, host, typed)
            XCTAssertTrue(address.isLocal, typed)
        }
        XCTAssertTrue(try AIAddress("http://[fd12:3456::7]:11434").isLocal)
    }

    func testAnAddressOutsideIsHTTPSOnly() throws {
        let address = try AIAddress("api.example.com/openai/v1")
        XCTAssertEqual(address.url.absoluteString, "https://api.example.com/openai/v1/chat/completions")
        XCTAssertFalse(address.isLocal)
        for typed in ["http://api.example.com/v1", "http://8.8.8.8", "http://172.32.0.1", "http://169.254.1.1", "http://100.128.0.1",
                      "http://ai.lan:8080", "http://192.168.1.20.example.com", "http://local.example.com", "http://[2001:db8::1]"] {
            XCTAssertEqual(problem(typed), .needsHTTPS, typed)
        }
        XCTAssertFalse(try AIAddress("https://notlocal").host.isEmpty)
        XCTAssertFalse(try AIAddress("https://mylan.example").isLocal)
    }

    func testWhatIsNotAnAddress() {
        for typed in ["", "   ", "ftp://nas/v1", "file:///etc/hosts", "https://", "https://me:secret@nas/v1", "https://nas/v1?key=1", "https://nas/v1#x",
                      "http://3232235777", "http://10.1", "http://0x7f000001", "http://0x7f.0x1", "https://a b.com", "https://nas/../admin", "javascript:alert(1)",
                      "https://nas:0", "https://ex%61mple.com%2f@evil", String(repeating: "a", count: 301)] {
            XCTAssertEqual(problem(typed), .unreadable, typed)
        }
    }
}
