// The kitchen scale over Bluetooth (ROADMAP "A kitchen scale that fills in the grams"): the Half Decent Scale, or a "QN-KS" scale
// such as the Arboleaf CK10A. Both offer service FFF0; which one it is shows in its characteristics (FFF4 and 36F5 for the Half
// Decent Scale, FFF1 for QN-KS). A QN-KS scale takes no commands: Zero is worked out here, as the Wi-Fi bridge does, and the
// scale's own tare key clears it. With a Wi-Fi bridge on (deploy/esphome/arboleaf-scale-bridge.yaml) the bridge holds the scale,
// so the phone only reaches it when the bridge is off or far away, for example when travelling.
//
// The page's scale panel (js/views/scale.js) asks through the bridge:
// * { kind: "scaleStatus" }: whether this iPhone can use a Bluetooth scale. Asks for nothing, so no question pops up.
// * { kind: "scaleRead" }: starts or keeps the connection and answers the same shape as the server's GET /api/scale:
//   { ok, available, state, grams, recent: [[age_ms, grams]], holder: null, mine: true }. The first call is when iOS asks
//   for Bluetooth, with the sentence in INFOPLIST_KEY_NSBluetoothAlwaysUsageDescription.
// * { kind: "scaleTare" }: sets the scale to zero.
// * { kind: "scaleStop" }: lets go of the scale now.
//
// The page asks scaleRead about 5 times a second while the panel is open. The app lets go of the scale 10 seconds after the
// page stops asking, and at once when the app goes to the background (KidneyHealthApp's scenePhase), so another phone in the
// family can connect. Readings are kept in memory only, for 2 seconds; nothing is
// written to disk and nothing is sent anywhere. Whether the weight is steady is the page's call (js/engine/scale.js).
import CoreBluetooth
import Foundation
import KidneyHealthCore

@MainActor
final class KitchenScale: NSObject {
    static let shared = KitchenScale()
    /// Let go of the scale this long after the page last asked.
    static let letGoAfter: TimeInterval = 10
    /// Stop looking for a scale after this long, and say it was not found.
    static let lookFor: TimeInterval = 15
    /// Give up on a scale that was found but does not connect in this time: something else took its one Bluetooth link. iOS itself never does.
    static let connectFor: TimeInterval = 8

    private var central: CBCentralManager?
    private var scale: CBPeripheral?
    private var writer: CBCharacteristic?
    private var readings = ScaleReadings()
    private enum Kind { case halfDecent, qn }
    private var kind: Kind?
    /// QN-KS only: what the app's Zero takes off, and the scale's last own reading.
    private var tareGrams = 0.0
    private var lastRaw: Double?
    /// idle, connecting, ready, unreachable (not found or lost), bluetooth_off, not_allowed
    private var state = "idle"
    private var lastAsked = Date.distantPast
    private var heartbeat: Timer?
    private var watchdog: Timer?
    private var lookingSince: Date?
    private var connectingSince: Date?

    private var now: TimeInterval { Date().timeIntervalSinceReferenceDate }

    func answer(_ kind: String) -> [String: Any] {
        switch kind {
        case "scaleStatus":
            return status()
        case "scaleRead":
            lastAsked = Date()
            start()
            return view()
        case "scaleTare":
            guard state == "ready" else {
                return ["error": "not_ready", "message": "The scale is not connected yet."]
            }
            if self.kind == .qn {  // self: "kind" here is the request
                guard let raw = lastRaw else { return ["error": "not_ready", "message": "The scale is not connected yet."] }
                tareGrams = raw
                readings.clear()
                return ["ok": true]
            }
            guard let scale, let writer else {
                return ["error": "not_ready", "message": "The scale is not connected yet."]
            }
            scale.writeValue(Data(HalfDecentScale.tare), for: writer, type: .withResponse)
            return ["ok": true]
        case "scaleStop":
            stop()
            return ["ok": true]
        default:
            return ["error": "bad_request"]
        }
    }

    /// { ok, available, reason }. available is false only when the person said no to Bluetooth for this app.
    func status() -> [String: Any] {
        switch CBManager.authorization {
        case .denied, .restricted:
            return ["ok": true, "available": false, "reason": "not_allowed"]
        default:
            return ["ok": true, "available": true, "reason": NSNull()]
        }
    }

    private func view() -> [String: Any] {
        let time = now
        readings.trim(time)
        let ready = state == "ready"
        var grams: Any = NSNull()
        if ready, let latest = readings.latest { grams = latest }
        let recent: [[Double]] = ready ? readings.recent(time) : []
        return ["ok": true, "available": true, "state": state, "grams": grams, "recent": recent,
                "holder": NSNull(), "mine": true]
    }

