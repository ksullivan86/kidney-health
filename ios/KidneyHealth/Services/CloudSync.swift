// The food log on the person's own devices through their iCloud, with no server (design note 58). The page owns the rules
// (js/mock/icloud_sync.js, which describes the four messages); this file only carries records to and from CloudKit.
//
// * Only the person's private database is used, in one zone. Nobody else can read it, the developer included.
// * What a record holds goes into CloudKit's encrypted fields. Only its kind and random ID, and when it was saved, are not.
// * CloudRules refuses anything but foods, saved meals, the food log, the Journal's notes and the settings it lists. Health information never goes to iCloud.
// * A save is made on the version the page saw. When another device was first, the page hears "conflict" and nothing is written.
// * A deleted row stays as an empty record, so every device learns of it. "Erase" removes the whole zone.
//
// The app offers this only when its Info.plist names the container (KHICloudContainer), which is added together with the iCloud
// entitlement. CloudKit stops an app that opens a container it has no entitlement for.
import CloudKit
import Foundation
import KidneyHealthCore

@MainActor
final class CloudSync {
    static let shared = CloudSync()

    private static let zoneID = CKRecordZone.ID(zoneName: "FoodLog", ownerName: CKCurrentUserDefaultName)
    private static let recordType = "FoodLogRow"
    private static let pageSize = 200

    private let container: CKContainer?
    private var zoneReady = false

    init() {
        #if targetEnvironment(simulator)
        container = nil // the simulator's builds are not signed, so they have no entitlement
        #else
        let name = Bundle.main.object(forInfoDictionaryKey: "KHICloudContainer") as? String
        container = name.flatMap { $0.hasPrefix("iCloud.") ? CKContainer(identifier: $0) : nil }
        #endif
    }

    func answer(_ kind: String, _ request: [String: Any]) async -> [String: Any] {
        guard let container else { return kind == "icloudStatus" ? ["ok": true, "available": false, "account": "off"] : ["error": "account"] }
        let database = container.privateCloudDatabase
        do {
            switch kind {
            case "icloudStatus": return await status(container)
            case "icloudFetch":
                guard let cursor = request["cursor"] as? String else { return ["error": "bad_request"] }
                return try await fetch(database, cursor: cursor)
            case "icloudSave":
                guard let changes = CloudRules.changes(request["changes"]) else { return ["error": "refused"] }
                return try await save(database, changes)
            case "icloudErase":
                zoneReady = false
                do { _ = try await database.deleteRecordZone(withID: Self.zoneID) } catch let error as CKError where error.code == .zoneNotFound || error.code == .userDeletedZone {}
                return ["ok": true]
            default: return ["error": "bad_request"]
            }
        } catch {
            let answer = Self.problem(error)
            if let code = answer["error"] as? String, ["no_zone", "purged", "keys_reset"].contains(code) { zoneReady = false }
            return answer
        }
    }

    // MARK: - Status

    private func status(_ container: CKContainer) async -> [String: Any] {
        var out: [String: Any] = ["ok": true, "available": true]
        guard let account = try? await container.accountStatus() else { return out.merging(["account": "later"]) { $1 } }
        switch account {
        case .available: out["account"] = "ok"
        case .noAccount: out["account"] = "none"
        case .restricted: out["account"] = "off"
        default: out["account"] = "later"
        }
        // Which Apple Account this is, as a hash, so the page notices another one. The page never gets the ID itself.
        if account == .available, let user = try? await container.userRecordID() {
            out["user"] = SHA256.hex(user.recordName)
        }
        return out
    }

    // MARK: - Reading

    private func fetch(_ database: CKDatabase, cursor: String) async throws -> [String: Any] {
        var since: CKServerChangeToken?
        if !cursor.isEmpty {
            guard let data = Data(base64Encoded: cursor),
                  let token = try? NSKeyedUnarchiver.unarchivedObject(ofClass: CKServerChangeToken.self, from: data) else { return ["error": "reset"] }
            since = token
        }
        let page = try await database.recordZoneChanges(inZoneWith: Self.zoneID, since: since, desiredKeys: nil, resultsLimit: Self.pageSize)
        var changes: [[String: Any]] = []
        for (_, result) in page.modificationResultsByID {
            let record = try result.get().record // one that could not be read fails the page, so the cursor does not pass it
            guard CloudRules.isName(record.recordID.recordName) else { continue }
            changes.append(Self.row(record))
        }
        for deletion in page.deletions where CloudRules.isName(deletion.recordID.recordName) {
            changes.append(["name": deletion.recordID.recordName, "deleted": true])
        }
        let next = try NSKeyedArchiver.archivedData(withRootObject: page.changeToken, requiringSecureCoding: true)
        return ["ok": true, "changes": changes, "next": next.base64EncodedString(), "more": page.moreComing]
    }

