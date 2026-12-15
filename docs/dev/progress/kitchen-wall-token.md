Status: complete (PR pending CI)

# Kitchen Wall token and routes (design note 44 §6 steps 3 and 4)

Branch `claude/kitchen-wall-token` from main ae50eea.

## Done
* Schema step 45 `kitchen_tokens` (household-owned, SHA-256 only, can_change, created_by SET NULL, CASCADE with household).
* `app/kitchen.py`: tokens at `/api/household/kitchen-tokens` (list for members; make and remove for owners; switch
  `kitchen.enabled`, env `KITCHEN_ENABLED`, off by default) and the wall's routes under `/push/v1/kitchen/` (about, pantry,
  pantry/use, plan, plan/cooked). Runs as maker-if-member, else an owner, else a member.
* `app/household_plan.py`: `cook()` and `POST /api/household/plan/cooked`.
* Security: `KITCHEN_PREFIX` gets the gateway's Origin rule and no-store; `khk_` redacted in logs; brand `KITCHEN_TOKEN_PREFIX`.
* OpenAPI: `kitchenToken` scheme; regenerated (356 operations).
* Settings → Household: Kitchen Wall block (js/views/household.js); admin group "Kitchen Wall"; activity labels.
* Docs: docs/kitchen-wall.md (guide for the wall's side), ARCHITECTURE, CHANGELOG, ROADMAP, handbook logging + configuration,
  note 44 §3/§4 "as built", deploy env files.

## Checks
* `python -m pytest tests/test_kitchen.py tests/test_household*.py tests/test_auth_coverage.py tests/test_isolation_v03.py
  tests/test_openapi_snapshot.py tests/test_settings_ui.py tests/test_brand.py tests/test_security.py`
* `node tests/js/run_vectors.mjs`
* Playwright walk at 390 px (token made, shown once, list, wall reads pantry with it), no console errors.

## Next
* Step 5: change feed kinds `pantry` and `plan` for the kitchen token.
* Maybe: a food search for the wall, so it can plan a food not yet in the pantry.
