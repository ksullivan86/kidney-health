# 42 · Meals from recipe apps

| | |
|---|---|
| Status | Built 2026-12-10. |
| Owner's words | "saved recipes from Mealie, Tandoor, KitchenOwl and Grocy in the Make it menu, each ingredient matched to a food and checked by the person, as recipe import does now." ([note 40 §7](40-make-it.md) item 4) |
| Builds on | Recipe import ([note 30](30-list-sync-and-recipe-import.md) §3), the shopping list link (note 30 §2, `docs/list-sync.md`), the pantry links ([note 41](41-pantry.md) §5), Make it ([note 40](40-make-it.md)). |

## 1. What it does

The Make it menu shows **Bring in a recipe from Mealie** (or Tandoor, KitchenOwl, Grocy) for each recipe app the person has
linked. It opens a list of their recipes with a search box. Picking one reads its ingredients and servings, matches each
ingredient to a food, and opens the same "check each ingredient" screen as Plan → Import a recipe. Save makes an ordinary saved
meal, which then shows in the Make it menu.

## 2. Which link is used

No new link and no new key. The app reads recipes with a link the person already has:

| App | Link |
|---|---|
| Mealie, KitchenOwl | The shopping list link (Settings → Shopping list app). |
| Tandoor | The pantry link (Pantry → Linked apps). |
| Grocy | The pantry link if there is one, else the shopping list link. |

Both links need the admin's switch `lists.sync_enabled`. While it is off, `GET /api/recipe-apps` answers `enabled: false` and
every other route is `404`. When it is on and the person has none of these links, the menu says where to add one.

Requests go through the same checked connection as the links (`app/list_sync/apps.py`): `LIST_SYNC_ALLOWED_HOSTS`, no
redirects, at most 1 MiB of answer, 15 seconds per request, 60 seconds in all. What is sent: the key in the app's header, and a
search word. Nothing about the person. Recipe pictures are not shown: the browser loads nothing from the person's app, and the
server does not fetch them.

## 3. API

* `GET /api/recipe-apps`: `{enabled, apps: [{id, name, link}], help}`. `link` says which link is used (`list` or `pantry`).
* `GET /api/recipe-apps/{app}/recipes?q=`: `{app, app_name, recipes: [{id, name, servings}], more, error, message}`. At most 50
  recipes, sorted by name; `more` says there are others to find with a search. A failure of the app is an error code in a `200`,
  as for the pantry links. `404` when the person has no link for that app.
* `GET /api/recipe-apps/{app}/recipes/{id}`: the same draft as recipe import (`app/recipe_import/api.py`), plus `app` and
  `app_name`. A failure of the app is `422` with the short code and a plain sentence.

Both reads count against one limit, 120 an hour per person. Saving is the ordinary `POST /api/meals`; nothing new writes meals.

## 4. Each app's recipes (read from the source, 2026-12-10)

| App | List | One recipe | Ingredient |
|---|---|---|---|
| Mealie | `GET /api/recipes?search=&page=1&perPage=50&orderBy=name&orderDirection=asc` → `items[{slug, name, recipeServings}]` | `GET /api/recipes/{slug}` → `recipeIngredient[]`, `recipeServings`, `recipeYieldQuantity`, `recipeInstructions[{text}]` | `quantity`, `unit{name, abbreviation}`, `food{name}`, `note`, `display`, `originalText` |
| Tandoor | `GET /api/recipe/?query=&page_size=50` → `results[{id, name, servings}]` | `GET /api/recipe/{id}/` → `steps[{instruction, ingredients[]}]`, `servings` | `food{name}`, `unit{name}`, `amount`, `note`, `is_header`, `no_amount`, `original_text` |
| KitchenOwl | `GET /api/household` then `GET /api/household/{id}/recipe` → `[{id, name, yields}]` | `GET /api/recipe/{id}` → `items[{name, description, optional}]`, `yields`, `description` | `name` is the item, `description` the amount as text ("200 g") |
| Grocy | `GET /api/objects/recipes`, only `type` `normal` | `GET /api/objects/recipes/{id}`, `GET /api/objects/recipes_pos?query[]=recipe_id={id}`, `GET /api/objects/products/{id}`, `GET /api/objects/quantity_units` | `product_id`, `amount`, `qu_id`, `only_check_single_unit_in_stock`, `note` |

