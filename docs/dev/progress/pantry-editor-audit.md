Status: fix published; full CI and browser verification pending

# Pantry editor late replies

Resumed 2026-12-10 from main `573f5ce5efd3f75124f2a84330c373d1a00f3c19` (unreleased pantry, note 41).
Branch: `audit/pantry-editor-replies`. Leave the PR unmerged for the user's other session.

## Finding and change

The list already guards its reads by `st.turn`, but an item editor did not capture that turn for writes.
A held Add, Save or Remove could finish after Close/Back and a new item opening, call `showList()`, and clear the new draft.
An earlier Add/Save failure wrote its error only into the detached old editor, so the person never heard it failed.

Capture the editor's turn. Only a still-current write may return to the list. A late Add/Save failure is announced with
the existing toast error handler; it does not touch the new editor. Current success and refusal keep their prior behavior.
Remove already announced failures; that remains covered by a control.

## Evidence

The real `js/views/pantry.js` and repository `fake_page.mjs` were executed in the isolated JavaScript runner,
with only the API and scale availability faked. The wrapper reflects value/checked/hidden/disabled properties as a DOM would,
and supplies the one checked-radio selector the shared fake page does not implement.

- Unchanged main: **5 fail, 3 pass**. Three old successes clear the new draft; two old save failures are silent.
- Fixed source: **all 8 pass**, including normal current success/refusal and an already-announced delete failure.
- The same harness is saved in `tests/js/pantry_editor_lifecycle.mjs`, called by `tests/test_pantry_editor_lifecycle.py`.
- These are not local Node/pytest or Chromium results. The Cloud executor failed to query configuration capabilities.
  Full CI and a real browser walk are pending. No stock amounts, nutrient rules, server route or schema changed.
- Contract, pantry design guide, handbook and changelog updated. Avoid repeated docs-only pushes while CI is running.

## Both apps

Kidney Health: reproduced and fixed here. General health app: `docs/dev/two-apps.md` says it has not started and has no
chosen name/repository. No second repository is identified to inspect. This shared view fix must carry over when created.
The family app feed-me is explicitly unrelated.

## Resume

```sh
node tests/js/pantry_editor_lifecycle.mjs
python -m pytest tests/test_pantry_editor_lifecycle.py tests/test_pantry.py tests/test_pantry_links.py tests/test_pantry_vectors.py -o addopts='' -q
node tests/js/run_vectors.mjs
ruff check .
python scripts/build_handbook.py --check
python -m pytest
```

In Chromium, hold the Add/Save/Remove answer, close or go Back, open another item, type a distinct draft, then release success
and failure. Verify the new fields remain and old failures are said. Also check normal current success/refusal.
This fix scopes reply rendering; it does not introduce a cross-editor write queue or change stock-consumption transactions.

## Other checkpoints / leads

- #214 contains the separate completed account-cache fix. Its PR body also records a reproduced mid-run pairing issue that
  remains unfixed: the sender checked A, pairing changed during the local flush, and the fake native bridge sent the fixture
  under B. Native pairing revisions across each request need investigation; do not call it fixed by #214.
- Source-review lead only: `app/pantry.py use` calls `use_stock`, which reads before its first update without an explicit
  write lock. Reproduce two overlapping stock deductions before reporting a lost-update bug. No SQL race was executed here.
- Scale claim/release lifetime and same-editor changes during a pending write remain untested by these eight cases.
