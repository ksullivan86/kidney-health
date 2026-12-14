# 44 · The Kitchen Wall link: the pantry, the meal plan and the log for the family's wall screen

| | |
|---|---|
| Status | Planned 2026-12-14. Not built. Waits for the owner's answer in §2 and for 0.27.0 to be released. |
| Owner's words | "Id like kitchen wall to beable to connect to the food logger for the panty and any planned meals." "both versions the logger should have that connection, dont limit it to just the non kideny logger. remember both versions should get the same features except for the kidney features." (2026-12-14) |
| Who it is for | A household with a Kitchen Wall screen: see what is in the pantry, add to it, see the planned meals, and mark a meal as cooked so its ingredients come off the pantry. |
| Builds on | The pantry ([note 41](41-pantry.md)), Cook a batch ([note 43](43-cook-a-batch.md)), planned entries and `POST /api/log/mark-eaten`, API tokens (`app/auth/api_tokens.py`), the change feed (`app/sync_feed.py`, note 39 §8). |

## 1. Both apps get it

This is shared work under [two-apps.md](../two-apps.md). It is built here first, and the general app gets it when it next merges
`upstream/main`. Nothing in it is kidney-only. The kidney rating may show in an answer, as it does everywhere in this app; the
general app's rule pack replaces it there.

## 2. Whose pantry (the owner decides)

Today every pantry item, saved meal, plan and batch belongs to one person. A kitchen is shared. There are two ways:

* **A. Kitchen Wall links to one person's account.** The person who shops and cooks makes a Kitchen Wall token in Settings. The
  wall sees and changes that person's pantry and plan. Others in the house keep their own log. Small, and it uses checks that exist.
* **B. A household pantry.** One pantry, one plan and shared batches for everyone in a household. Each person still has their own
  log. It needs a household in the data model, and a rule for foods only one person may use. A larger change.

Recommended: A first, then B as its own step. The routes in §4 stay the same either way.

## 3. The token

A new token family, `kitchen`, made by the person in Settings and shown once, like the assistant tokens. Scopes: `pantry:read`,
`pantry:write`, `plan:read`, `plan:write` and `log:write`. It reaches only the routes in §4, under `/push/v1/kitchen/`, with the
gateway's checks: no cookie, `Origin` refused, rate limits, and every query scoped to the token's owner. The admin turns the family
on with `kitchen.enabled`, which is off by default.

## 4. What Kitchen Wall can do

1. **The pantry.** List, add, change and remove items, with the pantry routes as they are. New: an amount can be in `g`, `ml` or
   `pcs` (a schema step adds `unit` to `pantry_items`, default `g`). Taking stock out stays in grams for `g` items. `ml` and `pcs`
   items are changed by hand or by the wall.
2. **Cook a planned meal.** `POST .../plan/cooked` `{"date", "meal"}` marks that meal's planned entries as eaten (the work of
   `mark-eaten`) and takes their grams out of the pantry (the work of `POST /api/pantry/use`). The wall can also log a bowl from a
   batch.
3. **The meal plan.** Read the planned entries for a range. Add a planned food or a saved meal for a day. Move or remove one. These
   are the log and saved-meal routes there are now, with `status: "planned"`.
4. **Changes.** The change feed gains the kinds `pantry` and `plan`, with the same cursor, so the wall can ask what changed since
   its last read every minute or so. A push to a webhook can come later, through the checked transport.

## 5. Safety

* Nothing here doses. A food for treating a low stays marked as one when it is logged from the wall.
* The wall never sees lab results, the profile, notes or anything outside §4.
* The token is shown once, its owner can turn it off, and every write it makes is in the activity list.

## 6. Order of work

1. A schema step: `unit` on `pantry_items`.
2. The `kitchen` token family and its gateway.
3. The pantry and plan routes for the wall, and "cooked".
4. The change feed kinds.
5. Docs, and a short guide for the Kitchen Wall side. The Kitchen Wall thread builds the wall's screens against it.