Sources:

* Mealie (`mealie-recipes/mealie`, branch `mealie-next`): `mealie/routes/recipe/recipe_crud_routes.py` (`get_all`, `get_one`
  by slug or id), `mealie/schema/recipe/recipe.py` (`RecipeSummary`, `Recipe`), `mealie/schema/recipe/recipe_ingredient.py`
  (`RecipeIngredientBase`, `RecipeIngredient`), `mealie/schema/recipe/recipe_step.py`, `mealie/schema/response/pagination.py`.
  JSON keys are camelCase (`mealie/schema/_mealie/mealie_model.py`, `alias_generator=camelize`).
* Tandoor (`TandoorRecipes/recipes`, branch `develop`): `cookbook/serializer.py` (`RecipeOverviewSerializer`,
  `RecipeSerializer`, `StepSerializer`, `IngredientSimpleSerializer`), `cookbook/views/api.py` (`RecipePagination`:
  `page_size` up to 100), `cookbook/helper/recipe_search.py` (`query`), `cookbook/urls.py`.
* KitchenOwl (`TomBursch/kitchenowl`, branch `main`): `backend/app/controller/recipe/recipe_controller.py` (`getAllRecipes`,
  `getRecipeById`), `backend/app/models/recipe.py` (`obj_to_full_dict`, `RecipeItems.obj_to_item_dict`),
  `backend/app/api/register_controller.py`.
* Grocy (`grocy/grocy`, branch `master`): `grocy.openapi.json` (`ExposedEntity` lists `recipes` and `recipes_pos`),
  `services/RecipesService.php` (`RECIPE_TYPE_NORMAL`, the `recipes_pos` columns), `public/viewjs/components/productamountpicker.js`
  (an ingredient's `amount` is kept in the product's stock unit; `qu_id` is only the unit it is shown in, unless
  `only_check_single_unit_in_stock` is 1).

The fakes in `tests/test_recipe_apps.py` answer in these shapes.

## 5. Amounts and units

Each ingredient becomes one line, shown to the person as the app has it ("200 g flour", "2 Prise Salz"). For matching:

* A weight unit is turned into grams: g, kg, oz, lb and their German names (`Gramm`, `Kilogramm`).
* A volume or count unit the recipe parser knows (cup, tbsp, tsp, ml, l, slice, clove) is kept, and the servings are worked out
  the same way as for an imported page (`recipe_servings`).
* A unit the app does not know leaves the amount empty, so the person types it. The app never guesses.
* No unit is a count ("2 eggs"), as in recipe import.
* An ingredient with no food (Mealie before its parser has run, Tandoor's free text) is read like a pasted line.
* Headings (Tandoor's `is_header`) are left out.

Then each line is matched with the person's own food search, exactly as recipe import does (`match_line`). The person checks
every line before Save.

## 6. Safety

* Nothing is saved until the person has checked every line and pressed Save.
* No new clinical numbers. The estimate sentence of recipe import is shown here too.
* A food marked for treating a low stays one, as in any saved meal.

## 7. The demo and the iPhone app

The demo has no recipe app: `GET /api/recipe-apps` answers `enabled: false`, and the other routes `404`, as the server does with
the switch off (checked by `tests/data/pantry_vectors.json`). So does the iPhone app with no server.

Paired both ways with a server that offers it (`services.recipe_apps` in `GET /push/v1/about`), the iPhone app uses the server's
apps, list and search through the gateway. The draft's foods are the server's, and their ids differ on the phone. The phone keeps
the recipe's name, servings, steps and each line's words, amount and unit, and matches every line again with its own foods, as it
does for a recipe page the server read. Saving is the phone's own `POST /api/meals`, which then syncs. A line with no food on the
phone is left for the person to search, never filled with another food. The links are set up in the web app only.
