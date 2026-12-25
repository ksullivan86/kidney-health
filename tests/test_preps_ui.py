"""Meal prep's screens (design note 56): its place in the Kitchen, its files, and the guess of what waits for the day."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
VIEW = (STATIC / "js/views/preps.js").read_text(encoding="utf-8")


def test_prep_is_a_place_of_the_kitchen():
    for wanted in ('data-kx="prep"', 'id="kx-prep"', 'id="prep-new"', 'id="prep-body"', 'id="sheet-prep"'):
        assert INDEX.count(wanted) == 1, wanted
    kitchen = (STATIC / "js/views/kitchen.js").read_text(encoding="utf-8")
    assert "railLink('prep', 'Meal prep')" in kitchen and "KH.views.preps.load()" in kitchen
    assert "'kitchen/prep'" in (STATIC / "js/views/help.js").read_text(encoding="utf-8")
    order = [INDEX.index(f'src="js/{p}"') for p in ("engine/make.js", "mock/preps.js", "views/make.js", "views/preps.js")]
    assert order == sorted(order)
    worker = (STATIC / "sw.js").read_text(encoding="utf-8")
    assert "'/js/views/preps.js'" in worker and "'/js/mock/preps.js'" in worker


def test_removing_and_throwing_out_ask_first():
    assert VIEW.count("KH.confirm.inline(") == 2
    assert "request('DELETE'" in VIEW[VIEW.index("confirmText: 'Remove'"):]


def test_a_container_is_never_weighed_with_the_food():
    """The scale fills in a weight only after Zero, and only once it has read empty since."""
    reading = VIEW[VIEW.index("const read = (r)"):]
    assert reading.index("if (!zeroed)") < reading.index("if (!empty) return;") < reading.index("input.value = String(r.grams)")


def test_no_storage_times_are_given():
    assert not re.search(r"\b(keeps|lasts|good) for\b", VIEW)


def test_what_waits_for_the_day():
    script = """
      const fs = require('fs'); global.window = {}; eval(fs.readFileSync(process.argv[1], 'utf8'));
      const f = (meal, food) => window.KH.make.forLater({ name: meal }, { food_name: food });
      console.log(JSON.stringify([f('Overnight oats', 'Almond milk'), f('Overnight oats', 'Greek yogurt'), f('Overnight oats', 'Rolled oats'),
        f('Berry smoothie', 'Ice cubes'), f('Berry smoothie', 'Protein powder'), f('Beef stew', 'Beef broth'), f('Mac and cheese', 'Milk')]));
    """
    out = subprocess.run(["node", "-e", script, str(STATIC / "js/engine/make.js")], capture_output=True, text=True, check=True, timeout=30)
    assert json.loads(out.stdout) == [True, True, False, True, False, False, False]


def test_the_pantry_lists_what_is_ready_to_eat():
    page = (STATIC / "js" / "views" / "pantry_page.js").read_text(encoding="utf-8")
    assert "ask('/api/batches', 'batches'), ask('/api/preps', 'preps')" in page and "'Ready to eat'" in page


def test_a_food_can_be_scanned_or_taken_from_the_pantry():
    """Owner, 2026-12-25: "the meal prep should also have a scanner or add from pantry". Scanning puts nothing in the pantry."""
    picker = (STATIC / "js/views/foodpick.js").read_text(encoding="utf-8")
    cook = (STATIC / "js/views/cook.js").read_text(encoding="utf-8")
    assert VIEW.count("KH.foodPick.scanButton(") == 2 and "KH.foodPick.pantryList(onFood)" in VIEW  # a new prep, and one more food for it
    assert "KH.foodPick.scanButton(take)" in cook and "KH.foodPick.pantryList(take)" in cook
    assert "'POST'" not in picker and "it.food_id != null" in picker
    assert INDEX.index('src="js/views/foodpick.js"') < INDEX.index('src="js/views/cook.js"')
    assert "'/js/views/foodpick.js'" in (STATIC / "sw.js").read_text(encoding="utf-8")
