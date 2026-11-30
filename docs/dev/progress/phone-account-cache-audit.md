Status: fix prepared; full CI and native/browser verification pending

# Phone account cache audit

Resumed 2026-11-30 from main `2d9e5d7e03d7f6f551bdd138141bd592e5aa1b2d` (0.26.0).
Branch: `audit/phone-account-cache`. Leave the PR unmerged for the user's other session.

## Confirmed

`mock/server_api.js` keeps the completed `about` answer for five minutes. A normal automatic sync's
`serverChanges.gate()` reused it. If Phone settings replaced the pairing with account B, the cache could still
say account A, matching the saved account. The gate returned true without asking account B for its identity;
`server_sync.js run()` would then continue to the send phase. The native bridge uses the currently saved token.

This was reproduced with the two real modules and a fake native bridge: warm the completed account-A cache,
change the bridge's account to B, and invoke the gate without force. It returns true and makes no B identity request.
Both changing account on the same host and changing the host reproduce it.

The fix requests an uncached identity check at the start of the gate. Once the phone has an established two-way
account, an offline server, add-only token or missing identity also pauses the run rather than falling through to
one-way sending. A phone that never established a two-way identity may still use its original add-only flow.

## Verification

- Isolated JavaScript execution of the real cache and gate: **unchanged main fails 5 cases, passes 4 controls**;
  fixed code **passes all 9**. Controls keep same-account sync, same-account address changes, sample data and first-use
  add-only behavior. The regression is `tests/js/phone_account_cache.mjs`, called by pytest.
- These are not local Node/pytest, browser or simulator runs. The selected Cloud executor failed to start with
  `timed out recovering environment readiness from ERS`; full CI is pending on the draft PR.
- Updated ARCHITECTURE's account check, push guide, handbook and changelog. No clinical values or rules changed.

## Scope and unresolved follow-up

This fixes reuse of a completed cached identity before a run, and the unknown-identity fallback for an established
account. **It does not pin a whole sync to a native pairing generation.** A pairing change during a capability request,
row send or receive is a separate lifecycle issue: `check` can coalesce an in-flight request, and the native
`Services/ServerSync.swift` bridge reads the pairing for each call. Do not claim these in-flight cases are fixed by
forcing the cache refresh. Investigate an opaque pairing revision on bridge requests and validate it before sending
and after replies. The existing SyncModel generation guards cover Health sending, not this newer bridge.

The separate late Withings/Whoop import fix is #198; its progress note is `phone-device-import-audit.md`.

## Resume

```sh
node tests/js/phone_account_cache.mjs
node tests/js/server_changes.mjs
node tests/js/server_services.mjs
python -m pytest tests/test_phone_account_cache.py tests/test_server_changes_phone.py tests/test_server_services_phone.py -o addopts='' -q
node tests/js/run_vectors.mjs
ruff check .
python -m pytest
```

Check full CI before marking the PR ready, then reproduce pairing on the same host and a different host in the real app.
Do not merge, deploy or bump a version. Keep the separate branches separate.
