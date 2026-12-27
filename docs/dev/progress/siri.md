Status: complete (Siri, hands free; released as 0.52.0 in both apps; design note 67). Left: a real voice on a real iPhone.

Branch `claude/project-thread-oxd7zc`, built on `claude/active-targets` (0.44.0). Kidney Health first, then Feed Me.

## Done
* Page rules: `js/engine/voice.js`, `js/mock/voice.js`; `node --test tests/js/voice.test.mjs`.
* iPhone side: `Phone/VoiceTalk.swift`, `VoiceIntents.swift`, `AppShortcuts.swift`, `WebPage` in `WebShell/WebAppView.swift`.
* Settings → Siri (`js/views/siri.js`), page help, handbook, privacy, ARCHITECTURE, design note 67.

## Next
* Swift compiles only in CI (ios-app job): fix what it finds. `ios/KidneyHealthTests/VoiceTests.swift` runs in its simulator.
* Port to Feed Me. The thread that owns releases sets the version numbers and merges.

## Decisions
* `KH.rules.isToReach` decides which one number Today and Siri show.
* No rules in Swift; one page only, since two pages saving one log would conflict.
* The CHANGELOG entry sits under "Unreleased" until the release gives it a number.
