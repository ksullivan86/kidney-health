# household: a household that shares one pantry and its batches (design note 44 §2.1, step 1 of §6)

Status: complete (2026-12-14). Branch claude/kitchen-wall-link.

## Done
* Schema step 43 (`app/migrations/m043_households.py`): households, household_members, household_invites; household_id on
  pantry_items and batches. Test: tests/test_migration_m043.py.
* `app/household.py`: the routes, `scope()` (the one check for pantry_items and batches), `food_for()` (foods named by the
  household's rows), `release()` (leaving, removal, account deletion and test-account reset hand the rows on, copy custom foods).
* `app/pantry.py`, `app/batches.py`, `app/pantry_links.py` use `scope()`. `GET /api/pantry` names the household.
* Settings → Household (`js/views/household.js`), the Pantry sheet's "Shared with everyone in …" line, activity labels.
* Tests: tests/test_household.py (15), tests/test_household_ui.py, isolation matrix entries. A Playwright walk by hand (two
  accounts: make, code, join, Pantry shows the shared item, leave gives back the own item; no console errors, no overflow at 390 px).
* Docs: ARCHITECTURE "A household", handbook logging.md "Share the pantry with your household", privacy.md row, CHANGELOG,
  ROADMAP, note 44 status, openapi.json regenerated.

## Next (note 44 §6)
2. `unit` on pantry_items (g, ml, pcs) and `household_plan`.
3. The `kitchen` token family. 4. The wall's routes and "cooked". 5. Change feed kinds pantry and plan. 6. Docs for Kitchen Wall.

## Reproduce
`python -m pytest tests/test_household.py tests/test_household_ui.py tests/test_migration_m043.py tests/test_isolation_v03.py tests/test_pantry.py tests/test_batches.py`

## Step 5 (2026-12-15, branch claude/kitchen-changes)
* Schema step 46 (`m046_kitchen_changes.py`): `kitchen_changes` (one row per household pantry item or planned meal, its latest
  change; tombstones), `kitchen_purged`, triggers on `pantry_items` and `household_plan`. A person's own pantry is never in it.
* `GET /push/v1/kitchen/changes?after&limit` in `app/kitchen.py` (`changes_page`, `purge_tombstones`, daily housekeeping).
* Tests: tests/test_kitchen_changes.py, tests/test_migration_m046.py; isolation matrix and OpenAPI counts updated.
* Docs: docs/kitchen-wall.md "Keeping up with changes", ARCHITECTURE "What changed", note 44 status, CHANGELOG.
* Next: step 6 is done (docs/kitchen-wall.md). Tell the Kitchen Wall thread the feed is there.

## Step 2 (2026-12-14, branch claude/kitchen-wall-plan)
* Schema step 44 (`m044_kitchen_plan.py`): `pantry_items.unit` (g, ml, pcs) and `household_plan`.
* `app/household_plan.py`: `/api/household/plan` GET (≤ 62 days), POST, PUT, DELETE; 404 outside a household.
* Units in the pantry (server, `js/mock/pantry.js`, `js/engine/pantry.js` amountText/qty, export and import twins, the pantry
  form's "Counted in"). Only g items are taken out; others go to `unknown`.
* Vectors regenerated: pantry, import, export. Tests: test_household_plan.py, test_migration_m044.py.
