Status: in progress (2026-12-03): all fixes in; release PR #201 open (0.26.1), waiting on CI; then merge and TestFlight build 12 (no certificate box).

Status: in progress (2026-12-03)

Owner, 2026-12-03: "any audits you want to do?" → "start". Three, in parallel:
1. Walk every screen of the iPhone app (device mode) in Chromium at 390 px, no server and paired, light and dark.
   Read-only; findings come back to the orchestrator.
2. Plain words and safety lines in the text added in 0.26.0 (git diff 3fbe8ac..2d9e5d7). Read-only.
3. Fix the four leftovers of the 0.26.0 audit (role audit-leftovers, own note): own-key text limit, care_team docs,
   recipe fetch address check, old-runs dry run by default.

Then: fix confirmed findings of 1 and 2, full tests, release 0.26.1, TestFlight build 12 (no certificate box needed now).

## Results (2026-12-03)
* Text review: no safety problems; ~20 text fixes done in 8f19cc3 (role text-fixes).
* Leftovers: done in 3c21cc8, 34ef5f3, 4fb442e, 9edecf8 (role audit-leftovers).
* Screen walk (390 px, A no server / B both ways; shots in scratchpad walk/shots): 10 confirmed problems. High: Delete my
  account strands the iPhone app on a demo sign-in; paired both ways the page saves + posts a safety copy every ~5 s idle.
  Medium: web sign-in/admin parts in Settings → Account; This device says "no server"/"Not paired" while paired; server/admin
  wording with no server; Labs photo text says "your own network". Low: stray "null" (web too), "Connected Connected.",
  focus lost after Start / Back to Profile / quick action, duplicate lines, "2 eggs" matched to egg noodles.
* Fixing: role sync-loop (the save loop; also checks Ask in B) and role screen-fixes (the rest).
