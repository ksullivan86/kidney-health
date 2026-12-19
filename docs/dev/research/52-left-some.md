# 52. Left some: take what you did not eat off a logged food

Owner, 2026-12-19: "if I get a new york steak weigh it and log it and then I don't eat the fat, I'd want to log the weight
of the fat that was left so it could be subtracted from the meal to be more correct."

## What the person does

1. On a logged food, tap **Left some**.
2. Put what is left on the scale, or type its weight.
3. Say what it is:
   * **The same food** (the default). Half the steak, a bone, a peel. The entry shrinks by that weight.
   * **Another food.** Trimmed fat, chicken skin. The person picks it with the usual food search, USDA included. Its own
     numbers are taken off, because fat is not like the rest of the steak.
4. The entry shows what was weighed first and what was left. **Undo** puts it back.

## Rules

* The app makes up no numbers. A leftover that is another food uses that food's values from the food database, with the same
  source as any logged food. There is no built-in "fat factor".
* A value never goes below zero. If the leftover food lists more of something than the entry had, that value is 0.
* A value the leftover food does not list is left as it was, and the entry counts as "not complete" for it, the same way a
  food with a missing value does today.
* The leftover can not weigh more than what was logged (422).
* Changing the entry's amount later clears the leftover: the person weighed again.
* Hypo treatment entries work the same. Nothing here blocks or warns against treating a low.

## Data

Schema step 53 adds to `log_entries`:

| Column | Meaning |
|---|---|
| `weighed_g` | grams first logged, kept so Undo is exact |
| `left_g` | grams left |
| `left_food_id` | the food that was left; null means the same food |
| `left_food_name` | its name at that time, for display |

`grams`, `servings` and the nutrient columns hold the result, so totals, Trends, exports, Apple Health and the Kitchen Wall
link need no change.

## API

* `POST /api/log/{id}/left` `{grams, food_id?}` with `If-Match`, returns the entry.
* `DELETE /api/log/{id}/left` with `If-Match`, returns the entry as first weighed.
* `Entry` gains `weighed_g`, `left_g`, `left_food_id`, `left_food_name`.

Both are the person's own entry only (404 otherwise). The iPhone's local log gets the same two calls (JS twin, vectors in
`tests/data/left_some.json`), and the sync payload carries the four fields.

## Steps

1. Server: schema, maths (`app/left.py`), routes, tests, vectors.
2. JS twin for device and preview mode, parity vectors.
3. Screen: button on the entry sheet, scale panel, food picker, Undo.
4. Sync fields for the iPhone app, docs, handbook, Feed Me.
