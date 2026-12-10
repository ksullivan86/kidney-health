# Progress: pantry in the data export (role pantry-export)

Branch `claude/pantry-export`, from `claude/adoring-sagan-th5swr` (8548c9d2). No pull request.

## Plan
1. Export: `pantry` (items, oldest first, no user_id, with `food_name`), `pantry_links` ([{app, base_url}] only), `pantry.csv`,
   README, docstring; pantry foods added to `builtin_foods`.
2. Import: `ImportPantryItem` checked like POST /api/pantry; food through food_map (unmatched: kept without food, reported);
   duplicates left out on merge; full pantry skipped; Grocy link fields dropped; `pantry_links` accepted, never read.
3. JS twins (mock/export.js, mock/import.js, mock/pantry.js `_pantryBody`), settings.js import labels.
4. Vectors: gen_export_vectors.py, gen_import_vectors.py; demo_local_storage key list.
5. Tests, docs, CHANGELOG.

## Status
- [ ] 1 export  - [ ] 2 import  - [ ] 3 JS  - [ ] 4 vectors  - [ ] 5 tests/docs  - [ ] full suite

## Decisions
- Grocy `link_app`, `link_id`, `link_unit` are exported (they are stored) but dropped on import: the Grocy link itself (address,
  key) is not moved, and a product id from one Grocy must never be used to take stock out of another.
