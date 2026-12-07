"""Fixes from a review of the iPhone app's native code (start over, the safety copy, the lock, native screens, the phone log's
status, Health wakes, the Keychain). The app compiles only on a Mac in CI, so these checks read the Swift as text and run with
every pytest. The pure rules are also tested in Swift (ios/KidneyHealthCore/Tests: SafetyCopyTests, SyncTests)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IOS = ROOT / "ios"
SWIFT = {p.relative_to(IOS).as_posix(): p.read_text(encoding="utf-8") for p in sorted(IOS.rglob("*.swift")) if ".build" not in p.parts}
CODE = {name: re.sub(r"//[^\n]*", "", text) for name, text in SWIFT.items()}


def app(name: str) -> str:
    return CODE[f"KidneyHealth/{name}"]


def body(text: str, start: str) -> str:
    """The text of one function: from `start` to the next line that starts a declaration at the same depth."""
    at = text.index(start)
    indent = text[text.rindex("\n", 0, at) + 1:at]
    end = re.compile(rf"\n{indent}(?:@MainActor |private |static |fileprivate |nonisolated )*(?:func|var|let|init|enum|struct|final class|\}})")
    found = end.search(text, at + len(start))
    return text[at:found.start() if found else len(text)]


# --------------------------------------------------------------------------- start over and reinstall


def test_start_over_forgets_where_the_phone_log_got_to_in_health():
    view = app("WebShell/WebAppView.swift")
    assert 'guard message.name == "phone" else { return }' in view
    assert 'if name == "startOver" { MainActor.assumeIsolated { SafetyCopy.startingOver() } }' in view
    assert '(message.body as? [String: Any])?["kind"] as? String' in view  # {kind: 'startOver'} too
    assert 'case "startOver":' in app("Services/FoodServices.swift")  # and through the bridge
    assert "WebShellConfig.startedOver()" in body(view, "@MainActor static func startingOver()")
    assert "@MainActor static func startedOver() { SyncModel.shared.startedOver() }" in app("WebShell/WebShellConfig.swift")
    model = app("SyncModel.swift")
    started = body(model, "func startedOver()")
    assert "Keychain.delete(.phoneAnchors)" in started and "defaults.removeObject(forKey: Key.phoneSince)" in started
    assert "phoneGeneration &+= 1" in started and "if phoneSyncing { phoneAgain = true }" in started
    # a sync into the old log keeps no place in Health for the new one
    rounds = body(model, "private func phoneRounds(")
    assert rounds.index("guard generation == phoneGeneration else { return }") < rounds.index("Keychain.save(keep, as: .phoneAnchors)")
    # the next sync sends the history again and the page skips what it already has by its source key
    page = (ROOT / "app" / "static" / "js" / "mock" / "body.js").read_text(encoding="utf-8")
    assert page.count("if (known.has(data.source_key)") == 2


def test_start_over_offers_to_remove_the_token_and_every_key():
    model = app("SyncModel.swift")
    assert "askToRemoveKeys = Keychain.keys.contains { Keychain.read($0) != nil }" in model
    remove = body(model, "func removeEveryKey() async")
    for step in ("Devices.shared.removeApp(company)", "FoodServices.shared.removeUsdaKey()", "OwnAI.shared.remove()", "removeToken()",
                 "Keychain.deleteAll()"):
        assert step in remove, step
    keychain = app("Keychain.swift")
    assert "static let keys: [Item] = [.token, .usdaKey, .ownAIKey, .withingsApp, .whoopApp, .withingsTokens, .whoopTokens]" in keychain
    assert "kSecAttrService as String: service]" in body(keychain, "static func deleteAll()")
    root = app("KidneyHealthApp.swift")
    assert 'isPresented: $model.askToRemoveKeys' in root and "await model.removeEveryKey()" in root
    view = app("ContentView.swift")
    assert 'Button("Remove the token and every key", role: .destructive) { removingKeys = true }' in view
    assert view.index('.alert("Pair with') < view.index('.alert("Remove the token and every key?"')  # asked first, then removed


def test_a_reinstall_starts_without_the_old_installs_keys():
    keychain = app("Keychain.swift")
    check = body(keychain, "static func check(")
    assert "defaults.persistentDomain(forName: $0)" in check
    assert check.index("guard earlier.isEmpty else { return false }") < check.index("Keychain.deleteAll()")
    root = app("KidneyHealthApp.swift")
    launch = root[root.index("didFinishLaunchingWithOptions"):]
    assert launch.index("if application.isProtectedDataAvailable { FreshInstall.check() }") < launch.index("LocalReminders.shared.install()")


# --------------------------------------------------------------------------- the safety copy


def test_the_safety_copy_is_written_off_the_main_thread_and_answers_the_page():
    view = app("WebShell/WebAppView.swift")
    assert 'addScriptMessageHandler(SafetyCopyHandler(), contentWorld: .page, name: "safetyCopy")' in view
    assert 'removeScriptMessageHandler(forName: "safetyCopy", contentWorld: .page)' in view
    assert "message.frameInfo.securityOrigin.protocol == WebShellConfig.scheme" in body(view, "func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) async")
    save = body(view, "@MainActor static func save(")
    assert "queue.async { next.resume(returning: store(" in save and 'BackgroundTime.begin("Safety copy")' in save
    assert 'let startOver = object?["reason"] as? String == "start_over"' in save
    assert "64 * 1024 * 1024" not in view  # a large log is no longer dropped quietly
    answer = body(view, "@MainActor private static func answer(")
    assert '["ok": false, "error": code, "message": message]' in answer and "UserDefaults.standard.set(message, forKey: problemKey)" in answer
    assert "if let problem = SafetyCopy.problem {" in app("ContentView.swift")


def test_the_safety_copy_keeps_the_one_before_and_never_loses_data():
    view = app("WebShell/WebAppView.swift")
    store = body(view, "static func store(")
    assert "case .setAsideThenWrite:\n            guard setAside(startOver: startOver, now: now) else { return .refused(\"write_failed\") }" in store
    assert "case .write:\n            keepPrevious()" in store
    assert "[.atomic, .completeFileProtectionUntilFirstUserAuthentication]" in store
    assert "try manager.linkItem(at: fileURL, to: previousURL)" in body(view, "private static func keepPrevious()")
    assert "try manager.moveItem(at: fileURL, to: target)" in body(view, "static func setAside(")
    assert "typealias CopyRules = SafetyCopyRules" in app("WebShell/WebShellConfig.swift")  # the shell stays product-neutral
    rules = CODE["KidneyHealthCore/Sources/KidneyHealthCore/SafetyCopy.swift"]
    assert "if new == .empty, old == .hasData { return .setAsideThenWrite }" in rules
    assert "public static let maxBytes = 256 * 1024 * 1024" in rules
    # every list of the export that holds the person's data, and nothing an empty log has
    keys = re.search(r"dataKeys = \[([^\]]*)\]", rules).group(1)
    listed = set(re.findall(r'"(\w+)"', keys))
    export = (ROOT / "app" / "static" / "js" / "mock" / "export.js").read_text(encoding="utf-8")
    for key in listed:
        assert re.search(rf"\b{key}\b", export), key
    assert {"log_entries", "weights", "blood_pressures", "lab_results", "custom_foods", "meal_templates"} <= listed
    assert not {"activity", "builtin_foods", "settings", "profile"} & listed


# --------------------------------------------------------------------------- the lock


def test_the_lock_covers_the_app_switcher_and_every_sheet():
    root = app("KidneyHealthApp.swift")
    assert "case .inactive: lock.coverIfEnabled()" in root and "case .background: lock.lockIfEnabled()" in root
    assert ".overlay { if lock.locked" not in root  # the cover is a window of its own now
    lock = app("Phone/AppLock.swift")
    assert "UIWindow.Level(rawValue: UIWindow.Level.alert.rawValue + 1)" in lock
    assert "LockCover.shared.update(show: locked || covered, lock: self)" in lock
    assert "makeKey" not in lock  # shown, never key: the app's screens keep presenting as before


def test_unlocking_asks_once_and_a_removed_passcode_turns_the_lock_off():
    lock = app("Phone/AppLock.swift")
    unlock = body(lock, "func unlock() async")
    assert "guard locked, !unlocking else { return }" in unlock and "unlocking = true" in unlock
    gone = unlock[unlock.index("guard available else {"):unlock.index("unlocking = true")]
    assert "enabled = false" in gone and "locked = false" in gone and "turnedOff = true" in gone
    assert 'isPresented: $lock.turnedOff' in app("KidneyHealthApp.swift") and "Text(AppLock.noPasscodeOff)" in app("KidneyHealthApp.swift")


# --------------------------------------------------------------------------- native screens


def test_native_screens_wait_for_a_closing_screen_and_answer_busy_when_they_do_not_show():
    presenter = app("WebShell/Presenter.swift")
    assert "current.isBeingDismissed || current.isBeingPresented" in presenter
    assert "shown.answer(controller.presentingViewController != nil)" in presenter  # checked after presenting, and on a time limit
    assert "UInt64(showSeconds * 1_000_000_000)" in presenter
    for name in ("Phone/BarcodeScanner.swift", "Phone/Dictation.swift", "Services/Devices.swift", "WebShell/HelpPages.swift",
                 "WebShell/WebAppView.swift"):
        text = app(name)
        assert "Presenter.present(" in text, name
        assert re.search(r"\btop\.present\(", text) is None, name
        assert "topController" not in text, name
    scanner = app("Phone/BarcodeScanner.swift")
    assert "self.finish(Self.busy)" in scanner and '"error": "busy"' in scanner
    assert "await AVCaptureDevice.requestAccess(for: .video)" in scanner  # camera access asked before the scanner
    devices = app("Services/Devices.swift")
    assert 'guard await Presenter.present(page) else {' in devices and "pageOpen = false" in devices


def test_dictation_starts_the_microphone_only_once_its_sheet_shows():
    dictation = app("Phone/Dictation.swift")
    asked = body(dictation, "func dictate() async")
    assert asked.index("await Presenter.present(host)") < asked.index("try self.start(recognizer)")
    assert '"error": "busy"' in asked[asked.index("await Presenter.present(host)"):]
    assert "guard self.continuation != nil, !self.stopping else { return }" in asked


# --------------------------------------------------------------------------- the phone log and Health wakes


def test_a_page_that_refused_the_rows_is_never_up_to_date():
    local = app("Phone/LocalLog.swift")
    assert "return HTTPReply(status: 400, body: detail)" in local
    assert "setPhoneStatus(Sync.describePhone(total))" in app("SyncModel.swift")
    assert '"Up to date with Health."' not in app("SyncModel.swift")
    core = CODE["KidneyHealthCore/Sources/KidneyHealthCore/Sync.swift"]
    phone = body(core, "public static func describePhone(")
    assert phone.count("Up to date") == 1 and phone.index("case .done:") < phone.index("Up to date")


def test_a_health_wake_during_a_sync_runs_it_again_with_time_to_finish():
    model = app("SyncModel.swift")
    for flag, run in (("phoneAgain", "await phoneRounds(health)"), ("sendAgain", "await sendRounds()")):
        assert f"{flag} = true\n            return" in model, flag
        assert re.search(rf"repeat \{{\n\s+{flag} = false\n\s+{re.escape(run)}\n\s+\}} while {flag}", model), flag
    observe = body(model, "func startObserving()")
    assert observe.index('BackgroundTime.begin("Apple Health")') < observe.index("syncNow()") < observe.index("await time.end()")
    assert "beginBackgroundTask(withName: name)" in app("WebShell/Presenter.swift")


def test_deleting_a_reading_in_health_is_said_to_stay_in_the_phone_log():
    # HealthKit tells only a deleted sample's UUID; the log's source key is built from the time, value and source, so a deletion
    # cannot be matched. The app and the docs say so instead.
    assert "deletedObjects" not in app("HealthSource.swift")
    assert "A reading you delete or change in Health stays in the log on this phone" in SWIFT["KidneyHealth/ContentView.swift"]
    readme = (IOS / "README.md").read_text(encoding="utf-8")
    assert "stays in the log on the phone" in readme
    install = (ROOT / "handbook" / "docs" / "app" / "install.md").read_text(encoding="utf-8")
    assert "delete or change in Health stays in the log on the phone" in install


# --------------------------------------------------------------------------- the Keychain, the AI, exports


def test_a_failed_keychain_save_keeps_the_old_value():
    save = body(app("Keychain.swift"), "static func save(")
    assert "delete(item)" not in save
    assert save.index("SecItemUpdate(") < save.index("guard updated == errSecItemNotFound") < save.index("SecItemAdd(")
    assert save.count("kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly") == 2


def test_a_refusal_of_the_iphones_own_ai_is_a_refusal_for_the_page():
    ai = app("Services/OnDeviceAI.swift")
    assert "catch let error as LanguageModelSession.GenerationError" in ai
    assert 'case .guardrailViolation, .refusal:' in ai and 'return problem("refused",' in ai
    page = (ROOT / "app" / "static" / "js" / "mock" / "ai.js").read_text(encoding="utf-8")
    assert "if (code === 'refused')" in page


def test_an_export_leaves_no_file_behind():
    view = app("WebShell/WebAppView.swift")
    share = body(view, "@MainActor static func present(file: URL)")
    assert "completionWithItemsHandler = { _, _, _, _ in try? FileManager.default.removeItem(at: file) }" in share
    assert "if !(await Presenter.present(sheet)) { try? FileManager.default.removeItem(at: file) }" in share
    assert "if downloads.isEmpty { try? FileManager.default.removeItem(at: folder) }" in view
