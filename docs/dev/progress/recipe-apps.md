# Progress: recipe-apps (Make it part 4: meals from recipe apps)

Status: in progress. Branch `claude/recipe-apps`.

## Done
* Design note docs/dev/research/42-recipe-apps.md (API facts from each app's source, fetched from raw.githubusercontent.com).

## Plan
1. app/recipe_apps.py: clients (subclass list_sync/pantry clients), line builder, routes /api/recipe-apps.
2. recipe_import/api.py: split draft() so parsed lines can be passed in (draft_from_lines).
3. UI: make.js menu buttons + recipe list screen; recipe_import.js openDraft().
4. Demo: mock/pantry.js routes (enabled false / 404), vectors via tests/data/gen_pantry_vectors.py.
5. Tests tests/test_recipe_apps.py, isolation matrix refs, openapi (scripts/gen_openapi.py).
6. Docs: ARCHITECTURE, docs/list-sync.md, handbook Make it page, CHANGELOG, ROADMAP, docs/README.md.
