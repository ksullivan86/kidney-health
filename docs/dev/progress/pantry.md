# pantry: part 2 of Make it (design note 41)

Status: complete (2026-12-10), once the full suite passes. Part 2 is built. Parts 3 (set up from a photo, local AI only) and
4 (recipe apps) wait for the owner.

## Done
* 2a. Step 41 `pantry_items` and `pantry_links`; `app/pantry.py` routes and `take`; demo twin `js/engine/pantry.js`,
  `js/mock/pantry.js`, `tests/data/pantry_vectors.json`; the Pantry sheet `js/views/pantry.js` (weigh with the scale);
  the Make it done screen takes what was used out of stock.
* 2b. Grocy: `app/pantry_apps.py` (`GrocyStock`), `app/pantry_links.py` (`/api/pantry/links`, import, consume after use).
* 2c. Tandoor: mark foods on hand by exact name.
* The links reuse the shopping-list switch (`lists.sync_enabled`) and `LIST_SYNC_ALLOWED_HOSTS`. Settings help updated.
* Docs: ARCHITECTURE, note 41, list-sync, security, handbook logging and configuration, CHANGELOG, ROADMAP, openapi.

## Checks
`python -m pytest -q tests/test_pantry.py tests/test_pantry_links.py tests/test_pantry_vectors.py tests/test_migration_m041.py tests/test_isolation_v03.py`
and `node tests/js/run_vectors.mjs` (pantry vectors: 88 checks).
