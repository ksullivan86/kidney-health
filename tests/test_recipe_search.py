"""Recipes found on the web (owner, 2026-12-24; app/recipe_import/search.py): ``POST /api/recipe-import/search``, a page the owner's
reader service opens, ``POST /api/ai/read-recipe`` and Ask's ``find_web_recipes``.

A fake search service and a fake reader answer behind the app's real checked transport; nothing touches the network."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from ai_support import FakeProvider, attach, attach_routed, chat
from conftest import TestClient
from lists_support import PUBLIC, FakeSite, attach_site, page_html, recipe_jsonld
from test_ai_chat import step_answer, step_call
from test_ai_chat_save import plain_client, send  # noqa: F401 - the fixture
from test_ai_routing import fakes, ready, route
from test_pantry_photo import shelf  # noqa: F401 - the fixture
from app.ai import features as F
from app.recipe_import import search as S

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
URL = "https://recipes.example.com/chili"
FOUND = {"results": [
    {"title": "Turkey <b>chili</b>\u202e", "url": "https://www.recipes.example.com/chili", "content": "A one-pot  dinner."},
    {"title": "The same page again", "url": "https://recipes.example.com/chili/?utm=1", "content": ""},
    {"title": "A video", "url": "https://www.youtube.com/watch?v=1", "content": ""},
    {"title": "Not a web address", "url": "javascript:alert(1)", "content": ""},
    {"title": "A strange port", "url": "https://recipes.example.com:8443/x", "content": ""},
    {"title": "", "url": "https://empty.example.com/x", "content": ""},
    "not a row",
    {"title": "Bean chili", "url": "https://beans.example.com/chili", "content": None},
]}


class Services:
    """SearXNG on search.lan and Firecrawl on reader.lan, both on the home network."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any]] = []
        self.found: Any = FOUND
        self.status = 200
        self.ended = URL  # where the reader says it ended after redirects
        self.html = page_html(recipe_jsonld())
        self.markdown = "# Chili\nIngredients\n- 1 lb turkey\n- 1 cup beans"

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        parts = urlsplit(str(request.url))
        host = request.headers["host"].split(":")[0]
        if host == "search.lan":
            self.calls.append((host, parts.path, {k: v[0] for k, v in parse_qs(parts.query).items()}))
            return httpx2.Response(self.status, json=self.found)
        self.calls.append((host, parts.path, json.loads(request.content)))
        return httpx2.Response(self.status, json={"success": True, "data": {"rawHtml": self.html, "markdown": self.markdown,
                                                                                      "metadata": {"url": self.ended}}})

    def to(self, host: str) -> list[tuple[str, str, Any]]:
        return [c for c in self.calls if c[0] == host]


def resolver(host: str, port: int) -> list[str]:
    return ["10.0.0.5"] if host.endswith(".lan") else [PUBLIC]


def turn_on(client: TestClient, *, reader: bool = True, pages: bool = True) -> Services:
    services = Services()
    client.app.state.recipe_search = S.RecipeSearch("http://search.lan:8080/", "http://reader.lan:3002" if reader else "", resolver=resolver,
                                                    direct=httpx2.MockTransport(services.handler), use_env_proxy=False)
    if pages:
        assert client.patch("/api/admin/settings", json={"recipes.import_enabled": True}).status_code == 200
    return services


def find(client: TestClient, q: str = "turkey chili") -> Any:
    return client.post("/api/recipe-import/search", json={"q": q})


# --------------------------------------------------------------------------- #
# The search
# --------------------------------------------------------------------------- #


def test_off_without_a_search_service_or_with_pages_off(client: TestClient) -> None:
    assert client.get("/api/recipe-import").json()["search"] is False
    assert find(client).status_code == 404
    turn_on(client, pages=False)
    assert client.get("/api/recipe-import").json()["search"] is False and find(client).status_code == 404


def test_anonymous_is_401(anon_client: TestClient) -> None:
    assert find(anon_client).status_code == 401
    assert anon_client.post("/api/ai/read-recipe", json={"url": URL}).status_code == 401


