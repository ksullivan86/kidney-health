// The token is kept in the Keychain for this device only, readable after the first unlock (design note 15, fact I4).
import XCTest
@testable import KidneyHealth

final class KeychainTests: XCTestCase {
    override func tearDown() {
        Keychain.delete(.token)
    }

    func testTheTokenIsKeptForThisDeviceOnly() throws {
        try Keychain.save(Data("khd_one".utf8), as: .token)
        try Keychain.save(Data("khd_two".utf8), as: .token)
        XCTAssertEqual(Keychain.read(.token), Data("khd_two".utf8))
        XCTAssertEqual(Keychain.accessibility(.token), kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly as String)
        Keychain.delete(.token)
        XCTAssertNil(Keychain.read(.token))
    }

    /// Keychain items outlive the app: a reinstall (nothing in the app's UserDefaults) starts without them; an update keeps them.
    func testAReinstallStartsWithoutTheOldKeys() throws {
        let fresh = "KeychainTests-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: fresh))
        try Keychain.save(Data("khd_old".utf8), as: .token)
        XCTAssertTrue(FreshInstall.check(defaults, domain: fresh))
        XCTAssertNil(Keychain.read(.token))
        try Keychain.save(Data("khd_new".utf8), as: .token)
        XCTAssertFalse(FreshInstall.check(defaults, domain: fresh)) // once only
        XCTAssertEqual(Keychain.read(.token), Data("khd_new".utf8))
        let updated = "KeychainTests-\(UUID().uuidString)"
        let older = try XCTUnwrap(UserDefaults(suiteName: updated))
        older.set("https://kidney.example.org", forKey: "address")
        XCTAssertFalse(FreshInstall.check(older, domain: updated))
        XCTAssertEqual(Keychain.read(.token), Data("khd_new".utf8))
        defaults.removePersistentDomain(forName: fresh)
        older.removePersistentDomain(forName: updated)
    }
}
