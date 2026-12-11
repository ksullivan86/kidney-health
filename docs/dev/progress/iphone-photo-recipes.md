Status: complete

# iPhone app: the pantry photo and recipe apps through the server

Branch `claude/iphone-photo-recipes` (from `claude/adoring-sagan-th5swr`). No pull request.

## Done

1. Server gateway (`app/app_gateway.py`): `POST /api/vision/pantry` and the three `/api/recipe-apps` GET routes on ALLOWED;
   `services.recipe_apps` in `GET /push/v1/about` (follows `lists.sync_enabled`, like `pantry_links`). Pinned in
   `tests/test_app_gateway.py` (allow-list, about, a pantry photo through the gateway with consent, recipe apps through the gateway
   with another person's token reading nothing).
2. iPhone allow-list (`ServerAPI.swift`): the pantry photo route (`photo: true`); the recipe apps by name (four apps) with a new
   `{recipe_id}` segment (`slugSegments`: 1 to 100 of `A-Za-z0-9_-`, the server's `RECIPE_ID`). `ServerAPITests.swift` and
   `tests/test_ios_app.py` updated. Swift not built here.
3. Page:
   * `js/mock/server_api.js` readAbout: `recipeApps`.
   * `js/mock/ai.js`: `POST /api/vision/pantry` in device mode goes only to the server, and only while the server's
     `GET /api/ai/status` says `features.pantry_photo` (and "Use only this iPhone's AI" is off). Never the own key, never Apple's
     model. `mergedStatus` sets `features.pantry_photo` from the server only. Candidates (server food ids) are named by the phone's
     food of the same name and brand (`foodHere`); a candidate the phone lacks is left out. Consent: the server's 409 opens the
     usual sheet, and `POST /api/ai/consent` already goes to the server.
   * `js/mock/pantry.js`: recipe apps use the server when it says `services.recipe_apps`; else the switch-off answer.
   * `js/mock/lists.js`: `_importDraftOfLines` (twin of `draft_of_lines`); `_importDraft` uses it (no change in behaviour).
4. Tests: `tests/js/server_photo_recipes.mjs` (alone, fake gateway, and `--relay` against the real server) run by
   `tests/test_server_photo_recipes_phone.py` (marked `safety`, includes a code-reading check that the phone never reads a pantry
   photo itself).

## Decision: food ids in a recipe-app draft

The server's draft names the server's foods. The phone keeps only the recipe's name, servings, steps and each line's words, amount,
unit and food words, and matches every line again with its own foods (`_importDraftOfLines`), as it already does for a recipe page
the server read. No server food id reaches the phone, so saving (`POST /api/meals` on the phone, then sync) links only the phone's
foods, and a line with no food on the phone is left empty for the person to search. Mapping ids by exact name and brand was the
other choice; re-matching was chosen because it needs no lookups and cannot link a wrong food. The relay test shows the phone picks
the same foods as the server when both hold the same food list.

## Checks (2026-12-11)

* Docs: docs/push.md table and about example, ARCHITECTURE.md (pantry and recipe apps), note 41 §8, note 42 §7, handbook
  logging.md, CHANGELOG. docs/api/openapi.json regenerated (`services.recipe_apps`).
* Full `python -m pytest -q -p no:cacheprovider`: one failure, not from this work:
  `test_ai_routing_ui.py::test_the_ui_rule_is_the_servers_rule_and_the_new_pieces_are_wired` pinned `: null` in
  js/views/ai.js, which commit 8548c9d2 changed to `: ''`. The needle in the test is updated; that file and test_no_null_text.py
  now pass. Every other test passed.
* `node tests/js/run_vectors.mjs` and `ruff check app tests` pass.
* Swift is not built here (no toolchain).

## Commands

    node tests/js/server_photo_recipes.mjs
    python -m pytest -q -p no:cacheprovider tests/test_server_photo_recipes_phone.py tests/test_app_gateway.py tests/test_ios_app.py