def test_a_search_gives_pages_and_sends_only_the_words(client: TestClient) -> None:
    services = turn_on(client)
    assert client.get("/api/recipe-import").json()["search"] is True
    r = find(client)
    assert r.status_code == 200, r.text
    rows = r.json()["recipes"]
    assert [(x["site"], x["url"]) for x in rows] == [("recipes.example.com", "https://www.recipes.example.com/chili"),
                                                     ("beans.example.com", "https://beans.example.com/chili")]
    assert rows[0]["text"] == "A one-pot dinner." and "\u202e" not in rows[0]["title"] and rows[1]["text"] == ""
    assert services.calls == [("search.lan", "/search", {"q": "turkey chili recipe", "format": "json"})]
    find(client, "best soup recipes")
    assert services.calls[-1][2]["q"] == "best soup recipes"  # the word is not added twice


@pytest.mark.parametrize("bad", ["", " ", "a", "x" * 101])
def test_bad_words_are_refused(client: TestClient, bad: str) -> None:
    services = turn_on(client)
    assert find(client, bad).status_code in (400, 422) and services.calls == []


def test_a_search_that_fails_says_so(client: TestClient) -> None:
    services = turn_on(client)
    services.status = 500
    r = find(client)
    assert r.status_code == 502 and r.json()["detail"] == S.SEARCH_FAILED and r.json()["code"] == "search_failed"
    services.status, services.found = 200, {"results": "nothing"}
    assert find(client).json() == {"recipes": []}


def test_the_hourly_limit(client: TestClient) -> None:
    from app.recipe_import import api

    turn_on(client)
    assert [find(client).status_code for _ in range(api.SEARCHES_PER_HOUR + 1)][-2:] == [200, 429]


# --------------------------------------------------------------------------- #
# The reader service
# --------------------------------------------------------------------------- #


def page(client: TestClient, url: str = URL) -> Any:
    return client.post("/api/recipe-import/page", json={"url": url})


def test_a_page_that_turns_the_app_away_is_read_by_the_reader(client: TestClient) -> None:
    services = turn_on(client)
    site = attach_site(client.app, FakeSite())
    site.add("/chili", "<p>No robots</p>", status=403)
    r = page(client)
    assert r.status_code == 200 and r.json()["name"] == "Lemon chicken & rice" and r.json()["source_url"] == URL
    assert services.to("reader.lan") == [("reader.lan", "/v2/scrape", {"url": URL, "formats": ["rawHtml", "markdown"]})]


def test_a_page_the_app_can_read_never_goes_to_the_reader(client: TestClient) -> None:
    services = turn_on(client)
    attach_site(client.app, FakeSite()).add("/chili", page_html(recipe_jsonld()))
    assert page(client).status_code == 200 and services.calls == []


def test_a_home_address_never_goes_to_the_reader(client: TestClient) -> None:
    services = turn_on(client)
    attach_site(client.app, FakeSite(), "10.0.0.9")
    r = page(client)
    assert r.status_code == 422 and r.json()["code"] == "blocked" and services.calls == []
    with pytest.raises(S.PageError) as caught:  # and the reader's own check, for a name that looked public the first time
        client.app.state.recipe_search.read("http://printer.lan/")
    assert caught.value.code == "blocked" and services.calls == []


def test_a_reader_sent_on_to_a_home_address_is_refused(client: TestClient) -> None:
    services = turn_on(client)
    services.ended = "http://printer.lan/admin"
    with pytest.raises(S.PageError) as caught:
        client.app.state.recipe_search.read(URL)
    assert caught.value.code == "blocked"
    services.ended = "https://recipes.example.com/chili-2"
    assert "1 lb turkey" in client.app.state.recipe_search.read(URL)[1]


def test_no_recipe_data_says_whether_ai_may_read_the_words(client: TestClient) -> None:
    turn_on(client)
    attach_site(client.app, FakeSite()).add("/chili", "<h1>Chili</h1>")
    r = page(client)
    assert r.status_code == 422 and r.json()["code"] == "no_recipe" and r.json()["readable"] is True
    turn_on(client, reader=False)
    assert page(client).json()["readable"] is False