    private func start() {
        if watchdog == nil {
            watchdog = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in
                MainActor.assumeIsolated { KitchenScale.shared.tick() }
            }
        }
        guard let central else {
            state = "connecting"
            central = CBCentralManager(delegate: self, queue: nil)  // iOS asks for Bluetooth now, the first time
            return
        }
        if central.state == .poweredOn, scale == nil, lookingSince == nil {
            look()  // also after "not found": the page is still asking, so keep trying
        }
    }

    private func look() {
        guard let central, central.state == .poweredOn else { return }
        state = "connecting"
        lookingSince = Date()
        // No service filter: a QN-KS scale may name only itself in what it sends out. didDiscover picks the scale.
        central.scanForPeripherals(withServices: nil)
    }

    /// Once a second while the panel may be open: let go when the page stopped asking, stop looking after a while.
    private func tick() {
        if Date().timeIntervalSince(lastAsked) > Self.letGoAfter {
            stop()
            return
        }
        if let since = lookingSince, Date().timeIntervalSince(since) > Self.lookFor {
            central?.stopScan()
            lookingSince = nil
            state = "unreachable"
        }
        if let since = connectingSince, let found = scale, state != "ready", Date().timeIntervalSince(since) > Self.connectFor {
            lost()  // first, so the disconnect that follows is not taken for another one
            central?.cancelPeripheralConnection(found)
        }
    }

    func stop() {
        heartbeat?.invalidate()
        heartbeat = nil
        watchdog?.invalidate()
        watchdog = nil
        central?.stopScan()
        if let scale { central?.cancelPeripheralConnection(scale) }
        scale = nil
        writer = nil
        lookingSince = nil
        connectingSince = nil
        forget()
        if state != "bluetooth_off" && state != "not_allowed" { state = "idle" }
    }

    private func lost() {
        heartbeat?.invalidate()
        heartbeat = nil
        scale = nil
        writer = nil
        connectingSince = nil
        forget()
        state = "unreachable"
    }

    private func forget() {
        readings.clear()
        kind = nil
        tareGrams = 0  // the scale forgets its own tare when it turns off, so the app does too
        lastRaw = nil
    }

    private func beat() {
        guard let scale, let writer else { return }
        scale.writeValue(Data(HalfDecentScale.heartbeat), for: writer, type: .withoutResponse)
    }
}

extension KitchenScale: CBCentralManagerDelegate, CBPeripheralDelegate {
    nonisolated func centralManagerDidUpdateState(_ central: CBCentralManager) {
        MainActor.assumeIsolated {
            switch central.state {
            case .poweredOn:
                if Date().timeIntervalSince(lastAsked) <= Self.letGoAfter { look() }
            case .unauthorized:
                stop()
                state = "not_allowed"
            case .poweredOff:
                stop()
                state = "bluetooth_off"
            default:
                break
            }
        }
    }

    nonisolated func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral,
                                    advertisementData: [String: Any], rssi RSSI: NSNumber) {
        MainActor.assumeIsolated {
            guard scale == nil else { return }
            let services = advertisementData[CBAdvertisementDataServiceUUIDsKey] as? [CBUUID] ?? []
            let name = advertisementData[CBAdvertisementDataLocalNameKey] as? String ?? peripheral.name ?? ""
            guard services.contains(CBUUID(string: HalfDecentScale.service)) || name.hasPrefix(QnKitchenScale.name) else { return }
            central.stopScan()
            lookingSince = nil
            scale = peripheral
            connectingSince = Date()
            peripheral.delegate = self
            central.connect(peripheral)
        }
    }

    nonisolated func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        MainActor.assumeIsolated {
            peripheral.discoverServices([CBUUID(string: HalfDecentScale.service)])
        }
    }

    nonisolated func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        MainActor.assumeIsolated {
            guard scale === peripheral else { return }
            lost()
        }
    }

    nonisolated func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        MainActor.assumeIsolated {
            guard scale === peripheral else { return }
            lost()
        }
    }

    nonisolated func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        MainActor.assumeIsolated {
            guard let service = peripheral.services?.first(where: { $0.uuid == CBUUID(string: HalfDecentScale.service) }) else {
                lost()
                return
            }
            peripheral.discoverCharacteristics([CBUUID(string: HalfDecentScale.notify), CBUUID(string: HalfDecentScale.write),
                                                CBUUID(string: QnKitchenScale.notify)], for: service)
        }
    }

    nonisolated func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        MainActor.assumeIsolated {
            let found = service.characteristics ?? []
            if !found.contains(where: { $0.uuid == CBUUID(string: HalfDecentScale.notify) }),
               let qn = found.first(where: { $0.uuid == CBUUID(string: QnKitchenScale.notify) }) {
                kind = .qn
                peripheral.setNotifyValue(true, for: qn)
                state = "ready"
                return
            }
            guard let notify = found.first(where: { $0.uuid == CBUUID(string: HalfDecentScale.notify) }),
                  let write = found.first(where: { $0.uuid == CBUUID(string: HalfDecentScale.write) }) else {
                lost()
                return
            }
            kind = .halfDecent
            writer = write
            peripheral.setNotifyValue(true, for: notify)
            beat()
            heartbeat = Timer.scheduledTimer(withTimeInterval: HalfDecentScale.heartbeatEvery, repeats: true) { _ in
                MainActor.assumeIsolated { KitchenScale.shared.beat() }
            }
            state = "ready"
        }
    }

    nonisolated func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        MainActor.assumeIsolated {
            guard let value = characteristic.value else { return }
            let bytes = [UInt8](value)
            if kind == .qn {
                if QnKitchenScale.isTareKey(bytes) {
                    tareGrams = 0
                    readings.clear()
                    return
                }
                guard let raw = QnKitchenScale.grams(bytes) else { return }
                lastRaw = raw
                readings.add(((raw - tareGrams) * 10).rounded() / 10, at: now)
                return
            }
            guard let grams = HalfDecentScale.grams(bytes) else { return }
            readings.add(grams, at: now)
        }
    }
}
