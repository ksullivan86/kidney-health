Status: step 1 complete (PR open); step 2 (iPhone Apple Health) not started

# Blood sugar log (design note 54)

Owner 2026-12-19 chose "Log, chart and low/high colors" and "not in the way of everyone who doesn't use it".

## Done (step 1)

* Schema step 54 `glucose_readings`; `app/glucose.py` routes, bands (TIR19, A26-6), `show`.
* Export (`glucose_readings`, `blood_sugar.csv`) and import (like weights).
* Twins: `js/engine/glucose.js`, `js/mock/glucose.js`; export and import twins. Vectors `tests/data/glucose_vectors.json`
  (`python3 tests/data/gen_glucose_vectors.py`); export and import vectors regenerated. `node tests/js/run_vectors.mjs` passes.
* Screens: Add → Blood sugar, Today card, sheet (mg/dL or mmol/L), Trends chart. Checked in the demo with Playwright
  (/tmp/pw/glucose.cjs): saved 62 mg/dL (Low, link to Treating a low), 12.5 mmol/L (High), chart, no page errors.
* Tests: tests/test_glucose.py, tests/test_glucose_ui.py; isolation MATRIX; import dicts; export file list.
* Docs: ARCHITECTURE "Blood sugar log", handbook app/blood-sugar.md, CHANGELOG.

## Next (step 2)

* iPhone: read and write HKQuantityTypeIdentifierBloodGlucose after the person asks; batch route with source_key.
* Two-way sync (change feed) and If-Match; Care team share.

Branch claude/blood-sugar is based on claude/left-some (schema step 53). Merge main in after #280 merges.