@pytest.mark.parametrize("line", ["1 cup rice \ud83d", "1/0 cup rice", "((((", "1 (0 ounce) can beans", "\u202e1 egg"])
def test_an_odd_line_never_breaks_the_import(client: TestClient, line: str) -> None:
    turn_on(client)
    attach_site(client.app, FakeSite()).add("/chili", "no", status=402)
    html = page_html(recipe_jsonld(name="Soup \ud83d", recipeIngredient=[line, "2 eggs"]))
    answer = json.dumps({"data": {"rawHtml": html, "markdown": "Soup \ud83d"}}).encode()
    client.app.state.recipe_search.direct = httpx2.MockTransport(lambda request: httpx2.Response(200, content=answer))
    r = page(client)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Soup" and [x["text"] for x in r.json()["lines"]][-1] == "2 eggs"
    assert client.app.state.recipe_search.read(URL)[1] == "Soup"


@pytest.mark.parametrize("answer", [b"", b"[" * 200_000, b"\xff{", b"[]", b'{"data": {"rawHtml": 5, "markdown": [], "metadata": "x"}}'])
def test_an_odd_answer_from_the_reader_is_said_in_plain_words(client: TestClient, answer: bytes) -> None:
    turn_on(client)
    attach_site(client.app, FakeSite()).add("/chili", "no", status=402)
    client.app.state.recipe_search.direct = httpx2.MockTransport(lambda request: httpx2.Response(200, content=answer))
    r = page(client)
    assert r.status_code == 422 and r.json()["code"] in ("unreachable", "no_recipe"), r.text


def test_a_failure_nobody_foresaw_leaves_the_person_a_way_on(client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: Any) -> None:
    from app.recipe_import import api

    turn_on(client)
    attach_site(client.app, FakeSite()).add("/chili", page_html(recipe_jsonld()))
    real = api.K.read_line

    def one_fails(parsed: dict[str, Any]) -> dict[str, Any]:
        if "thyme" in parsed["text"]:
            raise KeyError("a fault")
        return {**real(parsed), **({"grams": "many"} if "egg" in parsed["text"] else {})}

    monkeypatch.setattr(api.K, "read_line", one_fails)
    r = page(client)
    assert r.status_code == 200, r.text
    (odd,) = [x for x in r.json()["lines"] if "thyme" in x["text"]]
    assert [x["matches"] for x in r.json()["lines"] if "egg" in x["text"]] == [[]]
    assert odd["matches"] == [] and not odd["sure"] and len(r.json()["lines"]) > 1 and "KeyError" in caplog.text
    monkeypatch.setattr(api.P, "recipe_from_jsonld", lambda recipe: 1 / 0)
    r = page(client)
    assert r.status_code == 422 and r.json()["code"] == "no_recipe" and r.json()["readable"] is True and "Paste the ingredients" in r.json()["detail"]
    assert "ZeroDivisionError" in caplog.text  # the owner's log says why


def test_a_site_that_breaks_the_apps_own_look_is_still_read_by_the_reader(client: TestClient) -> None:
    services = turn_on(client)

    def broken(request: httpx2.Request) -> httpx2.Response:
        raise EOFError("an answer nobody foresaw")

    attach_site(client.app, FakeSite())
    client.app.state.recipe_fetcher.direct = httpx2.MockTransport(broken)
    assert page(client).status_code == 200 and len(services.to("reader.lan")) == 1


def test_the_words_of_a_long_page_start_at_the_ingredients() -> None:
    text = S.page_text("# Chili\n![pic](https://x.example/p.jpg)\n[Jump](https://x.example/#r)\n" + "A long story.\n" * 3000
                       + "## Ingredients\n- 1 lb turkey\n" + "A comment.\n" * 3000)
    assert len(text) <= S.MAX_PAGE_TEXT_CHARS and text.startswith("# Chili") and "- 1 lb turkey" in text and "x.example" not in text


# --------------------------------------------------------------------------- #
# The AI reads a page's words
# --------------------------------------------------------------------------- #

COPIED = {"status": "ok", "name": "Chili", "servings": 4, "ingredients": ["1 lb turkey", "1 cup beans"], "steps": ["Cook it."]}


