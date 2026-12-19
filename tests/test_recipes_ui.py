"""The recipe book's screen (``app/static/js/views/recipes.js``, design note 53 step 8), checked from its source: the card's
search and chips, the recipe sheet, cook mode and timers, and that Cooked it asks first. The rules it uses (timers, scaling, the
pantry marks) are checked against the server by ``tests/data/recipe_vectors.json``. No network."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
VIEW = (STATIC / "js" / "views" / "recipes.js").read_text(encoding="utf-8")
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
SW = (STATIC / "sw.js").read_text(encoding="utf-8")
KITCHEN = (STATIC / "js" / "views" / "kitchen.js").read_text(encoding="utf-8")


def test_the_card_has_search_and_chips_and_the_sheet_exists() -> None:
    for wanted in ('id="recipes-q"', 'id="recipes-chips"', 'id="kitchen-recipes"', 'id="sheet-recipe"', 'aria-labelledby="sheet-recipe-title"'):
        assert wanted in INDEX, wanted
    for label in ("'All'", "'Favourites'", "'I can make'"):
        assert label in VIEW
    assert "KH.views.recipes.load()" in KITCHEN  # the Kitchen tab draws the card through the recipe book


def test_the_scripts_load_in_order_and_work_offline() -> None:
    order = [INDEX.index(f'<script src="{p}"></script>') for p in
             ("js/engine/recipes.js", "js/mock/recipes.js", "js/views/recipes.js", "js/views/kitchen.js")]
    assert order == sorted(order)
    for path in ("/js/engine/recipes.js", "/js/mock/recipes.js", "/js/views/recipes.js"):
        assert f"'{path}'" in SW


def test_cooked_it_asks_first_and_saves_only_on_confirm() -> None:
    ask = VIEW[VIEW.index("function askCooked"):VIEW.index("// ---- timers")]
    assert "KH.confirm.inline(" in ask
    assert ask.index("KH.confirm.inline(") < ask.index("api.cooked(")
    assert "onConfirm: async () =>" in ask and "Take what it uses out of the pantry" in ask


def test_timers_and_cook_mode() -> None:
    assert "Start a timer for ${t.label}" in VIEW
    assert "navigator.wakeLock" in VIEW and "release()" in VIEW  # the screen stays on in cook mode only
    assert "Step ${i + 1} of ${d.steps.length}" in VIEW
    assert "role: 'timer'" in VIEW and "'aria-live': 'polite'" in VIEW
    assert "dlg.addEventListener('close', () => { stopCook(); })" in VIEW


def test_no_markup_from_strings_and_safe_links() -> None:
    assert not re.search(r"innerHTML|insertAdjacentHTML|outerHTML", VIEW)
    assert "rel: 'noopener noreferrer'" in VIEW
    assert "fetch(" not in VIEW  # every request goes through KH.request
