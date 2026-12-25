// The native barcode scanner (owner, 2026-11-21: make the most-used parts native, starting with the barcode scanner).
//
// The page's Scan sheet (js/scan.js) asks for a scan ({ kind: "scanBarcode" } through the bridge). The app shows Apple's own scanner
// (VisionKit) for food barcodes (EAN-13, EAN-8, UPC-E; a UPC-A code reads as EAN-13 with a leading 0, which the server's rules
// accept) and for the QR and Data Matrix codes that carry a product number (owner, 2026-12-19). Only a code inside the white frame
// counts, so a pack beside it is not read by mistake, and it must read the same for a moment first. It answers that code:
// { ok: true, code, format }, or { error: "cancelled" | "unavailable" }. A QR code's text goes to the page as it is; the page takes
// the product number out of it (KH.gtin.fromScan) and never opens a link. Everything else,
// the look-up, the server's food rules and asking before anything is saved, stays in the page, so the rules live in one place.
//
// Camera first (owner, 2026-12-20): when the page says the AI can read a meal or a label photo, the same camera has buttons to take
// one, and a Saved photo button picks one from the library (also a saved barcode photo). That answer is
// { ok: true, photo: "meal" | "label" | "barcode", jpeg } (base64 JPEG, long edge at most 1600 px, no location data); the page
// reads it like a photo chosen there. Nothing is kept on the phone.
//
// Many in a row (owner, 2026-12-21: the pantry's bulk add): { kind: "scanBarcode", many: true } keeps the camera open. Every code
// read is counted, Take photo adds a photo without closing it, and Done (or ✕, or swiping it away) answers once with everything:
// { ok: true, many: true, codes: [{ code, format }], photos: [jpeg] }. The same code read again within a moment is the same read.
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
    /// Many in a row: what was read and taken so far, and the line that counts it.
    private var many = false
    private var codes: [[String: Any]] = []
    private var shots: [String] = []
    private var lastRead: (code: String, at: Date)?
    private weak var countLabel: UILabel?
    /// The codes in the frame now, by the scanner's own id for each: what it last read there.
    private var inView: [UUID: String] = [:]
    /// Codes are left alone while a photo is being taken, and while the person has turned them off to photograph a pack that has one
    /// (owner, 2026-12-25: "its almot impossible to take a photo if it has a barcode").
    private var shooting = false
    private var photosOnly = false
    private weak var hintLabel: UILabel?
    /// How long a code must read the same before it counts (the browser's scanner asks for two equal reads).
    static let steadyFor: Duration = .milliseconds(250)
    /// At most this many photos in one go (each is a few hundred kilobytes on its way to the page).
    static let maxPhotos = 20
    static let maxCodes = 200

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

    func scan(photos: [String] = [], many: Bool = false) async -> [String: Any] {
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
        self.many = many
        codes = []
        shots = []
        lastRead = nil
        inView = [:]
        shooting = false
        photosOnly = false
        // A plain X to leave the camera, a title and a line of help, so it is clear this is a code scanner and how to close it.
        controller.title = many ? "Scan many" : "Scan a code"
        controller.navigationItem.leftBarButtonItem = UIBarButtonItem(systemItem: .close, primaryAction: UIAction { [weak self] _ in
            guard let self else { return }
            self.many ? self.finishMany() : self.finish(["error": "cancelled"])
        })
        let overlay = Self.overlay(in: controller.overlayContainerView, photos: !photos.isEmpty, many: many)
        controller.overlayContainerView.addSubview(overlay)
        // Read only inside the frame, with a little room around it, also after the phone turns.
        overlay.onLayout = { [weak controller, weak overlay] in
            guard let controller, let overlay, let frame = overlay.scanFrame, frame.bounds.width > 0 else { return }
            controller.regionOfInterest = frame.convert(frame.bounds, to: controller.view).insetBy(dx: -16, dy: -16)
                .intersection(controller.view.bounds)
        }
        countLabel = overlay.viewWithTag(Self.countTag) as? UILabel
        hintLabel = overlay.hint
        if many || !photos.isEmpty { controller.navigationItem.rightBarButtonItem = codesButton(controller: controller) }
        let wrapper = UINavigationController(rootViewController: controller)
        controller.toolbarItems = many ? manyToolbar(controller: controller) : toolbar(photos: photos, controller: controller, wrapper: wrapper)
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

    /// Turns reading codes off and on again, to photograph a pack with its barcode in the picture.
    private func codesButton(controller: DataScannerViewController) -> UIBarButtonItem {
        let words = hintLabel?.text
        let item = UIBarButtonItem(title: "Ignore barcodes", style: .plain, target: nil, action: nil)
        item.primaryAction = UIAction(title: "Ignore barcodes") { [weak self, weak controller, weak item] _ in
            guard let self, let controller else { return }
            self.photosOnly.toggle()
            item?.title = self.photosOnly ? "Read barcodes" : "Ignore barcodes"
            self.hintLabel?.text = self.photosOnly ? "Barcodes are ignored. Take your photo with a button below." : words
            self.inView = [:]
            if !self.photosOnly { // start again, so a code already in the picture is read
                controller.stopScanning()
                try? controller.startScanning()
            }
        }
        return item
    }

    /// The frame and the words over the camera picture. It takes no touches, so tapping a code still works.
    private static let countTag = 4242

    private static func overlay(in container: UIView, photos: Bool, many: Bool = false) -> ScanOverlay {
        let view = ScanOverlay(frame: container.bounds)
        view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        view.isUserInteractionEnabled = false
        let frame = UIView()
        frame.layer.borderColor = UIColor.white.cgColor
        frame.layer.borderWidth = 3
        frame.layer.cornerRadius = 14
        view.scanFrame = frame
        let label = UILabel()
        label.text = many
            ? "Each barcode is counted as it is read. For something with no barcode, tap Take photo. Tap Done when you have them all."
            : photos
            ? "A barcode in the frame is read by itself. For a meal or a label, tap its button below. Tap ✕ to stop."
            : "Hold the barcode or QR code inside the frame. Saved photo picks one from your photos."
        view.hint = label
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
        var parts: [UIView] = [frame, label]
        let count = UILabel()
        if many {
            count.tag = countTag
            count.text = "Nothing yet"
            count.textColor = .white
            count.font = .preferredFont(forTextStyle: .headline)
            count.adjustsFontForContentSizeCategory = true
            count.textAlignment = .center
            count.layer.shadowColor = UIColor.black.cgColor
            count.layer.shadowOpacity = 0.9
            count.layer.shadowRadius = 3
            count.layer.shadowOffset = .zero
            parts.append(count)
        }
        for part in parts {
            part.translatesAutoresizingMaskIntoConstraints = false
            view.addSubview(part)
        }
        if many {
            NSLayoutConstraint.activate([
                count.bottomAnchor.constraint(equalTo: frame.topAnchor, constant: -12),
                count.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 20),
                count.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -20),
            ])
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

    /// Many in a row: Done, and Take photo, which keeps the camera open.
    private func manyToolbar(controller: DataScannerViewController) -> [UIBarButtonItem] {
        let done = UIBarButtonItem(title: "Done", primaryAction: UIAction { [weak self] _ in self?.finishMany() })
        done.style = .done
        let photo = UIBarButtonItem(title: "Take photo", image: UIImage(systemName: "camera"), primaryAction: UIAction { [weak self, weak controller] _ in
            guard let controller else { return }
            Task { @MainActor in await self?.addPhoto(with: controller) }
        })
        return [photo, UIBarButtonItem(systemItem: .flexibleSpace), done]
    }

    private func addPhoto(with controller: DataScannerViewController) async {
        guard continuation != nil, many else { return }
        guard shots.count < Self.maxPhotos else {
            countLabel?.text = "That is \(Self.maxPhotos) photos. Tap Done, then add more after."
            return
        }
        if let image = try? await controller.capturePhoto(), let jpeg = Self.jpeg(image) {
            shots.append(jpeg)
            UINotificationFeedbackGenerator().notificationOccurred(.success)
            showCount()
        } else {
            countLabel?.text = "The photo could not be taken. Try again."
        }
    }

    private func addCode(_ answer: [String: Any]) {
        guard let code = answer["code"] as? String, codes.count < Self.maxCodes else { return }
        if let last = lastRead, last.code == code, Date().timeIntervalSince(last.at) < 1.5 { return } // the same read again
        lastRead = (code, Date())
        codes.append(["code": code, "format": answer["format"] ?? "unknown"])
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        showCount()
    }

    private func showCount() {
        let c = codes.count == 1 ? "1 code" : "\(codes.count) codes"
        let p = shots.count == 1 ? "1 photo" : "\(shots.count) photos"
        countLabel?.text = "\(c), \(p)"
    }

    private func finishMany() {
        let answer: [String: Any] = ["ok": true, "many": true, "codes": codes, "photos": shots]
        codes = []
        shots = []
        many = false
        finish(answer)
    }

    private func takePhoto(_ kind: String, with controller: DataScannerViewController) async {
        guard continuation != nil, !shooting else { return }
        shooting = true // a code read while the photo is taken does not close the camera without it
        defer { shooting = false }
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

    /// The codes among the scanner's items: its id for each, and the answer the page would get.
    nonisolated private static func codes(in items: [RecognizedItem]) -> [(id: UUID, answer: [String: String])] {
        items.compactMap { item in
            guard case .barcode(let code) = item,
                  let answer = Self.answer(payload: code.payloadStringValue, symbology: code.observation.symbology),
                  let text = answer["code"] as? String, let format = answer["format"] as? String else { return nil }
            return (item.id, ["code": text, "format": format])
        }
    }

    nonisolated func dataScanner(_ dataScanner: DataScannerViewController, didAdd items: [RecognizedItem], allItems: [RecognizedItem]) {
        let found = Self.codes(in: items)
        Task { @MainActor in for item in found { self.watch(item.id, item.answer) } }
    }

    nonisolated func dataScanner(_ dataScanner: DataScannerViewController, didUpdate items: [RecognizedItem], allItems: [RecognizedItem]) {
        let found = Self.codes(in: items)
        Task { @MainActor in for item in found where self.inView[item.id] != item.answer["code"] { self.watch(item.id, item.answer) } }
    }

    nonisolated func dataScanner(_ dataScanner: DataScannerViewController, didRemove items: [RecognizedItem], allItems: [RecognizedItem]) {
        let gone = items.map(\.id)
        Task { @MainActor in for id in gone { self.inView[id] = nil } }
    }

    /// Takes a code once it has read the same for a moment. One that changed or left the frame meanwhile does not count.
    private func watch(_ id: UUID, _ answer: [String: String]) {
        guard let code = answer["code"] else { return }
        inView[id] = code
        Task { @MainActor in
            try? await Task.sleep(for: Self.steadyFor)
            guard self.continuation != nil, !self.shooting, !self.photosOnly, self.inView[id] == code else { return }
            let read: [String: Any] = ["ok": true, "code": code, "format": answer["format"] ?? "unknown"]
            if self.many { self.addCode(read) } else { self.finish(read) }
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
        Task { @MainActor in self.many ? self.finishMany() : self.finish(["error": "cancelled"]) }
    }
}

/// The frame and the words over the camera. It says when it was laid out, so the scanner can read inside the frame only.
@MainActor
final class ScanOverlay: UIView {
    weak var scanFrame: UIView?
    weak var hint: UILabel?
    var onLayout: (() -> Void)?

    override func layoutSubviews() {
        super.layoutSubviews()
        onLayout?()
    }
}
