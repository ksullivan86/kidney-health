"""``POST /api/ai/recipe-lines`` (owner, 2026-12-26: "maybe there can also be a local and cloud Ai help?"): AI names the food and the
weight of the recipe lines the app is not sure of. The numbers of a food always come from the app's own list."""
from __future__ import annotations

from typing import Any

import pytest

from ai_support import chat
from conftest import TestClient
from ai_support import attach_routed
from test_ai_routing import fakes, ready, route
from test_pantry_photo import shelf  # noqa: F401 - the fixture
from app.ai import features as F
from app.ai import schemas

LINES = ["1 cup dragon sauce", "2 handfuls gochujang", "a knob of ghee"]
ANSWER = {"status": "ok", "lines": [
    {"n": 1, "food": "Hot sauce", "closest": None, "grams": 240},
    {"n": 2, "food": "gochujang", "closest": "miso", "grams": 60.04},
    {"n": 3, "food": "ghee", "closest": "ghee", "grams": 15}]}


def ask(rig: Any, *answers: Any, cloud_answers: tuple[Any, ...] = (), body: Any = None, **params: Any) -> tuple[Any, Any, Any]:
    local, cloud = fakes(*[chat(a) for a in answers], cloud_answers=tuple(chat(a) for a in cloud_answers))
    with attach_routed(rig.client.app, local=local, cloud=cloud):
        r = rig.client.post("/api/ai/recipe-lines", json=body or {"lines": LINES, "makes": 4}, params=params)
    return r, local, cloud


def test_only_the_open_lines_go_and_the_foods_come_back(shelf: Any) -> None:  # noqa: F811
    assert route(shelf.client, recipes="local").status_code == 200
    ready(shelf.client, {shelf.local: ("text",)})
    assert shelf.client.get("/api/ai/status").json()["features"]["recipe_lines"] is True
    r, local, cloud = ask(shelf, ANSWER)
    body = r.json()
    assert r.status_code == 200 and body["status"] == "ok" and body["notice"] == F.RECIPE_LINES_NOTICE
    assert body["lines"] == [{"n": 1, "food": "Hot sauce", "closest": None, "grams": 240}, {"n": 2, "food": "gochujang", "closest": "miso", "grams": 60.0},
                             {"n": 3, "food": "ghee", "closest": None, "grams": 15}]
    sent = local.requests[0].content.decode()
    assert "dragon sauce" in sent and '\\"makes\\":4' in sent and "stage" not in sent.lower() and cloud.requests == []


def test_the_cloud_is_the_backup_when_the_local_ai_reads_none(shelf: Any) -> None:  # noqa: F811
    assert route(shelf.client, recipes="local_then_cloud").status_code == 200
    ready(shelf.client, {shelf.local: ("text",), shelf.cloud: ("text",)})
    r, local, cloud = ask(shelf, {"status": "unsure", "lines": []}, cloud_answers=(ANSWER,))
    assert r.json()["status"] == "ok" and len(r.json()["lines"]) == 3 and local.calls == 1 and cloud.calls == 1
    r, _, cloud = ask(shelf, ANSWER, body={"lines": ["1 cup moon cheese"]})
    assert r.json()["status"] == "ok" and cloud.requests == []  # the local answer was enough


def test_the_dry_run_and_the_off_switch(shelf: Any) -> None:  # noqa: F811
    assert route(shelf.client, recipes="local").status_code == 200
    ready(shelf.client, {shelf.local: ("text",)})
    r, local, _ = ask(shelf, ANSWER, dry_run="true")
    assert r.json()["dry_run"] is True and local.calls == 0
    assert route(shelf.client, recipes="off").status_code == 200
    assert shelf.client.get("/api/ai/status").json()["features"]["recipe_lines"] is False
    assert ask(shelf, ANSWER)[0].status_code == 503


@pytest.mark.parametrize("body", [{"lines": []}, {"lines": [" "]}, {"lines": ["x"] * 41}, {"lines": ["x" * 301]}, {"lines": ["x"], "name": "Soup"},
                                  {"lines": ["x"], "makes": 0}])
def test_a_bad_request_is_refused(shelf: Any, body: Any) -> None:  # noqa: F811
    assert shelf.client.post("/api/ai/recipe-lines", json=body).status_code == 400


def test_it_needs_a_signed_in_person(anon_client: TestClient) -> None:
    assert anon_client.post("/api/ai/recipe-lines", json={"lines": ["x"]}).status_code == 401


def test_what_the_ai_says_is_checked() -> None:
    def judged(*lines: dict[str, Any], count: int = 3) -> dict[str, Any]:
        return F.recipe_lines_judge(schemas.RecipeLinesAnswer(status="ok", lines=[{"food": None, "closest": None, "grams": None, **x} for x in lines]), count)

    out = judged({"n": 1, "food": "<b>Miso</b>; drop\u202e", "grams": 30}, {"n": 1, "food": "again", "grams": 1}, {"n": 4, "food": "no such line"},
                 {"n": 0, "food": "nor this"}, {"n": 2, "grams": 20}, {"n": 3, "closest": "cheddar cheese", "grams": -5})
    assert out["lines"] == [{"n": 1, "food": "Miso drop", "closest": None, "grams": 30}, {"n": 3, "food": "cheddar cheese", "closest": None, "grams": None}]
    assert judged({"n": 1, "food": "rice", "grams": 20_000})["lines"][0]["grams"] is None
    empty = judged({"n": 9, "food": "x"})
    assert empty["status"] == "dropped_all" and empty["lines"] == [] and empty["message"] == F.LINES_UNSURE
