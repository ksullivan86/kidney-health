Status: in progress (PR open; release 0.29.0 and Feed Me port next)

# Kitchen redesign (design note 55)

Branch claude/kitchen-redesign, stacked on claude/recipe-scale (cook mode weighing, 539fae78) which is stacked on
claude/recipe-book (PR #290). Screen pictures in /mnt/project-files/kitchen/redesign/.

## Done
- Design note docs/dev/research/55-kitchen-redesign.md.

- Step 1 front end (WIP commit): kitchen.js rewritten (menu, #kitchen/<place> with pushState, popstate), core.js/main.js/auth.js
  keep a view's place after "/", index.html Kitchen markup (kx-rail, kx-switch, kx-pick, kx-library, kx-recipe, kx-shop,
  kx-pantry), recipes.js library grid + recipe page (cook mode stays in #sheet-recipe), plan.css styles, jumpbar drops Kitchen.
  Checked: Kitchen tests pass; /tmp/pw/kx.cjs on iPad and phone (navigation, Back, reload on a recipe address, cook mode) no errors.

## Next
- Step 1 docs: ARCHITECTURE, CHANGELOG, handbook planning-and-menus.md (The recipe book), screenshots.
- Step 2: schema 57 + full editor page, collections, want to try, notes, ingredient sections and line notes.
- Step 3: shopping upgrade.

## Checks
- python -m pytest -q tests/test_recipes_ui.py tests/test_recipes.py
- node tests/js/run_vectors.mjs
- Demo: python3 scripts/build_preview.py --pages /tmp/demoK; serve on 8791; node /tmp/pw/scale.cjs

## Step 2 server (done)
- Schema 57 (app/migrations/m057_recipe_more.py): recipe_details.notes / want_to_try / lines_json; recipe_collections and recipe_collection_meals.
- app/recipes.py: notes, want to try, a section and note per food (lines), collections routes (GET/POST /api/recipes/collections, PATCH/DELETE /collections/{cid}), book filters want_to_try and collection.
- Twins: engine/recipes.js cleanLine/cleanNotes/cleanLines, mock/recipes.js. Vectors steps 27-40. run_vectors passes.
- tests/test_recipe_more.py; isolation matrix rows; OpenAPI regenerated.
- Known limit: lines are by position; the editor must always send lines with the foods.
- Next: the full editor page at #kitchen/edit/<id> and #kitchen/new; collections and Want to try in the menu; notes on the recipe page.

## Step 2 screens (done)
- js/views/recipe_edit.js: full editor page at #kitchen/new and #kitchen/edit/<id> (photo, name, description, meant for, makes, times, tags, link, collections + Want to try, foods with section and note, steps with reorder, notes, delete asks first). Saves PUT/POST /api/meals then PATCH /api/recipes/{id}, then the photo.
- kitchen.js: Want to try place, Collections in the rail and picker (recipes/c/<id>), loadCollections, go(..., {replace}).
- recipes.js: Edit/New go to the editor; sections and food notes on the page; My notes; collection Rename/Delete (asks first); old "Times and tags" form removed.
- make.js exports KH.mealPhoto.prepare. plan.css: var(--muted) did not exist, now var(--text-3).
- Checked: /tmp/pw/edit.cjs on iPad and phone, no errors. Tests: test_recipes_ui, test_delete_asks_first, front-end test set.
- Next: step 3 shopping, step 4 full pantry page (Sully 12:04Z: pantry gets a full page in the Kitchen; a lite view elsewhere is fine). Then docs, PR, release 0.29.0.

## Step 4 pantry page (done, Sully 12:04Z)
- js/views/pantry_page.js renders #kx-pantry: search, sort, chips (place, Use soon within 3 days, Running low = no packs and a quarter or less open, Not linked), Use soon strip, cards with -/+ pack (PUT whole item), To the list, Edit.
- pantry.js: st.fromPage; done() closes the sheet when opened from the page; exports edit/add/scan/photo/photoOffered/canScan. Sheet stays the quick view in Add.
- Checked: /tmp/pw/pantry.cjs on iPad and phone, no errors.

## Step 3 shopping (done)
- Schema 58: shopping_items.cleared_at; clear-ticked keeps rows (newest 400 per list). GET /api/shopping-lists/{id}/again (buy_again rule + JS twin buyAgain, vectors). Every list query filters cleared_at IS NULL.
- shopping.js: list name as title, progress bar, Buy again / Running low / From a recipe helpers; two columns at >= 900px.
- Docs: ARCHITECTURE "The Kitchen as its own section", CHANGELOG, handbook planning-and-menus (Kitchen, Pantry, recipes, shopping).
- Full local pytest is too slow here (times out at 34%); rely on CI.
