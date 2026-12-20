"""Ask's "change this entry" card (``app/static/js/views/ask.js``, "change_entry") and the day-long Undo AI work, run in Node
against a fake page and a fake server (``tests/js/ask_entry_page.mjs``). No network.

Owner, 2026-12-19: Ask said it could not edit an entry, and "i also dont see a undo what Ai did"."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOCK_AI = (ROOT / "app" / "static" / "js" / "mock" / "ai.js").read_text(encoding="utf-8")
AUTH = (ROOT / "app" / "static" / "js" / "views" / "auth.js").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def ran() -> dict[str, Any]:
    assert shutil.which("node"), "Node.js 22 is needed to run the browser code (CLAUDE.md, Parity)"
    done = subprocess.run(["node", str(ROOT / "tests" / "js" / "ask_entry_page.mjs")], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_undo_ai_work_is_always_there_and_greyed_out_when_empty(ran):
    assert ran["button_at_start"] == {"hidden": False, "disabled": True}


def test_the_card_changes_nothing_until_change_and_undo_puts_the_old_food_back(ran):
    pending = ran["pending"]
    assert pending["calls"] == []
    assert pending["lines"][0] == "Change this entry? Dinner, 2026-12-18"
    assert "Before" in pending["lines"] and "After" in pending["lines"]
    changed = ran["changed"]
    assert changed["calls"] == [["PUT entry", 5, {"food_id": 12, "grams": 250}]]
    assert changed["entry"]["food_name"] == "Orange chicken sauce" and changed["reloads"] == 1
    assert "It was: Orange chicken lighter, 2.5 servings · 250 g." in changed["lines"]
    assert changed["kept"]["records"] == [{"kind": "entry", "data": {"entry_id": 5, "body": {"food_id": 11, "grams": 250}}}]
    assert changed["undo_all_disabled"] is False
    undone = ran["undone"]
    assert undone["calls"] == [["PUT entry", 5, {"food_id": 11, "grams": 250}]]
    assert undone["entry"]["food_name"] == "Orange chicken lighter" and undone["kept"] is False and undone["undo_all_disabled"] is True


def test_a_usda_food_is_added_first(ran):
    assert ran["usda"]["calls"] == [["POST import", 77], ["PUT entry", 5, {"grams": 250, "food_id": 900}]]


def test_a_refusal_keeps_the_card_and_cancel_changes_nothing(ran):
    assert ran["refused"]["lines"][-1] == "This entry was changed on another device"
    assert ran["refused"]["entry"]["food_id"] == 11
    assert ran["cancelled"]["lines"][-1] == "Nothing was changed." and ran["cancelled"]["entry"]["food_id"] == 11


def test_the_days_saves_outlive_the_page_but_not_the_day(ran):
    assert ran["reloaded"] == {"disabled": False, "hidden": False}
    assert ran["reloaded_question"] == ["Undo everything Ask saved today? 2 saves are undone, newest first."]
    done = ran["reloaded_undone"]
    assert done["entry"]["food_id"] == 11 and done["kept"] is False and done["disabled"] is True
    assert ran["old_day"] == {"disabled": True, "kept": False}


def test_signing_out_forgets_them_and_the_phone_finds_the_entry_by_its_own_id():
    assert "localStorage.removeItem(`kh.ask.work.${who}`)" in AUTH
    assert "if (card.tool === 'change_entry')" in MOCK_AI
