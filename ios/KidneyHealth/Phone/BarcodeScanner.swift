// The native barcode scanner (owner, 2026-11-21: make the most-used parts native, starting with the barcode scanner).
//
// The page's Scan sheet (js/scan.js) asks for a scan ({ kind: "scanBarcode" } through the bridge). The app shows Apple's own scanner
// (VisionKit) for food barcodes (EAN-13, EAN-8, UPC-E; a UPC-A code reads as EAN-13 with a leading 0, which the server's rules
// accept) and for the QR and Data Matrix codes that carry a product number (owner, 2026-12-19). It answers the first code it reads:
// { ok: true, code, format }, or { error: "cancelled" | "unavailable" }. A QR code's text goes to the page as it is; the page takes
// the product number out of it (KH.gtin.fromScan) and never opens a link. Everything else,
// the look-up, the server's food rules and asking before anything is saved, stays in the page, so the rules live in one place.
//
// Camera first (owner, 2026-12-20): when the page says the AI can read a meal or a label photo, the same camera has buttons to take
// one, and a Saved photo button picks one from the library (also a saved barcode photo). That answer is
// { ok: true, photo: "meal" | "label" | "barcode", jpeg } (base64 JPEG, long edge at most 1600 px, no location data); the page
// reads it like a photo chosen there. Nothing is kept on the phone.
import AVFoundation
import PhotosUI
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
    /// The photos the camera may take besides a code, as the page names them.
    static let photoKinds: Set<String> = ["meal", "label"]
    /// The longest edge of a photo sent to the page (js/views/ai.js prepareJpeg makes the same size).
    static let photoEdge: CGFloat = 1600
    private var savedKind = "barcode"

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

    func scan(photos: [String] = []) async -> [String: Any] {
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
        controller.overlayContainerView.addSubview(Self.overlay(in: controller.overlayContainerView, photos: !photos.isEmpty))
        let wrapper = UINavigationController(rootViewController: controller)
        controller.toolbarItems = toolbar(photos: photos, controller: controller, wrapper: wrapper)
        wrapper.isToolbarHidden = false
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
    private static func overlay(in container: UIView, photos: Bool) -> UIView {
        let view = UIView(frame: container.bounds)
        view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        view.isUserInteractionEnabled = false
        let frame = UIView()
        frame.layer.borderColor = UIColor.white.cgColor
        frame.layer.borderWidth = 3
        frame.layer.cornerRadius = 14
        let label = UILabel()
        label.text = photos
            ? "A barcode is read by itself. For a meal or a label, tap its button below. Tap ✕ to stop."
            : "Hold the barcode or QR code inside the frame. Saved photo picks one from your photos."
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

    /// Saved photo, then Meal photo and Label photo when the page offers them. Each answers the page once and closes the camera.
    private func toolbar(photos: [String], controller: DataScannerViewController, wrapper: UINavigationController) -> [UIBarButtonItem] {
        let saved: UIBarButtonItem
        let savedImage = UIImage(systemName: "photo.on.rectangle")
        if photos.isEmpty {
            saved = UIBarButtonItem(title: "Saved photo", image: savedImage, primaryAction: UIAction { [weak self, weak wrapper] _ in
                if let wrapper { self?.pickSaved("barcode", over: wrapper) }
            })
        } else {
            // A saved photo of what? The person says, so a label is never read as a meal.
            let kinds = [("meal", "Meal"), ("label", "Nutrition label")].filter { photos.contains($0.0) } + [("barcode", "Barcode")]
            let menu = UIMenu(title: "Use a saved photo of", children: kinds.map { kind, title in
                UIAction(title: title) { [weak self, weak wrapper] _ in
                    if let wrapper { self?.pickSaved(kind, over: wrapper) }
                }
            })
            saved = UIBarButtonItem(title: "Saved photo", image: savedImage, menu: menu)
        }
        var items = [saved, UIBarButtonItem(systemItem: .flexibleSpace)]
        for (kind, title) in [("meal", "Meal photo"), ("label", "Label photo")] where photos.contains(kind) {
            let item = UIBarButtonItem(title: title, primaryAction: UIAction { [weak self, weak controller] _ in
                guard let controller else { return }
                Task { @MainActor in await self?.takePhoto(kind, with: controller) }
            })
            item.style = kind == "meal" ? .done : .plain
            items.append(item)
        }
        return items
    }

    private func takePhoto(_ kind: String, with controller: DataScannerViewController) async {
        guard continuation != nil else { return }
        do {
            let image = try await controller.capturePhoto()
            guard let jpeg = Self.jpeg(image) else {
                finish(["error": "photo_failed", "message": "The photo could not be taken. Try again."])
                return
            }
            finish(["ok": true, "photo": kind, "jpeg": jpeg])
        } catch {
            finish(["error": "photo_failed", "message": "The photo could not be taken. Try again."])
        }
    }

    private func pickSaved(_ kind: String, over wrapper: UINavigationController) {
        guard continuation != nil, wrapper.presentedViewController == nil else { return }
        savedKind = kind
        scanner?.stopScanning()
        var config = PHPickerConfiguration()
        config.filter = .images
        config.selectionLimit = 1
        let picker = PHPickerViewController(configuration: config)
        picker.delegate = self
        wrapper.present(picker, animated: true)
    }

    /// The photo as base64 JPEG, redrawn (no location or other data from the file), long edge at most ``photoEdge``.
    nonisolated static func jpeg(_ image: UIImage) -> String? {
        let size = image.size
        guard size.width > 0, size.height > 0 else { return nil }
        let scale = min(1, photoEdge / max(size.width, size.height))
        let target = CGSize(width: (size.width * scale).rounded(), height: (size.height * scale).rounded())
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        let drawn = UIGraphicsImageRenderer(size: target, format: format).image { _ in image.draw(in: CGRect(origin: .zero, size: target)) }
        return drawn.jpegData(compressionQuality: 0.85)?.base64EncodedString()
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

extension BarcodeScanner: PHPickerViewControllerDelegate {
    /// A saved photo was picked (or the picker was closed: the camera goes on).
    nonisolated func picker(_ picker: PHPickerViewController, didFinishPicking results: [PHPickerResult]) {
        guard let provider = results.first?.itemProvider, provider.canLoadObject(ofClass: UIImage.self) else {
            Task { @MainActor in
                picker.dismiss(animated: true)
                try? self.scanner?.startScanning()
            }
            return
        }
        provider.loadObject(ofClass: UIImage.self) { object, _ in
            let jpeg = (object as? UIImage).flatMap { Self.jpeg($0) }
            Task { @MainActor in
                picker.dismiss(animated: false)
                guard let jpeg else {
                    self.finish(["error": "photo_failed", "message": "That photo could not be opened. Try another one."])
                    return
                }
                self.finish(["ok": true, "photo": self.savedKind, "jpeg": jpeg])
            }
        }
    }
}

extension BarcodeScanner: UIAdaptivePresentationControllerDelegate {
    /// Swiping the scanner away is a cancel.
    nonisolated func presentationControllerDidDismiss(_ presentationController: UIPresentationController) {
        Task { @MainActor in self.finish(["error": "cancelled"]) }
    }
}
