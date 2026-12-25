"""Assistant tokens set by the server (ASSISTANT_TOKENS_DIR; schema step 49; app/auth/api_tokens.py ``sync_server_tokens``).

The owner, 2026-12-18: a family assistant gets each person's token from the lab's secret store, with no step in Settings. One
file per person, named by their username. The server keeps one row for each: made at the start, or when the token is first used
after its person signed in; changed with the settings; gone with its file. A person sees it as "Set by the server", cannot revoke
it, and it does not count toward their limit. It reads and saves only its own person's data, like any assistant token."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from app.auth import api_tokens
from app.config import AssistantTokensEnv, ConfigError, load_assistant_tokens_env
from app.db import connect
from conftest import USER_PASSWORD, TestClient, add_user
from test_api_tokens import bearer, make, switch

SAM = "kha_" + "S" * 43
ADMIN = "kha_" + "a" * 43
NOBODY = "kha_" + "n" * 43


def use(client: TestClient, tokens: dict[str, str], **flags: Any) -> None:
    """Change the running app's settings as a restart with this folder would."""
    ctx = client.app.state.auth
    ctx.settings = replace(ctx.settings, assistant_tokens=AssistantTokensEnv(tokens=tuple(tokens.items()), **flags))


def sync(client: TestClient) -> list[str]:
    ctx = client.app.state.auth
    conn = connect(ctx.settings.db_path)
    try:
        return api_tokens.sync_server_tokens(conn, ctx.settings)
    finally:
        conn.close()


def listed(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/me/tokens").json()["tokens"]


def password_sign_in(client: TestClient, username: str) -> Any:
    """A sign-in by someone else at the same address."""
    other = TestClient(client.app, base_url=str(client.base_url))
    return other.post("/api/auth/login", json={"username": username, "password": USER_PASSWORD})


def test_each_person_gets_their_own_token_with_no_step_in_settings(two_clients):
    admin, sam = two_clients
    switch(admin, True)
    use(admin, {"sam": SAM, "Admin": ADMIN})
    assert sync(admin) == []
    assert bearer(admin.app, SAM).json()["username"] == "sam"
    assert bearer(admin.app, ADMIN).json()["username"] == "admin"
    [item] = listed(sam)
    assert (item["name"], item["from_server"], item["prefix"], item["never_expires"]) == (api_tokens.SERVER_NAME, True, SAM[:12], True)
    assert item["scopes"] == ["assistant:read"]  # read only unless the operator says more
    assert SAM not in str(listed(sam)) and ADMIN not in str(listed(sam))


def test_a_person_who_has_not_signed_in_yet_is_logged_and_works_later(two_clients):
    admin, _ = two_clients
    switch(admin, True)
    use(admin, {"kim": NOBODY})
    [problem] = sync(admin)
    assert "'kim'" in problem and NOBODY not in problem
    assert bearer(admin.app, NOBODY).status_code == 401
    add_user(admin, "kim")
    assert bearer(admin.app, NOBODY).json()["username"] == "kim"  # made on first use, no restart


def test_waiting_for_its_person_never_blocks_sign_in(two_clients):
    admin, _ = two_clients
    switch(admin, True)
    use(admin, {"kim": NOBODY})
    assert {bearer(admin.app, NOBODY).status_code for _ in range(25)} == {401}
    add_user(admin, "kim")
    assert password_sign_in(admin, "kim").status_code == 200  # the same address
    assert bearer(admin.app, NOBODY).json()["username"] == "kim"


def test_a_wrong_token_still_blocks_the_address(two_clients):
    admin, _ = two_clients
    switch(admin, True)
    use(admin, {"kim": NOBODY})
    assert [bearer(admin.app, SAM).status_code for _ in range(21)] == [401] * 20 + [429]
    assert password_sign_in(admin, "sam").status_code == 429
    assert bearer(admin.app, NOBODY).status_code == 429  # the block holds for the server's own token too


def test_a_token_that_works_is_not_refused_for_other_peoples_failures(two_clients):
    admin, _ = two_clients
    switch(admin, True)
    use(admin, {"sam": SAM})
    sync(admin)
    for _ in range(21):
        last = bearer(admin.app, NOBODY)
    assert last.status_code == 429  # the address is blocked
    assert bearer(admin.app, SAM).json()["username"] == "sam"
    assert bearer(admin.app, NOBODY).status_code == 429  # and stays so for a guess


def test_it_cannot_be_revoked_in_settings_and_does_not_count(two_clients):
    admin, sam = two_clients
    switch(admin, True)
    use(admin, {"sam": SAM})
    sync(admin)
    [item] = listed(sam)
    r = sam.delete(f"/api/me/tokens/{item['id']}")
    assert r.status_code == 409 and r.json()["detail"] == api_tokens.FROM_SERVER
    for n in range(api_tokens.MAX_ACTIVE):
        make(sam, name=f"Own {n}")
    assert len(listed(sam)) == api_tokens.MAX_ACTIVE + 1
    assert bearer(admin.app, SAM).status_code == 200


def test_settings_changes_follow_at_the_next_start(two_clients):
    admin, sam = two_clients
    switch(admin, True)
    use(admin, {"sam": SAM})
    sync(admin)
    use(admin, {"sam": SAM}, can_save=True, can_remember=True)
    sync(admin)
    assert listed(sam)[0]["scopes"] == ["assistant:read", "assistant:log", "assistant:prefs"]
    use(admin, {"admin": SAM})  # the file moved to another person: the token follows it
    sync(admin)
    assert listed(sam) == [] and bearer(admin.app, SAM).json()["username"] == "admin"
    use(admin, {})  # the file is gone: so is the token
    sync(admin)
    assert listed(admin) == [] and bearer(admin.app, SAM).status_code == 401


def test_the_switch_still_rules(two_clients):
    admin, _ = two_clients
    use(admin, {"sam": SAM})
    sync(admin)
    switch(admin, False)
    assert bearer(admin.app, SAM).status_code == 401


def test_the_folder_is_read_strictly(tmp_path):
    assert load_assistant_tokens_env({}) == AssistantTokensEnv()
    folder = tmp_path / "tokens"
    folder.mkdir()
    (folder / "sam").write_text(SAM + "\n", encoding="utf-8")
    (folder / "..data").write_text("not a token", encoding="utf-8")  # Kubernetes' own entries are skipped
    (folder / "sub").mkdir()
    env = load_assistant_tokens_env({"ASSISTANT_TOKENS_DIR": str(folder), "ASSISTANT_TOKENS_CAN_SAVE": "true"})
    assert env.tokens == (("sam", SAM),) and env.can_save and not env.can_remember
    assert SAM not in repr(env)
    (folder / "kim").write_text(SAM, encoding="utf-8")
    with pytest.raises(ConfigError, match="same token"):
        load_assistant_tokens_env({"ASSISTANT_TOKENS_DIR": str(folder)})
    (folder / "kim").write_text("khk_" + "k" * 43, encoding="utf-8")
    with pytest.raises(ConfigError, match="kim must hold kha_") as caught:
        load_assistant_tokens_env({"ASSISTANT_TOKENS_DIR": str(folder)})
    assert "khk_" not in str(caught.value)
    with pytest.raises(ConfigError, match="not a folder"):
        load_assistant_tokens_env({"ASSISTANT_TOKENS_DIR": str(folder / "sam")})
