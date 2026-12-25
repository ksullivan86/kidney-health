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
    assert "'All'" in VIEW
    for label in ("'Favourites'", "'I can make now'", "'Cooked lately'"):
        assert label in KITCHEN  # the Kitchen's own menu (design note 55)
    assert "KH.views.recipes.load()" in KITCHEN  # the Kitchen tab draws the library through the recipe book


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
    assert "dlg.addEventListener('close', () => { const was = my.cook != null; stopCook();" in VIEW


def test_no_markup_from_strings_and_safe_links() -> None:
    assert not re.search(r"innerHTML|insertAdjacentHTML|outerHTML", VIEW)
    assert "rel: 'noopener noreferrer'" in VIEW
    assert "fetch(" not in VIEW  # every request goes through KH.request


def test_a_step_shows_the_foods_it_uses() -> None:
    import json
    import subprocess
    script = (
        "global.window={};require(process.argv[1]);const R=window.KH.recipeRules;"
        "const n=['Rice, white, long-grain, cooked','Egg, hard-boiled','Black beans','Onions, raw','Olive oil'];"
        "console.log(JSON.stringify(['Cook the rice.','Scramble the eggs.','Add the beans and onion.','Heat the oil.','Stir well.']"
        ".map((s)=>R.stepFoods(s,n))));"
    )
    done = subprocess.run(["node", "-e", script, str(STATIC / "js" / "engine" / "recipes.js")], capture_output=True, text=True, check=True)
    assert json.loads(done.stdout) == [[0], [1], [2, 3], [4], []]


def test_ipad_and_computer_get_two_columns_and_a_full_screen_cook_mode() -> None:
    css = (STATIC / "css" / "plan.css").read_text(encoding="utf-8")
    wide = css[css.index("@media (min-width: 900px) {\n  #sheet-recipe"):]
    assert "@media (min-width: 700px) {\n  .recipe-layout { display: grid;" in css and ".cook-all { display: flex; }" in wide
    assert "dlg.classList.add('cooking')" in VIEW and "classList.remove('cooking')" in VIEW
    assert "'ArrowRight'" in VIEW and "'ArrowLeft'" in VIEW and "touchend" in VIEW  # swipe and keys move between steps
    assert "'aria-current': k === i ? 'step' : null" in VIEW and "role: 'progressbar'" in VIEW


def test_weighing_a_food_says_how_much_more_and_when_it_is_done() -> None:
    import json
    import subprocess
    script = (
        "global.window={};require(process.argv[1]);const R=window.KH.recipeRules;"
        "console.log(JSON.stringify([[5,4.2],[5,6.2],[400,390],[400,380],[400,0.2],[400,420],[0,3]].map(([t,g])=>R.weighed(t,g).state)));"
    )
    done = subprocess.run(["node", "-e", script, str(STATIC / "js" / "engine" / "recipes.js")], capture_output=True, text=True, check=True)
    assert json.loads(done.stdout) == ["done", "over", "done", "adding", "empty", "over", "empty"]


def test_cook_mode_weighs_on_the_scale_and_lets_it_go() -> None:
    js = (STATIC / "js" / "views" / "recipes.js").read_text()
    scale = (STATIC / "js" / "views" / "scale.js").read_text()
    assert "KH.scaleLive = { there: scaleThere, reader, picker }" in scale
    assert "/api/scale/release" in scale
    assert "Weigh them one by one" in js and "SETTLE_MS" in js
    # stopping cook mode (and closing the sheet, which stops it) lets go of the scale
    assert "function stopCook() { my.cook = null; stopWeigh();" in js


def test_the_kitchen_has_its_own_menu_and_addresses() -> None:
    # design note 55: a sidebar on a wide screen, the switch and picker on a phone, and #kitchen/<place> addresses.
    for wanted in ('id="kx-rail"', 'class="segmented kx-switch"', 'id="kx-pick"', 'id="kx-library"', 'id="kx-recipe"', 'id="kx-shop"', 'id="kx-pantry"'):
        assert wanted in INDEX, wanted
    assert "history.pushState(null, '', url)" in KITCHEN and "window.addEventListener('popstate'" in KITCHEN
    core = (STATIC / "js" / "core.js").read_text()
    assert "location.hash.replace('#', '').split('/')[0] !== name" in core  # a view keeps its place after the slash
    assert "function showPage(" in VIEW and "function showLibrary(" in VIEW
    css = (STATIC / "css" / "plan.css").read_text()
    assert ".main:has(#view-kitchen:not([hidden])) { max-width: 1440px; }" in css
    assert ".recipe-grid {" in css


