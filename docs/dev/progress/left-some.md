Status: complete

# Left some (design note 52) and Profile from Apple Health

Branch `claude/left-some` (kidney-health first, then Feed Me by diff).

## Done
* Design note `docs/dev/research/52-left-some.md` written and told to the owner (2026-12-19).

* Server (2026-12-19): schema step 53, `app/left.py`, `POST`/`DELETE /api/log/{id}/left`, a PUT keeps the leftover unless the
  amount changes, export and import carry it. `python -m pytest tests/test_left_some.py` passes (7 tests); openapi regenerated.

* JS twin (2026-12-19): `afterLeftover` and the `/api/log/{id}/left` routes in `js/mock/log.js`, the import and export twins,
  vectors `tests/data/left_some_vectors.json` (`python3 tests/data/gen_left_some_vectors.py`). Batch, import and export vectors
  regenerated. `node tests/js/run_vectors.mjs` passes.

## Done too
* Screen (2026-12-19): `js/views/left.js`, scale `bind` prefix `left`, Today row, docs, ARCHITECTURE, handbook. Checked in
  the demo with Playwright (take off 20 g, undo, search another food).

## Next (own steps)
1. iPhone two-way sync of the four fields (`app/app_sync.py`, `app/sync_feed.py`, `js/mock/server_changes.js`). Until then a
   leftover of another food reaches the server as the eaten weight of the entry's own food (ARCHITECTURE "Not yet").
2. Feed Me port by diff.
3. "Fill in from Apple Health" for Profile (date of birth, sex, height, weight) is its own task.
