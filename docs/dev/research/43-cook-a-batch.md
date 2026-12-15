# 43 · Cook a batch: a pot that bowls are logged from by weight

| | |
|---|---|
| Status | Built 2026-12-13 (§1 to §6). §7 is planned. |
| Owner's words | "what if I wanted to put the whole instapot on the scale so I could brown stuff and then add more ingredients using the scale to know how much is in the soup so when I go to eat the soup we know exactly what we are eating: calories, protein, fat." "Weighing what is left in the pot is not a solution." (2026-12-13) |
| Who it is for | Anyone who cooks a pot of soup, stew or chili and eats it over several meals. |
| Builds on | Make it ([note 40](40-make-it.md)), the kitchen scale (ARCHITECTURE "The kitchen scale"), the pantry's arithmetic in tenths of a gram ([note 41](41-pantry.md)). |

## 1. What it does

Make it already takes a person through a saved meal one ingredient at a time and weighs each one. Its last screen gains **Save
it as a batch**. The app then keeps what went in the pot and what the pot's contents weigh. Nothing is logged yet.

The Make it menu lists **Your batches**. A batch shows what 100 g of it holds. The person puts their empty bowl on the scale,
taps **Zero**, fills the bowl, and taps **Log the bowl**. Without a scale they type the grams. The app shows what the bowl holds
before it is logged, and how much of the batch is left after.

## 2. The arithmetic

A bowl of `g` grams from a pot of `total_g` grams is `g / total_g` of every food in the pot. So a food that went in as 5
servings is logged as `5 × g / total_g` servings. Grams are whole tenths, rounded half up, as in the pantry
(`app/batches.py share`, `left_after`; twins in `js/engine/batch.js`; `tests/data/batch_vectors.json`).

This assumes the pot is stirred, so every bowl is like every other. A bowl with more broth than chicken is still logged as the
average.

`total_g` is the weight of everything in the pot. Water has weight and no calories, so the save screen asks for the grams of
"water and anything else not in the list" and adds them to what the app weighed. A food with no gram weight is added there too.

A pot that simmers with the lid off loses water, so each 100 g then holds more. The person can weigh what is in the pot and
change the weight on the batch. Bowls logged after that use the new weight. Bowls already logged stay as they are. A sealed
pressure cooker loses little, so this step is optional.

## 3. Safety

* Saving a batch logs nothing. A bowl is logged only by **Log the bowl**.
* A bowl is logged as one entry per food, like a saved meal, with the note "From <batch name>". So the day's totals, the kidney
  ratings and the warnings are worked out as for any entry. There are no new clinical numbers.
* A food for treating a low stays marked as one (`resolve_purpose`), as with any saved meal. Nothing here blocks or warns
  against treating a low.
* If a food in the batch no longer exists, the bowl is refused and nothing is logged, so a bowl is never logged with a food
  missing.

## 4. Data (schema step 42)

`batches(id, user_id, name, meal_id, items_json, total_g, left_g, created_at, updated_at)`. `items_json` is
`[{"food_id", "servings"}]`, as a saved meal keeps its items. `left_g` never goes below 0. `meal_id` is the saved meal the batch
was made from, kept only as a link (`ON DELETE SET NULL`). The rows go with the account (`ON DELETE CASCADE`). At most 50 batches
a person, and at most 50 kg in one.

## 5. API

* `GET /api/batches` → `{"batches": [...]}`, newest first. Each has `items`, `totals` (the whole pot), `per_100g`, `unknown`,
  `kidney_rating`, `total_g` and `left_g`.
* `POST /api/batches` `{"name", "items": [{"food_id", "servings"}], "total_g", "meal_id"?}` → 201.
* `PUT /api/batches/{id}` `{"name", "total_g", "left_g"}`. More left than the whole pot is 422.
* `DELETE /api/batches/{id}` → 204. Entries logged from it stay.
* `POST /api/batches/{id}/serve` `{"grams", "date", "meal", "status"}` → 201 `{"entries", "batch"}`. More than the whole pot is
  422. Serving more than is left is allowed and leaves 0.
* Every route needs a signed-in person. Someone else's batch is 404, and a batch may only name foods the person may use.

## 6. Where a batch lives

A batch stays where it was made, like a saved meal's photo. The server keeps the web app's batches. The demo and the iPhone app
keep their own (`js/mock/batches.js`). Batches are not synced between the iPhone app and the server and are not in the export
yet. The entries logged from a batch are ordinary entries, so they sync and export as always.

## 7. Later

* **A batch for the household.** Today a batch belongs to one person, and only they can log a bowl from it. Sharing one pot
  between accounts needs a rule for foods only one of them may use.
* **The pantry.** A batch in the fridge or freezer could show in the pantry with its date.
* **Sync and export**, with the iPhone app.
* **Start a batch without a saved meal**, adding foods by search as they go in the pot.
