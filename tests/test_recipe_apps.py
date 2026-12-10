"""Recipes from the person's own Mealie, Tandoor, KitchenOwl and Grocy (design note 42; app/recipe_apps.py).

Fakes answer like each app (the shapes read from each project's source, note 42 §4) behind the app's real checked transport,
routed by the Host header because the transport connects to the checked address. Nothing touches the network. Covered: the
admin's switch; sign-in and isolation; which link each app uses; the list with its search; each app's recipe as a draft with
units turned into grams, kept, or left for the person; errors as short codes; nothing is saved until POST /api/meals.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from app.db import connect
from app.recipe_apps import Ingredient, line_of
from conftest import HTTPS_URL, TestClient, add_user, make_settings, signed_in_client
from lists_support import PUBLIC

KEY = "recipe-app-key-0123456789abcdef-test"

MEALIE_RECIPE = {
    "id": "5b4e7b0e-0000-4000-8000-000000000001", "slug": "chicken-and-rice", "name": "Chicken and rice", "recipeServings": 4,
    "recipeYieldQuantity": 0,
    "recipeIngredient": [
        {"quantity": 1, "unit": {"name": "pound", "abbreviation": "lb"}, "food": {"name": "chicken breast"}, "note": "",
         "display": "1 pound chicken breast", "originalText": None, "title": "For the chicken"},
        {"quantity": 2, "unit": {"name": "cup", "abbreviation": "c"}, "food": {"name": "water"}, "note": "", "display": "2 cups water"},
        {"quantity": 3, "unit": None, "food": {"name": "egg whites"}, "note": "large", "display": "3 egg whites large"},
        {"quantity": 1, "unit": {"name": "Prise", "abbreviation": ""}, "food": {"name": "salt"}, "note": "", "display": "1 Prise salt"},
        {"quantity": 0, "unit": None, "food": None, "note": "1/2 cup apple juice", "display": "1/2 cup apple juice"},
    ],
    "recipeInstructions": [{"title": "", "text": "Roast the chicken."}, {"text": "Cook the rice in the water."}],
}
TANDOOR_RECIPE = {
    "id": 12, "name": "Hähnchen", "servings": 2,
    "steps": [{"instruction": "Alles braten.", "ingredients": [
        {"food": None, "unit": None, "amount": 0, "note": "Für das Hähnchen", "is_header": True, "no_amount": True},
        {"food": {"name": "chicken breast"}, "unit": {"name": "Gramm"}, "amount": "453.6", "note": "", "is_header": False,
         "no_amount": False, "original_text": "453.6 Gramm chicken breast"},
        {"food": {"name": "water"}, "unit": {"name": "Liter"}, "amount": 0.5, "note": None, "is_header": False, "no_amount": False},
        {"food": {"name": "egg whites"}, "unit": None, "amount": 3, "note": "", "is_header": False, "no_amount": True},
    ]}],
}
KITCHENOWL_RECIPE = {
    "id": 5, "name": "Breakfast", "yields": 1, "description": "Mix.\nEat.",
    "items": [{"id": 1, "name": "chicken breast", "description": "0.4536 kg", "optional": False},
              {"id": 2, "name": "egg whites", "description": "3", "optional": False},
              {"id": 3, "name": "apple juice", "description": "a splash", "optional": True}],
}


@dataclass
class FakeApps:
    """mealie.example.com, tandoor.example.com, kitchenowl.example.com and grocy.example.com. Every request is recorded."""

    fail: bool = False
    calls: list[dict[str, Any]] = field(default_factory=list)

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        parts = urlsplit(str(request.url))
        host = (request.headers.get("host") or "").split(":")[0]
        query = parse_qs(parts.query)
        self.calls.append({"method": request.method, "host": host, "path": parts.path, "query": query})
        if self.fail:
            return httpx2.Response(500)
        if request.method != "GET":
            return httpx2.Response(405)
        app = host.split(".")[0]
        if app == "grocy":
            if request.headers.get("grocy-api-key") != KEY:
                return httpx2.Response(401)
        elif request.headers.get("authorization") != f"Bearer {KEY}":
            return httpx2.Response(401)
        return getattr(self, f"_{app}")(parts.path, query)

    def _mealie(self, path: str, query: dict[str, list[str]]) -> httpx2.Response:
        if path == "/api/recipes":
            items = [{"id": "x1", "slug": "chicken-and-rice", "name": "Chicken and rice", "recipeServings": 4},
                     {"id": "x2", "slug": "apple-pie", "name": "Apple pie", "recipeServings": 8},
                     {"id": "x3", "slug": "bad slug!", "name": "Broken"}]
            q = (query.get("search") or [""])[0].lower()
            items = [i for i in items if q in i["name"].lower()]
            return httpx2.Response(200, json={"page": 1, "per_page": 51, "total": len(items), "total_pages": 1, "items": items})
        if path == "/api/recipes/chicken-and-rice":
            return httpx2.Response(200, json=MEALIE_RECIPE)
        return httpx2.Response(404)

    def _tandoor(self, path: str, query: dict[str, list[str]]) -> httpx2.Response:
        if path == "/api/recipe/":
            results = [{"id": 12, "name": "Hähnchen", "servings": 2}, {"id": 13, "name": "Apfelkuchen", "servings": 0}]
            return httpx2.Response(200, json={"count": 2, "next": None, "previous": None, "results": results})
        if path == "/api/recipe/12/":
            return httpx2.Response(200, json=TANDOOR_RECIPE)
        return httpx2.Response(404)

    def _kitchenowl(self, path: str, query: dict[str, list[str]]) -> httpx2.Response:
        if path == "/api/household":
            return httpx2.Response(200, json=[{"id": 1, "name": "Home"}, {"id": 2, "name": "Cabin"}])
        if path == "/api/household/1/recipe":
            return httpx2.Response(200, json=[KITCHENOWL_RECIPE])
        if path == "/api/household/2/recipe":
            return httpx2.Response(200, json=[{**KITCHENOWL_RECIPE, "id": 6, "name": "Apple cake", "items": []}])
        if path == "/api/recipe/5":
            return httpx2.Response(200, json=KITCHENOWL_RECIPE)
        return httpx2.Response(404)

    def _grocy(self, path: str, query: dict[str, list[str]]) -> httpx2.Response:
        # Grocy answers numbers as strings.
        if path == "/api/objects/recipes":
            return httpx2.Response(200, json=[{"id": "1", "name": "Chicken bowl", "base_servings": "2", "type": "normal"},
                                              {"id": "2", "name": "2026-12-10", "base_servings": "1", "type": "mealplan-day"}])
        if path == "/api/objects/recipes/1":
            return httpx2.Response(200, json={"id": "1", "name": "Chicken bowl", "base_servings": "2", "type": "normal",
                                              "description": "<p>Roast the chicken.</p><p>Serve.</p>"})
        if path == "/api/objects/recipes/2":
            return httpx2.Response(200, json={"id": "2", "name": "2026-12-10", "type": "mealplan-day"})
        if path == "/api/objects/recipes_pos":
            assert query == {"query[]": ["recipe_id=1"]}
            return httpx2.Response(200, json=[
                {"id": "1", "recipe_id": "1", "product_id": "7", "amount": "0.4536", "qu_id": "2", "only_check_single_unit_in_stock": "0", "note": ""},
                {"id": "2", "recipe_id": "1", "product_id": "8", "amount": "3", "qu_id": "1", "only_check_single_unit_in_stock": "1", "note": "large"},
                {"id": "3", "recipe_id": "9", "product_id": "7", "amount": "1", "qu_id": "3"}])
        if path == "/api/objects/quantity_units":
            return httpx2.Response(200, json=[{"id": "1", "name": "Piece"}, {"id": "2", "name": "g"}, {"id": "3", "name": "kg"}])
        if path == "/api/objects/products/7":
            return httpx2.Response(200, json={"id": "7", "name": "Chicken breast", "qu_id_stock": "3"})
        if path == "/api/objects/products/8":
            return httpx2.Response(200, json={"id": "8", "name": "Egg whites", "qu_id_stock": "1"})
        return httpx2.Response(404)


def attach(app: Any, fake: FakeApps) -> FakeApps:
    net = app.state.list_sync_net
    net.resolver = lambda host, port: [PUBLIC]
    net.direct = httpx2.MockTransport(fake.handler)
    net.use_env_proxy = False
    return fake


def db(client: TestClient) -> sqlite3.Connection:
    return connect(client.app.state.settings.db_path)


@pytest.fixture
def on(tmp_path: Path, foods_json: Path):
    s = make_settings(tmp_path, foods_json)
    with signed_in_client(s, base_url=HTTPS_URL) as admin:
        assert admin.patch("/api/admin/settings", json={"lists.sync_enabled": True}).status_code == 200
        yield admin


def list_link(client: TestClient, app: str) -> None:
    r = client.put("/api/list-sync", json={"app": app, "base_url": f"https://{app}.example.com/", "key": KEY})
    assert r.status_code == 200, r.text


def pantry_link(client: TestClient, app: str) -> None:
    r = client.put(f"/api/pantry/links/{app}", json={"base_url": f"https://{app}.example.com", "key": KEY})
    assert r.status_code == 200, r.text


def first(line: dict[str, Any]) -> tuple[str, Any]:
    m = line["matches"][0] if line["matches"] else None
    return (m["food"]["name"], m["servings"]) if m else (None, None)


# --------------------------------------------------------------------------- #
# The switch, sign-in, isolation
# --------------------------------------------------------------------------- #


def test_off_by_default_answers_and_every_other_route_is_404(client: TestClient) -> None:
    assert client.get("/api/recipe-apps").json() == {"enabled": False, "apps": [], "help": None}
    assert client.get("/api/recipe-apps/mealie/recipes").status_code == 404
    assert client.get("/api/recipe-apps/mealie/recipes/chicken-and-rice").status_code == 404


def test_anonymous_is_401(anon_client: TestClient) -> None:
    assert anon_client.get("/api/recipe-apps").status_code == 401
    assert anon_client.get("/api/recipe-apps/mealie/recipes").status_code == 401
    assert anon_client.get("/api/recipe-apps/tandoor/recipes/12").status_code == 401


def test_without_a_link_the_menu_says_where_to_add_one(on: TestClient) -> None:
    body = on.get("/api/recipe-apps").json()
    assert body["enabled"] is True and body["apps"] == [] and "Shopping list app" in body["help"] and "Pantry" in body["help"]
    for app in ("mealie", "tandoor", "kitchenowl", "grocy"):
        assert on.get(f"/api/recipe-apps/{app}/recipes").status_code == 404
    assert on.get("/api/recipe-apps/paprika/recipes").status_code == 400


def test_each_app_uses_the_link_the_person_has(on: TestClient) -> None:
    list_link(on, "mealie")
    pantry_link(on, "tandoor")
    body = on.get("/api/recipe-apps").json()
    assert body["apps"] == [{"id": "mealie", "name": "Mealie", "link": "list"}, {"id": "tandoor", "name": "Tandoor", "link": "pantry"}]
    assert body["help"] is None
    list_link(on, "grocy")  # the shopping list link now goes to Grocy: Mealie is gone
    assert [a["id"] for a in on.get("/api/recipe-apps").json()["apps"]] == ["tandoor", "grocy"]
    assert on.get("/api/recipe-apps").json()["apps"][1]["link"] == "list"
    pantry_link(on, "grocy")  # Grocy's pantry link wins
    assert on.get("/api/recipe-apps").json()["apps"][1] == {"id": "grocy", "name": "Grocy", "link": "pantry"}


def test_another_person_never_reads_recipes_through_a_link(on: TestClient) -> None:
    fake = attach(on.app, FakeApps())
    list_link(on, "mealie")
    pantry_link(on, "tandoor")
    sam = add_user(on)
    assert sam.get("/api/recipe-apps").json()["apps"] == []
    assert sam.get("/api/recipe-apps/mealie/recipes").status_code == 404
    assert sam.get("/api/recipe-apps/mealie/recipes/chicken-and-rice").status_code == 404
    assert sam.get("/api/recipe-apps/tandoor/recipes/12").status_code == 404
    assert fake.calls == []
    assert on.get("/api/recipe-apps/mealie/recipes").json()["error"] is None


def test_the_key_never_comes_back(on: TestClient) -> None:
    attach(on.app, FakeApps())
    list_link(on, "mealie")
    for path in ("/api/recipe-apps", "/api/recipe-apps/mealie/recipes", "/api/recipe-apps/mealie/recipes/chicken-and-rice"):
        assert KEY not in on.get(path).text


# --------------------------------------------------------------------------- #
# Lists
# --------------------------------------------------------------------------- #


def test_mealie_list_is_sorted_searched_and_skips_bad_ids(on: TestClient) -> None:
    fake = attach(on.app, FakeApps())
    list_link(on, "mealie")
    body = on.get("/api/recipe-apps/mealie/recipes").json()
    assert body["app_name"] == "Mealie" and body["more"] is False and body["error"] is None
    assert body["recipes"] == [{"id": "apple-pie", "name": "Apple pie", "servings": 8.0},
                               {"id": "chicken-and-rice", "name": "Chicken and rice", "servings": 4.0}]
    assert fake.calls[-1]["path"] == "/api/recipes" and fake.calls[-1]["query"]["perPage"] == ["51"]
    found = on.get("/api/recipe-apps/mealie/recipes", params={"q": "  chicken "}).json()["recipes"]
    assert [r["id"] for r in found] == ["chicken-and-rice"] and fake.calls[-1]["query"]["search"] == ["chicken"]
    assert on.get("/api/recipe-apps/mealie/recipes", params={"q": "x" * 101}).status_code == 400


def test_other_apps_lists(on: TestClient) -> None:
    fake = attach(on.app, FakeApps())
    pantry_link(on, "tandoor")
    pantry_link(on, "grocy")
    list_link(on, "kitchenowl")
    tandoor = on.get("/api/recipe-apps/tandoor/recipes", params={"q": "hähn"}).json()["recipes"]
    assert tandoor == [{"id": "12", "name": "Hähnchen", "servings": 2.0}]  # the fake answers both: the search runs here too
    assert fake.calls[-1]["query"] == {"page_size": ["51"], "query": ["hähn"]}
    owl = on.get("/api/recipe-apps/kitchenowl/recipes").json()["recipes"]
    assert [(r["id"], r["name"]) for r in owl] == [("6", "Apple cake"), ("5", "Breakfast")]
    grocy = on.get("/api/recipe-apps/grocy/recipes").json()["recipes"]
    assert grocy == [{"id": "1", "name": "Chicken bowl", "servings": 2.0}]  # meal plan days are not recipes


def test_a_failing_app_is_a_short_code(on: TestClient) -> None:
    fake = attach(on.app, FakeApps(fail=True))
    list_link(on, "mealie")
    body = on.get("/api/recipe-apps/mealie/recipes").json()
    assert body["recipes"] == [] and body["error"] == "app_error" and "recipe app" in body["message"]
    r = on.get("/api/recipe-apps/mealie/recipes/chicken-and-rice")
    assert r.status_code == 422 and r.json()["code"] == "app_error"
    fake.fail = False
    assert on.get("/api/recipe-apps/mealie/recipes/no-such-recipe").status_code == 404
    with db(on) as conn:
        conn.execute("UPDATE list_sync SET key_enc = X'00'")
    assert on.get("/api/recipe-apps/mealie/recipes").json()["error"] == "no_key"


# --------------------------------------------------------------------------- #
# A recipe becomes a draft
# --------------------------------------------------------------------------- #


def test_a_mealie_recipe_becomes_a_draft_and_nothing_is_saved(on: TestClient) -> None:
    attach(on.app, FakeApps())
    list_link(on, "mealie")
    before = len(on.get("/api/meals").json()["meals"])
    r = on.get("/api/recipe-apps/mealie/recipes/chicken-and-rice")
    assert r.status_code == 200, r.text
    d = r.json()
    assert (d["app"], d["app_name"], d["name"], d["servings_made"], d["source_url"]) == ("mealie", "Mealie", "Chicken and rice", 4, None)
    assert d["steps"] == ["Roast the chicken.", "Cook the rice in the water."] and "Check each food" in d["notice"]
    lines = {line["text"]: line for line in d["lines"]}
    assert list(lines) == ["1 pound chicken breast", "2 cup water", "3 egg whites, large", "1 Prise salt", "1/2 cup apple juice"]
    chicken = lines["1 pound chicken breast"]
    assert (chicken["amount"], chicken["unit"]) == (pytest.approx(453.59237), "g") and first(chicken) == ("Chicken breast, roasted", 5.34)
    assert first(lines["2 cup water"])[1] == 2
    assert first(lines["3 egg whites, large"])[1] == 3 and lines["3 egg whites, large"]["note"] == "large"
    salt = lines["1 Prise salt"]
    assert salt["amount"] is None and salt["unit"] is None  # a unit the app does not know: the person types the amount
    assert all(m["servings"] is None for m in salt["matches"])
    juice = lines["1/2 cup apple juice"]  # no food in Mealie: read like a pasted line
    assert first(juice) == ("Juice, apple", 1) and "hypo_treatment" in juice["matches"][0]["food"]["flags"]
    assert len(on.get("/api/meals").json()["meals"]) == before


def test_a_tandoor_recipe_skips_headings_and_reads_german_units(on: TestClient) -> None:
    attach(on.app, FakeApps())
    pantry_link(on, "tandoor")
    d = on.get("/api/recipe-apps/tandoor/recipes/12").json()
    assert d["name"] == "Hähnchen" and d["servings_made"] == 2 and d["steps"] == ["Alles braten."]
    assert [line["text"] for line in d["lines"]] == ["453.6 Gramm chicken breast", "0.5 Liter water", "egg whites"]
    chicken, water, eggs = d["lines"]
    assert (chicken["amount"], chicken["unit"]) == (453.6, "g") and first(chicken)[1] == 5.34
    assert (water["amount"], water["unit"]) == (0.5, "l") and first(water)[0] == "Water, tap"
    assert eggs["amount"] is None  # Tandoor says no amount
    assert on.get("/api/recipe-apps/tandoor/recipes/abc").status_code == 404


def test_a_kitchenowl_recipe_reads_the_amount_from_the_description(on: TestClient) -> None:
    attach(on.app, FakeApps())
    list_link(on, "kitchenowl")
    d = on.get("/api/recipe-apps/kitchenowl/recipes/5").json()
    assert d["steps"] == ["Mix.", "Eat."] and d["servings_made"] == 1
    chicken, eggs, juice = d["lines"]
    assert chicken["text"] == "0.4536 kg chicken breast" and (chicken["amount"], chicken["unit"]) == (pytest.approx(453.6), "g")
    assert eggs["text"] == "3 egg whites" and first(eggs)[1] == 3
    assert juice["text"] == "apple juice, a splash" and juice["amount"] is None


def test_a_grocy_recipe_uses_the_stock_unit(on: TestClient) -> None:
    fake = attach(on.app, FakeApps())
    pantry_link(on, "grocy")
    d = on.get("/api/recipe-apps/grocy/recipes/1").json()
    assert d["name"] == "Chicken bowl" and d["servings_made"] == 2 and d["steps"] == ["Roast the chicken.", "Serve."]
    assert [line["text"] for line in d["lines"]] == ["0.4536 kg Chicken breast", "3 Piece Egg whites, large"]
    assert (d["lines"][0]["amount"], d["lines"][0]["unit"]) == (pytest.approx(453.6), "g") and first(d["lines"][0])[1] == 5.34
    assert (d["lines"][1]["amount"], d["lines"][1]["unit"]) == (3, "piece")  # counted in single units: Grocy's qu_id
    assert {c["path"] for c in fake.calls} >= {"/api/objects/products/7", "/api/objects/products/8"}
    assert on.get("/api/recipe-apps/grocy/recipes/2").status_code == 404  # a meal plan day is not a recipe


def test_the_draft_saves_with_the_ordinary_meal_route(on: TestClient) -> None:
    attach(on.app, FakeApps())
    list_link(on, "mealie")
    d = on.get("/api/recipe-apps/mealie/recipes/chicken-and-rice").json()
    items = [{"food_id": line["matches"][0]["food"]["id"], "servings": line["matches"][0]["servings"]}
             for line in d["lines"] if line["matches"] and line["matches"][0]["servings"]]
    r = on.post("/api/meals", json={"name": d["name"], "items": items, "servings_made": d["servings_made"], "steps": d["steps"]})
    assert r.status_code == 201, r.text
    assert any(m["name"] == "Chicken and rice" for m in on.get("/api/meals").json()["meals"])


@pytest.mark.parametrize("ing, want", [
    (Ingredient(amount=2, units=("oz",), food="cheese"), ("2 oz cheese", pytest.approx(56.699), "g")),
    (Ingredient(amount=1.5, units=("Esslöffel", "EL"), food="oil"), ("1.5 Esslöffel oil", None, None)),
    (Ingredient(amount=1, units=("tablespoon", "tbsp"), food="oil"), ("1 tablespoon oil", 1, "tbsp")),
    (Ingredient(amount=None, units=("g",), food="salt"), ("salt", None, None)),
    (Ingredient(amount=2, units=(), food="eggs"), ("2 eggs", 2, None)),
    (Ingredient(text="2 cups rice"), ("2 cups rice", 2, "cup")),
])
def test_line_of(ing: Ingredient, want: tuple[str, Any, Any]) -> None:
    line = line_of(ing)
    assert line is not None and (line["text"], line["amount"], line["unit"]) == want
    assert line_of(Ingredient()) is None
    assert json.dumps(line)


# --------------------------------------------------------------------------- #
# The screens and the demo
# --------------------------------------------------------------------------- #

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"


def test_make_it_offers_the_linked_apps_and_hands_the_draft_to_the_check_screen() -> None:
    view = (STATIC / "js" / "views" / "make.js").read_text(encoding="utf-8")
    assert "'/api/recipe-apps'" in view and "/api/recipe-apps/${encodeURIComponent(app.id)}/recipes" in view
    assert "Bring in a recipe from ${app.name}" in view and "if (turn !== st.turn || !info || !info.enabled) return;" in view
    assert "KH.recipeImportView.openDraft(" in view and "innerHTML" not in view
    check = (STATIC / "js" / "views" / "recipe_import.js").read_text(encoding="utf-8")
    assert "KH.recipeImportView = { open, openDraft };" in check
    assert "api.createMeal(body)" in check  # saved with the ordinary saved-meal route
    for text in (view, check):  # nothing about insulin was added
        assert "insulin" not in text.lower()


def test_the_demo_has_no_recipe_app() -> None:
    mock = (STATIC / "js" / "mock" / "pantry.js").read_text(encoding="utf-8")
    assert "route('GET', '/api/recipe-apps'" in mock and "{ enabled: false, apps: [], help: null }" in mock
    vectors = json.loads((Path(__file__).resolve().parent / "data" / "pantry_vectors.json").read_text(encoding="utf-8"))
    paths = {s["path"] for s in vectors["script"]}
    assert {"/api/recipe-apps", "/api/recipe-apps/mealie/recipes?q=oats", "/api/recipe-apps/tandoor/recipes/12"} <= paths
