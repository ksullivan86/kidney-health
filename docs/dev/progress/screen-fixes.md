Status: complete

# screen-fixes progress


Task: ten device-mode (iPhone app) screen fixes from the browser walk.

## Done (verified)
1. Delete my account: `dataBlock` in settings.js returns a one-line pointer (`#set-delete-device`) in device mode.
3. Account: `hasLocalPassword()` is false in device mode (password, email, two-step, passkeys, OIDC gone); activity list and
   username/role/sign-in rows hidden; name hint without "admin". mock/auth.js `_audit` writes `ip_prefix: null` in device mode.
4. This device: `KH.mock.serverApi.pairedHost()` (new, server_api.js); "This app" line (`#set-device-where`) and "Your server" row use it.
5. Wording: `data-device-text` in index.html (Profile hint, Settings card, scan sub-line, lab photo sentence) swapped in main.js
   init; About, dataSources, Food data (no in-page key widget, OFF hint, no demo note) and scan.js OFF consent panel check DEVICE.
6. Lab photo sentence (device): "This iPhone's own AI ... or the AI on your own network when your server is paired. A lab report never goes to a company's AI."
7. guidance.js: no `null` appended (everywhere).
8. devices.js statusText no longer starts "Connected." (everywhere; the pill says it). tests/test_connected_devices_ui.py updated.
9. Focus: welcome Start → Today tab; Labs Back → Profile tab (focusTab); quickAction add → #food-search.
10. sr-only status lines no longer repeat the visible sentence (What fits, Plan the rest of my day, scan problems say the title).

11. (coordinator) An open Ask screen now turns on after the first both-ways sync: main.js subscribes to serverChanges and calls
    `KH.views.ask.refreshTab()` when `active()` or `_serverChanges.first` changes. Check: ask_walk in tools/e2e/device_mode.py
    (fails without the fix, 196 passed with it); pin in tests/test_device_screen_fixes.py.

## "2 eggs" finding (not changed)
The on-device AI gives `search: 'egg'`. Food search (server `app/foods.py search_rank` and its twin in `js/mock/foods.js`)
ranks every name starting with "egg" as 0 and breaks ties by name, so "Egg noodles", "Egg roll", "Egg substitute" sort before
"Egg, hard-boiled" (a space sorts before a comma) and the judge keeps the top 3. "eggs" matches nothing. A fix means changing
search ranking for everyone (e.g. prefer a name whose first word is exactly the query, followed by a comma or the end), with
server + JS + parity vectors; not small, so left for a decision.

## Checks
- `node tests/js/run_vectors.mjs`, `node tests/js/device_mode.mjs` (96 checks)
- pytest: tests/test_device_screen_fixes.py, test_device_mode, test_device_ui, test_settings_ui, test_connected_devices_ui,
  test_guidance_ui, test_plan_days_ui, test_scan_late_reply, test_two_step_ui, test_passkeys_ui, test_oidc_ui, etc. pass.
  test_demo_local_ui fails on persist.js (sync-loop's work in progress, not mine).
- `python tools/e2e/device_mode.py --out <scratch>`: 195 passed.

Commits: 1d8360b (items 7-10 part), 2437c98 (1, 3-6, 9, tests, handbook). ARCHITECTURE.md and CHANGELOG.md hunks go in with or after the sync-loop commit (both agents edit those files).
