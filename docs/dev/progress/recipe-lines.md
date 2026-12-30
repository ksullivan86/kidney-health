Status: complete

# Recipe lines that need no fixing (2026-12-30)

Goal from the owner: 99 of 100 ingredient lines right without help. Reached: 94 on recipes kept apart until the count. The numbers and
what is left are in [`docs/recipe-import.md`](../../recipe-import.md#how-well-it-works).

## What was done

* About 70 foods and hundreds of words in `scripts/recipe_ingredients.py`; `own`, `tsp` and `drained=-1` are new there.
* More ways of writing a line in `app/recipe_import/parse.py` and `kitchen.py`, with the same rules in the JavaScript twins.
* `up_to_the_cook`: a line without an amount is left out when most lines have one.
* Checked: Python and JavaScript gave the same answer for all 52,000 collected lines. `tools/e2e/recipe_links.py` imported three pasted
  recipes and nine real links on the web page and the iPhone app's page: 136 of 139 lines of the real links needed no help at the first try.

## Decisions

* Cajun seasoning, gochujang, curry paste, mascarpone and dashi are asked about. USDA has nothing close enough.
* The collected recipes are other people's texts, so they are not in the repository. To count again, collect fresh ones.

## Not tried

* A real AI for the lines still open. The sites that turn automated readers away (EatingWell, Allrecipes, Serious Eats): their lines were typed in.
* A real iPhone.
