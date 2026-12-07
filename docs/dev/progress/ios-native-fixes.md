# ios-native-fixes progress

Status: complete

Role: fix the native iPhone code after a read-only review (8 items). Own paths: `ios/**`, `tests/test_ios_native_fixes.py`
(new), `tests/test_ios_app.py`, this note; one hunk of CHANGELOG `## Unreleased`; doc lines in ios/README.md, ARCHITECTURE
"Device mode", handbook `app/install.md` / `app/privacy.md`.

No Swift on this machine: Swift compiles only in CI. Pin each fix with pytest reading the Swift.
Check: `python -m pytest -q tests/test_ios_app.py tests/test_ios_native_fixes.py tests/test_phone_*.py tests/test_handbook_in_app.py tests/test_device_mode.py`

## Contract with perf-page (page side, app/static/js/mock/persist.js)

The app accepts all of these, so the page may pick any:
* start over: `window.webkit.messageHandlers.phone.postMessage('startOver')` (or `{kind: 'startOver'}`), or the bridge
  `{kind: 'startOver'}` → `{ok: true}`. The app then sets the current safety copy aside as
  "Kidney Health safety copy before start over <date>.json", forgets where Health got to for the phone log (phoneAnchors,
  phoneSince), and offers to remove its keys.
* safety copy: `safetyCopy.postMessage(text)` as now, or `{text, reason: 'start_over'}`. The handler now has a reply:
  `{ok: true}` or `{ok: false, error: 'too_large' | 'not_export' | 'write_failed', message}`. The page may ignore it.

## Decisions

* Health deletions (item 7): not sent. HKDeletedObject carries only the sample's UUID; the log's source_key is a hash of
  time, value and source, and the page has no delete-by-source-key route. Documented as a limit instead.
* Reinstall: Keychain items survive an uninstall. On a launch whose app UserDefaults domain is empty (a fresh install) and
  with protected data available, every Keychain item of the app's service is deleted; an upgrade (domain not empty) only
  gets the marker.

## Done (first checkpoint; verified by pytest reading the Swift, no Swift compiler here)

1. Start over: `phone` 'startOver' / {kind}, bridge `startOver` → `SafetyCopy.startingOver()` → `WebShellConfig.startedOver()` →
   `SyncModel.startedOver()` (phoneAnchors, phoneSince, phoneGeneration, ask to remove keys). `removeEveryKey()`; button in
   ContentView; alert in RootView. `FreshInstall.check` in AppDelegate. `Keychain.deleteAll`, `Keychain.keys`.
2. Safety copy: `SafetyCopyHandler` (reply), serial queue, `(previous)` hard link, set aside before an empty log, 256 MB,
   problem in ContentView. Rules in Core `SafetyCopy.swift` + `SafetyCopyTests.swift`.
3. AppLock: `.inactive` cover, `LockCover` window above alerts, `unlocking` flag, passcode removed → off + alert.
4. `WebShell/Presenter.swift` (wait for moving screens, check shown, 3 s limit) used by scanner, dictation (mic after the sheet
   shows), Devices server page, help pages, share sheet. Camera access asked first.
5. `Sync.describePhone` (Core, tested); LocalLog passes page refusals as 400 with the page's words.
6. `phoneAgain` / `sendAgain` loops; `BackgroundTime` around the Health wake and the safety copy write.
7. Deletions documented (README, ContentView footer, handbook install.md).
8. Keychain.save: SecItemUpdate then SecItemAdd. OnDeviceAI: GenerationError .guardrailViolation/.refusal → "refused".
   Export temp file removed after the share sheet; old exports folder cleared.
Docs: ios/README.md, ARCHITECTURE device mode, handbook install.md/privacy.md, CHANGELOG Fixed. Shared files committed
hunk-only with `scratchpad/iosfix/shared_commit.py` (temp index; edits recorded in `scratchpad/iosfix/edits.json`).

Follow-up: launch check wrapped in `MainActor.assumeIsolated` (as LocalReminders' install); `SafetyCopy.save` no longer
shadows a local with `guard let` (Swift may refuse that).

perf-page's `restart()` posts `phone.postMessage('startOver')` after writing the new record, and makes no copy of the empty
log until the first change: the app then sets the last copy aside as "before start over", and the next change writes a new copy.

## Only a real iPhone can confirm

* Start over: the alert, Remove (Withings/Whoop revoke too), and the next Health sync adding the last three months again.
* Reinstall: delete and install again, no token or keys; a TestFlight update keeps them.
* Files app: "(previous)" and "before start over <date>" copies; a large log written without the screen stalling.
* Lock: app switcher picture covered; settings sheet, server page and help pages covered; one Face ID question; Control Center
  or a notification banner does not ask again; removing the passcode turns the lock off with the alert.
* Native screens right after closing a sheet: scanner, dictation, server page show or answer busy; camera question on first scan.
* A Health wake in the background finishing its round (background time).
* The on-device AI's GenerationError case names compile with Xcode 27 (CI) and a refusal shows as one.
