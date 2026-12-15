"""A photo of the pantry and recipes from the person's recipe app, in the iPhone app paired with a server (design notes 41 §8 and
42; ``js/mock/ai.js``, ``js/mock/pantry.js``, ``app/app_gateway.py``).

``tests/js/server_photo_recipes.mjs`` checks the page with no server and against a fake of the gateway. With ``--relay`` it also
meets the real server: this test carries each request of the iPhone app's bridge to the real routes with a both-ways token and
nothing else, only when it is on the app's allow-list (``ServerAPI.swift``, with its ``{item_id}`` and ``{recipe_id}`` segments),
and a photo as the JPEG body the app sends. Fakes stand in for the server's local AI and the person's Mealie; nothing touches the
network. The local-only rule is checked on both sides: the photo reaches only the local AI, never the cloud AI or the person's own
key on the server, and never the own key or Apple's model on the phone."""
from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ai_support import FakeProvider, attach_routed, chat
from conftest import HTTPS_URL, TestClient, sign_in
from test_ai_routes import OWN_KEY
from test_ai_routing import Rig, add_local, cloud_id, fakes, ready, route, routed_settings, turn_on
from test_app_gateway import make_sync, switches
from test_pantry_photo import item
from test_push import bare
from test_recipe_apps import FakeApps, attach, list_link
from test_server_changes_phone import ROOT, App
from test_vision_api import IMAGES
from app.main import create_app

pytestmark = pytest.mark.safety

# The local AI's answer, with foods the test server has (tests/conftest.py FIXTURE_FOODS).
SHELF = {"status": "ok", "items": [item("Bananas", "banana", 3), item("Apples", "apple", 2, True)]}
TEMPLATES = ((re.compile(r"^(/push/v1/api/pantry)/\d{1,18}$"), r"\1/{item_id}"),
             (re.compile(r"^(/push/v1/api/recipe-apps/[a-z]+/recipes)/[A-Za-z0-9_-]{1,100}$"), r"\1/{recipe_id}"))


class PhoneApp(App):
    def bridge(self, req: dict[str, Any]) -> dict[str, Any]:
        if req.get("kind") != "serverApi":
            return super().bridge(req)
        method, plain = req["method"], req["path"].split("?", 1)[0]
        template = plain
        for pattern, repl in TEMPLATES:
            template = pattern.sub(repl, template)
        if (method, template) not in self.allowed:
            return {"error": "refused"}
        self.carried.append(f"{method} {template}")
        headers = {"Authorization": f"Bearer {self.token}"}
        content: bytes | str | None = req.get("body")
        if req.get("jpeg"):
            content = base64.b64decode(req["jpeg"])
            headers["Content-Type"] = "image/jpeg"
        elif content is not None:
            headers["Content-Type"] = "application/json"
        return self._answer(bare(self.admin.app).request(method, req["path"], content=content, headers=headers))


def run(app: App, foods: Path) -> str:
    args = ["--relay", "--foods", str(foods), "--photo", str(IMAGES / "label.jpg")]
    proc = subprocess.Popen(["node", str(ROOT / "tests" / "js" / "server_photo_recipes.mjs"), *args], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    out: list[str] = []
    try:
        assert proc.stdout is not None and proc.stdin is not None
        for line in proc.stdout:
            if not line.startswith("@@ "):
                out.append(line)
                continue
            answer = app.handle(json.loads(line[3:]))
            proc.stdin.write(json.dumps(answer) + "\n")
            proc.stdin.flush()
        proc.wait(timeout=300)
    finally:
        if proc.poll() is None:
            proc.kill()
    err = proc.stderr.read() if proc.stderr else ""
    assert proc.returncode == 0, "".join(out) + err
    return "".join(out)


def test_the_phone_uses_the_servers_pantry_photo_and_recipe_apps(tmp_path, foods_json):
    assert shutil.which("node"), "Node.js 22 is needed (CLAUDE.md, Parity)"
    with TestClient(create_app(routed_settings(tmp_path, foods_json)), base_url=HTTPS_URL) as c:
        sign_in(c)
        turn_on(c)
        rig = Rig(c, add_local(c), cloud_id(c))
        # photos routed to the cloud and the person's own key set: a shelf still goes to the local AI only
        assert route(c, local_provider=rig.local, cloud_provider=rig.cloud, photos="cloud").status_code == 200
        r = c.put("/api/me/ai/provider", json={"preset": "openai", "model": "gpt-6-luna", "vision_model": "gpt-6-luna", "api_key": OWN_KEY})
        assert r.status_code == 200, r.text
        ready(c, {})
        assert c.patch("/api/admin/settings", json={"lists.sync_enabled": True}).status_code == 200
        attach(c.app, FakeApps())
        list_link(c, "mealie")
        switches(c)
        app = PhoneApp(c, {"first": make_sync(c)["token"]})
        local, cloud = fakes(chat(SHELF), cloud_answers=(chat(SHELF),))
        own = FakeProvider([chat(SHELF)])
        with attach_routed(c.app, local=local, cloud=cloud, own=own):
            out = run(app, foods_json)
    assert "server photo and recipes (real server):" in out and "checks passed" in out
    assert local.calls == 1 and cloud.requests == [] and own.requests == []  # the server's side of the local-only rule
    for carried in ("GET /push/v1/about", "GET /push/v1/api/ai/status", "POST /push/v1/api/ai/consent", "POST /push/v1/api/vision/pantry",
                    "POST /push/v1/api/pantry", "GET /push/v1/api/recipe-apps", "GET /push/v1/api/recipe-apps/mealie/recipes",
                    "GET /push/v1/api/recipe-apps/mealie/recipes/{recipe_id}"):
        assert carried in app.carried, carried
    assert "POST /push/v1/api/meals" not in app.carried  # the recipe is saved on the phone, and syncs like any other


def test_with_no_server_and_a_fake_one():
    done = subprocess.run(["node", str(ROOT / "tests" / "js" / "server_photo_recipes.mjs")], capture_output=True, text=True, timeout=300,
                          check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "server photo and recipes:" in done.stdout and "checks passed" in done.stdout


def test_the_phone_never_reads_a_pantry_photo_itself():
    """The local-only rule on the phone, read from the code: the pantry photo route asks only the server; the person's own key
    (OwnAI.swift) and Apple's model (the app's on-device tasks) have no pantry task, and the page's own-key and on-device photo
    lists name only label and plate."""
    page = (ROOT / "app" / "static" / "js" / "mock" / "ai.js").read_text(encoding="utf-8")
    start = page.index("route('POST', '/api/vision/pantry'")
    handler = page[start:page.index("\n  });", start)]
    assert "S.call('POST', `/api/vision/pantry${query(qp)}`" in handler
    for other in ("viaOwnKey", "photoOnDevice", "device.lookup", "onPhone", "OWN_PHOTO"):
        assert other not in handler, other
    own_photo = page[page.index("const OWN_PHOTO = {"):page.index("};", page.index("const OWN_PHOTO = {"))]
    assert "pantry" not in own_photo
    swift = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "ios").rglob("*.swift"))
    assert "pantry_photo" not in swift and "list_pantry" not in swift