EDIT = (STATIC / "js" / "views" / "recipe_edit.js").read_text(encoding="utf-8")


def test_the_recipe_editor_is_a_full_page() -> None:
    # design note 55 step 2: #kitchen/new and #kitchen/edit/<id>, everything about a recipe on one page.
    assert 'id="kx-edit"' in INDEX and "'/js/views/recipe_edit.js'" in SW
    assert INDEX.index('<script src="js/views/recipes.js"></script>') < INDEX.index('<script src="js/views/recipe_edit.js"></script>')
    assert "go('new')" in KITCHEN and "edit/${id}" in VIEW and "KH.views.recipeEdit.show(" in KITCHEN
    for field in ("ed-name", "ed-note", "ed-hint", "ed-makes", "ed-prep", "ed-cook", "ed-tags", "ed-source", "ed-want", "ed-newcol",
                  "ed-food-q", "ed-sec-", "ed-fnote-", "ed-step-", "ed-notes", "ed-photo"):
        assert field in EDIT, field
    # the lines always go with the foods, so a section stays with its food
    save = EDIT[EDIT.index("async function submit"):EDIT.index("function leave")]
    assert "lines: ed.items.map(" in save and save.index("api.save(") < save.index("api.change(")


def test_the_editor_asks_before_removing_and_collections_have_their_menu() -> None:
    for what in ("'Delete recipe'", "'Remove photo'"):
        part = EDIT[EDIT.index(what) - 600:EDIT.index(what) + 300]
        assert "KH.confirm.inline(" in part, what
    assert "'Delete collection'" in VIEW and "KH.confirm.inline(box, del" in VIEW
    assert "recipes/c/${c.id}" in KITCHEN and "'Want to try'" in KITCHEN
    assert "<script" not in EDIT and "innerHTML" not in EDIT  # text only, no inline scripts


PANTRY_PAGE = (STATIC / "js" / "views" / "pantry_page.js").read_text(encoding="utf-8")
PANTRY_SHEET = (STATIC / "js" / "views" / "pantry.js").read_text(encoding="utf-8")


def test_the_pantry_has_a_full_page_and_keeps_the_quick_sheet() -> None:
    # design note 55 step 4: #kitchen/pantry is the whole pantry; the sheet stays the quick view in Add.
    for wanted in ('id="kx-pantry"', 'id="kp-q"', 'id="kp-sort"', 'id="kp-chips"', 'id="kp-body"', 'id="btn-pantry"'):
        assert wanted in INDEX, wanted
    assert "'/js/views/pantry_page.js'" in SW and "KH.views.pantryPage.load()" in KITCHEN
    for label in ("'Use soon'", "'Running low'", "'Not linked'", "'Add by hand'", "'Scan to add'", "'To the list'"):
        assert label in PANTRY_PAGE, label
    # Edit opens the sheet at the item, where Remove asks first; from the page the sheet closes when done
    assert "S.edit(it, trigger" in PANTRY_PAGE and "const done = () => { if (st.fromPage) dlg.close(); else showList(); };" in PANTRY_SHEET
    assert "innerHTML" not in PANTRY_PAGE


def test_a_phone_shows_one_part_of_a_recipe_at_a_time_and_cooks_full_screen():
    js = (STATIC / "js" / "views" / "recipes.js").read_text(encoding="utf-8")
    css = (STATIC / "css" / "plan.css").read_text(encoding="utf-8")
    for part, label in (("foods", "Ingredients"), ("steps", "Steps"), ("more", "More")):
        assert f"['{part}', '{label}']" in js and f"recipe-part part-{part}" in js
        assert f'.recipe-page[data-part="{part}"] .part-{part}' in css
    assert "\n#sheet-recipe.cooking { width: 100vw;" in css  # not only on a wide screen
