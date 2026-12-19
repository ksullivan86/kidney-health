import Foundation

/// The kind of device the app runs on, for the words on its own screens: "iPhone", "iPad", or "Mac" (the iPad app on an
/// Apple-silicon Mac). Read once from the hardware model, so it needs no main thread.
enum DeviceName {
    static let word: String = {
        if ProcessInfo.processInfo.isiOSAppOnMac { return "Mac" }
        var model = ProcessInfo.processInfo.environment["SIMULATOR_MODEL_IDENTIFIER"] ?? ""
        if model.isEmpty {
            var size = 0
            sysctlbyname("hw.machine", nil, &size, nil, 0)
            var bytes = [CChar](repeating: 0, count: max(size, 1))
            sysctlbyname("hw.machine", &bytes, &size, nil, 0)
            model = String(cString: bytes)
        }
        return model.hasPrefix("iPad") ? "iPad" : "iPhone"
    }()

    /// Where the Files app shows the app's own folder.
    static var filesPlace: String { word == "Mac" ? "the app's folder" : "On My \(word)" }
}
