# 44 · The Kitchen Wall link: the pantry, the meal plan and the log for the family's wall screen

| | |
|---|---|
| Status | Planned 2026-12-14. The owner chose a household pantry (§2, option B) the same day. §6 step 1, the household, is built (schema step 43, `app/household.py`). Step 2, units and the household plan, is built (schema step 44, `app/household_plan.py`). Steps 3 and 4, the token and the wall's routes, are built (schema step 45, `app/kitchen.py`, guide [kitchen-wall.md](../../kitchen-wall.md)). Step 5, the change feed, is built (schema step 46, `GET /push/v1/kitchen/changes`). |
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

**The owner chose B on 2026-12-14.** §2.1 is the plan for it.

### 2.1 The household

* **Data** (one schema step). `households(id, name, created_at)` and `household_members(household_id, user_id, role, joined_at)`,
  with `role` `owner` or `member`. A person is in at most one household. `pantry_items`, `batches` and a new `household_plan`
  gain `household_id`. A person with no household keeps everything as it is now, scoped by `user_id`.
* **Joining.** An owner invites a person who has an account on the same server, with a one-time code, like a Care team invite.
  The person accepts. Either can leave; the last owner cannot leave while others remain.
* **What is shared.** The pantry, soup batches and the household's meal plan. **What is not.** Each person's log, profile, labs,
  targets, notes and their own foods. A bowl from a shared batch, or a share of a planned meal, is logged in the log of the person
  who ate it.
* **Foods.** A shared item names a food. A member may use that food through the household row only: its name and nutrients show,
  and a member can log it from the batch or the plan. It does not join their food list. When the owner of a custom food leaves, the
  household keeps a copy.
* **The meal plan.** `household_plan(id, household_id, date, meal, meal_id | food_id, servings, note)`: what the household is cooking.
  "Cooked" takes the grams out of the pantry once. Each person then logs their own share from it, so nobody else's log changes
  without them.
* **Checks.** Every query on a shared table is scoped by the person's `household_id`; not in the household is 404. Leaving the
  household ends access at once. Moving existing items: when a person makes or joins a household, they choose whether to move
  their own pantry and batches into it.
* **Kitchen Wall** gets a token that belongs to the household, made by an owner. It sees only §4.

## 3. The token

A `kitchen` token (`khk_`), made by a household owner in Settings → Household and shown once. It reaches only the routes in §4,
under `/push/v1/kitchen/`, with the gateway's checks: no cookie, `Origin` refused, rate limits, and every query scoped to the
token's household. The admin turns it on with `kitchen.enabled`, which is off by default.

As built (schema step 45, `app/kitchen.py`):

* The tokens have their own table, `kitchen_tokens`, not a third family in `api_tokens`. A kitchen token belongs to a household,
  not a person, and the code for the other two families assumes a person owns each token.
* Instead of five scopes there is one choice: read only, or read and change (`can_change`). There is no `log:write`: the wall
  writes to no one's log (§4.2), so each person logs their own share.
* A token does not expire. An owner removes it, which deletes the row. Since 0.70.0 it ends when the person
  who made it leaves, and it always ends with the household. At most 5 a household.
* Each request runs as one person in the household with the role `user`: the maker, or for a token set on the
  server whoever has been in it longest and can use the app now. Since 0.70.0 the wall can name only foods and saved meals the household
  shares.

## 4. What Kitchen Wall can do

1. **The pantry.** List, add, change and remove items, with the pantry routes as they are. New: an amount can be in `g`, `ml` or
   `pcs` (a schema step adds `unit` to `pantry_items`, default `g`). Taking stock out stays in grams for `g` items. `ml` and `pcs`
   items are changed by hand or by the wall.
2. **Cook a planned meal.** `POST .../plan/cooked` `{"date", "meal"}` marks that meal's rows in the household plan cooked
   (`cooked_at`) and takes their grams out of the pantry (the work of `POST /api/pantry/use`), once. As built, it does not touch
   anyone's log: the plan is the household's, and each person logs their own share. The app has the same route at
   `POST /api/household/plan/cooked`.
3. **The meal plan.** Read the household plan for a range. Add a planned food or a saved meal for a day. Move or remove one. As
   built, these are the household plan routes of step 2, not the personal log.
4. **Changes.** The change feed gains the kinds `pantry` and `plan`, with the same cursor, so the wall can ask what changed since
   its last read every minute or so. A push to a webhook can come later, through the checked transport.

## 5. Safety

* Nothing here doses. A food for treating a low stays marked as one when it is logged from the wall.
* The wall never sees lab results, the profile, notes or anything outside §4.
* The token is shown once, its owner can turn it off, and every write it makes is in the activity list.

## 6. Order of work

1. The household: schema step, invites, shared pantry and batches, screens in Settings and the Pantry.
2. A schema step: `unit` on `pantry_items`, and the household plan.
3. The `kitchen` token family and its gateway.
4. The pantry and plan routes for the wall, and "cooked".
5. The change feed kinds.
6. Docs, and a short guide for the Kitchen Wall side. The Kitchen Wall thread builds the wall's screens against it.

## 7. The menu (the owner's, 2026-12-24)

The owner asked to see Feed Me's menu on Kitchen Wall. The menu is the one in Make it: the saved meals and recipes, as ready to make,
missing a few or need to shop. As built (`app/menu.py`, schema step 62):

* `GET menu` lists the dishes of everyone in the household who shows theirs, looked up in the pantry of today's home.
  `GET menu/{meal_id}/photo` is a dish's photo. A read-only token is enough.
* **Whose recipes.** Saved meals belong to one person, so each person decides (`household_members.menu`,
  `PUT /api/household/menu`). Until they choose, an owner's are shown, because an owner connects the wall, and nobody else's are.
* **What it shows.** Names, ingredients and amounts, steps, the link and the photo. No nutrition, rating or note.
* `POST plan`, from the wall or the app, takes your own dishes and any dish on the menu.
* **In the app.** Plan shows **What the household is cooking** for the week (`js/views/house_plan.js`): plan a dish from the same menu
  (`GET /api/household/menu`, with your own dishes too), mark a meal cooked, and log your share
  (`POST /api/household/plan/{id}/eat`). A share goes only in the log of the person who taps it. A paired iPhone uses the server's.
* The menu is not in the change feed. It depends on every pantry item and recipe, so the wall reads it when someone opens it.