    private static func stored(_ record: CKRecord) -> (version: String?, deleted: Bool) {
        let version = record.encryptedValues["rowVersion"] as? String
        return (version, record.encryptedValues["rowData"] as? String == nil)
    }

    private static func row(_ record: CKRecord) -> [String: Any] {
        guard let version = record.encryptedValues["rowVersion"] as? String, let data = record.encryptedValues["rowData"] as? String else {
            return ["name": record.recordID.recordName, "deleted": true]
        }
        return ["name": record.recordID.recordName, "version": version, "data": data]
    }

    // MARK: - Saving

    private func save(_ database: CKDatabase, _ changes: [CloudRules.Change]) async throws -> [String: Any] {
        if !zoneReady {
            _ = try await database.save(CKRecordZone(zoneID: Self.zoneID))
            zoneReady = true
        }
        let ids = changes.map { CKRecord.ID(recordName: $0.name, zoneID: Self.zoneID) }
        let found = try await database.records(for: ids)
        var results: [[String: Any]] = []
        var saving: [CKRecord] = []
        var asked: [String: CloudRules.Change] = [:]
        for (change, id) in zip(changes, ids) {
            var record: CKRecord?
            switch found[id] {
            case .success(let there): record = there
            case .failure(let error as CKError) where error.code == .unknownItem: record = nil
            case .failure(let error): throw error
            case nil: record = nil
            }
            switch CloudRules.step(change, stored: record.map(Self.stored)) {
            case .save:
                let target = record ?? CKRecord(recordType: Self.recordType, recordID: id)
                target.encryptedValues["rowVersion"] = change.version
                target.encryptedValues["rowData"] = change.data
                saving.append(target)
                asked[change.name] = change
            case .done: results.append(Self.done(change))
            case .gone: results.append(["name": change.name, "status": "gone"])
            case .missing: results.append(["name": change.name, "status": "missing"])
            case .conflict:
                if let record { results.append(Self.row(record).merging(["status": "conflict"]) { $1 }) }
            }
        }
        guard !saving.isEmpty else { return ["ok": true, "results": results] }
        // ifServerRecordUnchanged: a record another device saved since it was read above is not overwritten.
        let saved = try await database.modifyRecords(saving: saving, deleting: [], savePolicy: .ifServerRecordUnchanged, atomically: false)
        var failure: Error?
        for (id, result) in saved.saveResults {
            guard let change = asked[id.recordName] else { continue }
            switch result {
            case .success: results.append(Self.done(change))
            case .failure(let error as CKError) where error.code == .serverRecordChanged:
                guard let there = error.serverRecord else { failure = error; continue }
                let row = Self.row(there)
                results.append(row.merging(["status": row["deleted"] == nil ? "conflict" : "gone"]) { $1 })
            case .failure(let error as CKError) where error.code == .invalidArguments || error.code == .limitExceeded:
                results.append(["name": change.name, "status": "refused"])
            case .failure(let error): failure = error
            }
        }
        if let failure, results.isEmpty { throw failure }
        return ["ok": true, "results": results] // a row with no result is sent again on the next run
    }

    private static func done(_ change: CloudRules.Change) -> [String: Any] { ["name": change.name, "status": "done"] }

    // MARK: - Errors, as the page knows them

    static func problem(_ error: Error) -> [String: Any] {
        guard let error = error as? CKError else { return ["error": "error"] }
        if let inner = error.partialErrorsByItemID?.values.first as? CKError, inner.code != .partialFailure { return problem(inner) }
        switch error.code {
        case .networkFailure, .networkUnavailable: return ["error": "offline"]
        case .notAuthenticated, .accountTemporarilyUnavailable: return ["error": "account"]
        case .quotaExceeded: return ["error": "full"]
        case .changeTokenExpired: return ["error": "reset"]
        case .userDeletedZone: return ["error": "purged"]
        case .zoneNotFound:
            return ["error": error.userInfo[CKErrorUserDidResetEncryptedDataKey] == nil ? "no_zone" : "keys_reset"]
        case .requestRateLimited, .serviceUnavailable, .zoneBusy:
            return ["error": "wait", "retryAfter": Int((error.retryAfterSeconds ?? 60).rounded(.up))]
        default: return ["error": "error"]
        }
    }
}
