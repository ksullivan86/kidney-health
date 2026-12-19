Status: complete (PR open). Ask tools follow on their own branch.

# Stored shopping lists (design note 53 step 2), branch claude/shopping-lists

## Done
* Schema step 55 `app/migrations/m055_shopping_lists.py`: shopping_lists (household_id NULL = Just me), shopping_items.
* `app/shopping_lists.py` routes /api/shopping-lists (list, create, patch name/shared, delete, items CRUD, clear-ticked
  with to_pantry, from-plan less pantry grams, suggest). Starting lists: one per home (Household) or "My list".
* household.py: lists pass to the heir on leave; last person out keeps them as Just me.
* tests/test_shopping_lists.py, isolation matrix rows. Verified: pytest on shopping, isolation, auth coverage, household, migrations.

## Next
* JS engine twin js/engine/shopping.js (clean_name, name_key, aisle_for, merge_amount, sort_items) + tests/data/shopping_vectors.json.
* Demo mock js/mock/shopping_lists.js; Kitchen shopping card UI (list chips + tag, add box + suggestions, tick, Clear ticked,
  New list, rename/share/delete with confirm, Add from plan for Plan's week).
* Export (account.py) / import; docs, handbook, ARCHITECTURE, CHANGELOG.
* Ask tools: make_list / add_to_list (card unless trusted). Kitchen Wall + change feed later.
