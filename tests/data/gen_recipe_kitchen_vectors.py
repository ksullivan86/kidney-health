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
""".splitlines()

EACH_LINES = ["1/2 teaspoon each onion powder, garlic powder and paprika", "1/4 cup each: chopped parsley & chopped cilantro", "2 large eggs",
              "1 tsp each dragon dust and salt", "2 chicken breasts, about 6 oz each", "1 tablespoon each"]

FOODS: list[dict[str, Any]] = [
    {"name": "Chopped onion, bag", "serving_desc": "1/2 cup (80 g)", "serving_g": 80},
    {"name": "Rice, white, cooked", "serving_desc": "1 cup (158 g)", "serving_g": 158},
    {"name": "Bread", "serving_desc": "2 slices (60 g)", "serving_g": 60},
    {"name": "Sauce", "serving_desc": "1 serving", "serving_g": None},
]
SERVING_LINES = ["2 cups chopped onion", "1 cup rice", "1 cup cooked rice", "4 slices bread", "200 g pasta", "1 cup dragon sauce", "Salt to taste"]


def line_of(text: str) -> dict[str, Any]:
    parsed = P.parse_line(text)
    return {**parsed, **K.read_line(parsed)}


def build() -> dict[str, Any]:
    return {
        "plain_words": sorted(K.PLAIN),
        "line_cases": [{"line": t, "read": K.read_line(P.parse_line(t))} for t in LINES],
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
