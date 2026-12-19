Status: complete (PR open)

# Recipe book (design note 53 §10, step 8)

Branch `claude/recipe-book`, on top of `claude/ask-shopping-lists` (#289) because "Missing → list" needs shopping lists.

## Plan
1. Schema step 56 `recipe_details` (prep/cook min, tags, rating, favourite) + `recipe_cooks` (cooked history). DONE
2. `app/recipes.py` `/api/recipes`: list (search, tag, favourite, can_make + pantry have/some/missing), detail (scaled, steps with
   timers, history), PATCH details, POST cooked (use_pantry → pantry.use_stock), POST to-list. DONE (untested)
3. JS twin `js/engine/recipes.js` (timersIn, cleanTags, scaled, pantryStatus, toBuy, matches, clock). DONE
4. Demo routes `js/mock/recipes.js`; vectors + gen script + run_vectors section + README. DONE
5. Screen: Kitchen Recipes card → list with search, chips (All, Favourites, Can make, tags); recipe sheet with servings stepper,
   ingredients with pantry marks, steps with timer buttons, Missing → Add to list, Cooked it (ask: take from pantry), favourite,
   rating, edit times/tags; Cook mode (one step at a time, big text, timers, wake lock).
6. Export (recipe_details/recipe_cooks under a new key), import skip; isolation matrix; tests; docs; openapi.
7. Later PR: Ask tools for recipes (create/change, find, "what can I make").

## Done since
* Screen `js/views/recipes.js` + `#sheet-recipe`, CSS in plan.css, kitchen.js delegates. `KH.confirm.inline` takes `extra`.
* Export key `recipe_book`, import skips it. Isolation MATRIX rows. OpenAPI regenerated. Docs: ARCHITECTURE, CHANGELOG,
  handbook planning-and-menus.md "The recipe book", note 53 step 8 built.
* Checked in Chromium on the Pages demo (`scripts/build_preview.py --pages /tmp/demoK`, `/tmp/pw/recipes.cjs`): no errors.
* Known: tests/js/boot_fail.test.mjs fails 4 on main too (not this branch).

## Next
Ask tools for recipes (create/change, find, what can I make), then port lists + recipes to Feed Me.
