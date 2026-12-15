Status: complete

# Progress: pantry in the data export (role pantry-export)

Branch `claude/pantry-export`, from `claude/adoring-sagan-th5swr` (8548c9d2). No pull request.

## Done
1. Export (`app/account.py`, `app/pantry.py export_rows/export_links/CSV_COLUMNS`): `pantry` (items oldest first, no user_id,
   with `food_name`; a food the person may no longer use is null), `pantry_links` (`[{app, base_url}]` only), `pantry.csv`
   (csv_safe), README and docstring; pantry foods added to `builtin_foods`.
2. Import (`app/data_import.py`): `ImportPantryItem` checked through `PantryItemIn`; `Importer.import_pantry` maps the food through
   `food_map` (unmatched: kept without food, listed in `skipped`), duplicates on merge left out, full pantry skipped, link fields
   dropped; `pantry_links` in SKIPPED_SECTIONS; `pantry` in COUNT_KEYS, ALREADY_KEYS, existing counts (blocks), file summary,
   audit; RULE and NOT_IMPORTED texts.
3. JS twins: `mock/export.js`, `mock/import.js`, `mock/pantry.js` (`_pantryBody`), `views/settings.js` labels.
4. Vectors: `gen_export_vectors.py` (pantry.csv), `gen_import_vectors.py` (37 pantry refusals, flow, read back); both
   regenerated; `node tests/js/run_vectors.mjs` and `node tests/js/export_vectors.mjs` pass.
5. Tests: `tests/test_pantry_export.py` (11), `tests/js/pantry_export_demo.test.mjs` + `tests/test_pantry_export_demo.py`;
   existing expectations updated (test_data_import, test_export_delete, test_data_import_ui, demo_local_storage.mjs,
   tools/e2e/demo_local.py EXPORT_KEYS).
6. Docs: ARCHITECTURE.md (pantry section, export route), note 41 §4, handbook privacy.md and logging.md, docs/privacy.md,
   CHANGELOG. OpenAPI regenerated: unchanged.

## Checks
- Full suite: 8437 passed, 2 skipped, 1 failed. The failure, `tests/test_ai_routing_ui.py::test_the_ui_rule_is_the_servers_rule_and_the_new_pieces_are_wired`,
  is in files this branch does not touch and fails the same way on the base commit's code (it looks for a line in the AI script).
- `ruff check app tests`: clean. `node tests/js/run_vectors.mjs` and `node tests/js/export_vectors.mjs`: pass.

## Decisions
- Grocy `link_app`, `link_id`, `link_unit` are exported (they are stored) but dropped on import: the Grocy link itself (address,
  key) is not moved, and `consume_in_grocy` must never take stock out of a Grocy by another Grocy's product id. Cost: a later
  "Bring in from Grocy" adds those products as new items.
- An account with only pantry items counts as "has data" (409 without merge), like the other kinds.
- An unmatched food is reported in `skipped` while the item is still imported (as saved meals report lost foods).
- `importSizes` in settings.js shows pantry items only when there are any, so existing texts do not change.

## Commands
- `python -m pytest -q -p no:cacheprovider tests/test_pantry_export.py tests/test_data_import.py tests/test_export_delete.py`
- `python3 tests/data/gen_import_vectors.py --check`; `python3 tests/data/gen_export_vectors.py --check`
- `node tests/js/run_vectors.mjs`; `node tests/js/export_vectors.mjs`
