// The token and the Health anchors, in the Keychain for this device only (design note 15 §4.2, fact I4). They are readable after
// the first unlock, because Health wakes the app while the phone is locked. Nothing else the app keeps is a secret.
import Foundation
import Security

enum Keychain {
    static let service = "io.github.ksullivan86.kidneyhealth"

    enum Item: String {
        case token
        case anchors
        /// Where the sync into the log on this phone has got to in Health (design note 38, step 3); separate from the server's.
        case phoneAnchors
        /// The person's USDA FoodData Central key (step 2). Written once, never shown again.
        case usdaKey
        /// The person's own AI key (design note 39 §6.5). Written once, never shown again, never sent to the page.
        case ownAIKey
        /// The person's own Withings and Whoop developer apps (client ID and secret), and the tokens their sign-in gave (Services/
        /// Devices.swift). Never shown again, never sent to the page.
        case withingsApp
        case whoopApp
        case withingsTokens
        case whoopTokens
    }

    /// The secrets the person saved: the server's token and every key. Not the anchors, which only say where a sync got to.
    static let keys: [Item] = [.token, .usdaKey, .ownAIKey, .withingsApp, .whoopApp, .withingsTokens, .whoopTokens]

    struct Failure: Error, Equatable {
        let status: OSStatus
    }

    /// Replaces the item in place, or adds it when there is none. The old value is never deleted first, so a failed save keeps it
    /// (a rotated token is not lost).
    static func save(_ data: Data, as item: Item) throws {
        let change: [String: Any] = [kSecValueData as String: data,
                                     kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly]
        let updated = SecItemUpdate(base(item) as CFDictionary, change as CFDictionary)
        if updated == errSecSuccess { return }
        guard updated == errSecItemNotFound else { throw Failure(status: updated) }
        var query = base(item)
        query[kSecValueData as String] = data
        query[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        let status = SecItemAdd(query as CFDictionary, nil)
        guard status == errSecSuccess else { throw Failure(status: status) }
    }

    static func read(_ item: Item) -> Data? {
        var query = base(item)
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess else { return nil }
        return result as? Data
    }

    /// The accessibility class the item was stored with (for the tests).
    static func accessibility(_ item: Item) -> String? {
        var query = base(item)
        query[kSecReturnAttributes as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess,
              let attributes = result as? [String: Any] else { return nil }
        return attributes[kSecAttrAccessible as String] as? String
    }

    static func delete(_ item: Item) {
        SecItemDelete(base(item) as CFDictionary)
    }

    /// Deletes every item this app keeps: the token, the anchors and every key. Used after a reinstall (Keychain items outlive
    /// the app) and when the person asks to remove everything.
    static func deleteAll() {
        let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service]
        SecItemDelete(query as CFDictionary)
    }

    private static func base(_ item: Item) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: service,
         kSecAttrAccount as String: item.rawValue]
    }
}

/// Keychain items outlive the app: after it is deleted and installed again, the old token and keys would come back. A fresh
/// install has nothing in the app's own UserDefaults, while an update keeps them, so the first launch without the marker tells
/// the two apart. Runs at launch before anything reads the Keychain, and only once the phone was unlocked (before that neither
/// UserDefaults nor the Keychain can be read).
enum FreshInstall {
    static let marker = "install.seen"

    /// Deletes the Keychain items an earlier install left, once. True when it did.
    @discardableResult
    static func check(_ defaults: UserDefaults = .standard, domain: String? = Bundle.main.bundleIdentifier) -> Bool {
        guard !defaults.bool(forKey: marker) else { return false }
        let earlier = domain.flatMap { defaults.persistentDomain(forName: $0) } ?? [:]
        defaults.set(true, forKey: marker)
        guard earlier.isEmpty else { return false } // an update: the app's settings are here, so its keys are the person's
        Keychain.deleteAll()
        return true
    }
}
