import Foundation
import XCTest
@testable import KidneyHealthCore

final class UnreachableTests: XCTestCase {
    private func error(_ code: Int, _ info: [String: Any] = [:]) -> NSError { NSError(domain: NSURLErrorDomain, code: code, userInfo: info) }

    func testLocalNetworkSwitchedOffIsNamed() {
        let path = "unsatisfied (Local network prohibited), interface: en0[802.11], ipv4, dns"
        XCTAssertEqual(Unreachable.why(error(NSURLErrorNotConnectedToInternet, ["_NSURLErrorNWPathKey": path])), .localNetwork)
        XCTAssertEqual(Unreachable.why(error(NSURLErrorNotConnectedToInternet,
                                             [NSUnderlyingErrorKey: error(-1009, ["_NSURLErrorNWPathKey": path])])), .localNetwork)
    }

    func testOtherCauses() {
        XCTAssertEqual(Unreachable.why(error(NSURLErrorNotConnectedToInternet)), .noInternet)
        XCTAssertEqual(Unreachable.why(error(NSURLErrorCannotFindHost)), .notFound)
        XCTAssertEqual(Unreachable.why(error(NSURLErrorTimedOut)), .timeout)
        XCTAssertEqual(Unreachable.why(error(NSURLErrorServerCertificateUntrusted)), .certificate)
        XCTAssertEqual(Unreachable.why(error(NSURLErrorCannotConnectToHost)), .other)
        XCTAssertEqual(Unreachable.why(CancellationError()), .other)
    }
}
