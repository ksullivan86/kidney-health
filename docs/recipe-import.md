# Import a recipe: from a web page or pasted ingredients

**Plan → Saved meals → Import a recipe** turns a recipe into a saved recipe the app can count and fit to a person's targets. It
reads the ingredient list, matches each line to a food from the app's own list, and the person checks every match before saving.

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
2. The app shows every ingredient line with the food it chose, the amount in servings, and a **Checked** box. The person can pick
   another of the suggestions, **find another food**, or **leave the line out**. **Save** stays off until every line is
   checked. The amount can be typed in servings, grams or ounces. **Add an ingredient** adds a line the page left out.

   The search looks in the person's own list first, then at USDA when the server can. If neither has it, **Add as a new food**
   opens the food form, and the new food goes straight into the line. So no ingredient is ever a dead end.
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
* It searches the person's own foods and the built-in list with the food words, then fewer words, and offers up to three foods.
  Describing words such as "whole" or "reduced" are never searched alone. Stock also finds broth, and scallions find green
  onions. Fried and fast-food forms come last, unless the line asks for one.
* It works out the servings only when the food's serving allows it: a weight through the food's gram weight, a volume through a
  volume serving ("1/2 cup") or USDA's weight for a cup of that food (SR Legacy household portions), a count through a count serving ("1 large"). Otherwise the box is empty and the person types the
  number. **Never a guess, never 0.**
* A recipe's rice, pasta, other grains and lentils are dry, and the list has them cooked. Unless the line says cooked, the app gives
  no amount and asks for the cooked one.
* A food that does not list a nutrient makes the total "at least" (or "not listed"), as everywhere in the app.
* The page's own nutrition panel is never used: it usually leaves out potassium and phosphorus.
* A food marked as a low treatment stays one in the recipe, as in any saved meal. Nothing here warns against treating a low.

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

## For people who change the code

* Server: `app/recipe_import/parse.py` (pure: JSON-LD, the ingredient-line parser, search words, amounts),
  `app/recipe_import/fetch.py` (the page), `app/recipe_import/api.py` (the routes and the draft).
* The demo cannot fetch: any link answers with a built-in sample page (`js/mock/lists.js`). The parser has a JavaScript twin,
  `js/engine/recipe_import.js`, pinned by `tests/data/lists_recipes_vectors.json` (`tests/data/gen_lists_recipes_vectors.py`;
  `node tests/js/run_vectors.mjs`).
* Screens: `js/views/recipe_import.js`. Tests: `tests/test_recipe_import.py` (a fake site behind the real transport,
  `tests/lists_support.py`), `tests/test_lists_recipes_ui.py`, and the Chromium walk `tools/e2e/lists_recipes.py`.
