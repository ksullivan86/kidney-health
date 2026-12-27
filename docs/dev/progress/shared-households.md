# Shared households

Status: complete, released in 0.53.0. Finding it in Settings came after (branch claude/project-thread-zptojg). The plan is [design note 68](../research/68-shared-households.md).

**Done**

* Server: schema step 74, `app/household.py`, `app/household_asks.py`, homes with a place, the admin's way to take someone out.
* Web app: Settings → Household, the invite card on Today and the line on Add, the pantry's home buttons.
* iPhone: `Phone/HomePlace.swift` (which home it is at) and `Phone/InviteCheck.swift` (looks for invites). Built by CI only so far.
* Tests: `test_household.py`, `test_homes.py`, `test_household_ui.py`, `test_migration_m074.py`, `js/home_place.test.mjs`,
  `js/server_pantry.mjs`.

* Browser walk: `python3 tools/e2e/households.py` (88 checks, three people, 375, 820 and 1280 px).
* Handbook, `ARCHITECTURE.md`, changelog, page help, deploy examples.

**Next**

1. Pull request here, then the merge into Feed Me.
