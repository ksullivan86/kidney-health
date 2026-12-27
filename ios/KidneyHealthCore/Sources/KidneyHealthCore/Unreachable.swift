// Why a request to the person's server got no answer, for the words the app shows (js/mock/server_api.js offlineText).
// iOS lets an app reach an address on the same Wi-Fi only with the Local Network switch, and Safari does not need it. An address behind
// a router does not need it (Apple's TN3179), so the switch is one cause and not the only one.
import Foundation

public enum Unreachable: String, Sendable {
    case localNetwork = "local_network"
    case noInternet = "no_internet"
    case notFound = "not_found"
    case certificate
    case timeout
    case other

    /// iOS reports a switched off Local Network as "not connected to the internet", and names the cause only in the network path that
    /// comes with the error ("unsatisfied (Local network prohibited)").
    public static func why(_ error: Error) -> Unreachable {
        let error = error as NSError
        guard error.domain == NSURLErrorDomain else { return .other }
        if path(error).lowercased().contains("local network prohibited") { return .localNetwork }
        switch error.code {
        case NSURLErrorNotConnectedToInternet, NSURLErrorDataNotAllowed, NSURLErrorInternationalRoamingOff: return .noInternet
        case NSURLErrorCannotFindHost, NSURLErrorDNSLookupFailed: return .notFound
        case NSURLErrorTimedOut: return .timeout
        case NSURLErrorSecureConnectionFailed, NSURLErrorServerCertificateHasBadDate, NSURLErrorServerCertificateUntrusted,
             NSURLErrorServerCertificateHasUnknownRoot, NSURLErrorServerCertificateNotYetValid: return .certificate
        default: return .other
        }
    }

    private static func path(_ error: NSError) -> String {
        let own = error.userInfo["_NSURLErrorNWPathKey"].map { String(describing: $0) } ?? ""
        let under = (error.userInfo[NSUnderlyingErrorKey] as? NSError)
            .flatMap { $0.userInfo["_NSURLErrorNWPathKey"] }.map { String(describing: $0) } ?? ""
        return own + under
    }
}
