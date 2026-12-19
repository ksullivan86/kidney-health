Status: in progress

# Kitchen redesign (design note 55)

Branch claude/kitchen-redesign, stacked on claude/recipe-scale (cook mode weighing, 539fae78) which is stacked on
claude/recipe-book (PR #290). Screen pictures in /mnt/project-files/kitchen/redesign/.

## Done
- Design note docs/dev/research/55-kitchen-redesign.md.

## Next
- Step 1: Kitchen menu (sidebar ≥900 px, top switch on phones), #kitchen/... addresses, library grid, recipe page, cook mode.

## Checks
- python -m pytest -q tests/test_recipes_ui.py tests/test_recipes.py
- node tests/js/run_vectors.mjs
- Demo: python3 scripts/build_preview.py --pages /tmp/demoK; serve on 8791; node /tmp/pw/scale.cjs
