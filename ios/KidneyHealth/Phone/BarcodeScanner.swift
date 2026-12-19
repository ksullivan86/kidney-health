// The native barcode scanner (owner, 2026-11-21: make the most-used parts native, starting with the barcode scanner).
//
// The page's Scan sheet (js/scan.js) asks for a scan ({ kind: "scanBarcode" } through the bridge). The app shows Apple's own scanner
// (VisionKit) for food barcodes (EAN-13, EAN-8, UPC-E; a UPC-A code reads as EAN-13 with a leading 0, which the server's rules
// accept) and for the QR and Data Matrix codes that carry a product number (owner, 2026-12-19). It answers the first code it reads:
// { ok: true, code, format }, or { error: "cancelled" | "unavailable" }. A QR code's text goes to the page as it is; the page takes
// the product number out of it (KH.gtin.fromScan) and never opens a link. Everything else,
// the look-up, the server's food rules and asking before anything is saved, stays in the page, so the rules live in one place.
import AVFoundation
import UIKit
import Vision
import VisionKit

@MainActor
final class BarcodeScanner: NSObject, DataScannerViewControllerDelegate {
    static let shared = BarcodeScanner()
    private var continuation: CheckedContinuation<[String: Any], Never>?
    private weak var scanner: DataScannerViewController?
    private var asking = false

    /// The answer when the scanner could not be shown: another screen was in the way (one still closing, or a scan already open).
    static let busy: [String: Any] = ["error": "busy", "message": "Another screen is still open. Try again in a moment."]

    /// Whether this iPhone can scan: a camera that can, and camera access allowed or not asked yet (scan() asks first).
    static var available: Bool {
        DataScannerViewController.isSupported
            && (DataScannerViewController.isAvailable || AVCaptureDevice.authorizationStatus(for: .video) == .notDetermined)
    }

    /// The page's format names (js/engine/gtin.js FORMATS) for what Vision reports.
    nonisolated static func format(_ symbology: VNBarcodeSymbology) -> String? {
        switch symbology {
        case .ean13: "ean_13"
        case .ean8: "ean_8"
        case .upce: "upc_e"
        case .qr: "qr_code"
        case .dataMatrix: "data_matrix"
        default: nil
        }
    }

    func scan() async -> [String: Any] {
        guard continuation == nil, !asking else { return Self.busy }
        if AVCaptureDevice.authorizationStatus(for: .video) == .notDetermined { // iOS asks with the Info.plist sentence, once
            asking = true
            _ = await AVCaptureDevice.requestAccess(for: .video)
            asking = false
        }
        guard DataScannerViewController.isSupported, DataScannerViewController.isAvailable else {
            return ["error": "unavailable", "message": "This iPhone cannot scan barcodes, or the camera is not allowed. Type the digits instead."]
        }
        guard continuation == nil else { return Self.busy }
        let controller = DataScannerViewController(recognizedDataTypes: [.barcode(symbologies: [.ean13, .ean8, .upce, .qr, .dataMatrix])],
                                                   qualityLevel: .balanced, recognizesMultipleItems: false,
                                                   isHighFrameRateTrackingEnabled: true, isHighlightingEnabled: true)
        controller.delegate = self
        // A plain X to leave the camera, a title and a line of help, so it is clear this is a code scanner and how to close it.
        controller.title = "Scan a code"
        controller.navigationItem.leftBarButtonItem = UIBarButtonItem(systemItem: .close, primaryAction: UIAction { [weak self] _ in
            self?.finish(["error": "cancelled"])
        })
        controller.overlayContainerView.addSubview(Self.overlay(in: controller.overlayContainerView))
        let wrapper = UINavigationController(rootViewController: controller)
        wrapper.presentationController?.delegate = self
        scanner = controller
        return await withCheckedContinuation { (next: CheckedContinuation<[String: Any], Never>) in
            continuation = next
            Task { @MainActor in
                if await Presenter.present(wrapper) {
                    try? controller.startScanning()
                } else {
                    self.finish(Self.busy) // the page hears "busy" instead of waiting for a scanner that never showed
                }
            }
        }
    }

    /// The frame and the words over the camera picture. It takes no touches, so tapping a code still works.
    private static func overlay(in container: UIView) -> UIView {
        let view = UIView(frame: container.bounds)
        view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        view.isUserInteractionEnabled = false
        let frame = UIView()
        frame.layer.borderColor = UIColor.white.cgColor
        frame.layer.borderWidth = 3
        frame.layer.cornerRadius = 14
        let label = UILabel()
        label.text = "Hold the barcode or QR code inside the frame"
        label.textColor = .white
        label.font = .preferredFont(forTextStyle: .callout)
        label.adjustsFontForContentSizeCategory = true
        label.numberOfLines = 0
        label.textAlignment = .center
        label.layer.shadowColor = UIColor.black.cgColor
        label.layer.shadowOpacity = 0.9
        label.layer.shadowRadius = 3
        label.layer.shadowOffset = .zero
        label.isAccessibilityElement = false // the screen's title says it
        for part in [frame, label] {
            part.translatesAutoresizingMaskIntoConstraints = false
            view.addSubview(part)
        }
        NSLayoutConstraint.activate([
            frame.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            frame.centerYAnchor.constraint(equalTo: view.centerYAnchor),
            frame.widthAnchor.constraint(equalTo: view.widthAnchor, multiplier: 0.8),
            frame.heightAnchor.constraint(equalTo: frame.widthAnchor, multiplier: 0.6),
            label.topAnchor.constraint(equalTo: frame.bottomAnchor, constant: 12),
            label.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 20),
            label.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -20),
        ])
        return view
    }

    /// What a read code gives the page: digits for a barcode; a QR or Data Matrix code's text, which the page reads the number from.
    nonisolated static func answer(payload: String?, symbology: VNBarcodeSymbology) -> [String: Any]? {
        guard let text = payload?.trimmingCharacters(in: .whitespacesAndNewlines), !text.isEmpty, text.count <= 2000,
              let format = format(symbology) else { return nil }
        let carrier = symbology == .qr || symbology == .dataMatrix
        guard carrier || text.allSatisfy(\.isNumber) else { return nil }
        return ["ok": true, "code": text, "format": format]
    }

    nonisolated func dataScanner(_ dataScanner: DataScannerViewController, didAdd items: [RecognizedItem], allItems: [RecognizedItem]) {
        for item in items {
            guard case .barcode(let code) = item,
                  let answer = Self.answer(payload: code.payloadStringValue, symbology: code.observation.symbology) else { continue }
            Task { @MainActor in self.finish(answer) }
            return
        }
    }

    /// Closes the scanner (also one that showed too late to be waited for) and answers the page once.
    private func finish(_ answer: [String: Any]) {
        scanner?.stopScanning()
        if scanner?.navigationController?.presentingViewController != nil {
            scanner?.navigationController?.dismiss(animated: true)
        }
        guard let next = continuation else { return }
        continuation = nil
        next.resume(returning: answer)
    }
}

extension BarcodeScanner: UIAdaptivePresentationControllerDelegate {
    /// Swiping the scanner away is a cancel.
    nonisolated func presentationControllerDidDismiss(_ presentationController: UIPresentationController) {
        Task { @MainActor in self.finish(["error": "cancelled"]) }
    }
}
