"""Cook together's screens (design note 57): where they open, their files, and what must ask first."""
from __future__ import annotations

from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
VIEW = (STATIC / "js/views/cook.js").read_text(encoding="utf-8")


def read(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def test_it_opens_from_prep_and_from_a_recipe():
    assert INDEX.count('id="cook-new"') == INDEX.count('id="sheet-cook"') == 1
    assert INDEX.index('id="kx-prep"') < INDEX.index('id="cook-new"') < INDEX.index('id="prep-body"')
    assert "KH.views.cook.open(" in read("js/views/preps.js") and "KH.views.cook.fromRecipe(" in read("js/views/recipes.js")
    assert "openBatch:" in read("js/views/make.js")
    order = [INDEX.index(f'src="js/{p}"') for p in ("mock/batches.js", "mock/cooks.js", "views/make.js", "views/cook.js", "views/preps.js")]
    assert order == sorted(order)
    assert "'/js/views/cook.js'" in read("sw.js") and "'/js/mock/cooks.js'" in read("sw.js")


def test_removing_a_pot_or_a_food_asks_first():
    assert VIEW.count("KH.confirm.inline(") == VIEW.count("ask('DELETE'") == 2


def test_the_pot_is_not_weighed_with_the_food():
    reading = VIEW[VIEW.index("async function weigh("):]
    assert reading.index("if (!zeroed)") < reading.index("if (!empty) return;") < reading.index("input.value = String(r.grams)")


def test_an_open_pot_is_read_only_while_it_is_on_the_screen():
    poll = VIEW[VIEW.index("const poll = async"):]
    assert poll.index("!dlg.open) return;") < poll.index("document.visibilityState !== 'hidden'") < poll.index("ask('GET', url(cook))")
    assert "clearTimeout(st.timer)" in VIEW[VIEW.index("dlg.addEventListener('close'"):]
