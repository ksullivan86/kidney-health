# import-batches: send every imported row, 1,000 per request

Status: in progress

## Findings (verified by reading the code)
* POST /api/labs/import: 1 to 1,000 results, NO rate limit, and the server skips a result the person already has
  (same test, day and shown value) or one repeated in the request. So sending the rest again is safe.
* Body batch routes: 1 to 1,000 rows, 60 requests an hour (ratelimit `body_batch`). The view already sends every row in
  batches of 1,000. Gap: a retry re-sends rows already stored (skipped, but each request counts), so an import of more than
  60,000 rows could never finish; and nothing says up front that a big import needs more than an hour.
* Lab readers: fhir_labs.js collector keeps 5,000 and shows/sends the newest 1,000 (ccda uses it). lab_import.js (CSV) reads at
  most 1,000 data rows. Views disable Save over 1,000.

## Plan / decisions
1. Labs: engine keeps every result (bounded by 50,000 records per pick); KH.labImport.BATCH = 1000 and batches(); saveImported
   sends consecutive batches with progress "Adding 1,000 of 2,431…"; on a later failure it says how many were added and that
   Save again adds the rest (the server skips what is saved). Review lists the newest 1,000 one by one; older ones are one ticked line.
2. CSV: MAX_ROWS raised (1 MB file stays the browser cap).
3. Body: before sending, drop rows the server would skip as "the same reading" (non-manual stored row, same day, time and
   numbers), counted as already here, so a retry sends only the rest; review says up front when more than 60 requests are needed.

## Done
* Engines + views + node/pytest tests (verified: targeted pytest below and `node tests/js/run_vectors.mjs`, all pass):
  lab_import.js (BATCH, batches, MAX_ROWS 5,000), fhir_labs.js (MAX_SHOWN, no 1,000/5,000 cap), ccda header,
  labs.js saveImported (batches, progress, partial failure), lab_fhir.js review (older-results line), body_import.js
  (unsent, hour note). Vectors regenerated (gen_lab_import/gen_fhir_labs/gen_ccda_labs). New tests/js/lab_save_batches.test.mjs.
  Wording kept on "Save" (Save/Saving/Saved), not "Add", to match the rest of the Labs screen.

## Checks
`$PY -m pytest -q -p no:cacheprovider tests/test_body_import_ui.py tests/test_fhir_labs_ui.py tests/test_ccda_labs_ui.py tests/test_ccda_labs.py tests/test_fhir_labs.py tests/test_lab_import.py tests/test_lab_photo_ui.py tests/test_lab_cache.py`
`node tests/js/run_vectors.mjs`

## Next
Chromium walks (tools/e2e/regress.py lab parts, body_import.py) with a case over 1,000 rows; docs; changelog. NOT pushed (release in CI).
