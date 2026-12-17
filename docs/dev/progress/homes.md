# Progress: homes (design note 47)

Status: in progress. Step 1 (server) and step 2 screens (Settings homes, pantry picker) built; PR #253.

* Branch `claude/multi-home` from main.
* Step 1 done: schema step 48 (`app/migrations/m048_homes.py`), `app/homes.py` (/api/household/homes, /days), pantry `home_id`
  and `?home_id=`, `POST /api/pantry/use` `date`, cooked uses the day's home, change feed rows carry home. Demo twin
  (`js/mock/pantry.js`) answers home_id/home null and 404 for a home. Tests: tests/test_homes.py, tests/test_migration_m048.py,
  vectors regenerated (pantry, import). Checked: `pytest tests/test_homes.py tests/test_household*.py tests/test_kitchen*.py
  tests/test_pantry*.py tests/test_migration*.py tests/test_auth_coverage.py tests/test_isolation.py` and `node tests/js/run_vectors.mjs`.
* Step 2 screens done (Settings → Household homes + where you are; pantry home picker; handbook logging.md). Step 3 wall routes done
  (GET homes, GET/PUT days, pantry ?home_id). Not done: shopping list by home (needs /api/plan/shopping?home_id + demo twin),
  change feed kinds for homes/days (wall re-reads instead), iPhone screens (phone uses server pantry via gateway, so items show
  their home; no picker yet), Feed Me merge.
* Old next list: step 2 (Settings → Household homes list, pantry home picker, plan day homes, shopping by home), step 3 (wall
  routes /push/v1/kitchen/homes, days; change feed kinds home/day), step 4 iPhone, step 5 Feed Me merge.
