Status: complete, except turning it on

# iCloud sync (design note 58)

* Done: page engine, Journal notes, settings (`js/mock/icloud_settings.js`), app carrier, rules in the package, Settings block, setup
  step, help, note 58.
* Checks: `node tests/js/icloud_sync.mjs`, `python -m pytest tests/test_icloud_sync.py tests/test_ios_app.py`.
* Swift is compiled only in CI (no compiler in the cloud container).
* Next: `claude/icloud-on` adds the entitlement, `KHICloudContainer`, the changelog and the handbook. Merge it only after the owner has
  added the iCloud capability and deployed the schema, or TestFlight cannot sign. Then try it on two real devices.
