# Shared households

Status: in progress. The plan is [design note 68](../research/68-shared-households.md).

**Done**

* Server: schema step 74, `app/household.py`, `app/household_asks.py`, homes with a place, the admin's way to take someone out.
* Web app: Settings → Household, the invite card on Today and the line on Add, the pantry's home buttons.
* iPhone: `Phone/HomePlace.swift` (which home it is at) and `Phone/InviteCheck.swift` (looks for invites). Built by CI only so far.
* Tests: `test_household.py`, `test_homes.py`, `test_household_ui.py`, `test_migration_m074.py`, `js/home_place.test.mjs`,
  `js/server_pantry.mjs`.

**Next**

1. Look at every screen in a browser at phone, iPad and desktop size.
2. Handbook, `ARCHITECTURE.md`, changelog, help pages, deploy examples.
3. Pull request here, then the merge into Feed Me.
