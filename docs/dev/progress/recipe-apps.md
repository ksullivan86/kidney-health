Status: complete
# Progress: recipe-apps (Make it part 4: meals from recipe apps)

Status: complete. Full pytest passed (about 8,380 passed, 2 skipped), ruff and node vectors pass. Branch `claude/recipe-apps`.

## Done
* Design note docs/dev/research/42-recipe-apps.md (API facts from each app's source, fetched from raw.githubusercontent.com).
* app/recipe_apps.py: clients (subclasses of the list-sync/pantry clients), `line_of`, routes `/api/recipe-apps`.
  `app/recipe_import/api.py` gained `draft_of_lines` (draft() calls it). Registered in app/main.py.
* tests/test_recipe_apps.py (fake apps by Host header), isolation matrix refs (list_sync, pantry_links rows), OpenAPI regenerated
  (`python scripts/gen_openapi.py`).
* UI: make.js (buttons, recipe list, pick → `KH.recipeImportView.openDraft`), recipe_import.js `openDraft`, CSS `.make-apps`.
* Demo: js/mock/pantry.js answers enabled false / 404; vectors via `python3 tests/data/gen_pantry_vectors.py`;
  `node tests/js/run_vectors.mjs` passes.
* Docs: ARCHITECTURE "Meals from recipe apps", docs/list-sync.md, handbook app/logging.md, CHANGELOG, ROADMAP, docs/README.md,
  note 40 status. `python3 scripts/build_handbook.py --check` ok; tests/test_handbook_content.py passes.

## Next
* Full `python -m pytest -q` (about 20 minutes), then push `git push -u origin claude/recipe-apps`.

## Decisions
* No new table, no migration: links reused (note 42 §2).
* No recipe pictures (simplest safe option).
* Unknown units leave the amount empty (person types it); weights become grams.
