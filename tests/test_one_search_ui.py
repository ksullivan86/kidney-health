"""One search on Add (owner, 2026-12-20: "remove the search usda and instead have a full search that searches usda but also
basically everything else in feedme and tags what it is"). The search box finds foods, saved meals, recipes and pantry items,
then USDA once typing stops, and each row says where it came from. No network."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
ADD = (STATIC / "js" / "views" / "add.js").read_text(encoding="utf-8")
PICK = (STATIC / "js" / "views" / "foodpick.js").read_text(encoding="utf-8")
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")


def test_the_search_usda_button_is_gone_and_the_box_says_what_it_finds():
    actions = INDEX[INDEX.index('<div class="add-actions">'):INDEX.index('<div class="ai-add" id="ai-add-slot"')]
    assert 'id="btn-usda"' not in INDEX and "Search USDA\n" not in actions
    assert 'placeholder="Search foods, meals, recipes, pantry"' in INDEX
    assert '<dialog id="sheet-usda"' in INDEX  # "More from USDA" still opens the full USDA search


def test_every_row_is_tagged_with_its_source():
    names = (ROOT / "app/static/js/views/food_sources.js").read_text(encoding="utf-8")
    names = names[names.index("const NAMES = {"):]
    names = names[:names.index("};")]
    for word in ("'Food list'", "'USDA'", "'Open Food Facts'", "'Your food'"):
        assert word in names, word
    assert "f.source ? KH.foodSource.tag(f) : null" in ADD
    for tag in ("'Recipe'", "'Meal'", "'Pantry'", "'USDA', async (b) =>"):
        assert tag in ADD, tag


def test_meals_recipes_and_pantry_come_first_and_usda_waits_for_typing_to_stop():
    run = ADD[ADD.index("async function runSearch()"):ADD.index("searchInput.addEventListener('input'")]
    assert "if (q && !state.category) { searchEverywhere(q, reqId, res.foods || []); usdaLater(q, reqId, res.foods || []); offerEstimate(q, reqId); }" in run
    every = ADD[ADD.index("async function searchEverywhere("):ADD.index("let usdaTimer = null;")]
    assert "if (reqId !== searchRequest) return;" in every  # an older search never adds to a newer list
    assert "resultsEl.prepend(...rows);" in every
    later = ADD[ADD.index("function usdaLater("):ADD.index("function foodRow(f)")]
    assert "!KH.foodPick.canUsda(q)) return;" in later and "q.length >= 3" in PICK and "}, 700);" in later  # one USDA request per pause, not per key
    assert "if (e.status === 503 && !DEVICE()) usdaOff = true; return []; }" in PICK  # a server without a USDA key adds nothing and shows no error
    assert "!known.has(f.fdc_id)" in PICK  # a USDA food already in the list is not shown twice
    assert "x.s > 0.5" in PICK  # "Squash, raw" is no answer to "turkey and butternut squash chili"


def test_a_pasted_link_is_read_as_a_recipe():
    run = ADD[ADD.index("async function runSearch()"):ADD.index("searchInput.addEventListener('input'")]
    assert run.index("renderLink(q); return;") < run.index("api.foods(")  # the link is not searched for as a food, here or at USDA
    assert "KH.recipeImportView.open({ trigger: read, url," in ADD


def test_no_food_search_is_a_dead_end():
    """A family member, 2026-12-26: "Won't find the item and won't let me fix it". Each search for one more food goes on to USDA and
    offers to add the food from its label."""
    for name in ("recipe_import", "recipe_edit", "plan", "preps", "cook"):
        assert "KH.foodPick.more(" in (STATIC / "js" / "views" / f"{name}.js").read_text(encoding="utf-8"), name
    assert "as a new food" in PICK and "openQuick" in PICK


def test_a_row_without_a_colour_mark_uses_the_whole_width():
    """Owner's screenshot, 2026-12-24: a USDA result was squeezed into the narrow column of the colour mark, one word a line."""
    css = (ROOT / "app/static/css/base.css").read_text()
    assert ".row-main:first-child { grid-column: 1 / -1; }" in css


def test_a_dish_that_is_not_found_can_be_estimated():
    offer = ADD[ADD.index("async function offerEstimate("):ADD.index("let usdaTimer = null;")]
    assert "st.features.parse_meal" in offer and "KH.ai.openDescribe({ say: q, trigger: b })" in offer
