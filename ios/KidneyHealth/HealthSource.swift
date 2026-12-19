// Reads new weights and blood pressure readings from Health (design note 15 §4.2, facts I1 to I3). It asks for exactly the
// three read types of Body.readTypes, never asks to write, and keeps no values: they go straight into the request.
import Foundation
import HealthKit
import KidneyHealthCore

protocol HealthReading {
    func requestAccess() async throws
    func observe(_ onChange: @escaping () async -> Void)
    func newSamples(since stored: Data?) async throws -> (batch: SampleBatch, more: Bool)
}

final class HealthSource: HealthReading {
    /// At most this many new samples of each kind per round, so a round fits in a few requests and its anchor can be kept.
    static let roundSize = 500

    let store = HKHealthStore()

    static var available: Bool { HKHealthStore.isHealthDataAvailable() }

    /// Weight and the two blood pressure numbers, from the package's list. A reading's correlation needs no type of its own.
    static var readTypes: Set<HKObjectType> {
        Set(Body.readTypes.map { HKQuantityType(HKQuantityTypeIdentifier(rawValue: $0)) })
    }

    func requestAccess() async throws {
        try await store.requestAuthorization(toShare: [], read: Self.readTypes)
    }

    /// The samples saved since the anchors in `stored`, at most `roundSize` of each kind, the anchors to keep once they reached the
    /// server, and whether there may be more.
    func newSamples(since stored: Data?) async throws -> (batch: SampleBatch, more: Bool) {
        let anchors = Anchors(stored)
        let weightQuery = HKAnchoredObjectQueryDescriptor(
            predicates: [.quantitySample(type: HKQuantityType(.bodyMass))], anchor: anchors.weights, limit: Self.roundSize)
        let weights = try await weightQuery.result(for: store)
        let readingQuery = HKAnchoredObjectQueryDescriptor(
            predicates: [.correlation(type: HKCorrelationType(.bloodPressure))], anchor: anchors.readings, limit: Self.roundSize)
        let readings = try await readingQuery.result(for: store)
        let unit = await preferredWeightUnit()
        let batch = SampleBatch(
            weights: weights.addedSamples.map { HealthMapping.weight($0, unit: unit) },
            readings: readings.addedSamples.compactMap(HealthMapping.reading),
            anchor: Anchors(weights: weights.newAnchor, readings: readings.newAnchor).encoded)
        let more = weights.addedSamples.count >= Self.roundSize || readings.addedSamples.count >= Self.roundSize
        return (batch, more)
    }

    /// Calls `onChange` when Health saves a new weight or reading, also with the app in the background. A reading is saved as two
    /// samples, so watching the top number is enough.
    func observe(_ onChange: @escaping () async -> Void) {
        for type in [HKQuantityType(.bodyMass), HKQuantityType(.bloodPressureSystolic)] {
            let query = HKObserverQuery(sampleType: type, predicate: nil) { _, completion, error in
                guard error == nil else { completion(); return }
                Task {
                    await onChange()
                    completion()
                }
            }
            store.execute(query)
            store.enableBackgroundDelivery(for: type, frequency: .immediate) { _, _ in }
        }
    }

    /// Pounds when the person's Health shows weights in pounds, else kilograms. The Health export writes the value in the unit
    /// it was entered in; matching it on a real phone is a check for the owner (design note 15 §6).
    private func preferredWeightUnit() async -> WeightSample.Unit {
        let type = HKQuantityType(.bodyMass)
        guard let units = try? await store.preferredUnits(for: [type]), let unit = units[type] else { return .kg }
        return unit == HKUnit.pound() ? .lb : .kg
    }
}

/// HealthKit samples to the package's plain values.
enum HealthMapping {
    static func weight(_ sample: HKQuantitySample, unit: WeightSample.Unit) -> WeightSample {
        let hkUnit = unit == .lb ? HKUnit.pound() : HKUnit.gramUnit(with: .kilo)
        return WeightSample(start: sample.startDate, zone: zone(of: sample), value: sample.quantity.doubleValue(for: hkUnit),
                            unit: unit, source: sample.sourceRevision.source.name)
    }

    /// The two numbers of a blood pressure correlation, or nil when one is missing.
    static func reading(_ correlation: HKCorrelation) -> ReadingSample? {
        let mmHg = HKUnit.millimeterOfMercury()
        guard let top = correlation.objects(for: HKQuantityType(.bloodPressureSystolic)).first as? HKQuantitySample,
              let bottom = correlation.objects(for: HKQuantityType(.bloodPressureDiastolic)).first as? HKQuantitySample else {
            return nil
        }
        return ReadingSample(start: correlation.startDate, zone: zone(of: correlation), systolic: top.quantity.doubleValue(for: mmHg),
                             diastolic: bottom.quantity.doubleValue(for: mmHg), source: correlation.sourceRevision.source.name)
    }

