# 47 · Homes: one household, a pantry in each home, one meal plan

| | |
|---|---|
| Status | Built, then changed on 2026-12-27: the days (`household_days`, §2 to §4) are gone, and a home is called a **location** on every screen. See [note 68](68-shared-households.md), "The location you are at". |
| Owner's words | "something we need to is multi home pantry, for home and lake or anything else." "1 household serveral location but the meal plan can be shared somehow... id like to be able to plan both locations in the single meal plan (for ex id like to plan the next 5 days but will be at the lake for 3 days and back home for the last 2)" (2026-12-16) |
| Who it is for | A household that cooks in more than one place: a house and a lake cabin, a holiday flat, a grandparent's kitchen. |
| Builds on | The household and its plan ([note 44](44-kitchen-wall-link.md) §2.1), the pantry ([note 41](41-pantry.md)), the shopping list (`/api/plan/shopping`), the Kitchen Wall routes and change feed. |

## 1. What the owner chose

One household with several homes. Each home has its own pantry. There is one meal plan, and each day in it says which home the
household is at. Cooking a planned meal takes the food out of that day's home. The shopping list is split by home. This is shared
work: built here first, then merged into Feed Me ([two-apps.md](../two-apps.md)). Nothing in it is kidney-only.

## 2. Data (one schema step)

* `homes(id, household_id, name, position, created_at)`. Names are unique in a household, at most 10 homes. The first home is the
  main home. The step makes one home called "Home" for each household that exists and puts every existing row in it.
* `pantry_items.home_id`: the home an item is in. In a household it is always set. A person with no household has one pantry, as
  now, and `home_id` stays empty.
* `household_days(household_id, date, home_id)`: where the household is on a day. A day with no row is at the main home. One row
  per household and date.
* `household_plan` rows take their home from the day. They do not store one, so moving the trip moves every meal with it.

## 3. How it works

* **Pantry.** The pantry screen has a home picker at the top, shown only when there are two homes or more. It opens on the home for
  today. Adding an item puts it in the home on screen. An item can be moved to another home (taking it to the lake).
* **The plan.** Each day in the plan shows its home. Changing it ("Lake, 17 to 19 December") sets those days. The plan can show
  every home or one.
* **Cooked and eaten.** "Cooked" for a household plan row, and taking food out when a person logs it from the pantry, use the home
  for that row's date. If the food is not in that home, nothing is taken from another home; the answer says what was missing, as
  it does now.
* **Shopping.** `/api/plan/shopping` and the Kitchen Wall plan gain the home of each date. The shopping list groups by home, so
  "buy for the lake" and "buy for home" are two lists. Lists synced to another app (`app/list_sync`) send one list per home, named
  after the home.
* **Settings → Household** lists the homes: add, rename, reorder, remove. A home that still has pantry items or future days cannot
  be removed until they are moved; the main home cannot be removed.

## 4. API

* `GET/POST /api/household/homes`, `PUT/DELETE /api/household/homes/{id}`. Owners change homes; members read them.
* `GET /api/household/days?start&end` → `[{date, home_id}]`; `PUT /api/household/days` with `{start, end, home_id}` sets a run of
  days. At most 62 days in one call.
* `GET /api/pantry?home_id=`: one home's items. Without it, all items, each with `home_id` and `home`.
* Pantry item create and change take `home_id`; it must be a home of the person's household or the answer is 404.
* `POST /api/pantry/use` takes an optional `date` (default today) and uses that day's home.
* Every route stays behind `current_user`, scoped by the household; a home of another household is 404.

## 5. Kitchen Wall

The wall's token belongs to the household, so it sees every home. `/push/v1/kitchen/about` lists the homes and today's home.
`/push/v1/kitchen/pantry` and `/plan` rows carry `home_id` and `home`; `/pantry` takes `?home_id=`. `/plan` returns the days with
their home. The change feed gains kinds `home` and `day`. The wall can show the home it hangs in, which it sets in its own settings.
Kitchen Wall is told once the routes are in main.

## 6. The iPhone app

The pantry and plan screens get the same home picker. Its offline copy of the pantry keeps `home_id`. Scale weighing into the pantry
uses the home on screen.

## 7. Build order

1. Schema step, homes and days, Settings → Household homes list, pantry `home_id`, `/api/pantry/use` by date. Tests: scoping,
   404 for another household's home, cooked takes from the right home, migration puts old rows in "Home".
2. Plan screen: home per day, shopping grouped by home, list sync per home.
3. Kitchen Wall routes and change feed kinds; tell the Kitchen Wall thread.
4. iPhone app screens.
5. Feed Me merges it.
