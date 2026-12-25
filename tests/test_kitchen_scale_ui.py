"""The kitchen scale on the page (ROADMAP "A kitchen scale that fills in the grams").

``tests/js/kitchen_scale.test.mjs`` covers when the weight is steady (``js/engine/scale.js``), the demo's pretend scale and the
iPhone app's choice between the server's scale and its own Bluetooth (``js/mock/scale.js``). ``tests/js/kitchen_scale_panel.test.mjs``
covers the panel in the food entry sheet (``js/views/scale.js``). These tests run both and check the page's wiring: the scripts
are loaded and cached, the markup is there with no inline script, grams take a tenth of a gram, and weighing never writes the
demo's or the phone's saved copy. No network.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
SW = (STATIC / "sw.js").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["kitchen_scale.test.mjs", "kitchen_scale_panel.test.mjs", "scale_finds.test.mjs", "amount.test.mjs"])
def test_the_page_side(name: str) -> None:
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    done = subprocess.run(["node", "--test", "--test-timeout=30000", str(ROOT / "tests" / "js" / name)],
                          capture_output=True, text=True, timeout=180, check=False)
    assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-2000:]


def test_the_scripts_are_loaded_in_order_and_cached_for_offline() -> None:
    scripts = re.findall(r'<script[^>]*\ssrc="([^"]+)"', INDEX)
    assert scripts.index("js/engine/body.js") < scripts.index("js/engine/scale.js") < scripts.index("js/core.js")
    assert scripts.index("js/engine/amount.js") < scripts.index("js/views/add.js") and "'/js/engine/amount.js'," in SW
    assert scripts.index("js/mock/lists.js") < scripts.index("js/mock/scale.js") < scripts.index("js/mock/persist.js")
    assert scripts.index("js/views/add.js") < scripts.index("js/views/scale.js")
    for path in ("/js/engine/scale.js", "/js/mock/scale.js", "/js/views/scale.js"):
        assert f"'{path}'," in SW, path


def test_the_panel_markup() -> None:
    grams_field = INDEX.split('<label for="entry-grams">', 1)[1].split("</div>", 1)[0]
    assert 'step="0.1"' in grams_field, "a scale weighs to a tenth of a gram"
    assert 'id="entry-scale-open" hidden' in grams_field, "the button sits in the grams field, so it goes when grams do"
    for id_ in ("entry-scale", "entry-scale-weight", "entry-scale-status", "entry-scale-tare", "entry-scale-take", "entry-scale-done"):
        assert f'id="{id_}"' in INDEX, id_
    assert 'id="entry-scale-status" role="status" aria-live="polite"' in INDEX
    assert 'id="entry-scale-weight" aria-hidden="true"' in INDEX, "the live number would talk over everything"


def test_weighing_is_never_saved() -> None:
    persist = (STATIC / "js" / "mock" / "persist.js").read_text(encoding="utf-8")
    assert "scale(?:\\/|$|\\?)" in persist
    scale = (STATIC / "js" / "mock" / "scale.js").read_text(encoding="utf-8")
    assert "this._" not in scale, "nothing about the scale goes into the account's saved state"
    for word in ("localStorage", "indexedDB", "fetch(", "XMLHttpRequest", "WebSocket"):
        for name in ("mock/scale.js", "views/scale.js", "engine/scale.js"):
            assert word not in (STATIC / "js" / name).read_text(encoding="utf-8"), (name, word)


def test_an_entry_keeps_a_tenth_of_a_gram_when_edited() -> None:
    add = (STATIC / "js" / "views" / "add.js").read_text(encoding="utf-8")
    assert "String(Math.round(entry.grams * 10) / 10)" in add
    assert "if (KH.scale) KH.scale.sheetOpened();" in add


def test_every_screen_that_weighs_uses_the_one_reader() -> None:
    """Owner, 2026-12-25: "the pantry re weigh isnt connecting to the scale (it conneted fine with the add)". The pantry, Make it and
    cook mode each asked for the scale their own way, and only one of them tried them all."""
    views = STATIC / "js" / "views"
    for path in sorted(views.glob("*.js")):
        if path.name not in ("scale.js", "settings.js"):
            assert "/api/scale" not in path.read_text(encoding="utf-8").replace("(GET /api/scale)", ""), path.name
    for name in ("pantry.js", "make.js", "recipes.js"):
        assert "KH.scaleLive.reader(" in (views / name).read_text(encoding="utf-8"), name
    pantry = (views / "pantry.js").read_text(encoding="utf-8")
    assert "'Take over'" in pantry and "'Try the scale'" in pantry


def test_the_iphone_gives_up_on_a_scale_that_never_connects() -> None:
    swift = (ROOT / "ios" / "KidneyHealth" / "Phone" / "KitchenScale.swift").read_text(encoding="utf-8")
    tick = swift.split("private func tick() {", 1)[1].split("\n    }\n", 1)[0]
    assert "Self.connectFor" in tick and "cancelPeripheralConnection" in tick
