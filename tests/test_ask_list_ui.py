"""Ask's shopping list card (``app/static/js/views/ask.js``, "add_to_list"; design note 53 §10), run in Node against a fake page
and a fake server (``tests/js/ask_list_page.mjs``), so the behaviour is checked without a browser:

* the card names the list Ask heard, or offers "New list: <name>"; nothing is written before Add;
* Add posts exactly what the boxes hold (unticked rows stay off) to the Kitchen screen's own routes, and a new list starts Just me;
* Undo takes back exactly what Add did: rows it made are removed, a merged row gets its old amount back, and a list it made is
  removed when it is empty; Undo AI work covers list adds too;
* Cancel, nothing ticked and a refusal change nothing; on the iPhone the list is found again by its name. No network."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOCK_AI = (ROOT / "app" / "static" / "js" / "mock" / "ai.js").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def ran() -> dict[str, Any]:
    assert shutil.which("node"), "Node.js 22 is needed to run the browser code (CLAUDE.md, Parity)"
    done = subprocess.run(["node", str(ROOT / "tests" / "js" / "ask_list_page.mjs")], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def labels(buttons: list[dict[str, Any]]) -> list[str]:
    return [b["label"] for b in buttons]


def test_the_card_picks_the_list_ask_heard_and_writes_nothing(ran):
    pending = ran["pending"]
    assert pending["lines"][0] == "Add these to a shopping list?"
    assert labels(pending["buttons"]) == ["Add", "Cancel"]
    assert [o["label"] for o in pending["options"]] == ["Home (Household)", "Costco run (Just me)"]
    assert pending["picked"] == "2"
    assert pending["calls"] == [["GET lists"]]  # reading the lists only


def test_add_posts_what_the_boxes_hold_and_undo_removes_exactly_those_rows(ran):
    added = ran["added"]
    posts = [c for c in added["calls"] if c[0] == "POST item"]
    assert posts == [["POST item", 2, {"name": "Milk", "amount": "1 gallon"}], ["POST item", 2, {"name": "Eggs", "amount": "18"}]]
    assert "Added to Costco run" in added["lines"] and labels(added["buttons"]) == ["Undo"]
    assert added["reloads"] == 1  # the Kitchen list shows the new rows
    undone = ran["undone"]
    assert undone["items"] == [[1, "Bread", ""]] and undone["lists"] == [1, 2]
    assert undone["lines"][-1] == "Undone. The list is back as it was."


def test_a_merged_row_gets_its_old_amount_back(ran):
    assert ran["merged"]["items"] == [[2, "milk", "1 quart + 1 gallon"]]
    assert ran["merged_undone"]["calls"][-1] == ["PATCH item", 2, 60, {"amount": "1 quart"}]
    assert ran["merged_undone"]["items"] == [[2, "milk", "1 quart"]]


def test_a_new_list_starts_just_me_and_undo_removes_it_when_empty(ran):
    assert ran["new_pending"]["picked"] == "new"
    assert ran["new_pending"]["options"][-1]["label"] == "New list: Lake trip"
    assert ran["new_added"]["calls"][0] == ["POST list", {"name": "Lake trip", "shared": False}]
    assert ran["new_undone"]["calls"][-1] == ["DELETE list", 100]
    assert ran["new_undone"]["lists"] == [1] and ran["new_undone"]["items"] == []


def test_the_phone_finds_the_list_by_name(ran):
    assert ran["phone"]["picked"] == "7"
    assert "if (card.tool === 'add_to_list')" in MOCK_AI and "list_id: null" in MOCK_AI


def test_cancel_nothing_ticked_and_a_refusal_change_nothing(ran):
    assert ran["none_ticked"]["calls"] == [] and ran["none_ticked"]["lines"][-1] == "Check at least one item, or press Cancel."
    assert ran["cancelled"]["calls"] == [] and ran["cancelled"]["lines"][-1] == "Nothing was added."
    refused = ran["refused"]
    assert refused["items"] == [] and refused["lines"][-1].startswith("A list holds at most 500 items")
    assert not any(b["disabled"] for b in refused["buttons"])


def test_undo_ai_work_covers_list_adds_and_the_model_hears_what_happened(ran):
    assert ran["undo_all"]["items"] == []
    assert ran["thread"][1] == "assistant: The items added to the list were taken off again."
