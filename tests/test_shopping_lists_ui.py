"""Kitchen → Shopping lists (``js/views/shopping.js``, design note 53 step 2): the card, its wiring, plain titles with a
Household or Just me tag, and a question before anything is removed."""
from __future__ import annotations

from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
VIEW = (STATIC / "js" / "views" / "shopping.js").read_text(encoding="utf-8")
KITCHEN = (STATIC / "js" / "views" / "kitchen.js").read_text(encoding="utf-8")
SW = (STATIC / "sw.js").read_text(encoding="utf-8")


def test_the_card_sits_above_what_the_plan_needs() -> None:
    lists, plan = INDEX.index('id="kitchen-lists"'), INDEX.index('id="shopping-heading"')
    assert INDEX.index('id="view-kitchen"') < lists < plan
    assert '>What the plan needs</h2>' in INDEX and 'id="shopping-to-list"' in INDEX
    for el in ("lists-chips", "lists-tag", "lists-add-name", "lists-add-amount", "lists-items", "lists-clear", "lists-to-pantry",
               "lists-new", "lists-edit", "lists-editor", "lists-delete"):
        assert f'id="{el}"' in INDEX, el


def test_scripts_load_in_order_and_are_cached() -> None:
    order = [INDEX.index(f'<script src="js/{p}"></script>') for p in
             ("engine/shopping.js", "mock/shopping_lists.js", "views/kitchen.js", "views/shopping.js")]
    assert order == sorted(order)
    for p in ("/js/engine/shopping.js", "/js/mock/shopping_lists.js", "/js/views/shopping.js"):
        assert f"'{p}'," in SW, p
    assert "KH.views.shopping.load(id)" in KITCHEN


def test_titles_are_the_name_and_the_tag_is_household_or_just_me() -> None:
    assert "const tagOf = (l) => (l.shared ? 'Household' : 'Just me');" in VIEW
    assert "Just the name, such as Home, Lake or Costco run." in INDEX
    assert " - Household" not in VIEW and " - Just me" not in VIEW


def test_every_remove_asks_first() -> None:
    for call in ("api.removeItem(", "api.remove(", "api.clearTicked("):
        at = VIEW.index(call)
        assert "KH.confirm.inline(" in VIEW[max(0, at - 900):at], call


def test_no_html_sinks() -> None:
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert sink not in VIEW


def test_the_shopping_page_has_progress_and_one_tap_helpers() -> None:
    # design note 55 step 3: the list beside Buy again, Running low and From a recipe.
    view = (STATIC / "js" / "views" / "shopping.js").read_text(encoding="utf-8")
    for wanted in ('id="lists-progress"', 'role="progressbar"', 'id="shop-again"', 'id="shop-low"', 'id="shop-recipe"', 'class="kx-shop-side"'):
        assert wanted in INDEX, wanted
    assert "/again`" in view and "KH.views.pantryPage.isLow" in view and "/to-list`" in view
    assert "innerHTML" not in view
