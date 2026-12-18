# Design note 49: a shake or a burger is one item in the log

Status: step 1 in progress (2026-12-18).

## What the owner asked (2026-12-18)

> I want a way of doing health shakes or smoothies where it's an item that has all the ingredients attached to that item. A
> shake with milk, oats, fruit and protein shows up as a shake with those ingredients, instead of saying for breakfast you had
> milk, oats, fruit and protein. It must still work if I sync with Apple Health or anything else. This should also be part of
> the meals in the menu: a burger should have all the items on the burger already. Anything built like a sandwich or burger is
> put together on the scale, with a walk through to weigh each item easily.

## What is there already

* **Saved meals** (`meal_templates`) hold a list of foods and amounts. A recipe is a saved meal with `servings_made`.
* **Make it** (note 40) opens a saved meal and walks through each ingredient. With a kitchen scale it reads the weight and zeroes
  the scale between items, so a burger or a shake is built in one bowl or on one plate. "Log it" sends
  `POST /api/meals/{id}/apply` with the amounts.
* **Cook a batch** (note 43) is for a pot that many bowls come from. Not this case: a shake is made and eaten in one go.

What is missing is only how it lands in the log: `apply` writes one entry per ingredient with nothing tying them together.

## Decision

Keep one log entry per ingredient, and tie them together with a **group**.

* Every number, warning, total, target, insight and export keeps working on the ingredients as today. Nothing about safety
  changes: a hypo treatment food in a group is still marked as one, and is never blocked.
* A group has an id (`group_id`, a UUID) and a name (`group_name`, the saved meal's name, 1 to 80 characters). Both are set or
  both are empty. They are new nullable columns on `log_entries` (schema step 50).
* Screens show a group as one row: its name, its total, and its ingredients under it. Marking it eaten or deleting it acts on
  every ingredient.
* **Apple Health** gets one food per group, named after the group, with the summed nutrients the person chose to send. An
  ungrouped entry is sent as before. Other outside apps read the same entries with the group fields and can do the same.

The other way, making a shake one food with summed nutrients, was turned down. It loses the ingredients the owner wants to see,
breaks warnings that depend on a food's flags (for example phosphate additives) and makes editing one ingredient impossible.

## Steps

1. Server: schema step 50, `group_id` and `group_name` on entries (API, export and import, change feed). `apply` groups the
   entries it makes when it makes more than one. `POST /api/log` and `/api/log/batch` accept a group for clients that build one.
2. Web app: Today and the Plan day group the rows. Make it logs as a group (it already uses `apply`). The demo's twin of `apply`
   does the same.
3. iPhone: the phone's own log keeps the group fields, and Apple Health sends one food per group.
4. Later: "Save these as one item" for foods added one by one, and the AI plate photo logging as a group.

## Changes after the first build (owner, 2026-12-18)

* **Health knows the ingredients.** The item stays one food in Health, and its samples are now each ingredient's own values
  named after the ingredient, instead of one summed sample per nutrient. The totals Health adds up are the same.
* **The meal's photo.** Schema step 51 adds `log_entries.group_meal_id`, the saved meal a group came from. Today shows that
  meal's photo beside the item when it has one.
* **"Meals & combos".** The screens call saved meals "Meals & combos" (headings) and "meal or combo" (buttons), so a shake or a
  burger built from foods reads as something you can save. The API and the export keep their names.
