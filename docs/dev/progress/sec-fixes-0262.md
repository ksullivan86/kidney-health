# sec-fixes-0262: three review findings for 0.26.2

Status: in progress

## Done
1. Reset link removes provider (OIDC) links too (app/auth/routes.py `reset`), audit `oidc.unlinked` with `via` and `count`.
   Exception: with OIDC_ONLY the links stay (a password cannot sign in there; removing them would lock the person out).
   Tests: tests/test_oidc.py `test_a_reset_link_removes_provider_links`, tests/test_oidc_providers.py
   `test_oidc_only_a_reset_link_keeps_the_provider_links`. Failed before the fix (checked with `git apply -R`).
   `change_password` (app/auth/me.py) left as is: the person is signed in and chose it; it does not remove passkeys either,
   and notes 24 and 34 tie the clean-up to the reset link only.
2. Admin cannot remove own last way in: app/auth/admin_api.py `_keep_own_way_in` on DELETE /users/{id}/passkeys and /oidc (409).
   Tests: tests/test_oidc.py `test_an_admin_cannot_remove_their_own_last_way_in`, `test_an_admin_with_a_password_can_clear_their_own_links`.

3. Bounded path ids where an oversized id gave a 500: `RowId` in app/models.py (Path ge=1, le=MAX_SQLITE_INT), used by
   reminders (PATCH/DELETE /api/reminders/{id}, DELETE /api/reminders/subscriptions/{id}) and PATCH /api/me/passkeys/{id}.
   Decision: the other bare-int path ids (body, symptoms, foods, log, meals, labs, guidance, admin users, oidc unlink, passkey
   delete) already guard and answer 404 for 0, -1 and 2**63, and tests assert that 404 (test_body, test_symptoms, test_api,
   test_planning, test_targets_api). Kept: changing them to 400 changes the status a request gets (docs/api/README.md rule)
   for no safety gain. Found by probing every path with the bound removed. Tests: test_reminders/test_passkeys `too_big`.
   Validation errors here are 400, not 422 (the app turns 422 into 400).
Docs done: note 34, note 24 §6, docs/accounts.md, handbook settings-and-keys and users-and-keys.
Targeted suites passed (oidc*, passkeys, auth*, reset_email*, api_tokens, reminders, phone_reminders, body, openapi, admin_cli).

## Next
Wait for the "Release 0.26.2" commit, then: ARCHITECTURE.md (rows for POST /api/auth/reset and DELETE /api/admin/users/{id}/oidc
and /passkeys), regenerate docs/api/openapi.json (`python scripts/gen_openapi.py`), CHANGELOG ### Security lines.
