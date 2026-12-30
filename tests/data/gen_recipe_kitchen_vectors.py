#!/usr/bin/env python3
"""Generate tests/data/recipe_kitchen_vectors.json: an ingredient line → its food and its weight.

    python3 tests/data/gen_recipe_kitchen_vectors.py           # rewrite the file
    python3 tests/data/gen_recipe_kitchen_vectors.py --check   # exit 1 when the committed file is stale

Produced by ``app/recipe_import/kitchen.py`` and replayed by ``node tests/js/run_vectors.mjs`` against
``app/static/js/engine/recipe_kitchen.js``. The lines are the kinds recipe sites write, typed for this test.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "recipe_kitchen_vectors.json"
sys.path.insert(0, str(ROOT))

from app.recipe_import import kitchen as K  # noqa: E402
from app.recipe_import import parse as P  # noqa: E402

LINES = """1 cup whole-wheat orzo
1 tablespoon olive oil
1.3333333730698 cups diced carrots (1 large)
1.3333333730698 cups diced fennel bulb (1 medium bulb)
1 cup chopped onion
1 tablespoon minced garlic
1.5 teaspoons dried oregano
4 cups reduced-sodium chicken broth
0.5 teaspoon salt
0.25 teaspoon ground pepper
1 pound boneless, skinless chicken breast
0.25 cup lemon juice
0.5 cup crumbled feta cheese
1 tablespoon minced fresh dill
1 medium pineapple, peeled and cored
12 slices bacon
3 cloves garlic, minced
1 head garlic
2 heads broccoli, cut into florets
1 bunch cilantro
1 (14.5 oz) can diced tomatoes
2 15-ounce cans black beans, drained and rinsed
2 x 400 g tins chickpeas
1 14 oz can coconut milk
Salt and pepper, to taste
Kosher salt
Olive oil, for frying
Fresh parsley, for garnish
1 pinch cayenne pepper
Juice of 1 lemon
Zest and juice of 1 lime
2 tablespoons lemon zest
4 tablespoons butter, melted
1 stick unsalted butter
2 large eggs, beaten
3 egg whites
2 cups all-purpose flour, plus more for dusting
1 cup packed brown sugar
1 cup heavy cream
1/2 cup sour cream or Greek yogurt
200 g pasta
8 oz spaghetti
2 cups cooked white rice
1 1/2 cups long grain white rice
1 cup dried lentils
1 cup canned lentils
1 lb ground beef
Ground beef, 300 g
Optional: 1/4 cup raisins
2 large carrots, peeled and sliced
1 large onion, finely chopped
2 stalks celery, diced
1 inch piece ginger, grated
4 cups baby spinach
1 cup shredded cheddar cheese
1/2 cup grated Parmesan
2 slices bread
1 cup dragon sauce
1 packet mystery mix
6 skewers
Parchment paper
1 cup water
2 tbsp low sodium soy sauce
1 tsp vanilla extract
1 tbsp honey
2 lb chicken thighs, bone-in, skin-on
1 rotisserie chicken
6 cherry tomatoes sliced in half
4 rashers smoked streaky bacon, finely chopped
4 chicken breasts (, 150 - 180g / 5 - 6 oz each)
soured cream to serve
2 cups shredded rotisserie chicken
1 whole chicken (about 4 pounds)
1 whole chicken breast
2 lb boneless, skinless chicken thighs
4 salmon fillets
2 green onions, sliced
1 avocado
1/2 red bell pepper
1 cup frozen peas
heaping cup blueberries
2 T olive oil
1 kg potatoes
some chives
1 cup / 150g grated cheddar
1 dozen eggs
2 lbs. bone-in pork chops
1 can adzuki beans
1 cup dried adzuki beans
1 tsp Old Bay seasoning
1/2 cup sourdough discard
1 cup pearl onions
1 baguette
2 tablespoons tomato puree
1 cup tomato puree
3 ozs prosciutto
1 cup vegan mayonnaise
2- to 4-pound pork shoulder, trimmed
1 (3-lb) whole chicken
Optional toppings: sour cream
1 tsp liquid smoke
1/4 cup mirin
1 cup gochujang
2 tablespoons coconut sugar
2 lb chicken wings
1 cup asiago cheese
1 tbsp Worcestershire sauce
honey
1 cup quinoa
2 cups oat milk
1 (15 oz) can black beans, drained
1 can (15 oz) black beans, drained
2 cans (15 ounces) chickpeas
1 can chickpeas (240 g drained)
1 can (15 oz) sliced peaches, drained
1 (14 1/2 ounce) can green beans
1 cup green beans
1 (4 oz) can sliced mushrooms
2 cans (15 oz) black-eyed peas
2 (15-ounce cans) white beans
(2) 15-ounce cans kidney beans
1 28- ounce can crushed tomatoes
14 oz.crushed tomatoes
1 1/2 cups long grain or basmati brown rice
2 tablespoons freshly grated or shredded parmesan cheese
2 tomatoes (or one 14 oz can diced tomatoes)
half of a medium red onion
up to 3 tbsp olive oil
3-or-so cups baby spinach
4. Cherries
Kernels from 2 ears corn
2 tbsp packed brown sugar
60 mini marshmallows
60 wonton wrappers
4 strip steaks (7 ounces, 1 inch thick)
4 salmon fillets (wild caught, about 170 grams each)
12 almonds (~10 pieces, 15g/0.5oz)
2 cups gammon or ham stock
1/2 cup add-ins: chocolate chips
1/3 cup orange (apricot or pineapple marmalade)
2 peppers
1 cup vanilla
1.6 kg whole free-range chicken
4 chickens, 1 kg each
1 lime (juiced)
1 orange zested
2 lemons (1 juiced, 1 sliced)
1 teaspoon coriander
1 tablespoon coriander, chopped
2 cups chicken stock, low sodium
1 cup mushrooms (washed and dried with paper towel)
1 cup full-fat sour cream
1 cup jackfruit in brine or water
1/4 cup butter ((unsalted (or salted)))
1/2 cup almond paste
""".splitlines()

# A whole recipe: most lines have an amount, so the ones without are things to serve with it.
RECIPES = [["1 lb ground turkey", "1 onion, chopped", "1 can black beans", "2 cups broth", "white rice", "dragon crackers", "chicken breast", "tortillas 6"],
           ["white rice", "onions", "1 cup milk"], ["white rice", "1 cup milk"]]

EACH_LINES = ["1/2 teaspoon each onion powder, garlic powder and paprika", "1/4 cup each: chopped parsley & chopped cilantro", "2 large eggs",
              "1 tsp each dragon dust and salt", "2 chicken breasts, about 6 oz each", "1 tablespoon each"]

FOODS: list[dict[str, Any]] = [
    {"name": "Chopped onion, bag", "serving_desc": "1/2 cup (80 g)", "serving_g": 80},
    {"name": "Rice, white, cooked", "serving_desc": "1 cup (158 g)", "serving_g": 158},
    {"name": "Bread", "serving_desc": "2 slices (60 g)", "serving_g": 60},
    {"name": "Sauce", "serving_desc": "1 serving", "serving_g": None},
]
SERVING_LINES = ["2 cups chopped onion", "1 cup rice", "1 cup cooked rice", "4 slices bread", "200 g pasta", "1 cup dragon sauce", "Salt to taste"]


def recipe_of(lines: list[str]) -> list[dict[str, Any]]:
    parsed = [P.parse_line(text) for text in lines]
    read = [K.read_line(line) for line in parsed]
    K.up_to_the_cook(parsed, read)
    return read


def line_of(text: str) -> dict[str, Any]:
    parsed = P.parse_line(text)
    return {**parsed, **K.read_line(parsed)}


def build() -> dict[str, Any]:
    return {
        "plain_words": sorted(K.PLAIN),
        "line_cases": [{"line": t, "read": K.read_line(P.parse_line(t))} for t in LINES],
        "recipe_cases": [{"lines": lines, "read": recipe_of(lines)} for lines in RECIPES],
        "each_cases": [{"line": t, "lines": K.split_each(t)} for t in EACH_LINES],
        "serving_cases": [{"line": t, "food": f, "own": own, "servings": K.line_servings(line_of(t), f, own=own)}
                          for t in SERVING_LINES for f in FOODS for own in (False, True)],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the committed file is stale")
    args = parser.parse_args()
    data = build()
    text = json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run python3 tests/data/gen_recipe_kitchen_vectors.py", file=sys.stderr)
            return 1
        print(f"{OUT.relative_to(ROOT)} is up to date")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(data['line_cases'])} lines, {len(data['serving_cases'])} amounts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
