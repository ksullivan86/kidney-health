Status: in progress
# Health history and peptides

Asked by Sully 2026-12-26: detailed analytics over everything recorded, and tracking for peptides, in both apps.

Done:
* `GET /api/history` (`app/history.py`), its demo twin (`js/mock/history.js`), the arithmetic (`js/engine/history.js`) and the page
  (`js/views/history.js`, `css/history.css`). Walked in a real browser with 400 days of made-up data at phone, iPad and desktop size.
* Tests, help, docs and the handbook page for it: PR #345.
* Peptides (schema step 71, design note 65): server, twin, export and import, gateway and Swift routes, screens, Health history marks,
  tests, vectors and docs. Walked in a real browser at phone, iPad and desktop size.

* Several years (schema step 72, design note 66): full Whoop and Withings history in the background, `/api/history/years` and
  `/api/history/habits`, the years at a glance and four areas (`js/views/history_areas.js`). Walked with six years of made-up data.

Next:
0. An optional reminder per peptide (schema step 73), off by default. It says it is time to log and never an amount.
1. Its own PR after #345 merges.
2. Feed Me takes both by merging upstream.

Checks: `python -m pytest tests/test_peptides.py tests/test_peptides_ui.py tests/test_server_peptides_phone.py tests/test_migration_m071.py
tests/test_history.py`, `node tests/js/run_vectors.mjs`.

2026-12-27, faster peptide logging (design note 65, "Logging again"): Peptides card on Add, Log again, Change, Undo, earlier logs in the
sheet. Walked in a real browser at 320, 390, 820 and 1280 px. Next: the same change in Feed Me.
