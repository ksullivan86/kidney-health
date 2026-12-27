"""Which food a spoken or typed name means, on the shipped list. The cooking foods for reading recipes (raw meat, instant coffee powder)
never stand in the way of the food people eat."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.mcp import tools as T
from conftest import make_settings, signed_in_client

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def find(tmp_path_factory: pytest.TempPathFactory):
    folder = tmp_path_factory.mktemp("names")
    with signed_in_client(make_settings(folder, ROOT / "data" / "foods.json")):
        con = sqlite3.connect(next(folder.rglob("kidney.db")))
        con.row_factory = sqlite3.Row
        user = con.execute("SELECT id FROM users").fetchone()[0]
        yield lambda text: T.find_food(SimpleNamespace(conn=con, user=SimpleNamespace(id=user)), text)
        con.close()


@pytest.mark.parametrize("said, food", [
    ("coffee", "Coffee, brewed"), ("steak", "Beef, top sirloin steak, broiled"), ("pork chop", "Pork loin chop, broiled"),
    ("Coffee, instant, dry", "Coffee, instant, dry"),  # the exact name still finds it
])
def test_the_food_people_eat_is_found(find, said: str, food: str) -> None:
    got = find(said)
    assert isinstance(got, T.Found) and got.row["name"] == food


@pytest.mark.parametrize("said", ["flour", "rice"])
def test_a_name_for_several_foods_is_asked_about(find, said: str) -> None:
    got = find(said)
    assert not isinstance(got, T.Found) and got["reason"] == "several_matches"
