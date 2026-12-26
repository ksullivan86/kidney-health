"""Behavioural auth coverage (note 07 §4.10, §9 N5 (8)): every ``/api`` route answers 401 to an
anonymous request, except the short public list, including routes hidden from the OpenAPI schema.

FastAPI >= 0.137 keeps included routers as a tree, so ``app.routes`` alone finds no ``APIRoute``;
the routes are collected from ``app.openapi()`` **and** from a walk of the route tree (which also
sees ``include_in_schema=False`` routes), and then exercised with real requests.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

import pytest

from conftest import HTTPS_URL, TestClient

PUBLIC = {
    ("get", "/api/auth/status"),
    ("post", "/api/auth/login"),
    ("post", "/api/auth/setup"),
    ("post", "/api/auth/register"),
    ("post", "/api/auth/reset"),
    ("post", "/api/auth/reset/info"),
    ("post", "/api/auth/passkey/options"),  # passkey sign-in (note 18 §5)
    ("post", "/api/auth/passkey"),
    ("get", "/api/auth/oidc/start"),  # sign-in with a provider (note 24 §3): 404 while it is off
    ("get", "/api/auth/oidc/callback"),
    ("get", "/api/auth/oidc/callback/{name}"),  # a named provider's way back (note 24 §13)
    ("post", "/api/auth/oidc/invite"),
    ("post", "/api/auth/forgot"),  # password reset by email (note 34): 404 while email is off
    ("post", "/api/auth/email/confirm"),
}
METHODS = ("get", "post", "put", "patch", "delete")


def _walk(routes: Iterable[Any], prefix: str = "") -> Iterable[tuple[str, str, bool]]:
    """``(method, path, include_in_schema)`` for every endpoint in a (possibly nested) route list."""
    for route in routes:
        contexts = getattr(route, "effective_route_contexts", None)
        if callable(contexts):  # FastAPI >= 0.137: an included router
            for ctx in contexts():
                for method in getattr(ctx, "methods", None) or ():
                    yield method.lower(), ctx.path, bool(getattr(ctx, "include_in_schema", True))
            continue
        original = getattr(route, "original_router", None)
        if original is not None:  # fallback if the context API changes again
            include = getattr(route, "include_context", None)
            yield from _walk(original.routes, prefix + (getattr(include, "prefix", "") or ""))
            continue
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if path and methods:
            for method in methods:
                yield method.lower(), prefix + path, bool(getattr(route, "include_in_schema", True))
        sub = getattr(route, "routes", None)
        if sub and not methods:
            yield from _walk(sub, prefix + (path or ""))


def api_operations(app: Any) -> set[tuple[str, str]]:
    ops = {
        (method, path)
        for path, item in app.openapi()["paths"].items()
        for method in item
        if path.startswith("/api/") and method in METHODS
    }
    ops |= {(m, p) for m, p, _ in _walk(app.routes) if p.startswith("/api/") and m in METHODS}
    return ops


def test_the_route_walk_finds_the_api(anon_client):
    walked = {(m, p) for m, p, _ in _walk(anon_client.app.routes)}
    for op in (("get", "/api/foods"), ("post", "/api/auth/login"), ("delete", "/api/me"), ("get", "/api/admin/audit"),
               ("post", "/api/me/import")):
        assert op in walked, op
    assert len(api_operations(anon_client.app)) > 60


def test_every_api_route_requires_auth(anon_client):
    ops = api_operations(anon_client.app)
    assert PUBLIC <= ops
    checked = 0
    for method, path in sorted(ops):
        if (method, path) in PUBLIC:
            continue
        url = re.sub(r"\{[^}]+\}", "1", path)
        r = anon_client.request(method.upper(), url, json={})
        assert r.status_code == 401, (method, path, r.status_code, r.text[:200])
        checked += 1
    assert checked > 50


# Every route the v0.3 contract adds (ARCHITECTURE.md "M2 API: targets and labs", "guidance", "barcode",
# "AI and photos", "M3: the handbook at /learn"). The walk above finds routes generically; this list also
# fails when one of them is missing or renamed, so the contract and the app cannot drift apart unnoticed.
V03_ROUTES = {
    ("get", "/api/profile/suggested-targets"), ("get", "/api/profile/earlier-targets"), ("post", "/api/profile/earlier-targets"),
    ("post", "/api/labs"), ("get", "/api/labs"), ("delete", "/api/labs/{lab_id}"), ("get", "/api/labs/kidney-function"),
    ("post", "/api/labs/import"),  # v0.3.1
    ("get", "/api/guidance/next-meal"), ("get", "/api/guidance/swaps"), ("get", "/api/guidance/hypo-options"),
    ("post", "/api/guidance/plan-day"), ("get", "/api/guidance/insights/day"), ("get", "/api/guidance/insights/period"),
    ("post", "/api/guidance/plan-days"), ("post", "/api/log/clear-planned"),  # several days at once (design note 23)
    ("get", "/api/guidance/rules"), ("get", "/api/guidance/not-for-me"), ("put", "/api/guidance/not-for-me/{food_id}"),
    ("delete", "/api/guidance/not-for-me/{food_id}"),
    ("post", "/api/log/batch"),
    ("post", "/api/foods/barcode"),
    ("get", "/api/ai/status"), ("post", "/api/ai/next-meal"), ("post", "/api/ai/parse-meal"), ("post", "/api/ai/consent"),
    ("delete", "/api/ai/consent/{provider_id}"), ("get", "/api/ai/audit"), ("delete", "/api/ai/audit"),
    ("post", "/api/vision/label"), ("post", "/api/vision/plate"),
    ("post", "/api/ai/read-lab-report"),  # a photo of a lab report, local AI only (ROADMAP "Lab results ... photo version")
    ("get", "/api/me/ai"), ("patch", "/api/me/ai"), ("put", "/api/me/ai/provider"), ("delete", "/api/me/ai/provider"),
    ("post", "/api/me/ai/probe"),
    ("put", "/api/me/ai/route-choice"),  # design note 32: a person's choice of the server's local or cloud AI
    ("get", "/api/admin/ai-providers"), ("post", "/api/admin/ai-providers"), ("put", "/api/admin/ai-providers/{provider_id}"),
    ("delete", "/api/admin/ai-providers/{provider_id}"), ("post", "/api/admin/ai-providers/{provider_id}/probe"),
    ("get", "/api/admin/ai-usage"),
    ("get", "/api/admin/ai-routing"), ("put", "/api/admin/ai-routing"),  # privacy tiers: which AI each feature uses
    ("get", "/api/handbook"),
}


def test_every_v03_route_exists_and_needs_a_session(anon_client):
    ops = api_operations(anon_client.app)
    assert V03_ROUTES <= ops, sorted(V03_ROUTES - ops)
    assert not V03_ROUTES & PUBLIC
    for method, path in sorted(V03_ROUTES):
        r = anon_client.request(method.upper(), re.sub(r"\{[^}]+\}", "1", path), json={})
        assert r.status_code == 401 and r.json()["detail"] == "Sign in required", (method, path, r.status_code)


# The weight and blood pressure log (ARCHITECTURE.md "Weight and blood pressure", schema step 18): every route needs a session.
BODY_ROUTES = {
    ("get", "/api/body/weights"), ("post", "/api/body/weights"), ("put", "/api/body/weights/{weight_id}"),
    ("delete", "/api/body/weights/{weight_id}"), ("post", "/api/body/weights/batch"),
    ("get", "/api/body/blood-pressure"), ("post", "/api/body/blood-pressure"), ("put", "/api/body/blood-pressure/{reading_id}"),
    ("delete", "/api/body/blood-pressure/{reading_id}"), ("post", "/api/body/blood-pressure/batch"),
    ("get", "/api/body/summary"),
}


def test_the_body_routes_exist_and_need_a_session(anon_client):
    ops = api_operations(anon_client.app)
    assert BODY_ROUTES <= ops, sorted(BODY_ROUTES - ops)
    assert {op for op in ops if op[1].startswith("/api/body")} == BODY_ROUTES  # and nothing else under /api/body
    assert not BODY_ROUTES & PUBLIC
    for method, path in sorted(BODY_ROUTES):
        r = anon_client.request(method.upper(), re.sub(r"\{[^}]+\}", "1", path), json={})
        assert r.status_code == 401 and r.json()["detail"] == "Sign in required", (method, path, r.status_code)


# Assistant access tokens (ARCHITECTURE.md "Assistant access tokens"): managing them needs a session like every
# /api/me route, and a token counts only on the assistant surface (app/auth/api_tokens.py AssistantUser).
ASSISTANT_TOKEN_ROUTES = {("get", "/api/me/tokens"), ("post", "/api/me/tokens"), ("delete", "/api/me/tokens/{token_id}"),
                          # design note 12: "Delete what it sent" for a device token (app/push.py), a session route like the rest
                          ("delete", "/api/me/tokens/{token_id}/body-rows")}


def test_the_assistant_token_routes_exist_and_need_a_session(anon_client):
    ops = api_operations(anon_client.app)
    assert ASSISTANT_TOKEN_ROUTES <= ops, sorted(ASSISTANT_TOKEN_ROUTES - ops)
    assert not ASSISTANT_TOKEN_ROUTES & PUBLIC
    for method, path in sorted(ASSISTANT_TOKEN_ROUTES):
        r = anon_client.request(method.upper(), re.sub(r"\{[^}]+\}", "1", path), json={})
        assert r.status_code == 401 and r.json()["detail"] == "Sign in required", (method, path, r.status_code)


# An admin ends all of one person's assistant tokens (ARCHITECTURE.md "Assistant access tokens"): an admin route like
# the other per-person ones (reset-link, revoke-sessions), so a session, the admin role and a recent password.
ASSISTANT_ADMIN_ROUTES = {("post", "/api/admin/users/{user_id}/revoke-tokens")}


def test_the_admin_route_that_revokes_assistant_tokens_exists_and_is_for_admins_only(two_clients):
    admin, sam = two_clients
    ops = api_operations(admin.app)
    assert ASSISTANT_ADMIN_ROUTES <= ops, sorted(ASSISTANT_ADMIN_ROUTES - ops)
    assert not ASSISTANT_ADMIN_ROUTES & PUBLIC
    anon = TestClient(admin.app, base_url=HTTPS_URL)
    for method, path in sorted(ASSISTANT_ADMIN_ROUTES):
        url = re.sub(r"\{[^}]+\}", "1", path)
        r = anon.request(method.upper(), url, json={})
        assert r.status_code == 401 and r.json()["detail"] == "Sign in required", (method, path, r.status_code)
        r = sam.request(method.upper(), url, json={})
        assert r.status_code == 403 and r.json()["detail"] == "Admins only", (method, path, r.status_code)


def test_a_valid_assistant_or_device_token_opens_no_api_route(client):
    """Every /api route reads the session cookie only: a request that carries nothing but a valid bearer token, of either
    family (the switch on, the token fresh), is anonymous everywhere, admin routes included."""
    from test_api_tokens import bearer

    assert client.patch("/api/admin/settings", json={"assistant.enabled": True, "push.enabled": True}).status_code == 200
    assistant = client.post("/api/me/tokens", json={"name": "coverage"}).json()["token"]
    device = client.post("/api/me/tokens", json={"name": "coverage", "family": "device"}).json()["token"]
    assert assistant.startswith("kha_") and device.startswith("khd_")
    for token in (assistant, device):
        alone = TestClient(client.app, headers={"Authorization": f"Bearer {token}"})
        checked = 0
        for method, path in sorted(api_operations(client.app)):
            if (method, path) in PUBLIC:
                continue
            r = alone.request(method.upper(), re.sub(r"\{[^}]+\}", "1", path), json={})
            assert r.status_code == 401 and r.json()["detail"] == "Sign in required", (token[:4], method, path, r.status_code)
            checked += 1
        assert checked > 50
    assert bearer(client.app, assistant).status_code == 200  # the token was good all along, on the assistant surface
    assert bearer(client.app, device).status_code == 401  # and the device token is not an assistant token


# The assistant surface (ARCHITECTURE.md "Assistant MCP server", app/mcp): bearer-only routes outside /api. They are
# the only routes outside /api that take a write method, a session cookie never opens them, and while assistant
# access is off they answer 404 as if they did not exist.
BEARER_ROUTES = {("post", "/mcp")}
# The phone shortcuts' ingest route (design note 12; app/push.py) is the second bearer-only route outside /api: a device token, not
# an assistant token, and the instance switch push.enabled (off: the generic 401, not a 404). GET /push/v1/check tests the same token
# (design note 15 §4.3) and reads and stores nothing.
PUSH_ROUTES = {("post", "/push/v1/body"), ("get", "/push/v1/check")}
# The iPhone app's route for the rows it made (design note 38 §5.5; app/app_sync.py): a device token with app:add (an app token), the
# same switch. GET /push/v1/sync tests that token and reads and stores nothing.
SYNC_ROUTES = {("post", "/push/v1/sync"), ("get", "/push/v1/sync")}
# The iPhone app both ways (design note 39; app/app_gateway.py): a device token with app:sync, under push.enabled and push.app_sync.
# GET /push/v1/about says what the server offers; the gateway /push/v1/api/<path> is a middleware, not a route (tests/test_app_gateway.py).
TWO_WAY_ROUTES = {("get", "/push/v1/about"), ("get", "/push/v1/changes"), ("post", "/push/v1/changes"), ("post", "/push/v1/match")}
# A household's Kitchen Wall (design note 44 §3; app/kitchen.py): a kitchen token (khk_) under kitchen.enabled, never a session.
KITCHEN_ROUTES = {("get", "/push/v1/kitchen/about"), ("get", "/push/v1/kitchen/pantry"), ("post", "/push/v1/kitchen/pantry"),
                  ("put", "/push/v1/kitchen/pantry/{item_id}"), ("delete", "/push/v1/kitchen/pantry/{item_id}"),
                  ("post", "/push/v1/kitchen/pantry/use"), ("get", "/push/v1/kitchen/plan"), ("post", "/push/v1/kitchen/plan"),
                  ("put", "/push/v1/kitchen/plan/{row_id}"), ("delete", "/push/v1/kitchen/plan/{row_id}"),
                  ("post", "/push/v1/kitchen/plan/cooked"), ("get", "/push/v1/kitchen/changes"),
                  ("get", "/push/v1/kitchen/homes"), ("get", "/push/v1/kitchen/days"), ("put", "/push/v1/kitchen/days"),
                  ("get", "/push/v1/kitchen/menu"), ("get", "/push/v1/kitchen/menu/{meal_id}/photo")}


def test_the_bearer_routes_are_the_only_write_routes_outside_the_api(anon_client):
    unsafe = {(m, p) for m, p, _ in _walk(anon_client.app.routes)
              if not p.startswith("/api/") and m in ("post", "put", "patch", "delete")}
    assert BEARER_ROUTES | {r for r in PUSH_ROUTES | SYNC_ROUTES if r[0] == "post"} <= unsafe
    expected = {p for _, p in BEARER_ROUTES | PUSH_ROUTES | SYNC_ROUTES | TWO_WAY_ROUTES} | {p for m, p in KITCHEN_ROUTES if m != "get"}
    assert {p for _, p in unsafe} == expected, sorted(unsafe)  # the other methods: 405


def test_the_kitchen_routes_need_a_kitchen_token_and_never_take_a_session(client):
    walked = {(m, p) for m, p, _ in _walk(client.app.routes) if p.startswith("/push/v1/kitchen")}
    assert walked == KITCHEN_ROUTES
    assert client.patch("/api/admin/settings", json={"kitchen.enabled": True}).status_code == 200
    for method, path in sorted(KITCHEN_ROUTES):
        r = client.request(method.upper(), re.sub(r"\{[^}]+\}", "1", path), json={})
        assert r.status_code == 401, (method, path)  # the session cookie of an admin opens nothing


def test_the_two_way_routes_need_a_token_with_app_sync_and_never_take_a_session(client):
    for method, path in sorted(TWO_WAY_ROUTES):
        assert client.request(method.upper(), path).status_code == 401  # switched off: the generic 401
    assert client.patch("/api/admin/settings", json={"push.enabled": True, "push.app_sync": True}).status_code == 200
    old = client.post("/api/me/tokens", json={"name": "coverage", "family": "device", "kind": "app"}).json()["token"]
    both = client.post("/api/me/tokens", json={"name": "coverage", "family": "device", "kind": "app_sync"}).json()["token"]
    for method, path in sorted(TWO_WAY_ROUTES):
        body = {"ids": {"entry": []}} if path.endswith("/match") else {"changes": []}
        r = client.request(method.upper(), path, json=body)  # the signed-in admin's cookie, no token
        assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer"), (method, path)
        old_client = TestClient(client.app, headers={"Authorization": f"Bearer {old}"})
        assert old_client.request(method.upper(), path, json=body).status_code == 401
        ok = TestClient(client.app, headers={"Authorization": f"Bearer {both}"}).request(method.upper(), path, json=body).status_code
        assert ok == (400 if (method, path) == ("post", "/push/v1/changes") else 200), (method, path, ok)  # [] changes is a 400


def test_the_sync_route_needs_an_app_token_and_never_takes_a_session(client):
    body = {"labs": [{"client_id": "6f1c2a9e-3b7d-4e8a-9c0f-1d2e3f4a5b6c", "analyte": "potassium", "value": 5, "unit": "mmol/L",
                      "taken_on": "2026-10-05"}]}
    for method, path in sorted(SYNC_ROUTES):
        r = client.request(method.upper(), path, json=body)  # switched off: the generic 401, whoever asks
        assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer"), (method, path)
    assert client.patch("/api/admin/settings", json={"assistant.enabled": True, "push.enabled": True}).status_code == 200
    assistant = client.post("/api/me/tokens", json={"name": "coverage", "can_log": True}).json()["token"]
    shortcut = client.post("/api/me/tokens", json={"name": "coverage", "family": "device"}).json()["token"]
    app = client.post("/api/me/tokens", json={"name": "coverage", "family": "device", "kind": "app"}).json()["token"]
    for method, path in sorted(SYNC_ROUTES):
        r = client.request(method.upper(), path, json=body)  # the signed-in admin's cookie, no token
        assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer"), (method, path)
        assert TestClient(client.app).request(method.upper(), path, json=body).status_code == 401  # anonymous
        for wrong in (assistant, shortcut, "khd_" + "A" * 43):
            r = TestClient(client.app, headers={"Authorization": f"Bearer {wrong}"}).request(method.upper(), path, json=body)
            assert r.status_code == 401, (method, path, wrong[:4])
        right = TestClient(client.app, headers={"Authorization": f"Bearer {app}"})
        assert right.request(method.upper(), path, json=body).status_code == 200, (method, path)


def test_the_push_route_needs_a_device_token_and_never_takes_a_session(client):
    body = {"weights": [{"at": "2026-10-22T07:15:00-04:00", "value": 70, "unit": "kg", "source": "Health"}]}
    for method, path in sorted(PUSH_ROUTES):
        r = client.request(method.upper(), path, json=body)  # switched off: the generic 401, whoever asks
        assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer"), (method, path)
    assert client.patch("/api/admin/settings", json={"assistant.enabled": True, "push.enabled": True}).status_code == 200
    assistant = client.post("/api/me/tokens", json={"name": "coverage"}).json()["token"]
    device = client.post("/api/me/tokens", json={"name": "coverage", "family": "device"}).json()["token"]
    for method, path in sorted(PUSH_ROUTES):
        r = client.request(method.upper(), path, json=body)  # the signed-in admin's cookie, no token
        assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer"), (method, path)
        assert TestClient(client.app).request(method.upper(), path, json=body).status_code == 401  # anonymous
        for wrong in (assistant, "khd_" + "A" * 43):
            r = TestClient(client.app, headers={"Authorization": f"Bearer {wrong}"}).request(method.upper(), path, json=body)
            assert r.status_code == 401, (method, path, wrong[:4])
        right = TestClient(client.app, headers={"Authorization": f"Bearer {device}"})
        assert right.request(method.upper(), path, json=body).status_code == 200, (method, path)


def test_the_bearer_routes_need_a_token_and_never_take_a_session(client):
    from test_api_tokens import switch

    body = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    for method, path in sorted(BEARER_ROUTES):
        assert client.request(method.upper(), path, json=body).status_code == 404  # switched off
    switch(client, True)
    token = client.post("/api/me/tokens", json={"name": "coverage"}).json()["token"]
    alone = TestClient(client.app, headers={"Authorization": f"Bearer {token}"})
    for method, path in sorted(BEARER_ROUTES):
        r = client.request(method.upper(), path, json=body)  # the signed-in admin's cookie, no token
        assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer"), (method, path)
        assert TestClient(client.app).request(method.upper(), path, json=body).status_code == 401  # anonymous
        assert alone.request(method.upper(), path, json=body).status_code == 200, (method, path)


def test_public_routes_answer_without_a_session(anon_client):
    assert anon_client.get("/api/auth/status").status_code == 200
    assert anon_client.post("/api/auth/login", json={"username": "nobody", "password": "x"}).status_code == 401
    assert anon_client.post("/api/auth/setup", json={"code": "AAAA-AAAA-AAAA-AAAA"}).status_code == 409  # done already
    assert anon_client.post("/api/auth/register", json={"username": "x", "password": "y"}).status_code == 403
    assert anon_client.post("/api/auth/reset", json={"token": "a.b", "password": "y"}).status_code == 400
    assert anon_client.post("/api/auth/reset/info", json={"token": "a.b"}).status_code == 400


def test_invalid_bodies_still_get_401_not_400(anon_client):
    """Dependencies run before body validation, so an anonymous caller learns nothing about the shape."""
    assert anon_client.post("/api/log", json={"nonsense": True}).status_code == 401
    assert anon_client.put("/api/me/keys/usda", json={"api_key": " has spaces "}).status_code == 401
    assert anon_client.patch("/api/admin/users/1", json={"role": "god"}).status_code == 401


def test_admin_routes_are_403_for_people_who_are_not_admins(two_clients):
    admin, sam = two_clients
    for method, path in sorted(api_operations(admin.app)):
        if not path.startswith("/api/admin/"):
            continue
        url = re.sub(r"\{[^}]+\}", "1", path)
        r = sam.request(method.upper(), url, json={})
        assert r.status_code == 403, (method, path, r.status_code)


def test_no_api_route_hides_from_the_schema():
    """§9 N5 (8): ``include_in_schema=False`` must not be used for /api routes (the walk above would
    still catch one, but keep the schema complete for reviewers)."""
    root = Path(__file__).resolve().parent.parent / "app"
    offenders = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"@\w+\.(get|post|put|patch|delete|api_route)\(([^)]*)include_in_schema\s*=\s*False", text):
            offenders.append(f"{path.relative_to(root)}: {match.group(0)[:80]}")
    routers_hidden = [
        str(p.relative_to(root)) for p in root.rglob("*.py")
        if re.search(r"APIRouter\([^)]*prefix=\"/api[^)]*include_in_schema\s*=\s*False", p.read_text(encoding="utf-8"))
    ]
    assert not offenders and not routers_hidden, offenders + routers_hidden


@pytest.mark.parametrize("path", ["/healthz", "/sw.js", "/manifest.webmanifest", "/"])
def test_non_api_public_paths_do_not_need_a_session(anon_client, path):
    assert anon_client.get(path).status_code in (200, 404)  # 404 only when the frontend file is absent


def test_setup_gate_answers_503_until_first_run_setup(tmp_path, foods_json):
    from app.config import Settings
    from app.main import create_app

    with TestClient(create_app(Settings(data_dir=tmp_path / "d", foods_json=foods_json))) as c:
        status = c.get("/api/auth/status").json()
        assert status["setup_required"] is True and status["user"] is None
        for method, path in (("get", "/api/foods"), ("get", "/api/profile"), ("post", "/api/log"), ("get", "/api/me")):
            r = c.request(method.upper(), path, json={})
            assert r.status_code == 503 and r.json() == {"detail": "Setup required", "setup_required": True}, path
        assert c.post("/api/auth/login", json={"username": "admin", "password": "x"}).status_code == 503
