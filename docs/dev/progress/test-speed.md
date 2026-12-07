Status: complete

# Faster test suite (branch test-speed)

Goal: make `python -m pytest` much faster without weakening a test.

## Measurements

Scratch output: /tmp/claude-0/s/432961145547/scratchpad/speed/ (lost on reboot). The machine is shared
with other agents, so compare CPU (user) time as well as wall time.

* Per `client` fixture before: about 0.5 s. Argon2id at the production cost about 30 %, `init_db`
  (38 migration steps) about 25 %.
* After the steps below, per test with `client`: about 0.17 s. Of that, about 0.1 s is FastAPI building
  every included route lazily on the first non-auth request of each app (library behaviour; not
  changed, see below).
* Collection: about 9 s (3 s of that is importing the app).

## Done (each its own commit)

1. Test-only password cost: `cheap_password_hashing` (session autouse) in tests/conftest.py;
   `production_password_cost` restores the real values for tests/test_passwords.py.
   Subset passwords+auth+auth_hardening+api: 117 s -> 65 s.
2. Template database: `migrated_database_template` patches `app.main.init_db` to copy one migrated
   file for a new database (user 1 and `accounts_migrated_at` set to now). Migration tests call
   `app.db` directly and are unaffected. Same subset: 65 s -> 60 s.
3. `vector_run` session fixture: nine tests shared one `node tests/js/run_vectors.mjs` run each
   (5-8 s). Nine vector files: 109 s -> 51 s.
4. `shared_shell_version`: hash app/static once per session (about 15 ms per app).

## Not changed, and why

* FastAPI lazy route build per app (~0.1 s/app): avoiding it means sharing one app between tests,
  which leaks state.
* test_safety_set runs `pytest --collect-only` in a fresh process on purpose (strict markers).
* Short negative waits (smtp.wait timeout 0.3-1 s) check that nothing arrives; they need the wait.

5. `shared_route_signatures`: keep FastAPI's typed signature of each route function (weakly) for the
   session. About 20 % off each test that starts an app.

## Result

Full suite, both runs at the same time on the same machine (4 cores, shared):

* Before (479b192): 37 min 47 s wall, 32 min 44 s user. 8,191 collected.
* After: 19 min 39 s wall, 16 min 6 s user. 8,191 collected; 8,188 passed, 2 skipped, 1 failed.
* The one failure is also in the baseline: test_vectors_readme says tests/data/README.md does not list
  `batch_cases` of lab_import_vectors.json. Not fixed here (not a speed issue).
* The baseline copy also failed two tests only because it ran from a non-git scratch folder.

Reproduce: `python -m pytest -p no:cacheprovider -o addopts="" -q --durations=60 --durations-min=1`.
