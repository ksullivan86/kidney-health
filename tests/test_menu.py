"""The household's menu for a Kitchen Wall (app/menu.py; design note 44 §7; schema step 62)."""
from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path


from app import menu
from conftest import add_user
from test_household import food
from test_kitchen import call, house, make_token  # noqa: F401 (house is a fixture)
from test_making import jpeg64

ROOT = Path(__file__).resolve().parents[1]


def dish(client, name: str, items: list[tuple[int, float]], **more) -> int:
    r = client.post("/api/meals", json={"name": name, "items": [{"food_id": f, "servings": s} for f, s in items], **more})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def show(client, on: bool) -> None:
    r = client.put("/api/household/menu", json={"show": on})
    assert r.status_code == 204, r.text


def names(app, token: str) -> list[tuple]:
    return [(m["name"], m["group"], m["missing"]) for m in call(app, token, "GET", "/menu").json()["menu"]]


def test_the_wall_reads_the_dishes_by_what_the_pantry_has(house):  # noqa: F811
    owner, sam = house
    token = make_token(owner, can_change=False)["token"]
    rice, beef, peas, salt = (food(owner, n) for n in ("Rice", "Beef", "Peas", "Salt"))
    stew = dish(owner, "Beef stew", [(beef, 2), (peas, 1), (salt, 0.5)], servings_made=4, steps=["Brown the beef."], source_url="https://example.com/stew", note="Mine")
    dish(owner, "Rice bowl", [(rice, 1)])
    dish(owner, "Beef and peas", [(beef, 1), (peas, 1)])
    # Nothing in the pantry: one plain list, with no groups.
    empty = call(owner.app, token, "GET", "/menu").json()
    assert empty["has_pantry"] is False and {m["group"] for m in empty["menu"]} == {None}
    for f, name in ((rice, "Rice"), (peas, "Peas"), (salt, "Salt")):
        assert owner.post("/api/pantry", json={"name": name, "food_id": f, "open_g": 900}).status_code == 201
    r = call(owner.app, token, "GET", "/menu")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert names(owner.app, token) == [("Rice bowl", "ready", []), ("Beef and peas", "few", ["Beef"]), ("Beef stew", "few", ["Beef"])]
    got = next(m for m in r.json()["menu"] if m["meal_id"] == stew)
    assert set(got) == {"meal_id", "name", "by", "meal_hint", "group", "missing", "ingredients", "servings_made", "steps", "source_url", "picture", "photo"}
    assert (got["by"], got["servings_made"], got["steps"], got["source_url"], got["picture"], got["photo"]) == \
        ("admin", 4, ["Brown the beef."], "https://example.com/stew", "plate", None)
    assert got["ingredients"][0]["name"] == "Beef" and got["ingredients"][0]["grams"] == 200
    assert "kcal" not in r.text and "Mine" not in r.text  # no nutrition and no notes


def test_each_person_decides_and_only_the_household_is_read(house):  # noqa: F811
    owner, sam = house
    token = make_token(owner)["token"]
    dish(owner, "Owner soup", [(food(owner, "Leek"), 1)])
    sams = dish(sam, "Sam toast", [(food(sam, "Bread"), 1)])
    pat = add_user(owner, "pat")
    pats = dish(pat, "Pat pie", [(food(pat, "Pie crust"), 1)])
    assert [n for n, _, _ in names(owner.app, token)] == ["Owner soup"]  # an owner's are on, a member's are not
    assert [c.get("/api/household/kitchen-tokens").json()["menu"] for c in house] == [True, False]
    plan = {"date": "2026-12-25", "meal": "dinner", "meal_id": sams}
    assert call(owner.app, token, "POST", "/plan", json=plan).status_code == 404
    show(sam, True)
    assert [n for n, _, _ in names(owner.app, token)] == ["Owner soup", "Sam toast"]
    planned = call(owner.app, token, "POST", "/plan", json=plan)
    assert planned.status_code == 201 and planned.json()["name"] == "Sam toast"
    assert call(owner.app, token, "POST", "/plan", json={**plan, "meal_id": pats}).status_code == 404
    show(owner, False)
    assert [n for n, _, _ in names(owner.app, token)] == ["Sam toast"]
    assert sam.get("/api/meals").json()["meals"][0]["name"] == "Sam toast"
    assert pat.put("/api/household/menu", json={"show": True}).status_code == 404
    assert owner.get(f"/api/meals/{sams}/photo").status_code == 404  # on the menu is not in the app


