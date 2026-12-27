#!/usr/bin/env python3
"""Generate tests/data/lists_recipes_vectors.json: parity vectors for the browser twins of design note 30.

    python3 tests/data/gen_lists_recipes_vectors.py           # rewrite the file
    python3 tests/data/gen_lists_recipes_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code and replayed by ``node tests/js/run_vectors.mjs``:

* ``app/recipe_import/parse.py`` against ``app/static/js/engine/recipe_import.js``: text cleaning, finding the ``Recipe`` in
  JSON-LD, the yield, the steps, ingredient lines, pasted text, the ingredient-line parser, search words and amounts;
* ``app/list_sync/api.py`` (``list_item``) against the demo's ``js/mock/lists.js``: the words each list line is sent with.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "lists_recipes_vectors.json"
sys.path.insert(0, str(ROOT))

from app.list_sync.api import list_item  # noqa: E402
from app.recipe_import import parse as P  # noqa: E402

TEXTS = ["  Plain  text ", "<b>Bold</b> and <i>it</i>.", "Fish &amp; chips &#38; peas &#x27;n&#x27; &frac12; cup",
         "Tab\tand\nnew line", "Ends with a tag <br/>.", "&nbsp;Lead", 42, None, True, ["x"], "",
         "Quote &quot;this&quot; &lt;tag&gt;", "Control\u0007char"]

RECIPE_DOCS: list[Any] = [
    {"@type": "Recipe", "name": "Plain", "recipeYield": "4 servings", "recipeIngredient": ["1 cup rice", "2 eggs"],
     "recipeInstructions": "Cook the rice.\nAdd the eggs."},
    {"@context": "https://schema.org", "@graph": [{"@type": "WebSite", "name": "Site"},
                                                  {"@type": ["Recipe"], "name": "In a graph", "recipeYield": ["6", "6 bowls"],
                                                   "recipeIngredient": ["200 g pasta"],
                                                   "recipeInstructions": [{"@type": "HowToSection", "name": "Sauce",
                                                                           "itemListElement": [{"@type": "HowToStep", "text": "Stir."},
                                                                                               {"@type": "HowToStep", "name": "Serve."}]}]}]},
    [{"@type": "Organization"}, {"@type": "http://schema.org/Recipe", "name": "Second in an array", "ingredients": "3 cups milk"}],
    {"@type": "WebPage", "mainEntity": {"@type": "schema:Recipe", "name": "Main entity", "recipeYield": 2.5}},
    {"@type": "Article", "name": "No recipe"},
    {"@type": "Recipe", "name": "<b>Tagged</b> &amp; long", "recipeYield": "0",
     "recipeIngredient": [f"{i} g flour" for i in range(65)],
     "recipeInstructions": [f"Step {i}." for i in range(24)]},
    {"@type": "Recipe", "recipeInstructions": [" ".join(f"Sentence {i} is quite long, with words." for i in range(30)), "x" * 1100]},
    "just a string",
]

YIELDS = [4, "6 servings", ["2", "2 bowls"], "Makes 8", "4-6", "1.5", "0", 500, "a big pot", None, True, {"v": 4}, [], ["x", 3], 10 ** 400, "1" + "0" * 400]

LINES = [
    "2 cups white rice, rinsed", "1 1/2 lb boneless chicken breast", "½ cup low-sodium chicken broth", "1½ cups whole milk",
    "1 (14.5 oz) can diced tomatoes", "2 15-ounce cans black beans, drained", "3 cloves garlic, minced", "Salt and pepper, to taste",
    "2-3 carrots, peeled", "1 to 2 tbsp honey", "1 tablespoon olive oil", "200 g pasta", "1,5 kg potatoes", "1,000 g flour",
    "a pinch of salt", "a few sprigs thyme", "an apple", "One onion, diced", "twelve eggs", "2 large eggs", "1 cup (240 ml) milk",
    "350 g/12 oz flour", "▢ 1 c. sugar", "• 2 Tbsp. unsalted butter or margarine", "8 fl oz apple juice", "1 fl. oz lemon juice",
    "3 1/4 cups water", "1⁄2 tsp salt", "1/0 cup nothing", "2 (8 ounce) packages cream cheese, softened", "1 (large) onion",
    "4 slices bread", "Juice of 1 lemon", "(optional) parsley", ", just a note", "1 l stock", "500ml milk", "2lbs beef",
    "1 chicken, cut up", "10 1/2 oz soup", "  ", "1 cup/240 ml water", "3 ½ cups flour", "¾", "2 cans (15 oz each) beans",
    "1 pound boneless, skinless chicken breasts, trimmed", "Fresh, chopped parsley", "1 large, ripe, peeled", "chopped, , onion", "large,",
    "1.3333333730698 cups diced carrots (1 large)", "0.66666668653488 cup milk", "2.123456 cups flour", "1.125 lb beef", "0.9999 cup oil",
    "2 T olive oil", "1 t salt", "1 TB butter", "2 ts sugar", "1 heaping cup blueberries", "1 14-ounce can coconut milk", "2 x 400 g tins chickpeas",
    "2 16 oz packages pasta", "Flour: 500 g", "Ground beef, 300 g", "Optional: 1 tbsp honey", "\u200b1 cup oats", "250g sugar",
]
LINKS = ["https://www.example.com/recipe/1/soup/?hid=abc&did=12&lctg=abc&utm_source=mail&utm_medium=email", "https://example.com/r?id=7&utm_campaign=x#steps",
         "https://example.com/r?did=7", "https://example.com/r?fbclid=1&page=2", "https://example.com/r", "https://example.com/r?a=1&b=2", "not a link"]

PASTES = ["For the sauce:\n1 cup tomato\n\n2 tsp sugar\nStep 3:\n", "\r\n1 egg\r\n  • 2 cups milk  \r\n",
          "\n".join(f"{i} g banana" for i in range(1, 66)), ""]

FOODS = ["boneless skinless chicken breasts", "diced tomatoes", "butter or margarine", "fresh berries (any kind)",
         "Salt and pepper to taste", "", "chopped", "low-sodium chicken broth", "large eggs", "Jalapeño peppers", "olive oil, for frying",
         "rice/quinoa", "whole wheat flour plus more for dusting", "a b c d e f g h", "dishes boxes glasses", "asparagus hummus",
         "cheese for serving", "optional parsley", "dried thyme", "extra virgin olive oil", "chicken thighs, bone-in, skin-on",
         "whole-wheat orzo", "reduced-sodium chicken stock", "low sodium", "baby spinach", "scallions", "stock", "red bell pepper", "white wine"]

SERVINGS = [
    (2, "cup", "1/2 cup (79 g)", 79), (1.5, "lb", "3 oz (85 g)", 85), (200, "g", "1 cup (140 g)", 140),
    (2, None, "1 large (50 g)", 50), (3, "clove", "1 clove (3 g)", 3), (1, "tbsp", "1 tsp (5 g)", 5),
    (8, "fl_oz", "1 cup, 8 fl oz (248 g)", 248), (2, None, "3 oz (85 g)", 85), (1, "cup", "3 oz (85 g)", 85),
    (1, "pinch", "1 tsp (6 g)", 6), (None, "cup", "1 cup", 240), (2, "slice", "1 medium (118 g)", 118),
    (0.001, "g", "1 cup (240 g)", 240), (4, "slice", "2 slices (60 g)", 60), (1, "can", "1 can, 12 fl oz (355 g)", 355),
    (1, "l", "1 cup (240 g)", 240), (500, "ml", "1/2 cup (120 g)", 120), (1, "kg", "1 cup (0 g)", 0), (5000, "kg", "1 oz (28 g)", 28),
    (8, None, "4 spears (60 g)", 60), (1, None, "1 cup, chopped (160 g)", 160), (2, "piece", "1 piece (30 g)", 30),
    (1, "tsp", "1 1/2 tsp (7 g)", 7), (3, None, "", 0), (1, "cup", "½ cup (60 g)", 60),
]

CUPS = [(4 / 3, "cup", "1 medium (61 g)", 61, 170393), (1, "tbsp", "1 clove (3 g)", 3, 169230), (0.5, "cup", "1 oz (28 g)", 28, 173420),
        (2, None, "1 medium (61 g)", 61, 170393), (1, "cup", "1 medium (61 g)", 0, 170393), (1, "cup", "1 medium (61 g)", 61, 1),
        (1, "cup", "1/2 cup (80 g)", 80, 170393)]
DRY = [("Rice, white, long-grain, cooked", "1 cup rice"), ("Rice, white, long-grain, cooked", "1 cup cooked rice"),
       ("Lentils, cooked", "1 can lentils"), ("Black beans, cooked", "1 cup black beans"), ("Pasta, cooked", "8 oz pasta"), ("", ""),
       ("Pickle, dill", "1 tablespoon fresh dill"), ("Pickle, dill", "2 dill pickles")]

LIST_ITEMS = [("Banana, raw", 2, "1 medium (118 g)"), ("Chicken breast, roasted", 1, "3 oz (85 g)"), ("Rice", 0.5, "1/2 cup"),
              ("Milk", 1.255, "1 cup"), ("Water", 1200, "1 cup (240 g)"), ("Salt", 0.333, ""), ("Oil", 2.005, "1 tbsp")]


def build() -> dict[str, Any]:
    recipe_cases = []
    for doc in RECIPE_DOCS:
        found = P.find_recipe(doc)
        recipe_cases.append({"doc": doc, "found": found is not None,
                             "recipe": P.recipe_from_jsonld(found) if found is not None else None})
    return {
        "constants": {"max_lines": P.MAX_LINES, "max_line_chars": P.MAX_LINE_CHARS, "max_steps": P.MAX_STEPS,
                      "max_step_chars": P.MAX_STEP_CHARS},
        "text_cases": [{"value": v, "text": P.text_of(v)} for v in TEXTS],
        "recipe_cases": recipe_cases,
        "yield_cases": [{"value": v, "servings": P.yield_of(v)} for v in YIELDS],
        "line_cases": [{"line": line, "parsed": P.parse_line(line)} for line in LINES],
        "link_cases": [{"url": u, "plain": P.plain_link(u)} for u in LINKS],
        "paste_cases": [{"text": t, "lines": list(P.lines_of_text(t)[0]), "cut": P.lines_of_text(t)[1]} for t in PASTES],
        "term_cases": [{"food": f, "terms": P.search_terms(f)} for f in FOODS],
        "serving_cases": [{"amount": a, "unit": u, "serving_desc": d, "serving_g": g, "servings": P.recipe_servings(a, u, d, g)}
                          for a, u, d, g in SERVINGS],
        "cup_g": P.CUP_G,
        "cup_cases": [{"amount": a, "unit": u, "serving_desc": d, "serving_g": g, "fdc_id": i, "servings": P.recipe_servings(a, u, d, g, i)}
                      for a, u, d, g, i in CUPS],
        "dry_cases": [{"name": n, "line": t, "dry": P.sold_dry(n, t), "pickle": P.is_pickle(n, t)} for n, t in DRY],
        "list_text_cases": [{"food_name": n, "servings": s, "serving_desc": d,
                             **{k: v for k, v in vars(list_item({"food_id": 1, "food_name": n, "servings": s, "serving_desc": d})).items()
                                if k in ("name", "amount", "text")}} for n, s, d in LIST_ITEMS],
    }


def render() -> str:
    return json.dumps(build(), indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the committed file is stale")
    args = parser.parse_args()
    text = render()
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run python3 tests/data/gen_lists_recipes_vectors.py", file=sys.stderr)
            return 1
        print(f"{OUT.relative_to(ROOT)} is up to date")
        return 0
    OUT.write_text(text, encoding="utf-8")
    data = build()
    print(f"wrote {OUT.relative_to(ROOT)}: {len(data['line_cases'])} lines, {len(data['recipe_cases'])} recipes, "
          f"{len(data['serving_cases'])} amounts, {len(data['term_cases'])} searches")
    return 0


if __name__ == "__main__":
    sys.exit(main())
