"""The iPhone app's pantry is the server's while paired both ways (design note 41; ``js/mock/pantry.js``, ``app/app_gateway.py``).

``tests/js/server_pantry.mjs --relay`` runs the page; this test carries each request of the iPhone app's bridge to the real routes
with a both-ways token and nothing else, only when it is on the app's allow-list (``ServerAPI.swift``, with its ``{item_id}``
segment), and plays the web app. The plain run checks the phone with no server."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from typing import Any

from conftest import add_user
from test_app_gateway import make_sync, switches
from test_push import bare
from test_server_changes_phone import ROOT, App

ITEM = re.compile(r"^(/push/v1/api/pantry)/\d{1,18}$")


class PantryApp(App):
    sam: Any = None

    def handle(self, message: dict[str, Any]) -> dict[str, Any]:
        if "sam" in message:  # the other person, in the web app
            req = message["sam"]
            r = self.sam.request(req["method"], req["path"], json=req.get("json"))
            return {"status": r.status_code, "json": r.json()}
        return super().handle(message)

    def bridge(self, req: dict[str, Any]) -> dict[str, Any]:
        if req.get("kind") != "serverApi":
            return super().bridge(req)
        method, plain = req["method"], req["path"].split("?", 1)[0]
        template = ITEM.sub(r"\1/{item_id}", plain)
        for kind, one in (("asks", "ask_id"), ("homes", "home_id")):
            template = re.sub(rf"^(/push/v1/api/household/{kind})/\d{{1,18}}(?=/|$)", rf"\1/{{{one}}}", template)
        if (method, template) not in self.allowed:
            return {"error": "refused"}
        self.carried.append(f"{method} {template}")
        headers = {"Authorization": f"Bearer {self.token}"}
        if req.get("body") is not None:
            headers["Content-Type"] = "application/json"
        return self._answer(bare(self.admin.app).request(method, req["path"], content=req.get("body"), headers=headers))


def run(app: App) -> str:
    proc = subprocess.Popen(["node", str(ROOT / "tests" / "js" / "server_pantry.mjs"), "--relay"], stdin=subprocess.PIPE,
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


def test_the_phone_uses_the_servers_pantry(https_client):
    assert shutil.which("node"), "Node.js 22 is needed (CLAUDE.md, Parity)"
    admin = https_client
    switches(admin)
    app = PantryApp(admin, {"first": make_sync(admin)["token"]})
    app.sam = add_user(admin)
    out = run(app)
    assert "server pantry (real server):" in out and "checks passed" in out
    for route in ("GET /push/v1/about", "GET /push/v1/api/pantry", "POST /push/v1/api/pantry", "PUT /push/v1/api/pantry/{item_id}",
                  "DELETE /push/v1/api/pantry/{item_id}", "POST /push/v1/api/pantry/use", "GET /push/v1/api/foods",
                  "POST /push/v1/api/household/asks", "PUT /push/v1/api/household/homes/{home_id}/place"):
        assert route in app.carried, route
    assert not any("/pantry/links/" in c for c in app.carried)  # setting up a link never left the phone


def test_with_no_server():
    done = subprocess.run(["node", str(ROOT / "tests" / "js" / "server_pantry.mjs")], capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "server pantry:" in done.stdout and "checks passed" in done.stdout
