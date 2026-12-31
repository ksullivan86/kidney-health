# Import a recipe: from a web page or pasted ingredients

**Plan → Saved meals → Import a recipe** turns a recipe into a saved recipe the app can count and fit to a person's targets. It
reads the ingredient list, chooses a food and a weight for each line, and asks the person only about the lines it is not sure of.

This page is for the person who runs the server and for people who change the code. The contract is in
[`ARCHITECTURE.md`](../ARCHITECTURE.md) ("Recipe import") and the design is in
[`dev/research/30-list-sync-and-recipe-import.md`](dev/research/30-list-sync-and-recipe-import.md). The person's side is in the
handbook: **Planning, menus and shopping → Import a recipe**. Recipes themselves (servings, steps, Fit to my targets) are in
[`guidance.md`](guidance.md#recipes-that-fit).

## What a person sees

1. **Paste the ingredients**, one on each line, with a name and how many servings it makes. This always works and nothing leaves
   the server. Or, when the server owner turned it on, **paste the link of a recipe page**. With a search service set up, type
   what you want to cook under **Find a recipe on the web** and tap a result. **Make it** has the same search under **Find on the
   web**, and Ask can search too.
2. The app chooses a food and a weight for every ingredient line. A line it is sure of is one row with a **Change** button.
   "Salt to taste" is left out, and the row says so. Only the lines it is not sure of are open, each with the reason. There the
   person picks another suggestion, **finds another food**, types the amount in the recipe's own unit, grams, ounces or servings, **leaves the line
   out**, or checks **Checked**. **Save** stays off while a line is open. **Add an ingredient** adds a line the page left out.

   The search looks in the person's own list first, then at USDA when the server can. If neither has it, **Add as a new food**
   opens the food form, and the new food goes straight into the line. So no ingredient is ever a dead end.

   **AI can fill in the open lines.** With an AI for **Recipes**, the person taps **Let AI fill in …** and picks Local or Cloud. After
   they agree once, it runs by itself for the next recipe. See [below](#ai-for-the-lines-still-open).
3. Under the lines: one serving's potassium, phosphorus, sodium, protein, carbohydrate and the rest, the kidney warnings for one
   serving, and always this sentence: "These numbers are estimates. Recipe sites rarely list potassium or phosphorus, so the app
   works them out from its own food list. Cooking, soaking and draining change what ends up on the plate, and the app does not
   count that."
4. **Save recipe** saves it as a saved meal with its servings, the page's cooking steps and the page's link. Lines left out are
   named in the recipe's note ("Not counted: salt to taste").

Each opening keeps its own draft. Closing or reopening the sheet drops older loading replies and errors. A save already
sent still finishes and refreshes the caller that started it; it cannot close a newer sheet. The review fields stay disabled
while saving. If saving fails, the same checked ingredients and values remain for another try.

Searching for two different ingredient lines works independently. Changing a line's choice drops any search still waiting
for that line.

What the app does with a line:

* It reads the amount and unit ("1 ½ cups", "2 (15-ounce) cans", "a pinch of"), the food words, and keeps what comes after a comma
  as a note ("3 cloves garlic, minced").
  Words in front of the food stay with it: "boneless, skinless chicken breasts" is chicken breast.
* It looks the food up in a table of about 720 cooking foods, by the words recipes use for them (`data/recipe_foods.json`). The
  weights of a cup, a clove, a can or "1 medium" are USDA's (SR Legacy, Foundation Foods and the survey foods). A raw or dry food in the recipe is the raw or dry food in
  the list, so a pound of chicken and a cup of dry orzo need no working out.
* It is **sure** only when every word that names a food was understood. "1 cup dragon sauce" and "1 rotisserie chicken" are asked
  about.
* When USDA does not list a food but has one much like it, the closest one is counted, and the row says **closest food in the list**.
* A can's weight includes its liquid. For beans, corn and other vegetables only the drained part is counted, with USDA's share. When USDA
  does not say how much that is ("1 can peaches, drained"), the app asks.
* Vegetables from a can are not counted as fresh ones, because they have more salt. Broth "with no salt added" is not counted as
  "reduced sodium".
* When most lines of a recipe have an amount, a line without one ("white rice") is something to serve with it. It is left out, and the
  row says so. Meat and fish without an amount are asked about.
* When the rest of the line says the food is something else ("gammon or ham stock"), the app asks.
* A weight with bones in it ("2 lb bone-in thighs") is counted without them, using USDA's share of bone.
* "1 tsp each salt, paprika and cumin" becomes a line for each.
* The person's own food comes first when its name is what the line says, such as their brand of whole wheat orzo.
* A food that is not in the table is searched for in the person's own foods and the built-in list, and always asked about.
* When USDA has no weight for a measure, the box is empty and the person types the amount. **Never a guess, never 0.**
* Broth and other liquids count toward fluid, and foods that usually have phosphate additives are marked, as in the rest of the list.
* A food that does not list a nutrient makes the total "at least" (or "not listed"), as everywhere in the app.
* The page's own nutrition panel is never used: it usually leaves out potassium and phosphorus.
* A food marked as a low treatment stays one in the recipe, as in any saved meal. Nothing here warns against treating a low.

## AI for the lines still open

* It needs an AI for **Recipes** ([`ai.md`](ai.md)). The local AI is asked first. The cloud AI is the backup, only where the owner and
  the person allow it.
* **Only the open lines are sent**, with how many servings the recipe makes. Not the recipe's name, its link or anything about the person.
* The AI answers with the name of a food and a weight. The app looks the food up in its own list, so **the numbers are never the AI's**.
* A weight the recipe gives is kept, whatever the AI says.
* A line filled in this way is marked **AI**, and **Change** opens it. A food the app's list does not have stays open for the person.
* In the iPhone app this runs on the paired server.

## How well it works

Counted on 2026-12-30, without AI. 40 recipe sites gave about 1,000 recipes. A quarter was used to find what was wrong; the other
three quarters were kept apart and counted once, before anyone looked at them.

* **94 of 100 ingredient lines needed no help** on the recipes kept apart (8,715 lines). Version 0.66 got 91.
* Of 1,260 lines the app filled in by itself, read one by one, about 1 in 200 had a wrong food or weight. In 0.66 it was 1 in 70.
* The rest are mostly foods USDA does not list, a recipe inside the recipe ("1 batch pizza dough") and lines with no amount that can be
  weighed ("a handful of cheese"). The app asks about those. It does not guess to make the number higher.

## Turn on web pages (server owner)

Set `RECIPE_IMPORT_ENABLED=true` (or turn it on in **Server administration → Server settings → Shopping list app and recipe
import**). Pasting the ingredients works without it.

When it is on, **this server opens the page a person pastes**, from the internet:

* Only `http` and `https` links on the usual ports (80 and 443), with no user name or password in them.
* Through the app's SSRF-checked transport (`app/egress.py`): **private and local addresses are always refused**, and so are cloud
  metadata addresses. There is no allowlist for pages.
* Up to 3 redirects are followed; each new address is checked again the same way.
* At most 2 MiB of page, 15 seconds in all, and only HTML.
* The request carries no cookie, no key and nothing about the person. Its user agent is `kidney-health (recipe import)`.
* The server reads the page's schema.org `Recipe` data (the `<script type="application/ld+json">` blocks most recipe sites have)
  with Python's own HTML parser. Nothing on the page runs. **The page itself is never stored**; only its link is kept with the
  recipe.
* At most 20 pages an hour per person.
* The whole read, redirects included, has 15 seconds; a site that answers slowly cannot hold the server longer.
* If the server's outbound traffic goes through a proxy (`HTTPS_PROXY`), the proxy looks up the names, so it must refuse private
  addresses itself ([`security.md`](security.md)). An address written into the link (such as `http://10.0.0.5/`) is still
  refused before it reaches the proxy.

## Find recipes on the web (server owner)

The search needs recipe pages on, and a [SearXNG](https://docs.searxng.org/) server of your own with its JSON answers on
(`search.formats` includes `json`). Two settings, in the environment only:

| Setting | What it is | What is sent to it |
|---|---|---|
| `RECIPE_SEARCH_URL` | Your SearXNG address, such as `https://search.example.com`. It turns the search on. | The words the person typed, or a few food words Ask chose. Nothing else. |
| `RECIPE_READER_URL` | Optional. Your [Firecrawl](https://docs.firecrawl.dev/) address. It opens pages that turn the app away. | The link of the page. |

Both may be on your home network. A search result is only a link: it opens when someone taps it, with every check above. The
reader never gets a link to a private address.

With a reader and an AI for **Recipes**, a page with no recipe data can still be read. The app says so and shows the AI choices.
After **Read it with AI**, the reader opens the page and the AI copies the ingredients and steps from its words. The app then
matches each line itself, as for pasted ingredients.

A person can search 40 times an hour. In the iPhone app the search runs through the paired server.

Because the destination is any public web site, a strict egress firewall must allow HTTPS to the internet for this to work. If you
cannot, leave it off: pasting works with no network.

## Errors

| Code | What the person reads |
|---|---|
| `bad_link` | That link cannot be read. Use a web address that starts with http:// or https://. |
| `blocked` | This server does not open that address. It may be a private or local address. |
| `unreachable`, `timeout` | The page did not answer, or took too long. Paste the ingredients instead. |
| `too_large`, `not_html`, `http_error` | The page is too large, not a web page, or the site did not give it. |
| `too_many_redirects` | That link sends the app on to too many other addresses. |
| `no_recipe` | This page has no recipe data the app can read. Paste the ingredients instead. |

When something else goes wrong with a page, the app says it could not read it, also with the code `no_recipe`, and AI may read it
where that is set up. The server's log has the reason. One line the app cannot handle stays open for the person, and the rest of
the recipe is read as usual.

## For people who change the code

* The table: `scripts/recipe_ingredients.py` lists the foods and words, and `scripts/build_food_db.py` writes the table, its
  JavaScript copy and the foods. `app/recipe_import/kitchen.py` reads a line with it. Its twin is `js/engine/recipe_kitchen.js`,
  pinned by `tests/data/recipe_kitchen_vectors.json`.
* Server: `app/recipe_import/parse.py` (pure: JSON-LD, the ingredient-line parser, search words, amounts),
  `app/recipe_import/fetch.py` (the page), `app/recipe_import/api.py` (the routes and the draft).
* The demo cannot fetch: any link answers with a built-in sample page (`js/mock/lists.js`). The parser has a JavaScript twin,
  `js/engine/recipe_import.js`, pinned by `tests/data/lists_recipes_vectors.json` (`tests/data/gen_lists_recipes_vectors.py`;
  `node tests/js/run_vectors.mjs`).
* Screens: `js/views/recipe_import.js`. Tests: `tests/test_recipe_import.py` (a fake site behind the real transport,
  `tests/lists_support.py`), `tests/test_lists_recipes_ui.py`, `tests/test_recipe_lines_ai.py`, and the Chromium walks `tools/e2e/lists_recipes.py` `tools/e2e/recipe_ai.py` and
  `tools/e2e/recipe_links.py` (the same recipes on the web page and the iPhone app's page; give it links to try real pages).
