Status: in progress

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
