"""A Kitchen Wall token set by the server (KITCHEN_WALL_TOKEN_FILE; schema step 47; app/kitchen.py ``sync_server_token``).

The operator puts one token in a secret store for both apps. The server keeps one row for it: made at the start or when the
token is first used after the household exists, moved and changed with the settings, gone with the setting. An owner sees it as
"Set by the server" and cannot remove it, and it does not count toward the household's limit."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from app import kitchen
from app.config import ConfigError, KitchenWallEnv, load_settings
from app.db import connect
from conftest import USER_PASSWORD, TestClient
from test_household import make
from test_kitchen import call, make_token, switch

TOKEN = "khk_" + "A" * 43
OTHER = "khk_" + "b" * 43


def use(client: TestClient, **env: Any) -> None:
    """Change the running app's settings as a restart with this environment would (the lazy path needs no restart)."""
    ctx = client.app.state.auth
    ctx.settings = replace(ctx.settings, kitchen_wall=KitchenWallEnv(**env))


def sync(client: TestClient) -> str | None:
    ctx = client.app.state.auth
    conn = connect(ctx.settings.db_path)
    try:
        return kitchen.sync_server_token(conn, ctx.settings)
    finally:
        conn.close()


def listed(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/household/kitchen-tokens").json()["tokens"]


def password_sign_in(client: TestClient, username: str) -> Any:
    """A sign-in by someone else at the same address."""
    other = TestClient(client.app, base_url=str(client.base_url))
    return other.post("/api/auth/login", json={"username": username, "password": USER_PASSWORD})


def test_the_server_token_works_with_no_step_in_settings(two_clients):
    owner, _ = two_clients
    switch(owner)
    use(owner, token=TOKEN, can_change=True)
    assert sync(owner) is not None  # no household yet: logged, nothing made
    assert call(owner.app, TOKEN, "GET", "/about").status_code == 401
    make(owner, name="Home")
    r = call(owner.app, TOKEN, "GET", "/about")  # made on first use, no restart needed
    assert r.status_code == 200 and r.json()["household"] == "Home" and r.json()["can_change"] is True
    [item] = listed(owner)
    assert (item["name"], item["from_server"], item["made_by"], item["prefix"]) == (kitchen.SERVER_NAME, True, None, TOKEN[:12])
    assert TOKEN not in str(listed(owner))


def test_waiting_for_its_household_never_blocks_sign_in(two_clients):
    owner, _ = two_clients
    switch(owner)
    use(owner, token=TOKEN)
    assert {call(owner.app, TOKEN, "GET", "/about").status_code for _ in range(25)} == {401}
    assert password_sign_in(owner, "sam").status_code == 200  # the same address
    make(owner, name="Home")
    assert call(owner.app, TOKEN, "GET", "/about").status_code == 200


def test_a_wrong_token_still_blocks_the_address(two_clients):
    owner, _ = two_clients
    switch(owner)
    use(owner, token=TOKEN)
    assert [call(owner.app, OTHER, "GET", "/about").status_code for _ in range(21)] == [401] * 20 + [429]
    assert password_sign_in(owner, "sam").status_code == 429


def test_an_owner_cannot_remove_it_and_it_does_not_count(two_clients):
    owner, _ = two_clients
    switch(owner)
    make(owner)
    use(owner, token=TOKEN)
    assert sync(owner) is None
    [item] = listed(owner)
    r = owner.delete(f"/api/household/kitchen-tokens/{item['id']}")
    assert r.status_code == 409 and r.json()["detail"] == kitchen.FROM_SERVER
    for _ in range(kitchen.MAX_TOKENS):
        make_token(owner)
    assert len(listed(owner)) == kitchen.MAX_TOKENS + 1
    assert call(owner.app, TOKEN, "POST", "/pantry", json={"name": "Rice"}).status_code == 403  # read only by default


def test_settings_changes_follow_at_the_next_start(two_clients):
    owner, sam = two_clients
    switch(owner)
    make(owner, name="Home")
    make(sam, name="Flat")
    use(owner, token=TOKEN)
    assert "more than one household" in sync(owner)
    assert call(owner.app, TOKEN, "GET", "/about").status_code == 401
    use(owner, token=TOKEN, household=" flat ", can_change=True)
    assert sync(owner) is None
    about = call(owner.app, TOKEN, "GET", "/about").json()
    assert (about["household"], about["can_change"]) == ("Flat", True)
    use(owner, token=TOKEN, household="Home")
    assert sync(owner) is None
    assert call(owner.app, TOKEN, "GET", "/about").json() == {**about, "household": "Home", "can_change": False}
    use(owner, token=TOKEN, household="Nowhere")
    assert "no household is named 'Nowhere'" in sync(owner)
    assert call(owner.app, TOKEN, "GET", "/about").status_code == 401 and listed(owner) == []
    use(owner, token=TOKEN, household="Home")
    sync(owner)
    use(owner, token=OTHER, household="Home")  # a new token: the old one stops working
    sync(owner)
    assert call(owner.app, TOKEN, "GET", "/about").status_code == 401
    assert call(owner.app, OTHER, "GET", "/about").status_code == 200
    use(owner)  # the setting is gone
    sync(owner)
    assert call(owner.app, OTHER, "GET", "/about").status_code == 401 and listed(owner) == []


@pytest.mark.parametrize("named", [{"household": "Home"}, {}])
def test_it_stays_with_its_household_through_a_new_name_and_a_new_household(two_clients, named):
    """Anyone in it may rename it (design note 68), so the wall must not stop when they do (schema step 74 ``asked_name``)."""
    owner, sam = two_clients
    switch(owner)
    make(owner, name="Home")
    use(owner, token=TOKEN, **named)
    assert sync(owner) is None
    assert owner.put("/api/household", json={"name": "Our place"}).status_code == 200
    make(sam, name="Home")  # someone else's, with the old name
    assert sync(owner) is None
    assert call(owner.app, TOKEN, "GET", "/about").json()["household"] == "Our place"


def test_tokens_made_in_settings_are_left_alone(two_clients):
    owner, _ = two_clients
    switch(owner)
    make(owner)
    mine = make_token(owner)
    use(owner, token=TOKEN)
    sync(owner)
    use(owner)
    sync(owner)
    assert [t["id"] for t in listed(owner)] == [mine["item"]["id"]]
    assert call(owner.app, mine["token"], "GET", "/about").status_code == 200


def test_it_is_made_at_start(settings, tmp_path):
    from conftest import signed_in_client

    with signed_in_client(settings) as first:
        switch(first)
        make(first)
    with signed_in_client(replace(settings, kitchen_wall=KitchenWallEnv(token=TOKEN))) as again:
        assert [t["from_server"] for t in listed(again)] == [True]


def test_the_setting_is_checked(tmp_path):
    path = tmp_path / "wall"
    with pytest.raises(ConfigError, match="as a file"):
        load_settings({"DATA_DIR": str(tmp_path), "KITCHEN_WALL_TOKEN": TOKEN})
    path.write_text("not-a-token\n")
    with pytest.raises(ConfigError, match="khk_"):
        load_settings({"DATA_DIR": str(tmp_path), "KITCHEN_WALL_TOKEN_FILE": str(path)})
    path.write_text(TOKEN + "\n")
    s = load_settings({"DATA_DIR": str(tmp_path), "KITCHEN_WALL_TOKEN_FILE": str(path), "KITCHEN_WALL_HOUSEHOLD": "Home",
                       "KITCHEN_WALL_CAN_CHANGE": "true"})
    assert s.kitchen_wall == KitchenWallEnv(token=TOKEN, household="Home", can_change=True)
    assert TOKEN in s.secret_values() and TOKEN not in repr(s)


def test_the_server_token_check_follows_the_brand_prefix():
    # A copy that changes brand.KITCHEN_TOKEN_PREFIX must not be left with a check for the old prefix.
    from app import config, kitchen
    assert config.KITCHEN_WALL_TOKEN_RE.pattern == kitchen.TOKEN_RE.pattern
