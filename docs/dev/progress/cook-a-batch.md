Status: in progress (draft PR #218 open against the release branch for CI; point it at main after #217 merges)

# Cook a batch (design note 43)

Branch `claude/cook-a-batch`, based on the 0.27.0 release branch `claude/adoring-sagan-th5swr` (PR #217). Open its PR to `main`
once #217 has merged; until then a draft PR against the release branch runs CI.

## Done

* Server: `app/batches.py`, schema step 42 (`app/migrations/m042_batches.py`), routes registered in `app/main.py`.
  Checked by `tests/test_batches.py`, `tests/test_migration_m042.py`, and the isolation list in `tests/test_isolation_v03.py`.
* Twins: `app/static/js/engine/batch.js`, `app/static/js/mock/batches.js`; vectors `tests/data/batch_vectors.json`
  (`tests/data/gen_batch_vectors.py`, `tests/test_batch_vectors.py`, section `batch` in `tests/js/run_vectors.mjs`).
* Screens: `app/static/js/views/make.js` (Save it as a batch, Your batches, a batch's screen, Change the weights).
  `tests/js/batch.test.mjs`. Walked through in the built demo with a browser: make, save, log a bowl, change, remove.
* Docs: note 43, ARCHITECTURE "Cook a batch", CHANGELOG, ROADMAP, handbook `app/logging.md`, `docs/api/openapi.json`.

## Decisions

* A bowl is logged as one entry per food (like a saved meal), so no new kind of entry and no new clinical numbers.
* `total_g` includes water. The save screen asks for water and anything else not weighed.
* A batch belongs to one person. Sharing a pot in a household is left for later: it needs a rule for foods only one person may use.
* Not in the export, the iPhone gateway or sync yet (same as a saved meal's photo).

## Next

* Full `python -m pytest` and `node tests/js/run_vectors.mjs`, then the PR.
* Ask the owner about household sharing.

## Commands

    python -m pytest tests/test_batches.py tests/test_batch_vectors.py tests/test_migration_m042.py tests/test_isolation_v03.py
    python3 tests/data/gen_batch_vectors.py && node tests/js/run_vectors.mjs
    node --test tests/js/batch.test.mjs
    python scripts/gen_openapi.py --check
