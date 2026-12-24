Status: complete

# Second full audit, 2026-12-24 (both apps, version 0.32.0)

The first audit ([audit-2026-12-24-full.md](audit-2026-12-24-full.md)) covered 0.31.0. The owner asked for another once the whole
roadmap was in. This one covers what came after it: Ask without a server, iCloud sync, replies to coach notes, note alerts, food swaps
and Feed Me on Apple TV. It looks most at how they work together.

## Found and fixed

| App | Problem | Fix |
|---|---|---|
| Feed Me | Sentences such as "You left Lee's Health coach" and "End your whole Health coach" | New wording rules in `js/core.js` (`TEAM_WORDS`), checked by `tests/js/health_coach_words.mjs` |
| Feed Me | `tools/e2e/sharing.py` still looked for potassium and "Care team" | It uses HbA1c and "health coach" now |
| Kidney Health | Nothing broken found | The wording rules are in the shared file and change nothing here |

## Checked

| What | Kidney Health | Feed Me |
|---|---|---|
| Every screen and button at phone, iPad and desktop size, with a server | clean | clean, with all pieces joined |
| The demo with no server | clean | clean, with all pieces joined |
| No connection, 320 to 820 px wide | clean | clean, with all pieces joined |
| Broken requests to every API route | 4,248, no server error | 4,320, no server error, Apple TV routes included |
| The iPhone app's page with no server, on two devices sharing a stand-in iCloud | clean | clean |
| Sharing, coach notes and replies in a browser | 89 and 42 checks passed | 89 and 42 checks passed |
| An Apple TV against a real server: pair, read, lead from a phone, remove | not in this app | works; the TV's token opens nothing but recipes |

The shared iCloud test logs a food, saves a meal, plans a meal prep container and changes a setting on one device, then reads them on the
other. A rename and a delete on the second device come back to the first, and the prep counts its containers right. No weight, blood
pressure, symptom or "No grapefruit" was in what was sent.

Read line by line: `note_alerts.py`, the replies in `care_notes.py`, the swaps in `care_suggestions.py`, `mail.py`, `icloud_sync.js`,
the gateway additions.

## Not checked

* A real Apple TV, a real iCloud account, a real email and a real notification.
* Live answers from any AI, and Apple's AI on a device.
* A real camera, barcode scanner and Bluetooth scale.
* The lab itself.
* The browser walks `journey`, `ask`, `prefs`, `recipes_ai`, `route_choice`, `fallback` and `device_mode` in `tools/e2e` still expect
  older screens. They need updating.
