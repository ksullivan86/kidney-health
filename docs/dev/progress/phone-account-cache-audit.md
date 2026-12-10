Status: fix published; full CI and browser/native verification pending

# Phone account cache audit

Resumed 2026-12-10 from main `573f5ce5efd3f75124f2a84330c373d1a00f3c19` (0.26.4 plus scale, Make it and pantry work).
Branch: `audit/phone-account-cache-current`. Leave the PR unmerged for the user's other session.

## Checkpoint and confirmed finding

The earlier attempt saved a fix on `audit/phone-account-cache` at `0e7e927c3aab3c9c57b30112b2df6e2b705e0b74`.
Automatic approval review then failed because of the usage limit. The changelog write and PR creation did not complete.
That branch is historical; this continuation uses a fresh branch from current main and preserves the intervening work.

`mock/server_api.js` caches a completed `about` answer for five minutes. A normal automatic sync reused it at
`serverChanges.gate()`. Replacing the pairing with account B could leave the gate seeing cached A, matching the saved
account, and returning true without asking B for its identity. `server_sync.run()` proceeds to sending after true;
the native bridge uses the currently saved token. The unchanged guard also fell through to one-way sending if an
established two-way account could no longer be confirmed.

Fix: request an uncached check at the gate, and pause an established two-way account if identity is unavailable,
the server is offline or the token can only add. Preserve the initial add-only flow for a phone that has never
established a two-way account. No clinical values, import mapping, schemas or token scopes change.

## Evidence and remaining validation

- Executed the two real JavaScript modules in the isolated runner with the native bridge faked. Current main:
  **8 failing cases, 4 passing controls**. Fixed source: **all 14 pass**.
- Cases cover same-host and different-host account changes, offline/add-only/missing identity with a completed cache
  and with a forced check, plus same-account, same-account address changes, sample and first-use add-only controls, and add-only/unpaired phones with no saved two-way state.
- The identical harness is `tests/js/phone_account_cache.mjs`, called by `tests/test_phone_account_cache.py`.
- These are isolated JavaScript results, not local Node, pytest, browser or simulator results. The Cloud executor is
  starting at this checkpoint; no files on it have been changed. Full CI and real browser/native checks remain pending.
- Contract, push guide, handbook and changelog updated. Avoid repeated documentation pushes while CI is running.
- #198 was merged by another session on December 7. This audit has not merged any PR.

## Both apps

Kidney Health: reproduced and fixed here. General health app: the current `docs/dev/two-apps.md` says it has not
started and its name/repository are undecided; no second repository is identified to inspect or patch. This is
shared sync code and must carry over when that app is created. `ksullivan86/feed-me` is explicitly a different app.

## CI correction and current checkpoint

- Initial Python 3.15 CI job 149057482045: 7,740 passed, 6 skipped, 1 failed. The existing legacy add-only check
  in server_changes.mjs caught stateOf creating a blank _serverChanges object where none should be persisted.
- Corrected the code to inspect existing state with peek, then create it only when an established account needs
  an outcome or a valid two-way identity is available. The original legacy test is unchanged. Added two no-state controls;
  all 14 isolated cases pass. Full CI rerun pending after this fix.
- A separate isolated sender check has now reproduced the mid-run lead with a fake native bridge: about/account check A,
  native info/check A, pairing changes during the local flush, then serverSync sends the synthetic A row under B and marks
  it sent. This remains unfixed by this PR. Its body records the trace. No real server or native execution was used.
- The Cloud executor subsequently failed to query its configuration capabilities. No local Node/Python/browser/native
  checks are claimed. Companion pantry editor fix: PR #215, with its own progress note and CI.

## Scope and next lead

This fixes completed-cache reuse before a run and the unknown-account fallback. **It does not pin an entire sync
to a native pairing generation.** Pairing changes during a capability request, send or receive remain a separate
lifecycle investigation. `check` can coalesce an in-flight request, and `Services/ServerSync.swift` reads pairing
per call. Do not claim that forcing cache refresh fixes those cases. Investigate an opaque pairing revision on
bridge requests, checked before sending and after replies. SyncModel's Health-sending guards are separate.

## Resume commands

```sh
node tests/js/phone_account_cache.mjs
node tests/js/server_changes.mjs
node tests/js/server_services.mjs
python -m pytest tests/test_phone_account_cache.py tests/test_server_changes_phone.py tests/test_server_services_phone.py -o addopts='' -q
node tests/js/run_vectors.mjs
ruff check .
python scripts/build_handbook.py --check
python -m pytest
```

Check full CI before marking the PR ready. Reproduce pairing on the same and different hosts in the real app when
an executor is available. Keep PRs unmerged; no release, deployment or version bump is authorized here.
