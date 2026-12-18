// Sends eaten food to Apple Health, with only the nutrients the person turned on (owner, 2026-12-17). Each nutrient has its own
// switch, all off at first; nothing is asked of Health until one is turned on. The rules are KidneyHealthCore.HealthWrite.
//
// What it does, each time the app opens and a few seconds after the log is saved:
// * reads the eaten rows of the last HealthWrite.days days from the page (KHDevice.eatenEntries);
// * reads the app's own food in Health over those days (other apps' food is never read or touched);
// * takes out food whose row changed or was deleted, and saves what is new. Food the person deleted in Health is not sent again.
import Foundation
import HealthKit
import KidneyHealthCore

@MainActor
final class HealthWriter: ObservableObject {
    static let shared = HealthWriter()

    /// The nutrient keys the person turned on.
    @Published private(set) var on: Set<String>
    /// What the last send did, in plain words, shown under the switches.
    @Published private(set) var note: String?

    private let defaults: UserDefaults
    private let store = HKHealthStore()
    private var running = false
    private var again = false
    private var pending: Task<Void, Never>?

    enum Key {
        static let on = "healthWrite.on"
        static let sent = "healthWrite.sent"
    }

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        on = HealthWrite.allowed(Set(defaults.stringArray(forKey: Key.on) ?? []))
    }

    static func quantityType(_ kind: HealthWrite.Kind) -> HKQuantityType {
        HKQuantityType(HKQuantityTypeIdentifier(rawValue: kind.type))
    }

    static func shareTypes(_ keys: Set<String>) -> Set<HKSampleType> {
        Set(HealthWrite.kinds.filter { keys.contains($0.key) }.map { quantityType($0) as HKSampleType })
    }

    /// Turns one nutrient on or off. Turning one on asks Health once for it; then the log is sent.
    func set(_ kind: HealthWrite.Kind, _ value: Bool) async {
        var next = on
        if value { next.insert(kind.key) } else { next.remove(kind.key) }
        on = HealthWrite.allowed(next)
        defaults.set(on.sorted(), forKey: Key.on)
        guard HKHealthStore.isHealthDataAvailable() else {
            note = "Health is not available on this device."
            return
        }
        if value {
            do {
                try await store.requestAuthorization(toShare: Self.shareTypes(on), read: [])
            } catch {
                note = "Health access could not be asked for."
                return
            }
        }
        await send()
    }

    /// After the log is saved: send a few seconds later, so a run of quick changes is one send.
    func soon() {
        guard !on.isEmpty else { return }
        pending?.cancel()
        pending = Task {
            try? await Task.sleep(for: .seconds(5))
            guard !Task.isCancelled else { return }
            await send()
        }
    }

    func send() async {
        guard !on.isEmpty, HKHealthStore.isHealthDataAvailable() else { return }
        if running {
            again = true
            return
        }
        running = true
        defer { running = false }
        repeat {
            again = false
            await round()
        } while again
    }

    private func round() async {
        let allowed = Set(HealthWrite.kinds.filter {
            on.contains($0.key) && store.authorizationStatus(for: Self.quantityType($0)) == .sharingAuthorized
        }.map(\.key))
        guard !allowed.isEmpty else {
            note = "Health has not allowed the app to save these. To change that, open the Health app, tap your picture, then Apps, "
                + "then Kidney Health, and turn them on."
            return
        }
        let entries: [HealthWrite.Entry]
        do {
            entries = try await PageBridge.shared.eatenEntries(days: HealthWrite.days)
        } catch {
            return // the page is not open yet: the next open sends
        }
        var calendar = Calendar.current
        calendar.timeZone = .current
        let today = calendar.startOfDay(for: Date())
        guard let from = calendar.date(byAdding: .day, value: -(HealthWrite.days - 1), to: today) else { return }
        let wanted = HealthWrite.foods(entries, on: allowed, zone: .current)
        let written: [HKCorrelation]
        do {
            written = try await ownFood(since: from)
        } catch {
            note = "The app's food in Health could not be read."
            return
        }
        let tags = written.compactMap { $0.metadata?[HealthWrite.tagKey] as? String }
        let sent = Set(defaults.stringArray(forKey: Key.sent) ?? [])
        let plan = HealthWrite.changes(wanted: wanted, written: tags, sent: sent)
        var removed = 0
        for food in written {
            guard let tag = food.metadata?[HealthWrite.tagKey] as? String, plan.remove.contains(tag) else { continue }
            do {
                try await store.delete([food] + Array(food.objects))
                removed += 1
            } catch {
                continue
            }
        }
        var saved = Set<String>()
        for food in plan.save {
            do {
                try await store.save(Self.correlation(food))
                saved.insert(food.tag)
            } catch {
                continue
            }
        }
        // Remember what is in Health now, for the days kept in step, so a food deleted in Health is not sent again.
        let wantedTags = Set(wanted.map(\.tag))
        let keep = wantedTags.intersection(sent.union(tags).union(saved))
        defaults.set(keep.sorted(), forKey: Key.sent)
        if !saved.isEmpty || removed > 0 {
            note = "Sent \(saved.count) food\(saved.count == 1 ? "" : "s") to Health"
                + (removed > 0 ? " and updated \(removed)." : ".")
        } else {
            note = "Health is up to date."
        }
    }

    /// The app's own food in Health since `from`. Other apps' food is not read.
    private func ownFood(since from: Date) async throws -> [HKCorrelation] {
        let predicate = NSCompoundPredicate(andPredicateWithSubpredicates: [
            HKQuery.predicateForSamples(withStart: from, end: nil),
            HKQuery.predicateForObjects(from: HKSource.default()),
        ])
        let query = HKSampleQueryDescriptor(predicates: [.correlation(type: HKCorrelationType(.food), predicate: predicate)],
                                            sortDescriptors: [])
        return try await query.result(for: store)
    }

    static func correlation(_ food: HealthWrite.Food) -> HKCorrelation {
        func sample(_ value: HealthWrite.Value, named name: String?) -> HKSample {
            HKQuantitySample(type: HKQuantityType(HKQuantityTypeIdentifier(rawValue: value.type)),
                             quantity: HKQuantity(unit: HKUnit(from: value.unit), doubleValue: value.amount),
                             start: food.start, end: food.start, metadata: name.map { [HKMetadataKeyFoodType: $0] })
        }
        // An item made of several foods (design note 49): each ingredient's own samples, named, so Health knows what was in it.
        let objects: Set<HKSample> = food.parts.isEmpty
            ? Set(food.values.map { sample($0, named: nil) })
            : Set(food.parts.flatMap { part in part.values.map { sample($0, named: part.name) } })
        return HKCorrelation(type: HKCorrelationType(.food), start: food.start, end: food.start, objects: objects,
                             metadata: [HKMetadataKeyFoodType: food.name, HealthWrite.tagKey: food.tag])
    }
}
