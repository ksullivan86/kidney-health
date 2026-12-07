# perf-page progress

Status: complete

Role: make the page faster without changing what a person sees or what is saved (device mode save + safety copy,
cached Intl formatters, saved-meal chips drawn once per change, import freeId, Labs table drawn off-DOM).

## How to measure

* Heavy data: `python /tmp/claude-0/s/432961145547/scratchpad/perf/gen.py` writes `heavy-export.json` (27k entries, 2,000 foods,
  300 saved meals, 1,000 labs).
* `/tmp/claude-0/s/432961145547/scratchpad/perf/mine/run.sh <label>` builds the device site from the working tree and runs
  `mine/deviceperf.py` (4x CPU, 390x844); numbers land in `mine/device-<label>.json`.

## Done

1. Device-mode save (mock/persist.js, mock/export.js, mock/log.js; test tests/js/device_save.mjs run by
   tests/test_device_mode.py):
   * export builds entries with `_entryFields` (no FNV version), safety copy is compact JSON;
   * safety copy: after each save while the last copy took < 100 ms (before the first timed copy: log <= 3000 entries);
     otherwise it waits 3 minutes after the change; whatever waits is copied at once on `visibilitychange` hidden (before the
     save). Start over copies an uncopied change of the old log first, posts `'startOver'` to the `phone` handler, and makes
     no copy of the new start (the next page's first change does). Chosen for the Swift agent: no `reason` field, no copy.
   * flush() waits for a running save and then saves what it did not hold (addBody answers only after rows are stored).
   * IndexedDB: lists in PARTS longer than 1000 rows are stored in parts of 500 under "<name>#<i>" (schema 2, `parts`
     map in the record); a save writes only parts that differ from a copy of what was stored (deep compare). Short lists
     keep schema 1, so the demo walks and tests are unchanged.
   * Numbers at 4x, heavy account (before -> after): longest freeze after one change 2783 -> 150-190 ms; add one entry,
     request answered 3924 -> 174 ms; _exportDocument 2144 -> ~850 ms; whole-state IDB put 618 ms -> only changed parts;
     copy at background 2.1 s (29.8 MiB instead of 46.2 MiB).
2. Cached Intl formatters: one module-level formatter per option set in core.js, rules.js (cache by digits) and each view
   (no shared KH.util helper: node tests stub KH.util). `dateText` returns "Invalid Date" for a bad date like
   toLocale*String. Equivalence checked with a scratch script (all options used, invalid dates, en-GB).

3. Saved meals drawn once per change: add.js (identity of state.meals), plan.js (JSON of the list; redraw when a
   `.confirm-row` is open). Committed with 2 (7f852010).
4. mock/import.js freeId: per-Importer set per list, grown as rows are added (node bench with 27k client_ids, 1x:
   7.3 s -> 1.7 s; script /tmp/claude-0/s/432961145547/scratchpad/bench/bench.mjs old|new). Commit 137f9d5e.
5. Labs history built in a DocumentFragment, one fmtDay per row. Device Labs 1353 -> ~740 ms (with 2).
6. persist.js: the snapshot of stored parts is read again after the start in chunks of 8 (learnStored, guarded by
   storedGen) instead of copying at boot.

7. Docs + CHANGELOG committed via the index (7c72e909): helper /tmp/claude-0/s/432961145547/scratchpad/idx/stage.py
   stages HEAD + my edits only (shared files hold other agents' hunks), then `git commit` without pathspec.
8. learnStored starts 2 s after the start (LEARN_AFTER_MS) or when a save comes first (save waits for it): startup under
   load looked slower with the learning racing the first screen.

## Final numbers (4x CPU, 390x844, heavy account; machine load ~4 from other agents)

| | before | after |
|---|---|---|
| longest freeze after one change | 2783 ms | 90-295 ms (100-190 quiet) |
| add one entry, request answered | 3924 ms | 139 ms |
| one mock write (POST symptom) | 287-374 ms | 47 ms |
| flush (build record + IndexedDB) | 618 ms put | 307 ms |
| _exportDocument | 2144 ms | ~1150 ms |
| safety copy size | 46.2 MiB | 29.8 MiB |
| copy at background | every save | 1.5 s, once |
| Labs | 1353 ms | ~740-1260 ms |
| import with client_ids (node, 1x) | 7.3 s | 1.7 s |

* Startup A/B (siteA = HEAD, siteB = HEAD with the old persist.js): first reload after import 3016/2620 vs 2750/2721 ms,
  the same. Later reloads in siteA include the old page's background copy (it runs on `visibilitychange` hidden at
  reload); in siteB that copy ran right after the save. Profile: no startup cost from reading parts.
* What is left in a save: `same()` (180-300 ms busy at 4x) and the record clone (70-100 ms). Making the compare async
  would let rows change between parts of one save, so it was not done.
* Follow-up for the owner of mock/devices.js: every start posts `sync-due`, which counts as a change of data even when
  nothing synced, so one background copy per session is made. It was a copy at every start before.

## Checks (at HEAD 290f8f71 and later)

* node tests/js/run_vectors.mjs; device_save, device_mode, sync_idle, demo_local_storage and the other node tests: pass.
* tools/e2e/device_mode.py 202 passed; tools/e2e/demo_local.py 92 passed (outputs deleted).
* targeted pytest (device mode, demo, offline, export/import): pass.
