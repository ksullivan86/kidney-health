# audit-0261: checks after release 0.26.0 (orchestrator note)

Status: in progress (2026-12-03)

Owner, 2026-12-03: "any audits you want to do?" → "start". Three, in parallel:
1. Walk every screen of the iPhone app (device mode) in Chromium at 390 px, no server and paired, light and dark.
   Read-only; findings come back to the orchestrator.
2. Plain words and safety lines in the text added in 0.26.0 (git diff 3fbe8ac..2d9e5d7). Read-only.
3. Fix the four leftovers of the 0.26.0 audit (role audit-leftovers, own note): own-key text limit, care_team docs,
   recipe fetch address check, old-runs dry run by default.

Then: fix confirmed findings of 1 and 2, full tests, release 0.26.1, TestFlight build 12 (no certificate box needed now).