    /// The time zone the sample was taken in when its source saved it, else the phone's.
    static func zone(of sample: HKSample) -> TimeZone {
        (sample.metadata?[HKMetadataKeyTimeZone] as? String).flatMap(TimeZone.init(identifier:)) ?? .current
    }
}

/// The two HealthKit anchors, kept together as one Keychain item.
struct Anchors {
    var weights: HKQueryAnchor?
    var readings: HKQueryAnchor?

    init(weights: HKQueryAnchor?, readings: HKQueryAnchor?) {
        self.weights = weights
        self.readings = readings
    }

    init(_ data: Data?) {
        guard let data, let parts = try? JSONDecoder().decode([String: Data].self, from: data) else { return }
        weights = parts["weights"].flatMap(Self.anchor)
        readings = parts["readings"].flatMap(Self.anchor)
    }

    var encoded: Data? {
        var parts: [String: Data] = [:]
        if let weights, let data = try? NSKeyedArchiver.archivedData(withRootObject: weights, requiringSecureCoding: true) {
            parts["weights"] = data
        }
        if let readings, let data = try? NSKeyedArchiver.archivedData(withRootObject: readings, requiringSecureCoding: true) {
            parts["readings"] = data
        }
        return try? JSONEncoder().encode(parts)
    }

    private static func anchor(_ data: Data) -> HKQueryAnchor? {
        try? NSKeyedUnarchiver.unarchivedObject(ofClass: HKQueryAnchor.self, from: data)
    }
}

/// "Fill in from Apple Health" in Profile and the iPhone setup (owner, 2026-12-19: "for a lot of the profile data can't that be
/// gotten from Apple Health? DOB, height, weight"). Asked only when the person taps the button. It reads the birth month (never the
/// day), the sex, the latest height and the latest weight once, hands them to the page, and keeps nothing. The page shows them and
/// fills the boxes only when the person says so; Save profile saves them.
@MainActor
enum HealthProfile {
    static var available: Bool { HKHealthStore.isHealthDataAvailable() }

    /// The four things read: date of birth, sex, height and weight. Nothing is written.
    static var readTypes: Set<HKObjectType> {
        [HKCharacteristicType(.dateOfBirth), HKCharacteristicType(.biologicalSex), HKQuantityType(.height), HKQuantityType(.bodyMass)]
    }

    static func read() async -> [String: Any] {
        guard available else { return ["error": "unavailable", "message": "Apple Health is not on this device."] }
        let store = HKHealthStore()
        do {
            try await store.requestAuthorization(toShare: [], read: Self.readTypes)
        } catch {
            return ["error": "unavailable", "message": "Apple Health could not be asked. Try again."]
        }
        // iOS never says what the person allowed: a value that is not allowed reads as missing, like one never entered.
        var out: [String: Any] = ["ok": true]
        if let born = try? store.dateOfBirthComponents(), let year = born.year, let month = born.month {
            out["birth_month"] = String(format: "%04d-%02d", year, month)
        }
        if let sex = try? store.biologicalSex().biologicalSex {
            switch sex {
            case .female: out["sex"] = "female"
            case .male: out["sex"] = "male"
            default: break
            }
        }
        if let height = await latest(store, .height) {
            out["height_cm"] = (height.quantity.doubleValue(for: .meterUnit(with: .centi)) * 10).rounded() / 10
        }
        if let weight = await latest(store, .bodyMass) {
            out["weight_kg"] = (weight.quantity.doubleValue(for: .gramUnit(with: .kilo)) * 100).rounded() / 100
            var calendar = Calendar(identifier: .gregorian)
            calendar.timeZone = HealthMapping.zone(of: weight)
            let day = calendar.dateComponents([.year, .month, .day], from: weight.endDate)
            if let y = day.year, let m = day.month, let d = day.day { out["weight_date"] = String(format: "%04d-%02d-%02d", y, m, d) }
        }
        return out
    }

    private static func latest(_ store: HKHealthStore, _ id: HKQuantityTypeIdentifier) async -> HKQuantitySample? {
        let query = HKSampleQueryDescriptor(predicates: [.quantitySample(type: HKQuantityType(id))],
                                            sortDescriptors: [SortDescriptor(\.endDate, order: .reverse)], limit: 1)
        return try? await query.result(for: store).first
    }
}