def test_a_dishs_photo(house):  # noqa: F811
    owner, sam = house
    token = make_token(owner, can_change=False)["token"]
    mine = dish(owner, "Soup", [(food(owner, "Leek"), 1)])
    sams = dish(sam, "Toast", [(food(sam, "Bread"), 1)])
    for client, meal in ((owner, mine), (sam, sams)):
        assert client.put(f"/api/meals/{meal}/photo", json={"jpeg": jpeg64()}).status_code == 200
    got = call(owner.app, token, "GET", f"/menu/{mine}/photo")
    assert got.json()["sha"] == call(owner.app, token, "GET", "/menu").json()["menu"][0]["photo"] and got.headers["cache-control"] == "no-store"
    assert call(owner.app, token, "GET", f"/menu/{sams}/photo").status_code == 404
    show(sam, True)
    assert call(owner.app, token, "GET", f"/menu/{sams}/photo").status_code == 200
    assert {m["name"]: bool(m["photo"]) for m in call(owner.app, token, "GET", "/menu").json()["menu"]} == {"Soup": True, "Toast": True}
    assert call(owner.app, "khk_" + "x" * 43, "GET", "/menu").status_code == 401


def test_the_groups_and_pictures_match_the_app():
    """The same meals and pantries through js/engine/make.js."""
    rng = random.Random(7)
    cases = []
    for _ in range(300):
        items = [{"food_id": f, "food_name": f"F{f}", "servings": rng.choice([0.5, 1, 2.25]), "serving_g": rng.choice([None, 30, 100]), "hidden": rng.random() < 0.1}
                 for f in rng.sample(range(1, 7), rng.randint(1, 5))]
        pantry = [{"food_id": rng.choice([None, *range(1, 7)]), "unit": rng.choice(["g", "g", "ml", "pcs"]), "packs": rng.randint(0, 2),
                   "open_g": rng.choice([None, 0, 20, 200]), "on_hand_g": rng.choice([None, 0, 49.96, 100, 500])} for _ in range(rng.randint(0, 6))]
        cases.append({"meal": {"name": rng.choice(["Berry smoothie", "Overnight oats", "Goat curry", "Rice bowl", "Stew"]), "items": items}, "pantry": pantry})
    script = """
      const fs = require('fs'); global.window = {}; eval(fs.readFileSync(process.argv[1], 'utf8')); const M = window.KH.make;
      const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
      console.log(JSON.stringify(cases.map((c) => { const s = M.stock(c.meal, c.pantry); return [s.missing.map((m) => m.name), M.stockGroup(c.meal, s), M.mealPicture(c.meal)]; })));
    """
    out = subprocess.run(["node", "-e", script, str(ROOT / "app/static/js/engine/make.js")], input=json.dumps(cases), capture_output=True, text=True, check=True, timeout=30)
    want = []
    for c in cases:
        missing = menu.stock(c["meal"], c["pantry"])
        want.append([missing, menu.group(c["meal"], missing), menu.picture(c["meal"]["name"])])
    assert json.loads(out.stdout) == want
    assert {g for _, g, _ in want} == set(menu.GROUPS)


def test_step_62_can_run_twice(two_clients: tuple) -> None:
    from app.migrations import m062_household_menu as step
    from test_household import db

    conn = db(two_clients[0])
    step.migrate(conn)
    assert "menu" in {r["name"] for r in conn.execute("PRAGMA table_info(household_members)")}
