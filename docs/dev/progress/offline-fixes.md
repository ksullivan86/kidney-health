Status: complete

# offline-fixes

Role: fix the offline audit's defects in `app/static/js/offline.js` and `app/static/js/views/auth.js` (plus small hunks
elsewhere). Audit scripts: `/tmp/claude-0/s/432961145547/scratchpad/offline/` (s1..s12.py, lib.py, serve.py). My copies,
pointed at this checkout: `/tmp/claude-0/s/432961145547/scratchpad/offfix/`.

## Plan (in order)

1. Privacy: a tab whose session changed person.
   * `X-Expected-User: <state.me.id>` on every `/api` request but `/api/auth/*` (core.js); `current_user`
     (app/auth/deps.py) answers 409 `{user_changed: true}` when it differs; core.js reloads the page on it.
   * sync checks `GET /api/auth/status` first (stop + reload on another person, sign-in prompt when signed out).
   * onVisible checks the session too.
   * BroadcastChannel `kdl-session`: sign-in, sign-out, start and "synced" → other tabs reload or refresh their badge.
2. Offline Today: rows carry `purpose`; dayFigures gets the whole profile and the day's `carb_tolerance_g`.
3. 412 after a lost answer to the person's own edit: done quietly. 404 after a lost delete answer: dropped quietly.
4. Sign-out / Clear offline data: the server's logout sends Clear-Site-Data "storage", so other people's rows cannot be
   kept; the sheet counts them (no content shown) and says they go too.
5. POST /api/log/batch timeout 20 s.
6. pendingCount includes conflicts.
7. Signing out offline: "Signing out needs a connection to your server."

## Done (code + tests, commit "Offline: one person per page, ...")

* Items 1-7 and both minor items in `offline.js`, `views/auth.js`, a hunk each in `core.js` (X-Expected-User, onUserChanged,
  409 user_changed) and `views/settings.js` (lossText), and `app/auth/deps.py` (409 in current_user).
* Found on the way: Clear-Site-Data from another tab's sign-out force-closes this tab's IndexedDB connection without
  `versionchange`; the outbox then wrote to memory only and lost the item on reload. `db.onclose` now drops the handle.
* A delete that meets 404 is now always quiet (the entry is gone, as asked); tests/js/outbox_changes.mjs expectation updated.
* Tests: `tests/js/offline_fixes.test.mjs` (114 checks; 33 fail on the old code), `tests/test_offline_fixes.py` (server 409,
  static checks), section `people` of `tools/e2e/device.py` (21 checks).

## Commands

    node tests/js/offline_fixes.test.mjs; node tests/js/outbox_changes.mjs; node tests/js/outbox_inflight.test.mjs
    venv/bin/python -m pytest -q tests/test_offline_fixes.py tests/test_device_ui.py tests/test_offline_edits_ui.py
    cd tools/e2e && venv/bin/python device.py --only people --port 8381 --ai-port 8382 --out <scratch>/e2e-people
    audit scripts: cd <scratch>/offfix && KPORT=8761 python s10.py nochannel   (server: python serve.py 8761)

## Verified (final)

* node: offline_fixes 114, outbox_changes 79, outbox_inflight 68, run_vectors all pass.
* pytest: every test file naming offline.js, auth.js, core.js, settings.js, deps.py or current_user (65 files), and the
  docs/handbook/CHANGELOG tests: pass.
* device.py --only outbox,changes,people,demo: 94 passed. regress.py --only 375-light --no-pytest --no-probes: 149 passed.
* Docs, note 02 R5, install/privacy pages, handbook logging.md and CHANGELOG committed.

## Left alone on purpose

* docs/api/openapi.json: the Problem schema allows extra keys; `user_changed` is documented in ARCHITECTURE only, so the
  snapshot (shared with other agents' route changes) is not regenerated here.
* Signing out offline still opens the waiting-entries sheet first, as before (device.py outbox step 6 relies on it).

## Decisions

* Header name without the brand ("X-Expected-User"), so brand.js / app/brand.py stay untouched.
