"""Which of the server's AIs each feature may use (owner, 2026-12-20: "allow both cloud and or local not just one", and the admin
"is able to disable the cloud for set things"). ``ai.route_allow`` per feature: both (the default, as before), local or cloud.
Auto (the admin's route) must fit it; nobody can pick, try or be routed to an AI that a feature does not allow. No network."""
from __future__ import annotations

from conftest import TestClient
from test_ai_route_choice import agree_now, choose, store_directly, switch, two  # noqa: F401 - two is a fixture
from test_ai_cloud_routing import attached, servers
from test_ai_routing import PARSE, describe
from ai_support import chat
from app.ai import route_choice as RC


def routing(c: TestClient, **body):
    return c.put("/api/admin/ai-routing", json=body)


def test_every_feature_may_use_both_by_default(two):  # noqa: F811
    c = two.client
    features = {f["feature"]: f for f in c.get("/api/admin/ai-routing").json()["features"]}
    assert all(features[f]["may_use"] == ["local", "cloud"] for f in RC.FEATURES)
    assert features["labs"]["may_use"] == ["local"]
    agree_now(c)
    view = c.get("/api/me/ai").json()["route_choice"]
    assert all(f["allowed"] == ["local", "cloud"] for f in view["features"])
    assert {f["feature"]: f["auto"] for f in view["features"]}["describe"] == "cloud"  # the admin's route in this rig


def test_auto_must_use_an_allowed_ai(two):  # noqa: F811
    c = two.client
    r = routing(c, allow={"describe": "local"})  # describe a meal goes to the cloud now: Auto would use a blocked AI
    assert r.status_code == 400 and r.json()["reason"] == "route_not_allowed"
    r = routing(c, allow={"describe": "local"}, describe="local_then_cloud")  # "Local, then cloud" needs both
    assert r.status_code == 400 and r.json()["reason"] == "route_not_allowed"
    r = routing(c, allow={"describe": "local"}, describe="local")
    assert r.status_code == 200, r.text
    assert {f["feature"]: f["may_use"] for f in r.json()["features"]}["describe"] == ["local"]
    assert routing(c, describe="cloud").json()["reason"] == "route_not_allowed"  # and later route changes are checked too
    assert routing(c, allow={"labs": "cloud"}).status_code == 400  # lab report photos have no such choice


def test_a_blocked_ai_cannot_be_chosen_and_an_old_choice_is_ignored(two):  # noqa: F811
    c = two.client
    agree_now(c)
    switch(c)
    assert routing(c, allow={"describe": "local"}, describe="local").status_code == 200
    r = choose(c, describe="cloud")
    assert r.status_code == 409 and r.json()["reason"] == "blocked_by_admin"
    store_directly(c, 1, describe="cloud")  # chosen before the admin blocked it
    agree_now(c)
    view = {f["feature"]: f for f in c.get("/api/me/ai").json()["route_choice"]["features"]}
    assert view["describe"]["allowed"] == ["local"] and view["describe"]["auto"] == "local"
    hosts = servers(gpu=[chat(PARSE)])
    with attached(c.app, hosts):
        assert describe(c).json()["provider"]["id"] == two.local
    assert hosts.requests("litellm.lan") == []


def test_try_another_ai_cannot_use_a_blocked_ai(two):  # noqa: F811
    c = two.client
    agree_now(c)
    switch(c)
    assert routing(c, allow={"photos": "local"}).status_code == 200
    from test_vision_api import photo

    hosts = servers()
    with attached(c.app, hosts):
        r = photo(c, "/api/vision/label", ai="cloud")
    assert r.status_code == 503 and r.json()["reason"] == "blocked_by_admin"
    assert hosts.requests("litellm.lan") == []
