Status: in progress

# Left some (design note 52) and Profile from Apple Health

Branch `claude/left-some` (kidney-health first, then Feed Me by diff).

## Done
* Design note `docs/dev/research/52-left-some.md` written and told to the owner (2026-12-19).

* Server (2026-12-19): schema step 53, `app/left.py`, `POST`/`DELETE /api/log/{id}/left`, a PUT keeps the leftover unless the
  amount changes, export and import carry it. `python -m pytest tests/test_left_some.py` passes (7 tests); openapi regenerated.

## Known red
* `tests/test_import_vectors.py::test_vectors_are_current`: the import vectors need the JS twin of the import to know the four
  new entry fields first. Regenerate with `python tests/data/gen_import_vectors.py` once the twin is done.

## Next
1. JS twin: `app/static/js/engine/left.js` + mock log routes + import twin, vectors `tests/data/left_some.json`.
2. Screen: "Left some" on the entry sheet (scale panel, food picker, Undo). iPhone gateway allow-list + sync fields
   (`app/app_sync.py`, ServerAPI.swift). Docs, ARCHITECTURE (schema 53, routes), handbook, CHANGELOG.
3. After that: "Fill in from Apple Health" for Profile (date of birth, sex, height, weight) in the iPhone setup and Profile.
