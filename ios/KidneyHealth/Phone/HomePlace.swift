// Which location this phone is at (design note 68), so a household with two of them opens the right pantry.
//
// The page (js/engine/home_place.js) asks through the bridge:
// * { kind: "homePlace", action: "status" }: { ok, permission: "allowed" | "denied" | "not_asked" }. Asks for nothing.
// * { ..., action: "allow" }: iOS asks for location, only from the person's tap. Answers as "status" does.
// * { ..., action: "here" }: { ok, lat, lon, accuracy }, one position to about 100 m, or { error }.
// * { ..., action: "openSettings" }: this app's page in the Settings app.
//
// Location is used only while the app is open, one position at a time: nothing follows the phone. The position goes to the page and
// nowhere else. It is kept in memory for 5 minutes and is never written down, logged or sent. The page sends the server one place only
// when someone taps "I am here now" or "I am at Lake" to save where a location is. Refused, the main location's pantry opens.
import CoreLocation
import Foundation
import UIKit

@MainActor
final class HomePlace: NSObject, CLLocationManagerDelegate {
    static let shared = HomePlace()
    static let keepFor: TimeInterval = 300
    static let waitFor: TimeInterval = 10

    private lazy var manager: CLLocationManager = {
        let manager = CLLocationManager()
        manager.desiredAccuracy = kCLLocationAccuracyHundredMeters
        manager.delegate = self
        return manager
    }()
    private var last: CLLocation?
    private var asking: [CheckedContinuation<Void, Never>] = []
    private var looking: [CheckedContinuation<CLLocation?, Never>] = []
    private var round = 0

    func answer(_ request: [String: Any]) async -> [String: Any] {
        switch request["action"] as? String {
        case "status":
            return status()
        case "allow":
            if manager.authorizationStatus == .notDetermined {
                await withCheckedContinuation { waiting in
                    asking.append(waiting)
                    manager.requestWhenInUseAuthorization()
                }
            }
            return status()
        case "here":
            guard permission == "allowed" else {
                return ["error": "not_allowed", "message": "This app may not use your location."]
            }
            guard let place = await here() else {
                return ["error": "no_place", "message": "Your location could not be found. Try again in a moment."]
            }
            return Self.reply(place)
        case "openSettings":
            if let url = URL(string: UIApplication.openSettingsURLString) { _ = await UIApplication.shared.open(url) }
            return ["ok": true]
        default:
            return FoodServices.problem("bad_request")
        }
    }

    /// Rounded to 3 decimals, about 100 m, which is all it takes to tell two locations apart.
    static func reply(_ place: CLLocation) -> [String: Any] {
        let round3 = { (number: Double) in (number * 1000).rounded() / 1000 }
        return ["ok": true, "lat": round3(place.coordinate.latitude), "lon": round3(place.coordinate.longitude),
                "accuracy": max(0, place.horizontalAccuracy).rounded()]
    }

    private var permission: String {
        switch manager.authorizationStatus {
        case .authorizedWhenInUse, .authorizedAlways: return "allowed"
        case .notDetermined: return "not_asked"
        default: return "denied"
        }
    }

    private func status() -> [String: Any] { ["ok": true, "permission": permission] }

    private func here() async -> CLLocation? {
        if let last, abs(last.timestamp.timeIntervalSinceNow) < Self.keepFor { return last }
        return await withCheckedContinuation { waiting in
            looking.append(waiting)
            guard looking.count == 1 else { return } // already looking
            round += 1
            let mine = round
            manager.requestLocation()
            // Indoors iOS can take a long time: give up, and let the page use the main location.
            Task {
                try? await Task.sleep(for: .seconds(Self.waitFor))
                if mine == round { found(nil) }
            }
        }
    }

    private func found(_ place: CLLocation?) {
        if let place, place.horizontalAccuracy >= 0 { last = place }
        let waiting = looking
        looking = []
        for one in waiting { one.resume(returning: place) }
    }

    // Core Location calls these on the thread that made the manager: the main one.
    nonisolated func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        MainActor.assumeIsolated {
            guard self.manager.authorizationStatus != .notDetermined else { return }
            let waiting = asking
            asking = []
            for one in waiting { one.resume() }
        }
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        let place = locations.last
        MainActor.assumeIsolated { found(place) }
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        MainActor.assumeIsolated { found(nil) }
    }
}
