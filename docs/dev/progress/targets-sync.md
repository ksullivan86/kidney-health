Status: in progress
# Daily targets did not sync between the web and the iPhone app

Asked by Sully 2026-12-26: both sides said they had synced, and showed different targets. Pull down to sync in the app.

Cause, reproduced with `tools/e2e/sync_targets.py` before the fix: the sync carried the targets, but each open page kept its first copy of
the profile (`KH.state.profile`) until it was restarted.

Done: `js/fresh.js`, `js/pull_sync.js`, the profile on every sync, the card after a time apart (`base`), honest "Last synced", the question
before saving over a newer target. No schema step, no Swift.

Next: Feed Me merges it from upstream. It goes out as 0.50.0 of both.

Not tried on a real iPhone: how the pull feels against iOS's own bounce.

Checks: `python -m pytest tests/test_fresh_targets.py tests/test_server_account_phone.py tests/test_profile_unsaved_ui.py`,
`python tools/e2e/sync_targets.py`.