def read_ai(rig: Any, *answers: Any, **params: Any) -> tuple[Any, Any, Any]:
    local, cloud = fakes(*[chat(a) for a in answers], cloud_answers=tuple(chat(a) for a in answers))
    with attach_routed(rig.client.app, local=local, cloud=cloud):
        r = rig.client.post("/api/ai/read-recipe", json={"url": URL}, params=params)
    return r, local, cloud


def test_the_ai_copies_a_recipe_from_the_words(shelf: Any) -> None:  # noqa: F811
    assert route(shelf.client, recipes="local").status_code == 200
    ready(shelf.client, {shelf.local: ("text",)})
    assert shelf.client.get("/api/ai/status").json()["features"]["recipe_text"] is False
    services = turn_on(shelf.client)
    assert shelf.client.get("/api/ai/status").json()["features"]["recipe_text"] is True
    before = shelf.client.get("/api/meals").json()
    r, local, cloud = read_ai(shelf, COPIED)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["recipe"]["lines"] == ["1 lb turkey", "1 cup beans"] and body["recipe"]["servings_made"] == 4
    assert body["notice"] == F.RECIPE_TEXT_NOTICE and local.calls == 1 and cloud.requests == []
    assert "1 lb turkey" in local.requests[0].content.decode() and len(services.to("reader.lan")) == 1
    assert shelf.client.get("/api/meals").json() == before


def test_the_dry_run_opens_no_page_and_asks_no_ai(shelf: Any) -> None:  # noqa: F811
    assert route(shelf.client, recipes="local").status_code == 200
    ready(shelf.client, {shelf.local: ("text",)})
    services = turn_on(shelf.client)
    r, local, _ = read_ai(shelf, COPIED, dry_run="true")
    assert r.status_code == 200 and r.json()["dry_run"] is True and local.calls == 0 and services.calls == []


def test_no_reader_or_a_bad_link_is_refused(shelf: Any) -> None:  # noqa: F811
    assert route(shelf.client, recipes="local").status_code == 200
    ready(shelf.client, {shelf.local: ("text",)})
    turn_on(shelf.client, reader=False)
    assert read_ai(shelf, COPIED)[0].status_code == 404
    services = turn_on(shelf.client)
    assert shelf.client.post("/api/ai/read-recipe", json={"url": "file:///etc/passwd"}).status_code == 400 and services.calls == []


# --------------------------------------------------------------------------- #
# Ask
# --------------------------------------------------------------------------- #


def test_ask_finds_recipes_and_the_screen_gets_the_apps_own_links(plain_client: TestClient) -> None:  # noqa: F811
    services = turn_on(plain_client)
    script = [step_call("find_web_recipes", query="turkey chili"), step_answer("I found Turkey chili and Bean chili. Tap one below to read it.")]
    with attach(plain_client.app, FakeProvider(script)):
        body = send(plain_client, "find me a chili recipe on the web").json()
    assert body["kind"] == "answer", body
    assert [r["site"] for r in body["web_recipes"]] == ["recipes.example.com", "beans.example.com"]
    assert set(body["web_recipes"][0]) == {"title", "url", "site"}
    assert services.to("search.lan")[0][2]["q"] == "turkey chili recipe"


def test_ask_says_so_when_the_search_is_not_set_up(plain_client: TestClient) -> None:  # noqa: F811
    provider = FakeProvider([step_call("find_web_recipes", query="turkey chili"), step_answer("I cannot search the web on this server.")])
    with attach(plain_client.app, provider):
        body = send(plain_client, "find me a chili recipe on the web").json()
    assert body["web_recipes"] == [] and "not set up on this server" in provider.requests[1].content.decode()


# --------------------------------------------------------------------------- #
# The screens
# --------------------------------------------------------------------------- #


def test_the_screens_offer_the_search() -> None:
    view, make, ask = ((STATIC / "js" / "views" / f"{n}.js").read_text(encoding="utf-8") for n in ("recipe_import", "make", "ask"))
    assert "if (st.info.search) body.append(findBox());" in view
    assert "err.data.code === 'no_recipe' && err.data.readable" in view and "KH.ai.aiSwitch('recipes')" in view
    assert "id: 'make-web'" in make and "if (i && i.search) show(web)" in make
    assert "webRecipes(answer.web_recipes)" in ask and "KH.recipeImportView.open({ trigger: open, url: r.url" in ask
