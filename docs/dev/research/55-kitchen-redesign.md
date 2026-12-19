# 55. The Kitchen, rebuilt: recipes and shopping as full sections

Status: building. Screen pictures: the project's `kitchen/redesign/` folder (library, recipe, edit, cook mode, list, phone).

## Why

The owner, 2026-12-19: the recipe book "looks like an after thought just slapped on. FULL FEATURED IT IS NOT. ... it need to
have its own full UI and menu, shopping list also seems bare and minimal." Design note 53 put recipes, lists and the pantry as
cards on one Kitchen page with a sheet for each recipe. This note replaces that layout. Its rules (household lists, Just me,
pantry marks, Ask makes cards) stay.

What the best apps do, and what we take (Paprika, Mela, Crouton, Mealie for recipes; AnyList, OurGroceries, Bring! for lists):

| Recipes | Shopping |
| --- | --- |
| Photo grid, search by name, food or tag, sort, filters | Several lists, shared or private |
| Collections the person makes, favourites, want to try | Grouped by aisle, in the store's own order |
| Recipe page: photo, description, times, servings, sections, notes | Quantity, note, who added it, which recipe it is for |
| Scale servings; grams or ounces | Prices and a running total |
| Steps with timers, tick off steps and foods | Tick into "In the cart", then done shopping |
| Cook mode: big text, screen kept on, timers | Buy again from what was bought before |
| Full editor: lines matched to foods, sections, steps | Add what the week's plan needs; running low in the pantry |
| Cooked history and my notes | Store reminder (step 6 of note 53) |

What only this app can add: nutrition per serving and what fits today, pantry marks, cost from prices, the kitchen scale.

## Layout

The Kitchen tab has its own menu.

* **iPad and computer (≥ 900 px):** a sidebar. New recipe. Recipes: All, Favourites, Want to try, Cooked lately, I can make now.
  Collections (+ New collection). Shopping: each list with its count. Pantry: each home. Bring in: from a web page, from a photo,
  from a linked recipe app. The page beside it shows the chosen place.
* **iPhone:** Recipes / Shopping / Pantry at the top. The page title opens the same places as the sidebar.
* Each place has its own address (`#kitchen/recipes`, `#kitchen/recipes/fav`, `#kitchen/collection/3`, `#kitchen/recipe/12`,
  `#kitchen/edit/12`, `#kitchen/list/4`, `#kitchen/pantry`), so Back works and a place can be linked.

## Recipes

1. **Library:** a photo grid (the person's photo, else a drawing as in Make it). Title, time, stars, cooked count, pantry line.
   Search box, sort (recently cooked, newest, A to Z, rating, quickest), chips (under 30 minutes, I can make now, tags, 4 stars
   and up).
2. **Recipe page:** photo, name, favourite, stars, cooked count, source, tags, description, facts (prep, cook, makes, cost when
   prices are known). Servings − and +. Grams or ounces. Ingredients in sections with notes ("3 cloves, crushed") and Have/Need
   marks; add what is missing to a list. Steps with tick boxes, timers and the foods each uses. One serving holds (calories,
   protein, sodium, potassium, phosphorus, carbs; the general edition shows its own goal nutrients). My notes. Cooked history.
   Start cooking, Plan it, Cooked it, Edit, Share or print.
3. **Cook mode** (built on branch claude/recipe-scale): one step at a time, every step beside it on a wide screen, timers, the
   screen kept on, and the kitchen scale weighing each food one by one the way Make it does.
4. **Editor:** a full page. Photo. Name, short description, makes, prep and cook minutes, tags, collections, source. Ingredient
   lines in sections, each matched to a food (pick another match by tapping it), drag to order, paste many lines. Steps with
   drag to order; timers found in the text are shown. Notes.

## Shopping

A list page: add box with suggestions from what was bought before, voice and barcode. Items grouped by aisle in the chosen
store's order (the person can drag aisles). Each item: tick circle, name, amount, note, which recipe it is for, who added it,
price. "In the cart" holds ticked items; "Done shopping" offers to put them in the pantry and clears them. Beside the list (below
on iPhone): Buy again, Running low in the pantry, Add what this week's plan needs.

## Data (schema step 57)

* `recipe_details` gains `description` (≤ 500), `notes` (≤ 2000), `want_to_try` (0/1), and `lines_json`: one entry per item,
  `{section, note}`, so "3 cloves garlic, crushed" keeps its words while the item keeps its food and grams.
* `recipe_collections (id, user_id, name ≤ 40, position)` and `recipe_collection_meals (collection_id, meal_id)`.
* `shopping_lists` gains `store` (≤ 40) and `aisle_order_json`. `shopping_items` gains `price_cents` and `meal_id` (the recipe it
  is for). `shopping_bought (list scope, name, food_id, times, last_at)` feeds Buy again.
* Every new table is scoped by `user_id` (lists by household, as step 55). Export, import and the demo twins follow.

## Steps

1. Kitchen menu, library, recipe page and cook mode with the scale (front end on the step 56 API).
2. Schema step 57 and the editor: description, notes, sections and line notes, want to try, collections.
3. Shopping: store order, prices, buy again, running low, add what the plan needs, done shopping.
4. Ask: create and change recipes, find, what can I make, add what a recipe needs.
