Status: in progress

# Left some (design note 52) and Profile from Apple Health

Branch `claude/left-some` (kidney-health first, then Feed Me by diff).

## Done
* Design note `docs/dev/research/52-left-some.md` written and told to the owner (2026-12-19).

* Server (2026-12-19): schema step 53, `app/left.py`, `POST`/`DELETE /api/log/{id}/left`, a PUT keeps the leftover unless the
  amount changes, export and import carry it. `python -m pytest tests/test_left_some.py` passes (7 tests); openapi regenerated.

* JS twin (2026-12-19): `afterLeftover` and the `/api/log/{id}/left` routes in `js/mock/log.js`, the import and export twins,
  vectors `tests/data/left_some_vectors.json` (`python3 tests/data/gen_left_some_vectors.py`). Batch, import and export vectors
  regenerated. `node tests/js/run_vectors.mjs` passes.

## Next
1. Screen: "Left some" on the entry sheet (scale panel, food picker, Undo). iPhone gateway allow-list + sync fields
   (`app/app_sync.py`, ServerAPI.swift). Docs, ARCHITECTURE (schema 53, routes), handbook, CHANGELOG.
2. After that: "Fill in from Apple Health" for Profile (date of birth, sex, height, weight) in the iPhone setup and Profile.
