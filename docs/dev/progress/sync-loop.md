Status: complete

# sync-loop: the iPhone app's idle save/sync loop (both ways)

## Done
* Cause: every sync run saved (feed read with nothing new set `syncedAt` and saved; afterSend saved again); every save made a
  safety copy (with an `export.created` audit row via `GET /api/me/export.json`) and `server_sync.js` ran again 10 s after any
  new `savedAt`. Loop: ~60 feed reads in 10 idle minutes (sync_idle.mjs against the old files).
* `persist.js`: `changedAt` (last save holding a change of the person's data); `M.onWrite` with `/api/device/server-sync`,
  `-changes`, `-account` is bookkeeping (no `changedAt`, no safety copy); `<path>/data` counts as data. The safety copy builds
  `_exportDocument()` directly: no audit row (the server's own automatic copies are not in the person's activity either).
* `server_sync.js`: runs again on a new `changedAt`, not `savedAt`. The 15-minute timer (`server_changes.js` EVERY_MS, note 39
  §8.5) is unchanged and is now the idle poll.
* `server_changes.js`: a feed page with nothing new saves nothing; afterSend saves only when the outcome or waitUntil changed;
  saves that changed rows pass data. `server_account.js`: a pull saves as data only when the profile, settings or preferences differ.
* Test `tests/js/sync_idle.mjs` (fake page clock; wired into `tests/test_server_changes_phone.py`); fails on the old files.
  e2e: `sync_walk` idles 30 s on Today and checks no copy, no audit row, no feed read.
* Docs: ARCHITECTURE device mode (safety copy, When), docs/push.md, CHANGELOG Fixed line.

## Ask question (set-up B)
With SYNC's stand-in Ask leaves "works once this iPhone syncs both ways" after a sync (it then says the server has Ask off, as the
stand-in has no AI status). But the Ask screen does not redraw when sync becomes active while it is open: `js/views/ask.js:77`
`refreshTab` runs only at start (`js/main.js:44`) and on show; the `serverChanges.subscribe` in `js/main.js:56` only reloads Today.
Not in this role's files: reported (screen-fixes owns main.js/views).

## Checks
node tests/js/{sync_idle,server_changes,server_sync,server_account,device_mode,phone_reminders,demo_local_storage}.mjs;
node tests/js/run_vectors.mjs; pytest tests/test_server_changes_phone.py tests/test_server_sync_phone.py
tests/test_server_account_phone.py tests/test_device_mode.py tests/test_demo_local_storage.py tests/test_phone_reminders.py
tests/test_export_delete.py tests/test_export_vectors.py; tools/e2e/device_mode.py --out <scratch> (195 passed).
