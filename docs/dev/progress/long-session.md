# long-session: work queue for the owner's long run (orchestrator note)

Status: complete (2026-12-12). The 0.27.0 release is open as PR #217, not merged.

Handoff, 2026-12-12: everything on branch claude/adoring-sagan-th5swr is pushed. Release 0.27.0 (Make it, the pantry and its
photo set-up, recipe app links, the kitchen scale, the iPhone pantry) is PR #217 to main. Merging it tags v0.27.0 and
publishes the image, so only the owner merges it. Still to do before merging: CI green on #217, and the hand checks on real
iPhone and Android phones, keyboard only, VoiceOver and TalkBack (the Pantry and Make it screens most of all). After the
merge: TestFlight (workflow 424874703 from main, inputs[remove_old_ci_certificates]=false). Open question for the owner:
200 g rolled oats matches cooked oatmeal first in food search.

Owner, 2026-12-07: "fix the 2 eggs search order too" and "start another token burn and stop only when all usage has been
used, dont stop after the 5h usage limit, keep going ... after the 5hr timer resets". An hourly scheduled check-in brings the
session back after a limit; each check-in reads this note and carries on with the first item not done.

Rules for every item: CLAUDE.md (safety, no network from the page, security, parity vectors, tests, docs, plain words);
commit only own paths; never force-push; release through a PR that CI turns green, then TestFlight from main.
Environment: venv at /tmp/claude-0/s/432961145547/scratchpad/venv (rebuild with
`python3 -m venv V && V/bin/pip install --no-deps --require-hashes --only-binary=:all: -r requirements-dev.lock` if gone).

## Queue
1. [done, 262c9f2; 35 search test files pass] Food search: the food itself first ("Egg, …" before "Egg noodles"), plurals find the singular. app/foods.py
   search_rank/search_forms, js/mock/foods.js twin, js/offline.js, tests/data/search_rank_vectors.json (new), test_api.
2. [done: merged as #203 (2d8e7de), TestFlight build 13 started] Release 0.26.2 with 1, 4 and the fixes of 3 and 5 (fold their Unreleased CHANGELOG lines into the
   0.26.2 section when both are in), then PR, CI, merge, TestFlight build 13.
3. [done: a391151..d996c67] Accessibility walk of the iPhone app (device mode) at 390 px with keyboard and screen-reader checks (tools/e2e/a11y.py is the
   web one): labels, focus order, contrast in dark mode, target sizes. Fix what is confirmed.
4. [done, 36e6ce0] Lab PDF pages drawn once at 1600 px instead of 2048 then 1600 (ROADMAP "Lab results from a PDF report", small follow-up).
5. [done: fcdcf33, 80b3cdb] A security read of the parts not reviewed in the 0.26 audits: data import, sharing invites, reminders server side, admin
   settings, MCP tokens. Report, then fix confirmed findings.
6. Release what 3-5 changed (0.26.3 or 0.27.0), TestFlight.
6b. [done, pushed] Imports send every lab result and Apple Health row, 1,000 per request.
6c. [done, pushed] Plan asks for the Care team only when it is on (a 404 on every visit); regress.py settles.
6d. [done, pushed] C-CDA: a result dated only on its Result Organizer is read with that date.
6e. [dropped] Apple Health ClinicalRecord entries in export.xml: they only point at the same clinical-records files.
6f. [done, pushed] All 51 tools/e2e walks pass (stale checks fixed; two real Settings tap-size fixes).
6g. [done, pushed] Test suite about twice as fast (37:47 → 19:39), nothing weakened.
6h. [done: merged #205 (941530b), build 14 started; lint fix 0aa67ab: compile every .py on /usr/bin/python3.11 before pushing — local ruff 0.16.9 is older than CI's 0.17] Release 0.26.3, then TestFlight build 14.
6i. Merged Dependabot #200, #199, #204 (Debian and Caddy digests) and #198 (phone device fetch after Disconnect, 1391e32; the owner said to merge audit PRs that belong to this work). Only #168 open: leave it. Main still to be merged into this branch once the helpers stop committing.
6j. [done: all four helpers in; released as 0.26.4 (#206, be880fb), TestFlight build 15 started] Four checks: fuzz every file reader; sandbox focus errors; big-account performance; handbook against the app. Fix what they confirm, then 0.26.4.
7. Then: look for the next owner-visible improvement in ROADMAP "Ideas from the owner" that needs no owner decision; write a
   short design note first and ask the owner before anything clinical (SARC-F/FRAIL needs clinical review: ask, do not build).

## Done
* tools/e2e/a11y.py full run at 375 px fails one check, entry sheet Servings "under the Moderate pill", only when the 200 % text
  part runs before the keyboard part in the same page; it failed before the a11y fixes too. A probe at 200 % text that Tabs to
  Servings (scratchpad probe/probe.py) shows the field clear (elementFromPoint is the input). Left as a harness state question;
  not an app change made blind. Look again if a person reports it.

## Checks after 0.26.3 (2026-12-07)
* Fuzz: two server 500s from huge JSON integers (recipe yield, nutrients, targets, OFF, USDA), quadratic regexes in the
  browser recipe reader and the lab spreadsheet reader, unchecked time-zone offsets in FHIR/C-CDA, a lone surrogate in an
  import error, RecursionError on 3.11 in the gateway: role parser-hardening fixing.
* Sandbox focus errors: Chromium refuses focus in an untouched frame; harmless; walk filters it now (7390899).
  Remaining sweep note: the Settings button on Settings does nothing visible (expected).
* Handbook against the app: 19 fixes done (4c05847, 6247a8f, 1d66ace).
* Big-account performance: running.
* "2 eggs": amounts are left out of search words (cdb9699).
