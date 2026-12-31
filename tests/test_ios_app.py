"""The iOS app reads weight and blood pressure, and nothing else (design note 15 §4.2 and §5; CLAUDE.md: no insulin or medicine data).
It writes eaten food to Health only for the nutrients the person turned on (owner, 2026-12-17).

The app is built and tested on a macOS runner (the ios-app job in .github/workflows/ci.yml). These checks read its files as text, so
they run with every pytest, on any machine: what it may read from and write to Health, its entitlements, that it has no third-party
packages, and that it talks only HTTPS to the person's own server.
"""
from __future__ import annotations

import plistlib
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
IOS = ROOT / "ios"
PROJECT = (IOS / "KidneyHealth.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
SWIFT = {p.relative_to(IOS).as_posix(): p.read_text(encoding="utf-8") for p in sorted(IOS.rglob("*.swift")) if ".build" not in p.parts}
# The code without its comments, which may name what the app refuses.
CODE = {name: re.sub(r"//[^\n]*", "", text) for name, text in SWIFT.items()}
APP = {name: text for name, text in SWIFT.items() if name.startswith("KidneyHealth/")}

pytestmark = pytest.mark.safety


ICLOUD_CONTAINER = "iCloud.io.github.ksullivan86.kidneyhealth"  # the person's own iCloud, for iCloud sync (design note 58)


def test_the_entitlements_are_health_reading_background_delivery_and_one_icloud_container():
    entitlements = plistlib.loads((IOS / "KidneyHealth.entitlements").read_bytes())
    assert entitlements == {
        "com.apple.developer.healthkit": True,
        "com.apple.developer.healthkit.access": [],  # no clinical health records
        "com.apple.developer.healthkit.background-delivery": True,
        "com.apple.developer.icloud-container-environment": "Production",
        "com.apple.developer.icloud-container-identifiers": [ICLOUD_CONTAINER],
        "com.apple.developer.icloud-services": ["CloudKit"],  # no iCloud Drive documents
    }


def test_the_app_explains_reading_and_asks_to_write_only_the_food_switches():
    assert "INFOPLIST_KEY_NSHealthShareUsageDescription" in PROJECT
    updates = re.findall(r'INFOPLIST_KEY_NSHealthUpdateUsageDescription = "([^"]*)";', PROJECT)
    assert len(updates) == 2 and all(u.startswith("Only if you turn it on:") for u in updates)
    for key in ("NSHealthClinicalHealthRecordsShareUsageDescription", "NSAllowsArbitraryLoads",
                "NSAppTransportSecurity", "UIBackgroundModes"):
        assert key not in PROJECT, key
    asks = re.findall(r"requestAuthorization\(toShare:\s*([^,]*),\s*read:\s*([^)]*)\)", "\n".join(APP.values()))
    # Reading asks for the three read types and shares nothing; writing asks only for the switches that are on, and reads nothing.
    # "Fill in from Apple Health" asks once, on a tap, to read the four profile types (HealthProfile.readTypes).
    assert sorted(asks) == [("Self.shareTypes(on)", "[]"), ("[]", "Self.readTypes"), ("[]", "Self.readTypes")]


def test_the_write_list_is_food_only():
    core = SWIFT["KidneyHealthCore/Sources/KidneyHealthCore/HealthWrite.swift"]
    types = re.findall(r'type: "(HKQuantityTypeIdentifier\w+)"', core)
    assert types == [f"HKQuantityTypeIdentifierDietary{t}" for t in (
        "EnergyConsumed", "Protein", "Carbohydrates", "FatTotal", "FatSaturated", "Fiber", "Sugar", "Sodium", "Potassium", "Phosphorus", "Calcium", "Water")]
    writer = APP["KidneyHealth/HealthWriter.swift"]
    assert "HealthWrite.kinds.filter { keys.contains($0.key) }" in writer  # the share list comes from the package's list only
    assert "predicateForObjects(from: HKSource.default())" in writer  # only the app's own food is read back or deleted
    assert 'UserDefaults' in writer and "allowed(Set(defaults.stringArray(forKey: Key.on) ?? []))" in writer  # off until turned on


def test_the_page_hands_over_only_eaten_food():
    device = (ROOT / "app/static/js/mock/device.js").read_text(encoding="utf-8")
    assert "if (e.status !== 'eaten') continue;" in device
    assert "window.KHDevice = { addBody, eatenEntries };" in device


def test_the_read_types_come_from_the_package_list_of_three():
    core = SWIFT["KidneyHealthCore/Sources/KidneyHealthCore/Body.swift"]
    assert "public static let readTypes = [weightType, systolicType, diastolicType]" in core
    assert "Body.readTypes.map" in APP["KidneyHealth/HealthSource.swift"]


@pytest.mark.parametrize("word", ["glucose", "insulin", "medication", "dietary", "carbohydrate", "clinical", "HKWorkout",
                                  "HKCategoryType", "toShare: [HK", "HKClinicalType"])
def test_no_code_names_another_health_type(word):
    for name, text in CODE.items():
        if name.endswith(("SafetyTests.swift", "HealthWriteTests.swift")):
            continue  # the package's own guards list the words they refuse
        if word in ("dietary", "carbohydrate") and name.endswith("KidneyHealthCore/HealthWrite.swift"):
            continue  # the food list, checked type by type above
        if word == "carbohydrate" and name.endswith("Phone/VoiceIntents.swift"):
            assert "HealthKit" not in text and "HK" not in text
            continue  # a word a person may say to Siri; the file never touches Apple Health
        assert word.lower() not in text.lower(), (name, word)


def test_no_third_party_packages_and_only_apple_frameworks():
    assert "XCRemoteSwiftPackageReference" not in PROJECT
    allowed = {"AppIntents", "AuthenticationServices", "AVFoundation", "BackgroundTasks", "CloudKit", "CoreBluetooth", "CoreLocation", "CryptoKit", "Foundation", "FoundationModels", "HealthKit", "ImageIO", "LocalAuthentication", "PhotosUI", "SafariServices", "Security", "Speech", "SwiftUI", "UIKit", "UserNotifications", "Vision", "VisionKit", "WebKit", "XCTest",
               "PackageDescription", "KidneyHealthCore", "KidneyHealth",
               "Darwin", "Glibc"}  # the C library, to read an IP address (AIAddress)
    for name, text in SWIFT.items():
        for module in re.findall(r"^(?:@testable )?import (\w+)", text, re.M):
            assert module in allowed, (name, module)
    package = (IOS / "KidneyHealthCore" / "Package.swift").read_text(encoding="utf-8")
    assert "dependencies: [" not in package.replace('dependencies: ["KidneyHealthCore"]', "")


def test_the_app_talks_only_https_and_follows_no_redirect():
    for name, text in APP.items():
        assert "http://" not in text, name
    transport = APP["KidneyHealth/URLSessionTransport.swift"]
    assert "completionHandler(nil)" in transport and "httpCookieStorage = nil" in transport and "urlCache = nil" in transport


def test_the_token_and_anchors_stay_on_this_device():
    keychain = APP["KidneyHealth/Keychain.swift"]
    assert "kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly" in keychain
    assert "kSecAttrSynchronizable" not in keychain
    model = APP["KidneyHealth/SyncModel.swift"]
    assert re.search(r"defaults\.set\([^)]*token", model) is None  # the token never goes to UserDefaults


def test_the_app_opens_only_its_pairing_links_and_asks_before_it_saves():
    from app import brand

    info = plistlib.loads((IOS / "KidneyHealth-Info.plist").read_bytes())
    # Plain HTTP only to the home network, for an AI address the person types (design note 59): the ranges AIAddress calls local.
    ats = info.pop("NSAppTransportSecurity")
    insecure = {"NSExceptionAllowsInsecureHTTPLoads": True}
    assert ats == {"NSAllowsLocalNetworking": True, "NSExceptionDomains": {
        r: insecure for r in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fd00::/8")}}
    assert info == {"ITSAppUsesNonExemptEncryption": False,  # only standard HTTPS, so no export questions in App Store Connect
                    "KHICloudContainer": ICLOUD_CONTAINER,
                    # the look for household invites (Phone/InviteCheck.swift, design note 68)
                    "UIBackgroundModes": ["fetch"], "BGTaskSchedulerPermittedIdentifiers": ["$(PRODUCT_BUNDLE_IDENTIFIER).invites"],
                    "UIFileSharingEnabled": True, "LSSupportsOpeningDocumentsInPlace": True,  # the safety copy shows in Files
                    "CFBundleURLTypes": [{"CFBundleTypeRole": "Viewer", "CFBundleURLName": "io.github.ksullivan86.kidneyhealth.pair",
                                                              "CFBundleURLSchemes": [brand.PAIRING_SCHEME]}]}
    app_configs = [block for block in PROJECT.split("isa = XCBuildConfiguration;") if "PRODUCT_BUNDLE_IDENTIFIER = io.github.ksullivan86.kidneyhealth;" in block]
    assert len(app_configs) == 2 and all('INFOPLIST_FILE = "KidneyHealth-Info.plist";' in b for b in app_configs)
    assert len(re.findall(r"\sINFOPLIST_FILE =", PROJECT)) == 2  # the tests target has none
    pairing = SWIFT["KidneyHealthCore/Sources/KidneyHealthCore/Pairing.swift"]
    assert f'public static let scheme = "{brand.PAIRING_SCHEME}"' in pairing
    view = APP["KidneyHealth/ContentView.swift"]
    assert ".onOpenURL { url in" in view and "Pairing.parse(url.absoluteString)" in view
    # nothing is saved when the link arrives: only the alert's Pair button saves
    opened = view[view.index(".onOpenURL"):view.index(".alert(")]
    assert "model.save" not in opened
    alert = view[view.index(".alert("):]
    assert alert.index('Button("Pair")') < alert.index("model.save(address: link.server, token: link.token)")
    assert 'Button("Cancel", role: .cancel)' in alert and "model.pairingQuestion(link)" in alert


TEAM_ID = "579992SASJ"  # the owner's Apple Developer team (not a secret)
TESTFLIGHT = ROOT / ".github" / "workflows" / "testflight.yml"


def test_the_project_signs_for_the_owners_team_and_has_an_icon():
    assert PROJECT.count(f"DEVELOPMENT_TEAM = {TEAM_ID};") == 4 and 'DEVELOPMENT_TEAM = "";' not in PROJECT
    app_configs = [block for block in PROJECT.split("isa = XCBuildConfiguration;") if "PRODUCT_BUNDLE_IDENTIFIER = io.github.ksullivan86.kidneyhealth;" in block]
    assert all("ASSETCATALOG_COMPILER_APPICON_NAME = AppIcon;" in b for b in app_configs)
    iconset = IOS / "KidneyHealth" / "Assets.xcassets" / "AppIcon.appiconset"
    import json

    images = json.loads((iconset / "Contents.json").read_text(encoding="utf-8"))["images"]
    assert images == [{"filename": "AppIcon-1024.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}]
    png = (iconset / "AppIcon-1024.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR"
    width, height = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
    assert (width, height) == (1024, 1024)
    assert png[24] == 8 and png[25] == 2  # 8-bit RGB: App Store Connect refuses an icon with an alpha channel


def test_testflight_runs_by_hand_or_monthly_from_main_with_the_key_only_where_it_is_used():
    text = TESTFLIGHT.read_text(encoding="utf-8")
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    on = code[code.index("\non:\n"):code.index("\npermissions:")]
    assert re.search(r"^on:\n  workflow_dispatch:\n", on.lstrip("\n"))  # never on a push or a pull request
    assert "push" not in on and "pull_request" not in on
    # a fresh build each month: tries until the 7th, only while the month has none, and only the last try shows as failed
    assert re.findall(r'cron: "(.+?)"', on) == ["23 17-23/2 1-6 * *", "23 17 7 * *"]
    assert "!cancelled() && github.ref == 'refs/heads/main'" in code and "needs.due.outputs.platforms != '[]'" in code
    assert "github.event.schedule != '23 17 7 * *'" in code
    assert code.count("scripts/testflight_due.py") == 1
    assert "environment: release" in code
    assert f'TEAM_ID: "{TEAM_ID}"' in code
    # the key is read by the three steps that need it and nowhere else
    assert code.count("${{ secrets.") == 9 and set(re.findall(r"secrets\.(\w+)", code)) == {"ASC_KEY_ID", "ASC_ISSUER_ID", "ASC_KEY_P8"}
    job_env = code[code.index("    env:\n"):code.index("    steps:\n")]
    assert "secrets." not in job_env
    # the key file is private to the job and removed however the job ends
    assert "umask 077" in code and "trap cleanup EXIT" in code
    cleanup = code[code.index("cleanup() {"):code.index("trap cleanup EXIT")]
    assert 'rm -f "$key"' in cleanup and "python -I -S scripts/asc_ci_certs.py this-run" in cleanup  # no site packages near the key
    assert code.index("trap cleanup EXIT") < code.index('> "$key"')
    # removing the leftovers of earlier runs only when the person starting the run asks for it
    assert "remove_old_ci_certificates:" in code and "default: false" in code
    assert 'if [ "$REMOVE_OLD" = "true" ]; then python -I -S scripts/asc_ci_certs.py old-runs --delete; fi' in code
    assert "-allowProvisioningUpdates" in code and "app-store-connect" in code and 'CURRENT_PROJECT_VERSION="$GITHUB_RUN_NUMBER"' in code


def test_the_app_is_named_like_the_project():
    """The owner's rule (2026-11-20): the iPhone app has the project's name, Kidney Health, on the Home Screen and its title bar."""
    from app import brand

    names = re.findall(r'INFOPLIST_KEY_CFBundleDisplayName = "([^"]*)";', PROJECT)
    assert names == [brand.NAME, brand.NAME]
    assert f'.navigationTitle("{brand.NAME}")' in APP["KidneyHealth/ContentView.swift"]


CHECK = IOS / "KidneyHealth" / "StorageCheck"


def test_the_storage_test_page_has_no_inline_script_and_no_network():
    """Design note 38, step 0: the page is served from the app under its own scheme, runs only its own file, and never reaches
    the network (CLAUDE.md: no network from the browser, no inline scripts)."""
    html = (CHECK / "storage-check.html").read_text(encoding="utf-8")
    assert re.findall(r"<script\b[^>]*>", html, flags=re.I) == ['<script src="storage-check.js" defer>']  # any case
    assert re.search(r"\son\w+\s*=", html, flags=re.I) is None  # no inline event handlers either
    js = (CHECK / "storage-check.js").read_text(encoding="utf-8")
    for word in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "EventSource", "innerHTML", "eval(", "import("):
        assert word not in js, word
    swift = APP["KidneyHealth/StorageCheck/LocalFiles.swift"]
    assert "connect-src 'none'" in swift and "unsafe-inline" not in swift
    assert set(re.findall(r'"(/[\w.-]+)":', swift)) == {"/storage-check.html", "/storage-check.js", "/storage-check.css"}
    view = APP["KidneyHealth/StorageCheck/StorageCheckView.swift"]
    assert ": .cancel" in view  # every navigation outside the listed files is cancelled
    assert "HealthKit" not in view and "Keychain" not in view  # the test keeps dates only

SHELL = IOS / "KidneyHealth" / "WebShell"


def test_the_web_shell_serves_only_its_packed_files_and_opens_nothing_else():
    """Design note 38, step 1: the packed web app in a web view, under the app's own scheme, with no network of its own."""
    files = APP["KidneyHealth/WebShell/WebAppFiles.swift"]
    assert '"..", ' not in files or '$0 != ".."' in files
    assert '$0 != ".."' in files and '!$0.hasPrefix(".")' in files and 'file.path.hasPrefix(base + "/")' in files
    assert "URLSession" not in files and "URLSession" not in APP["KidneyHealth/WebShell/WebAppView.swift"]
    view = APP["KidneyHealth/WebShell/WebAppView.swift"]
    # only the packed page may message the app; every other navigation is cancelled, and a tapped https link goes to Safari
    assert "message.frameInfo.securityOrigin.protocol == WebShellConfig.scheme" in view
    assert 'url.scheme == "https", action.navigationType == .linkActivated' in view and "UIApplication.shared.open(url)" in view
    assert view.count("decisionHandler(.cancel)") == 3 and "decisionHandler(.download)" in view  # 3: a help page goes to its sheet
    assert "WKWebsiteDataStore(forIdentifier: WebShellConfig.storeID)" in view
    assert ".completeFileProtectionUntilFirstUserAuthentication" in view and ".atomic" in view
    # the shell is product-neutral: names live in WebShellConfig (a second app changes only that file)
    for name in ("WebAppFiles.swift", "WebAppView.swift"):
        assert "kidney" not in APP[f"KidneyHealth/WebShell/{name}"].lower(), name


def test_the_packed_web_app_is_built_before_every_xcode_build():
    assert "lastKnownFileType = folder; path = WebApp;" in PROJECT and "WebApp in Resources" in PROJECT
    assert "ios/WebApp/" in (ROOT / ".gitignore").read_text(encoding="utf-8")  # built, never committed
    for workflow in ("ci.yml", "testflight.yml"):
        text = (ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8")
        assert text.index("python scripts/build_preview.py --device ios/WebApp") < text.index("xcodebuild -version"), workflow


def test_the_app_scans_its_pairing_code_and_still_asks_first():
    """Owner, 2026-11-21: the app scans the pairing QR code itself. The scanner reads QR codes only and hands the text to the
    same handler as a link from the Camera app, which asks "Pair with …?" before anything is saved."""
    scanner = APP["KidneyHealth/Phone/QRScanner.swift"]
    assert "[.barcode(symbologies: [.qr])]" in scanner and "Keychain" not in scanner and ".save(" not in scanner
    view = APP["KidneyHealth/ContentView.swift"]
    assert 'Button("Scan the QR code") { scanning = true }' in view
    assert "if let url = URL(string: text) { handle(url) }" in view


def test_the_barcode_scanner_reads_food_codes_only_and_leaves_the_rules_to_the_page():
    """Owner, 2026-11-21: make the barcode scanner native. Apple's scanner reads EAN-13, EAN-8 and UPC-E only and answers the digits;
    the look-up, the food rules and asking before saving stay in the page (js/scan.js), so the rules live in one place."""
    scanner = CODE["KidneyHealth/Phone/BarcodeScanner.swift"]
    assert "[.barcode(symbologies: [.ean13, .ean8, .upce, .qr, .dataMatrix])]" in scanner
    for word in ("Keychain", "URLSession", "UserDefaults", "FileManager", ".save("):
        assert word not in scanner, word
    services = CODE["KidneyHealth/Services/FoodServices.swift"]
    assert 'case "scanBarcode":' in services and "BarcodeScanner.shared.scan(photos: photos, many: request[\"many\"] as? Bool == true)" in services
    # camera first (owner, 2026-12-20): the same camera takes a meal or label photo and picks a saved photo; nothing is kept
    assert "controller.capturePhoto()" in scanner and "PHPickerViewController" in scanner
    assert '"photo": kind, "jpeg": jpeg' in scanner and "Saved photo" in scanner
    page = (ROOT / "app" / "static" / "js" / "scan.js").read_text(encoding="utf-8")
    assert "kind: 'scanBarcode'" in page or 'kind: "scanBarcode"' in page


def test_home_screen_shortcuts_only_open_a_screen():
    """Owner, 2026-11-21: Home Screen shortcuts for the most-used parts. Each one asks the page to open a screen by name
    (KH.quickAction); the page accepts only its three names, in the iPhone app only, and saves nothing."""
    actions = CODE["KidneyHealth/Phone/QuickActions.swift"]
    assert "case scan" in actions and "case add" in actions and "case quick" in actions
    # 2026-12-19: the camera's choices too, four on the icon, all of them from Siri (Phone/AppShortcuts.swift)
    for case in ("meal", "receipt", "recipe", "pantry"):
        assert f"case {case}" in actions, case
    assert "static let onIcon: [QuickAction] = [.scan, .receipt, .recipe, .pantry]" in actions
    assert "UIApplication.shared.shortcutItems = QuickAction.onIcon.map(\\.item)" in actions
    intents = CODE["KidneyHealth/Phone/AppShortcuts.swift"]
    assert "static var openAppWhenRun: Bool { true }" in intents and "QuickActions.shared.handle(Self.action)" in intents
    assert "struct FoodShortcuts: AppShortcutsProvider" in intents
    phrases = [p for group in re.findall(r"phrases: \[(.*?)\]", intents, flags=re.S) for p in re.findall(r'"([^"]*)"', group)]
    assert len(phrases) >= 5 and all("\\(.applicationName)" in p for p in phrases), phrases  # Apple asks each phrase to name the app
    for word in ("Keychain", "URLSession", "UserDefaults", "FileManager", "request("):
        assert word not in intents, word
    assert 'window.KH.quickAction(name)' in actions and 'arguments: ["name": action.rawValue]' in actions
    for word in ("Keychain", "URLSession", "UserDefaults", "FileManager"):
        assert word not in actions, word
    assert "configuration.delegateClass = SceneDelegate.self" in CODE["KidneyHealth/KidneyHealthApp.swift"]
    assert "QuickActions.shared.run()" in CODE["KidneyHealth/WebShell/WebShellConfig.swift"]
    page = (ROOT / "app" / "static" / "js" / "main.js").read_text(encoding="utf-8")
    table = page[page.index("const QUICK_ACTIONS = {"):page.index("KH.quickAction = async")]
    assert re.findall(r"^\s+(\w+): ", table, flags=re.M) == ["add", "scan", "quick", "meal", "receipt", "recipe", "pantry"]
    assert "api." not in table and "request(" not in table  # opens screens only
    assert "DEVICE && Object.prototype.hasOwnProperty.call(QUICK_ACTIONS, name)" in page


def test_sending_to_the_server_goes_only_to_the_paired_server_with_the_keychain_token_and_logs_nothing():
    """Design note 38 step 4: the page owns the queue (js/mock/server_sync.js) and the app only carries its request. The new bridge
    kinds post only to the paired server's /push/v1/sync over HTTPS, with the token read from the Keychain, through the transport that
    sends no cookies and follows no redirect. The token never goes back to the page, and nothing is printed or logged."""
    sync = CODE["KidneyHealth/Services/ServerSync.swift"]
    assert 'case "serverInfo":' in sync and 'case "serverSyncCheck":' in sync and 'case "serverSync":' in sync
    assert "Settings.syncURL(SyncModel.shared.address)" in sync and 'url.scheme == "https"' in sync
    assert "Keychain.read(.token)" in sync and "Settings.isDeviceToken(token)" in sync
    assert "URLSessionTransport()" in sync and "URLSession(" not in sync  # the transport with no cookies and no redirects
    assert "transport.get(target.url, token: target.token)" in sync
    assert "transport.post(body, to: target.url, token: target.token)" in sync
    assert "body.count <= maxBody" in sync and "maxBody = 256 * 1024" in sync
    for word in ("print(", "NSLog", "os_log", "Logger(", "debugPrint", "dump("):
        assert word not in sync, word
    # what goes back to the page: whether it is paired and the host, or the status, the server's JSON and Retry-After; never the token
    assert set(re.findall(r'"(\w+)": ', sync)) == {"ok", "paired", "server", "error", "status", "json", "why"}
    assert 'out["retryAfter"] = wait' in sync and '"server": target.url.host' in sync
    services = CODE["KidneyHealth/Services/FoodServices.swift"]
    assert 'case "serverInfo", "serverSyncCheck", "serverSync", "serverApi":' in services and "ServerSync.answer(kind, request)" in services
    core = SWIFT["KidneyHealthCore/Sources/KidneyHealthCore/Sync.swift"]
    assert 'push.deletingLastPathComponent().appendingPathComponent("sync")' in core
    # the page asks with these kinds and never holds a token
    page = (ROOT / "app" / "static" / "js" / "mock" / "server_sync.js").read_text(encoding="utf-8")
    for kind in ("serverInfo", "serverSyncCheck", "serverSync"):
        assert f"kind: '{kind}'" in page, kind
    assert "khd_" not in page and "Authorization" not in page


def test_the_iphones_own_ai_does_narrow_tasks_and_keeps_nothing():
    """Design note 38, step 5, and note 39 §6.6: Apple's on-device model for describe a meal, lab text, meal ideas, recipes and (iOS
    27) plate and label photos only. Nothing leaves the phone and nothing
    is stored; the instructions are the server's own (ai-prompts.json, built from app/ai/prompts.py), never written twice."""
    ai = APP["KidneyHealth/Services/OnDeviceAI.swift"]
    assert ('static let tasks: Set<String> = ["parse_meal", "read_lab_report_text", "next_meal", "recipes", "read_label", "plate", "rerank", "swap",\n'
            '                                     "plan", "chat"]') in ai
    for word in ("URLSession", "UserDefaults", "FileManager.default.create", ".write(to:", "Keychain"):
        assert word not in ai, word  # no network, and no prompt or reply is kept
    assert "ai-prompts.json" in ai and "TASK_SYSTEM_PROMPT" not in ai.replace("TASK_SYSTEM_PROMPT, verbatim", "")
    code = re.sub(r"//[^\n]*", "", ai).lower()
    for word in ("insulin", "dose", "dosing", "bolus"):
        assert word not in code, word  # the model is never given a dosing task


def test_the_kitchen_scale_reads_weights_only_and_keeps_them_in_memory():
    """ROADMAP "A kitchen scale": Bluetooth only for a scale (the scales' service or a QN-KS name), asked for only when the person opens the scale panel, the
    connection let go when the page stops asking, and nothing written or sent. The page decides when the weight is steady."""
    scale = CODE["KidneyHealth/Phone/KitchenScale.swift"]
    core = CODE["KidneyHealthCore/Sources/KidneyHealthCore/KitchenScale.swift"]
    assert 'public static let service = "FFF0"' in core
    # The scan has no service filter, because a QN-KS scale may only send its name, but only a scale is taken: one that offers
    # the scales' service or is named QN-KS. Nothing about any other device is kept.
    assert "scanForPeripherals(withServices: nil)" in scale
    assert ("guard services.contains(CBUUID(string: HalfDecentScale.service)) || name.hasPrefix(QnKitchenScale.name) else { return }"
            in scale)
    assert 'public static let name = "QN-KS"' in core
    assert scale.count("CBCentralManager(") == 1 and "CBManager.authorization" in scale  # status asks for nothing
    for word in ("UserDefaults", "FileManager", "URLSession", "Keychain", "write(to", "steady"):
        assert word not in scale.split("import KidneyHealthCore", 1)[1], word
    assert "static let letGoAfter: TimeInterval = 10" in scale
    # Owner, 2026-12-18: a shared scale with no Wi-Fi bridge. iOS pauses a backgrounded app and its timers, so the app lets go
    # of the scale as it goes to the background, not 10 seconds later.
    app = APP["KidneyHealth/KidneyHealthApp.swift"]
    background = app[app.index("case .background:"):app.index("case .inactive:")]
    assert "KitchenScale.shared.stop()" in background
    services = APP["KidneyHealth/Services/FoodServices.swift"]
    assert 'case "scaleStatus", "scaleRead", "scaleTare", "scaleStop":' in services
    # On by default, with an easy switch in the page's Settings → Kitchen scales (owner, 2026-12-17), not in Keys and services.
    assert 'scaleOn = !defaults.bool(forKey: "service.kitchenScaleOff")' in services
    assert 'guard scaleOn || kind == "scaleStop" else' in services and 'case "scaleSetOn":' in services
    assert "kitchen scale" not in APP["KidneyHealth/Services/KeysView.swift"].lower()
    usage = re.findall(r'INFOPLIST_KEY_NSBluetoothAlwaysUsageDescription = "([^"]*)";', PROJECT)
    assert len(usage) == 2 and len(set(usage)) == 1 and "kitchen scale" in usage[0]
    page = (ROOT / "app" / "static" / "js" / "mock" / "scale.js").read_text(encoding="utf-8")
    for kind in ("scaleStatus", "scaleRead", "scaleTare", "scaleStop"):
        assert f"bridge('{kind}')" in page, kind


def test_location_is_one_look_while_the_app_is_open_and_stays_here():
    """Design note 68: which home the phone is at. Asked only from the person's tap, never in the background, never kept or sent."""
    place = APP["KidneyHealth/Phone/HomePlace.swift"]
    code = "\n".join(line.split("//")[0] for line in place.splitlines())
    assert "requestWhenInUseAuthorization()" in code and "requestLocation()" in code
    for never in ("requestAlwaysAuthorization", "startUpdatingLocation", "startMonitoring", "allowsBackgroundLocationUpdates",
                  "UserDefaults", "FileManager", "URLSession", "ServerSync", "print(", "Logger"):
        assert never not in code, never
    assert "CLLocationManager" not in "".join(text for name, text in APP.items() if not name.endswith("HomePlace.swift"))
    usage = re.findall(r'INFOPLIST_KEY_NSLocationWhenInUseUsageDescription = "([^"]*)";', PROJECT)
    assert len(usage) == 2 and len(set(usage)) == 1 and "Only if you turn it on" in usage[0]
    assert "NSLocationAlways" not in PROJECT
    page = (ROOT / "app" / "static" / "js" / "engine" / "home_place.js").read_text(encoding="utf-8")
    assert "kind: 'homePlace'" in page and "KH.api" not in page and "fetch(" not in page
    assert 'case "homePlace":' in APP["KidneyHealth/Services/FoodServices.swift"]


def test_the_app_looks_for_invites_without_names():
    """Design note 68: no push from the server, so the app looks. Its words are the server's (app/household_asks.py)."""
    from app import household_asks

    check = APP["KidneyHealth/Phone/InviteCheck.swift"]
    assert f'static let body = "{household_asks.ALERT_BODY}"' in check
    assert 'static let path = "/push/v1/api/household/asks/mine"' in check and '["screen": "today"]' in check
    app = APP["KidneyHealth/KidneyHealthApp.swift"]
    launch = app[app.index("didFinishLaunchingWithOptions"):app.index("Task { @MainActor in")]
    assert "InviteCheck.shared.install()" in launch  # iOS refuses it once launch has ended
    background = app[app.index("case .background:"):app.index("case .inactive:")]
    assert "InviteCheck.shared.schedule()" in background


def test_the_server_api_bridge_carries_only_its_allow_list():
    """Design note 39 §5.4, steps 3 and 4: one bridge kind, serverApi, carries the page's request to the paired server's gateway.
    The app checks the method and path against a short allow-list first (KidneyHealthCore/ServerAPI.swift): GET /push/v1/about, the
    food lookups and the AI routes. Nothing that needs the password, no keys, providers, tokens, sessions, admin, import or export.
    The token stays in the Keychain, no phone key is sent, and lab text has only the server's lab routes."""
    core = CODE["KidneyHealthCore/Sources/KidneyHealthCore/ServerAPI.swift"]
    listed = re.findall(r'Route\("(GET|POST|PUT|PATCH|DELETE)", "([^"]+)"', core)
    assert listed == [
        ("GET", "/push/v1/about"),
        ("GET", "/push/v1/api/foods/usda/search"), ("POST", "/push/v1/api/foods/usda/import"), ("POST", "/push/v1/api/foods/barcode"),
        ("GET", "/push/v1/api/foods/off/send"), ("POST", "/push/v1/api/foods/off/preview"), ("POST", "/push/v1/api/foods/off/send"),
        # connected devices on the server (owner, 2026-11-26): each company by name; never start or the way back
        ("GET", "/push/v1/api/devices"), ("POST", "/push/v1/api/devices/withings/sync"), ("POST", "/push/v1/api/devices/whoop/sync"),
        ("DELETE", "/push/v1/api/devices/withings"), ("DELETE", "/push/v1/api/devices/whoop"),
        ("GET", "/push/v1/api/activity"), ("PUT", "/push/v1/api/activity/extra"), ("PUT", "/push/v1/api/activity/more"),
        ("GET", "/push/v1/api/history"), ("GET", "/push/v1/api/history/years"), ("GET", "/push/v1/api/history/habits"), ("GET", "/push/v1/api/peptides"), ("POST", "/push/v1/api/peptides"),
        ("PUT", "/push/v1/api/peptides/schedule"), ("PUT", "/push/v1/api/peptides/{log_id}"), ("DELETE", "/push/v1/api/peptides/{log_id}"),
        ("PATCH", "/push/v1/api/me/settings"),
        ("GET", "/push/v1/api/ai/status"), ("PATCH", "/push/v1/api/me/ai"),
        ("GET", "/push/v1/api/me/ai"), ("PUT", "/push/v1/api/me/ai/route-choice"),  # the one AI switch: Auto, On device, Local, Cloud
        ("POST", "/push/v1/api/ai/consent"),
        ("POST", "/push/v1/api/ai/next-meal"), ("POST", "/push/v1/api/ai/parse-meal"), ("POST", "/push/v1/api/ai/recipes"),
        ("POST", "/push/v1/api/ai/chat"),
        ("POST", "/push/v1/api/ai/read-lab-report-text"), ("POST", "/push/v1/api/ai/read-lab-report"),
        ("POST", "/push/v1/api/vision/label"), ("POST", "/push/v1/api/vision/plate"), ("POST", "/push/v1/api/vision/recipe"),
        ("POST", "/push/v1/api/vision/menu"),
        ("POST", "/push/v1/api/vision/pantry"),  # a photo of the pantry: the server's local AI only (note 41 §8)
        ("POST", "/push/v1/api/vision/receipt"), ("POST", "/push/v1/api/ai/read-receipt-text"),  # a receipt: the same (note 53 step 4)
        # step 9: the server's recipe pages, Instacart and list app (never the list app's set-up)
        ("GET", "/push/v1/api/recipe-import"), ("POST", "/push/v1/api/recipe-import/page"), ("POST", "/push/v1/api/recipe-import/search"),
        ("POST", "/push/v1/api/ai/read-recipe"), ("POST", "/push/v1/api/ai/recipe-lines"),
        ("GET", "/push/v1/api/instacart"), ("POST", "/push/v1/api/instacart/preview"), ("POST", "/push/v1/api/instacart/send"),
        ("GET", "/push/v1/api/list-sync"), ("POST", "/push/v1/api/list-sync/preview"), ("POST", "/push/v1/api/list-sync/send"),
        # the pantry is the server's while paired; Grocy and Tandoor are used here but set up in the web app only
        ("GET", "/push/v1/api/pantry"), ("POST", "/push/v1/api/pantry"), ("PUT", "/push/v1/api/pantry/{item_id}"),
        ("DELETE", "/push/v1/api/pantry/{item_id}"), ("POST", "/push/v1/api/pantry/use"),
        ("GET", "/push/v1/api/pantry/photos"), ("GET", "/push/v1/api/pantry/photos/foods"),  # photos of its items (note 63)
        ("POST", "/push/v1/api/pantry/photos/find"),
        ("PUT", "/push/v1/api/pantry/{item_id}/photo"), ("DELETE", "/push/v1/api/pantry/{item_id}/photo"),
        ("GET", "/push/v1/api/pantry/links"),
        ("POST", "/push/v1/api/pantry/links/grocy/test"), ("POST", "/push/v1/api/pantry/links/tandoor/test"),
        ("POST", "/push/v1/api/pantry/links/grocy/import"), ("POST", "/push/v1/api/pantry/links/tandoor/on-hand"),
        # batches, preps and pots are the server's while paired (notes 43, 56 and 57)
        ("GET", "/push/v1/api/batches"),
        ("POST", "/push/v1/api/batches"),
        ("PUT", "/push/v1/api/batches/{batch_id}"),
        ("DELETE", "/push/v1/api/batches/{batch_id}"),
        ("POST", "/push/v1/api/batches/{batch_id}/serve"),
        ("GET", "/push/v1/api/preps"),
        ("POST", "/push/v1/api/preps"),
        ("PUT", "/push/v1/api/preps/{prep_id}"),
        ("DELETE", "/push/v1/api/preps/{prep_id}"),
        ("POST", "/push/v1/api/preps/{prep_id}/plan"),
        ("POST", "/push/v1/api/preps/{prep_id}/eat"),
        ("GET", "/push/v1/api/cooks"),
        ("POST", "/push/v1/api/cooks"),
        ("GET", "/push/v1/api/cooks/{cook_id}"),
        ("DELETE", "/push/v1/api/cooks/{cook_id}"),
        ("POST", "/push/v1/api/cooks/{cook_id}/items"),
        ("PUT", "/push/v1/api/cooks/{cook_id}/items/{item_id}"),
        ("DELETE", "/push/v1/api/cooks/{cook_id}/items/{item_id}"),
        ("POST", "/push/v1/api/cooks/{cook_id}/finish"),
        # the shopping lists of the household (note 58, second part)
        ("GET", "/push/v1/api/shopping-lists"),
        ("POST", "/push/v1/api/shopping-lists"),
        ("GET", "/push/v1/api/shopping-lists/suggest"),
        ("GET", "/push/v1/api/shopping-lists/{list_id}"),
        ("PATCH", "/push/v1/api/shopping-lists/{list_id}"),
        ("DELETE", "/push/v1/api/shopping-lists/{list_id}"),
        ("GET", "/push/v1/api/shopping-lists/{list_id}/again"),
        ("POST", "/push/v1/api/shopping-lists/{list_id}/items"),
        ("PATCH", "/push/v1/api/shopping-lists/{list_id}/items/{item_id}"),
        ("DELETE", "/push/v1/api/shopping-lists/{list_id}/items/{item_id}"),
        ("POST", "/push/v1/api/shopping-lists/{list_id}/clear-ticked"),
        ("POST", "/push/v1/api/shopping-lists/{list_id}/from-plan"),
        ("GET", "/push/v1/api/household/menu"),
        ("GET", "/push/v1/api/household/plan"),
        ("POST", "/push/v1/api/household/plan"),
        ("DELETE", "/push/v1/api/household/plan/{row_id}"),
        ("POST", "/push/v1/api/household/plan/cooked"),
        ("POST", "/push/v1/api/household/plan/{row_id}/eat"),
        # the household itself, its invites and its homes (note 68); never its Kitchen Wall tokens
        ("GET", "/push/v1/api/household"),
        ("POST", "/push/v1/api/household"),
        ("PUT", "/push/v1/api/household"),
        ("POST", "/push/v1/api/household/leave"),
        ("POST", "/push/v1/api/household/join"),
        ("POST", "/push/v1/api/household/invites"),
        ("DELETE", "/push/v1/api/household/invites/{invite_id}"),
        ("GET", "/push/v1/api/household/people"),
        ("POST", "/push/v1/api/household/asks"),
        ("DELETE", "/push/v1/api/household/asks/{ask_id}"),
        ("GET", "/push/v1/api/household/asks/mine"),
        ("POST", "/push/v1/api/household/asks/{ask_id}/accept"),
        ("POST", "/push/v1/api/household/asks/{ask_id}/decline"),
        ("GET", "/push/v1/api/household/homes"),
        ("POST", "/push/v1/api/household/homes"),
        ("PUT", "/push/v1/api/household/homes/{home_id}"),
        ("DELETE", "/push/v1/api/household/homes/{home_id}"),
        ("PUT", "/push/v1/api/household/homes/{home_id}/place"),
        ("DELETE", "/push/v1/api/household/homes/{home_id}/place"),
        # a logged meal offered to people in the household (note 61)
        ("GET", "/push/v1/api/household/meal-offers"),
        ("POST", "/push/v1/api/household/meal-offers"),
        ("GET", "/push/v1/api/household/meal-offers/{offer_id}/fit"),
        ("POST", "/push/v1/api/household/meal-offers/{offer_id}/add"),
        ("POST", "/push/v1/api/household/meal-offers/{offer_id}/decline"),
        # report a problem or suggest something (note 51): the person's own side only
        ("GET", "/push/v1/api/feedback"), ("POST", "/push/v1/api/feedback"), ("GET", "/push/v1/api/feedback/roadmap"),
        ("POST", "/push/v1/api/feedback/{feedback_id}/screenshots"),
        ("GET", "/push/v1/api/feedback/{feedback_id}/screenshots/{screenshot_id}"),
        ("DELETE", "/push/v1/api/feedback/{feedback_id}/screenshots/{screenshot_id}"),
        ("POST", "/push/v1/api/feedback/{feedback_id}/vote"), ("DELETE", "/push/v1/api/feedback/{feedback_id}/vote"),
        # recipes from the person's recipe app (note 42): each app by name; a recipe by its slug or number; never a link's set-up
        ("GET", "/push/v1/api/recipe-apps"),
        ("GET", "/push/v1/api/recipe-apps/mealie/recipes"), ("GET", "/push/v1/api/recipe-apps/tandoor/recipes"),
        ("GET", "/push/v1/api/recipe-apps/kitchenowl/recipes"), ("GET", "/push/v1/api/recipe-apps/grocy/recipes"),
        ("GET", "/push/v1/api/recipe-apps/mealie/recipes/{recipe_id}"), ("GET", "/push/v1/api/recipe-apps/tandoor/recipes/{recipe_id}"),
        ("GET", "/push/v1/api/recipe-apps/kitchenowl/recipes/{recipe_id}"), ("GET", "/push/v1/api/recipe-apps/grocy/recipes/{recipe_id}"),
        # the household's kitchen scale on the server's home network
        ("GET", "/push/v1/api/scale"), ("POST", "/push/v1/api/scale/claim"), ("POST", "/push/v1/api/scale/release"),
        ("POST", "/push/v1/api/scale/tare"),
        ("GET", "/push/v1/changes"), ("POST", "/push/v1/changes"), ("POST", "/push/v1/match"),
        # step 8: the profile, targets, account settings and food preferences the server owns; a food by its id or by the search
        ("GET", "/push/v1/api/profile"), ("PUT", "/push/v1/api/profile"), ("GET", "/push/v1/api/me/settings"),
        ("GET", "/push/v1/api/guidance/preferences"), ("PUT", "/push/v1/api/guidance/preferences/{food_id}"),
        ("DELETE", "/push/v1/api/guidance/preferences/{food_id}"),
        ("GET", "/push/v1/api/foods"), ("GET", "/push/v1/api/foods/{food_id}"),
        ("GET", "/push/v1/api/foods/checks"), ("PUT", "/push/v1/api/foods/checks/{gtin}"),
        # the Care team's notes and suggestions for the person (owner, 2026-11-26); never sharing itself
        ("GET", "/push/v1/api/me/notes"), ("POST", "/push/v1/api/me/notes/{note_id}/read"), ("DELETE", "/push/v1/api/me/notes/{note_id}"),
        ("POST", "/push/v1/api/me/notes/{note_id}/replies"), ("PUT", "/push/v1/api/me/notes/{note_id}/replies/{reply_id}"),
        ("DELETE", "/push/v1/api/me/notes/{note_id}/replies/{reply_id}"),
        ("GET", "/push/v1/api/me/suggestions"), ("POST", "/push/v1/api/me/suggestions/{suggestion_id}/accept"),
        ("POST", "/push/v1/api/me/suggestions/{suggestion_id}/decline"),
    ]
    # a path placeholder is a row's id: digits only, matched segment by segment
    ids = re.search(r"idSegments: Set<Substring> = \[([^\]]+)\]", core)
    assert ids and re.findall(r'"\{(\w+)\}"', ids[1]) == ["food_id", "note_id", "reply_id", "suggestion_id", "item_id", "feedback_id", "screenshot_id", "batch_id", "prep_id", "cook_id", "row_id", "offer_id", "log_id",
                                                             "invite_id", "ask_id", "home_id", "list_id", "gtin"]
    assert 'if Route.idSegments.contains(w)' in core and '$0.matches(plain)' in core
    # a recipe's id in the person's recipe app is a Mealie slug or a number: letters, digits, - and _, at most 100
    assert 'slugSegments: Set<Substring> = ["{recipe_id}"]' in core and "(1...100).contains(g.count)" in core
    assert set(re.findall(r"\{[a-z_]+\}", "".join(p for _, p in listed))) == {"{food_id}", "{note_id}", "{reply_id}", "{suggestion_id}", "{item_id}",
                                                                              "{recipe_id}", "{feedback_id}", "{screenshot_id}", "{batch_id}", "{prep_id}", "{cook_id}", "{row_id}", "{offer_id}", "{log_id}",
                                                                              "{invite_id}", "{ask_id}", "{home_id}", "{list_id}", "{gtin}"}
    from app.recipe_apps import RECIPE_ID

    assert RECIPE_ID == r"^[A-Za-z0-9_-]{1,100}$"  # the server's own rule for the same segment
    for app_name in ("mealie", "tandoor", "kitchenowl", "grocy"):
        assert f'Route("GET", "/push/v1/api/recipe-apps/{app_name}/recipes", query: ["q"])' in core
    # the notes take only their page; marking one read sends the version shown (If-Match), which the bridge carries as it is
    assert 'Route("GET", "/push/v1/api/me/notes", query: ["before", "limit"])' in core
    for _, path in listed:
        assert "/shares" not in path and "/shared" not in path, path  # sharing itself stays in the web app
    # sync both ways (note 39 steps 6 and 7): the feed takes only its cursor and page size
    assert 'Route("GET", "/push/v1/changes", query: ["after", "limit"])' in core
    # every route the app carries through the gateway is on the server's own gateway list (app/app_gateway.py)
    from app.app_gateway import ALLOWED

    for method, path in listed[1:]:
        if path.startswith("/push/v1/api/"):
            api = "/api" + path.removeprefix("/push/v1/api")
            api = re.sub(r"^/api/devices/(withings|whoop)", "/api/devices/{provider_id}", api)  # the app names each company
            api = re.sub(r"^/api/pantry/links/(grocy|tandoor)/test$", "/api/pantry/links/{app}/test", api)  # and each app
            api = re.sub(r"^/api/recipe-apps/(mealie|tandoor|kitchenowl|grocy)/", "/api/recipe-apps/{app}/", api)
            assert (method, api) in ALLOWED, (method, path)
    for _, path in listed:
        for word in ("/admin", "/auth", "/tokens", "/sessions", "/provider", "/me/import", "/export", "/keys", "delete", "transcribe"):
            assert word not in path, path
    # a settings route takes only its own key; the person's AI switch only opt_in
    assert ('bodyKeys: ["food.off_consent", "user.units.labs", "user.units.weight", "user.units.height", "body.weight_alarm", "body.bp_goal", '
            '"guidance"]' in core)
    from app.app_gateway import BODY_KEYS

    assert BODY_KEYS[("PATCH", "/api/me/settings")] == {"food.off_consent", "user.units.labs", "user.units.weight", "user.units.height",
                                                       "body.weight_alarm", "body.bp_goal", "guidance"}  # the app and the server agree
    assert 'Route("PATCH", "/push/v1/api/me/ai", bodyKeys: ["opt_in"])' in core
    # photos go only to the server's photo routes; the pantry's, like the lab report's, is read by its local AI only
    # the label route also takes a side: the front of a pack (design note 45); label, plate, recipe and menu take ai ("Try another AI"),
    # and so do meal ideas, describe a meal, recipes and Ask
    assert re.findall(r'Route\("POST", "([^"]+)", query: \["dry_run"(?:, "side")?(?:, "ai")?(?:, "note")?\], photo: true\)', core) == [
        "/push/v1/api/ai/read-lab-report", "/push/v1/api/vision/label", "/push/v1/api/vision/plate", "/push/v1/api/vision/recipe",
        "/push/v1/api/vision/menu", "/push/v1/api/vision/pantry", "/push/v1/api/vision/receipt"]
    assert core.count('"ai"') == 10 and 'query: ["dry_run", "ai"], photo: true)' in core
    # a plate photo also takes the person's note about the meal (owner, 2026-12-20: "describe plate")
    assert core.count('"note"') == 1 and 'Route("POST", "/push/v1/api/vision/plate", query: ["dry_run", "ai", "note"], photo: true)' in core
    assert core.count('"side"') == 1 and 'Route("POST", "/push/v1/api/vision/label", query: ["dry_run", "side", "ai"], photo: true)' in core
    sync = CODE["KidneyHealth/Services/ServerSync.swift"]
    assert 'case "serverApi":' in sync
    assert 'ServerAPI.route(method: method, path: path) else { return ["error": "refused"] }' in sync
    assert "found.route.allows(object)" in sync and "data.starts(with: [0xFF, 0xD8])" in sync
    assert "ServerAPI.url(SyncModel.shared.address, route: found.route, query: found.query)" in sync
    assert "Keychain.read(.token)" in sync and "usdaKey" not in sync  # the phone's own keys never go to the server
    assert "apiTransport.send(method, to: url" in sync and "URLSessionTransport(session: URLSessionTransport.makeSession(" in sync
    for word in ("print(", "NSLog", "os_log", "Logger(", "debugPrint", "dump("):
        assert word not in sync, word
    # the pairing screen tells the two kinds of token apart, from about
    model = CODE["KidneyHealth/SyncModel.swift"]
    assert "ServerAPI.url(address, route: ServerAPI.about)" in model and "ServerAPI.tokenKind(reply)" in model
    assert "if let kind = model.tokenKindText" in CODE["KidneyHealth/ContentView.swift"]
    assert "tokenKind == .bothWays" in CODE["KidneyHealth/Services/KeysView.swift"]
    # the page asks with this kind, holds no token, and sends lab text only to the lab route
    page = (ROOT / "app" / "static" / "js" / "mock" / "server_api.js").read_text(encoding="utf-8")
    assert "kind: 'serverApi'" in page and "khd_" not in page and "Authorization" not in page
    ai = (ROOT / "app" / "static" / "js" / "mock" / "ai.js").read_text(encoding="utf-8")
    assert ai.count("'/api/ai/read-lab-report-text") == 1 and "{ body: { text: body.text, page } }" in ai


def test_allowing_health_shows_what_happened_under_the_button():
    """Owner, 2026-12-17: the button "seems to do nothing". Apple shows its Health sheet only once; the note says so."""
    view = CODE["KidneyHealth/ContentView.swift"]
    button = view[view.index('Button("Allow weight and blood pressure")'):view.index('Text("Apple Health")')]
    assert "if let note = model.healthNote" in button
    model = CODE["KidneyHealth/SyncModel.swift"]
    assert "healthNote = Self.healthNoteText(askedBefore: askedBefore, phone: phoneStatus)" in model


def test_every_query_the_page_sends_to_the_servers_scale_is_on_the_iphones_list():
    """Owner, 2026-12-17: the paired iPhone said "The scale could not be reached". The page asked `/api/scale?live=true` (and
    `?scale=` with several scales) but the app's list carried the scale routes with no query, so it refused every read."""
    api = (IOS / "KidneyHealthCore/Sources/KidneyHealthCore/ServerAPI.swift").read_text(encoding="utf-8")
    assert 'Route("GET", "/push/v1/api/scale", query: ["live", "scale"]),' in api
    for action in ("claim", "release", "tare"):
        assert f'Route("POST", "/push/v1/api/scale/{action}", query: ["scale"]),' in api
    mock = (ROOT / "app/static/js/mock/scale.js").read_text(encoding="utf-8")
    sent = set(re.findall(r"[?&](\w+)=", "".join(re.findall(r"'/api/scale[^']*'|`[^`]*scale=[^`]*`", mock))))
    assert sent == {"live", "scale"}, sent


def test_the_iphones_list_has_every_route_of_the_gateway_and_sends_the_rows_id():
    """Owner, 2026-12-22: saving a pantry item on the iPhone said "item_id: Input should be a valid integer". The app sent the list's
    ``{item_id}`` in place of the id. A menu photo was refused, because the gateway had its route and the app's list did not."""
    from app.app_gateway import ALLOWED

    api = (IOS / "KidneyHealthCore/Sources/KidneyHealthCore/ServerAPI.swift").read_text(encoding="utf-8")
    listed = {(m, p) for m, p in re.findall(r'Route\("([A-Z]+)", "/push/v1(/api[^"]*)"', api)}
    # Not used from the phone's page: taking back a consent and voice are the web app's.
    unused = {("DELETE", "/api/ai/consent/{provider_id}"), ("POST", "/api/ai/transcribe")}
    for method, path in ALLOWED - unused:
        # The app names each company and recipe app in place of {provider_id} and {app}.
        pattern = re.compile(re.escape(path).replace(r"\{provider_id\}", "[a-z]+").replace(r"\{app\}", "[a-z]+"))
        assert any(m == method and pattern.fullmatch(p) for m, p in listed), (method, path)
    assert "return (Route(found.method, plain," in api
    for route in ("ai/next-meal", "ai/parse-meal", "ai/recipes", "ai/chat"):
        assert f'Route("POST", "/push/v1/api/{route}", query: ["dry_run", "ai"]),' in api
    # A delete and "Sync now" have no body, and go.
    sync = (IOS / "KidneyHealth/Services/ServerSync.swift").read_text(encoding="utf-8")
    assert "} else if found.route.photo || found.route.bodyKeys != nil {" in sync
