# pantry: part 2 of Make it (design note 41)

Status: in progress (2026-12-10). The owner said "yes start on part 2".

## Plan
* 2a. The pantry in the app: step 41 `pantry_items` (+ `pantry_links` for 2b and 2c), `app/pantry.py` routes, the demo twin
  `js/mock/pantry.js` with `js/engine/pantry.js` (`take`, `onHand`) and `tests/data/pantry_vectors.json`, a Pantry sheet, and
  the Make it done screen taking what was used out of stock.
* 2b. Grocy: bring stock in (`/api/stock`, quantity units, barcodes), take used grams out (`consume` with `exact_amount`).
* 2c. Tandoor: set `food_onhand` by exact name.

## Done
* Note 41 written. Step 41 migration and `app/pantry.py` with routes and `take`. Tests: `tests/test_pantry.py`,
  `tests/test_migration_m041.py`, isolation matrix rows. All pass.

## Next
* JS engine twin and vectors, mock routes, the sheet, Make it hook, docs.

## Checks
`python -m pytest -q tests/test_pantry.py tests/test_migration_m041.py tests/test_isolation_v03.py`
