"""The pantry keeps what the box weighs, a scan brings the pack size, and the Kitchen uses the same scanner (owner, 2026-12-22)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANTRY = (ROOT / "app/static/js/views/pantry.js").read_text(encoding="utf-8")
PAGE = (ROOT / "app/static/js/views/pantry_page.js").read_text(encoding="utf-8")


def test_the_box_rules() -> None:
    done = subprocess.run(["node", "--test", str(ROOT / "tests/js/pantry_box.test.mjs")], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stdout + done.stderr


def test_what_a_box_is_weighed_for_is_picked_first_and_nothing_is_logged_alone() -> None:
    """Owner, 2026-12-25: weigh what you took and log it, or check that the amount is right."""
    assert "[['took', 'I took some'], ['check', 'Check the amount'], ['full', 'It is full']]" in PANTRY
    weigh = PANTRY[PANTRY.index("function showWeigh("):PANTRY.index("const takeFor =")]
    assert weigh.count("KH.api.addEntry(") == 1 and "() => keep(true), { id: 'pantry-w-log' }" in weigh
    for words in ("is not recorded.", "Someone else did, or I don\\'t know", "I ate it", "Leave it", "It matches."):
        assert words in weigh, words
    # the empty box's weight is not known: two weighings of the same box give the difference
    assert "const known = box != null &&" in weigh and "P.tenths(before) - P.tenths(g)" in weigh


def test_logged_food_can_come_out_of_the_pantry_and_shows_its_numbers() -> None:
    add = (ROOT / "app/static/js/views/add.js").read_text(encoding="utf-8")
    facts = (ROOT / "app/static/js/views/foodfacts.js").read_text(encoding="utf-8")
    index = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
    assert 'id="entry-take" checked' in index and "KH.views.pantry.takeFor(created" in add and "status === 'eaten'" in add
    assert "KH.foodFacts.block(food)" in PANTRY and "KH.foodFacts.line(food)" in PANTRY
    assert "'not listed'" in facts and "KH.scan.renderWarning(" in facts and "KH.scan.renderProvenance(" in facts
    assert "KH.foodFacts.line(f)" in (ROOT / "app/static/js/views/receipt.js").read_text(encoding="utf-8")


def test_the_kitchen_opens_the_same_scanner_as_add() -> None:
    assert "scan: (trigger, home, items) => fromPage(trigger, home, items, () => showPhoto())," in PANTRY
    assert "Add from a photo" not in PAGE and "S.photo(" not in PAGE


def test_a_scan_or_a_photo_adds_the_pack_size() -> None:
    assert "row.pack = packFrom(res && res.pack);" in PANTRY
    assert "pack_g: d.pack_g || null" in PANTRY


def test_a_date_field_stays_inside_its_sheet() -> None:
    css = (ROOT / "app/static/css/base.css").read_text(encoding="utf-8")
    assert 'input[type="date"] { min-width: 0; max-width: 100%; }' in css


def test_every_screen_calls_a_pantry_function_that_exists() -> None:
    """Owner, 2026-12-23: Add to pantry on the Add page did nothing. It called a function that was renamed."""
    offered = PANTRY[PANTRY.index("KH.views.pantry = {"):]
    called = set()
    for path in (ROOT / "app/static/js").rglob("*.js"):
        text = path.read_text(encoding="utf-8")
        called |= set(re.findall(r"KH\.views\.pantry\.(\w+)\(", text))
        if re.search(r"const P = KH\.views\.pantry;", text):
            called |= set(re.findall(r"\bP\.(canScan|photoOffered|photo|scan|add|edit|open|weigh)\(", text))
        if path.name == "pantry_page.js":
            called |= set(re.findall(r"\bS\.(\w+)\(", text))
    assert {"scan", "add", "edit", "weigh"} <= called
    for name in called:
        assert re.search(rf"\b{name}(:|,| \}})", offered), name
