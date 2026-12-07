Status: in progress

# Faster test suite (branch test-speed)

Goal: make `python -m pytest` much faster without weakening a test.

## Measurements

Scratch output: /tmp/claude-0/s/432961145547/scratchpad/speed/ (lost on reboot).

* Per `client` fixture (one app, migrations, admin, sign-in): about 0.5 s. Of that, Argon2id at the
  production cost is about 30 % (admin hash, sign-in, dummy hash), `init_db` (38 migration steps) about
  25 %, building the FastAPI app about 25 %.
* Collection: about 9 s (3 s of that is importing the app).

## Done

1. Test-only password cost (tests/conftest.py `cheap_password_hashing`, session autouse). Argon2id
   m=8 t=1 p=1 and scrypt n=16 under test; `production_password_cost` fixture restores the real
   values, used by tests/test_passwords.py, which checks the production parameters. Subset
   test_passwords+test_auth+test_auth_hardening+test_api: 117 s -> 65 s.

## Next

* Template database: migrate once per session, copy per test.
* Look at --durations output for node subprocess and sleep-heavy tests.
