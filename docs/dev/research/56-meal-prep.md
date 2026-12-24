# 56 · Meal prep: containers made ahead and eaten one at a time

| | |
|---|---|
| Status | Built 2026-12-24. §6 is for later. |
| Owner's words | Plan prep for a week or any length of time, for parts of meals or whole ones. For overnight oats, weigh the dry parts into ready containers, then add the wet ones fast on the day (2026-12-20). |
| Builds on | Make it ([note 40](40-make-it.md)), the kitchen scale, the pantry ([note 41](41-pantry.md)), households ([note 44](44-kitchen-wall-link.md)), one-item meals ([note 49](49-one-item-meals.md)). |

## 1. How it differs from a batch

A batch ([note 43](43-cook-a-batch.md)) is one pot, and each bowl is weighed when it is eaten. A prep is portioned when it is made:
every container holds the same, so eating one is a tap.

## 2. The flow

1. **New prep**: pick a recipe, or tap **Meal prep** on its page. One container is one serving.
2. How many containers, and for each food **Now** or **On the day**. The app guesses for oats in a jar and for shakes: milk, yogurt
   and ice wait. Everything else goes in now.
3. **Prep now**, or **Save for later** with a day. The list says how much goes in each container and how much in all.
4. **Weigh each container** puts each one on the scale once and zeroes the scale between foods. Every container is then taken to
   hold the average of what was weighed.
5. Where it is kept, a best before date if wanted, one a day on the plan, and the pantry.
6. **Eat one** shows what to add, then logs it.

## 3. How many are left

Nothing counts down. `prep_uses` ties a container to the log entries made for it, by their `client_id`, and the app reads from
those entries whether it is planned or eaten. Marking it eaten on Today, moving it or deleting it is all it takes. Containers left
are the ones made, less those eaten and those thrown out.

## 4. Safety

* Containers are logged as ordinary entries, so totals, ratings and warnings work as always. There are no new clinical numbers.
* A food for treating a low stays marked as one.
* The app gives no storage times. How long food keeps depends on the food and the fridge, so the date is the person's own.

## 5. Data and API

Schema step 60 and the routes are in ARCHITECTURE.md, "Meal prep". A paired iPhone uses the server's preps
([note 57](57-cook-together.md) §5). Without a server it keeps its own.

## 6. Labels, a reminder and one food

* **Print labels** makes one for each container that is left: its name, the day it was made, best before, and what to add on the day.
  It prints from a browser. The iPhone app cannot print a page.
* **A reminder.** `meal_prep` is a kind of reminder (schema step 63, `app/reminders.py`): "Time to prep your meals." on the days and
  time the person picks. It opens Kitchen → Prep.
* **One food.** The search under **New prep** also finds single foods, such as rice for the week.
* **The export** has the preps a person made (`preps`). The import skips them, as it does shopping lists.
