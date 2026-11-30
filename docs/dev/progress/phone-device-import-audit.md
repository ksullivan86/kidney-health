Status: fix prepared; full CI and native/browser verification pending

# Phone device import lifecycle audit

Resumed 2026-11-30 from main `2d9e5d7e03d7f6f551bdd138141bd592e5aa1b2d` (0.26.0).
Branch: `audit/phone-device-import-lifecycle`. Leave the PR unmerged for the user's other session.

## Confirmed finding and fix

- In `app/static/js/mock/devices.js`, a phone-owned Withings/Whoop fetch captured its connection, awaited the
  native bridge, then imported without checking whether Disconnect or a newer sign-in replaced the connection.
  It could add readings/days/workouts after Disconnect completed, including after "also delete", or import an
  old account's response after a replacement connection was installed.
- Automatic sync also collected provider IDs before awaiting server discovery, then dereferenced a connection
  that could have been removed meanwhile. Keeping the old readings let it fetch after disconnect; deleting the
  connection caused a null-property error.
- The fix checks the live connection before fetching and checks object identity again after the bridge reply,
  before parsing/importing or changing status, ledger or cursor. The automatic loop rechecks each connection
  after discovery. Import rules, values, source keys and ledger policy are unchanged.

## Evidence

The real route module was executed in an isolated JavaScript runner with a held native bridge and faked mapping/import
boundaries. The same harness is saved in `tests/js/phone_device_lifecycle.mjs`, called by pytest.

- Unchanged main: **10 failing cases, 2 passing controls**. Six cases imported after disconnect/reconnect, two
  automatic-sync cases fetched after disconnect, and two automatic-sync cases threw on the removed connection.
- Fixed module: **all 12 cases pass**, both Withings and Whoop. Unchanged connections still import normally.
- The first harness attempt used URLSearchParams, unavailable in that runner; its query helper was corrected
  before collecting the baseline. This setup error is not counted as an app failure.
- These are JavaScript route checks, **not** Node, pytest, Chromium or an iOS simulator run. Those remain pending.
  The Cloud environment failed to start: "exec-server connection attempt failed: environment unavailable:
  timed out recovering environment readiness from ERS". Its status then reported failure querying executor capabilities.
  Environment ID: `ccarenv_b64_Y2NhcmVudl85ZjliMGNiYWU1ZDQ4MTkxYTBkNzBjY2YyYzgzODBhMg`.

## Resume and verify

Once an executor is available, refresh main and inspect intervening work before editing. Run:

```sh
node tests/js/phone_device_lifecycle.mjs
node tests/js/phone_devices.mjs
python -m pytest tests/test_phone_device_lifecycle.py tests/test_phone_devices.py -o addopts='' -q
node tests/js/run_vectors.mjs
ruff check .
python scripts/build_handbook.py --check
python -m pytest
```

Use the repository's existing device-mode browser harness for a real held bridge reply; check the two companies,
Disconnect with and without deleting rows, a replacement connection and normal successful sync. Check full CI before
marking the PR ready. Nothing was merged, released or deployed by this audit.

## Earlier verification reconciled

The other session merged #175 and #176 on November 12. Their final CI workflows succeeded:
- #175: [43102747122](https://github.com/ksullivan86/kidney-health/actions/runs/43102747122), Python 3.12 job
  130798263537: **7,576 passed, 2 skipped, 2 warnings**.
- #176: [43102759174](https://github.com/ksullivan86/kidney-health/actions/runs/43102759174), Python 3.12 job
  130798680843: **7,571 passed, 2 skipped, 2 warnings**.
These are CI results, not recovered local log results. The old progress notes' pending statements are historical.

## Separate leads, not fixed here

- The native `Services/Devices.swift` refresh/connect completion also needs a lifecycle review. It can keep tokens
  after awaited network calls; prove replacement/disconnect races before changing it. This PR guards page imports only.
- Review pairing changes against `mock/server_api.js`'s five-minute about cache and in-flight bridge requests.
  Native SyncModel has generation checks for Health sending, but the newer ServerSync bridge must be checked too.
  This is a lead, not yet a reproduced cross-account data disclosure.
