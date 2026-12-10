# pantry: part 2 of Make it (design note 41)

Status: complete (2026-12-10). Parts 2 and 3 are built. Part 4 (recipe apps) is a separate task.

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

## Part 3: set up from a photo (local AI only), 2026-12-10
* `POST /api/vision/pantry` (`app/vision.py`), `features.prepare_pantry_photo`, `schemas.pantry_photo_schema`,
  `prompts.TASK_LINES["pantry_photo"]` (PROMPT_VERSION 2026-12-10.1; fingerprint, aijudge.js, own_key_prompts.json and
  ai_device_vectors.json updated).
* `routing.resolve_local_photo`: the local AI only, whatever the photos route says; follows the photos switch. Consent purpose
  `photos`; the consent route also accepts the local AI's host for photos. `GET /api/ai/status` → `features.pantry_photo`.
* Decision: no new routed feature or consent purpose. A new purpose would need a migration of `ai_consents`, and a new route
  setting adds admin settings for little gain. The photos switch and photos consent fit, with the provider forced local.
* UI: `js/views/pantry.js` "Add from a photo" → place and photo → tick list → walk each ticked item ("Add and next", "Skip",
  "Stop"). "Read a barcode photo" decodes on the device.
* Not yet: the demo and the iPhone app do not offer it (no gateway route).
* Checks: `python -m pytest -q tests/test_pantry_photo.py` (13 tests) plus the AI, vision, handbook, front-end and openapi tests.
  A real-browser run (Playwright against a local server with the AI answers stubbed) added one item with its food, place,
  packs and open grams, skipped the next, and logged no console errors.
