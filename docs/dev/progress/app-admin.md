Status: built and tested here; Swift is compiled by CI only (server administration from the iPhone app, and names filled in).

Branch `claude/app-admin-and-names`. Kidney Health first, then Feed Me. The release thread sets the version and merges.

## Why the app had no admin settings
The app hid them on purpose: `/push/v1/about` never told it the role, and a gateway request is never an admin.

## Decisions
* The token stays unable to do an admin's work. The app opens the server's own page in Safari's sheet and the person signs in there.
* `about.person.admin` only decides whether the button shows. It stays while the server can't be reached.
* The sign-in service's name fills an empty account name when the two are linked, never later: a cleared name stays cleared.
* An empty profile starts with the account's name (`ensure_profile`).
* Apple: no app can read the person's own contact card on iPhone (`unifiedMeContactWithKeys` is macOS only), the device name is generic
  since iOS 16, and Sign in with Apple gives a name only once, after a sign-in. So: the account's name, then `autocomplete="name"`.

## Checks
`node tests/js/app_admin.mjs`; `python3 tools/e2e/app_admin.py`; `python3 tools/e2e/oidc.py`; `pytest tests/test_app_admin_page.py`.

## Not tried
The sheet and the keyboard's name suggestion on a real iPhone.
