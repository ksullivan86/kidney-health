Status: in progress (the kitchen, branch claude/icloud-kitchen)

# iCloud sync (design note 58)

* Done and released: log, foods, meals, Journal notes, settings, and the entitlement.
* The kitchen, 2026-12-30: engine (`js/mock/icloud_kitchen.js`), server lists on the phone (`js/mock/server_shopping.js`), `phone_rows`
  (step 78), Swift rules, texts and docs.
* Checks: `node tests/js/icloud_sync.mjs`, `node tests/js/icloud_kitchen.mjs [seed]`, `python -m pytest tests/test_icloud_sync.py
  tests/test_phone_rows.py tests/test_migration_m078.py tests/test_server_shopping_phone.py tests/test_server_kitchen_phone.py`.
* Swift is compiled only in CI. Real iCloud and real iPhones cannot be tried from the container.
* Next: the walk of the screens, the full suite, the pull request, then the same in Feed Me (its pantry activity syncs too).
