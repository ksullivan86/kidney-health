"""Adding food and pantry items with fewer steps (owner, 2026-12-14): scan beside the search, a pantry that starts from a scan,
USDA through the paired server in the iPhone app, and Apple Health read by the iPhone app itself."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
SCAN = (STATIC / "js" / "scan.js").read_text(encoding="utf-8")
PANTRY = (STATIC / "js" / "views" / "pantry.js").read_text(encoding="utf-8")
ADD = (STATIC / "js" / "views" / "add.js").read_text(encoding="utf-8")
BODY = (STATIC / "js" / "views" / "body_import.js").read_text(encoding="utf-8")


def test_scan_and_search_come_before_the_suggestions() -> None:
    add = INDEX[INDEX.index('id="view-add"'):INDEX.index('id="view-plan"')]
    assert add.index('id="food-search"') < add.index('id="btn-scan"') < add.index('id="btn-quick"') < add.index('id="guidance-fits"')
    assert add.index('id="guidance-fits"') < add.index('id="saved-shortcuts"') < add.index('id="food-results"')


def test_the_scan_sheet_has_a_pick_mode_for_the_pantry() -> None:
    assert "function open({ trigger: from = null, onPick = null, onClose = null, use = null } = {})" in SCAN
    assert "done({ food, code: lastCode ? lastCode.code : null, name: food.name, warning: res.warning || null, pack: res.pack ?" in SCAN
    assert "'Use this barcode'" in SCAN  # not found: the digits alone can still go back
    assert "'Scan to add to the pantry'" in SCAN


def test_the_pantry_starts_from_a_scan_and_folds_the_details() -> None:
    assert "btn('Scan to add', 'primary'" in PANTRY and "'Add by hand'" in PANTRY
    assert "scanToAdd" not in PANTRY  # one scanner, Add many, from Add and from the Kitchen (owner, 2026-12-22)
    assert "Read a barcode photo" not in PANTRY
    assert "h('details', { class: 'pantry-more', id: 'pantry-more' }" in PANTRY


def test_usda_in_the_iphone_app_says_what_is_missing() -> None:
    assert "This preview has no server" in ADD  # the online demo only
    assert "const USDA_DISABLED_MSG = DEVICE ? null : MOCK" in ADD
    for words in ("Ask your admin to add one (USDA_API_KEY)", 'make a token "For the iPhone app, both ways"',
                  "pair this iPhone with your server"):
        assert words in ADD, words
    assert "Search USDA for “${q}”" in ADD


def test_the_health_sheet_leads_with_the_apps_own_health_reading() -> None:
    assert '<div id="body-import-live" class="settings-note" role="note" hidden></div>' in INDEX
    assert "'Turn on Apple Health'" in BODY and "phone.postMessage('settings')" in BODY
    assert "Or bring in older readings from a Health export" in BODY


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
@pytest.mark.parametrize("name", ["scan.js", "views/pantry.js", "views/add.js", "views/body_import.js"])
def test_the_views_parse(name: str) -> None:
    subprocess.run(["node", "--check", str(STATIC / "js" / name)], check=True)
