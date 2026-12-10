# make-it: saved meals as a menu with pictures, made one ingredient at a time

Status: complete for part 1 (2026-12-09). Owner asked: "yes start on part 1". Parts 2 to 4 wait for the owner (note 40 §7).

## Done
* Server: schema step 40 `meal_making` (photo, photo_sha, make_order_json), `app/making.py` (GET/PUT/DELETE
  `/api/meals/{id}/photo` as base64 JSON, PUT `/make-order`), saved meals show `photo`, `make_order` and item `serving_g`,
  `POST /api/meals/{id}/apply` takes `amounts`. `tests/test_making.py`.
* Demo twin in `js/mock/meals.js`. Vectors regenerated (`export_vectors.json`, `import_vectors.json`).
* Page: `js/engine/make.js` (order, pictures, grams to servings), `js/views/make.js` (menu, meal, steps with the scale, done),
  `#btn-make` on Add, `#sheet-make`, CSS in `css/add.css`, 26 drawings in `img/make/` (cached by sw.js, copied by
  `scripts/build_preview.py` into the demo and the iPhone app). `tests/js/make.test.mjs`.
* Checked in Chromium at 390 px: menu, meal, a step with the demo scale, done, Log it.

## Next
* Docs done: design note 40, ARCHITECTURE "Make it", handbook logging page, CHANGELOG, ROADMAP. Migration test m040.
* Full pytest passes. Export file unchanged (Make it's fields left out, `account.export_template`). A PR when the owner asks.

## Decisions
* Photos and the order live in their own table, so they are not a change of the saved meal (no row version, no sync change).
* Photos stay where they were added: the iPhone app's own meals keep theirs on the phone; they are not synced yet.
* Photos travel as base64 JSON so the demo, the iPhone app and the server answer the same route.

## Checks
`python -m pytest tests/test_making.py`, `node --test tests/js/make.test.mjs`, `node tests/js/run_vectors.mjs`.
