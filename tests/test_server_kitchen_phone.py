"""Batches, preps and pots in the iPhone app paired with a server (``js/mock/server_kitchen.js``; design notes 43, 56 and 57).

``tests/js/server_kitchen.mjs`` checks the page with no server, an older one and no connection. With ``--relay`` it meets the real
server: each request of the app's bridge is carried to the real routes with a both-ways token, only when it is on the app's
allow-list. The phone is Sam's and the web app is the owner's, in one household.
"""
from __future__ import annotations

import json
import re
import subprocess
from typing import Any

from conftest import add_user
from test_app_gateway import make_sync, switches
from test_household import code, join
from test_household import make as household
from test_push import bare
from test_server_changes_phone import ROOT, App

SCRIPT = str(ROOT / "tests" / "js" / "server_kitchen.mjs")
IDS = [(re.compile(rf"^(/push/v1/api/{kind})/\d{{1,18}}(?=/|$)"), rf"\1/{{{one}_id}}") for kind, one in (("batches", "batch"), ("preps", "prep"), ("cooks", "cook"))]
IDS += [(re.compile(r"^(/push/v1/api/shopping-lists)/\d{1,18}(?=/|$)"), r"\1/{list_id}"), (re.compile(r"^(/push/v1/api/pantry)/\d{1,18}(?=/|$)"), r"\1/{item_id}")]
IDS += [(re.compile(r"/items/\d{1,18}$"), "/items/{item_id}"), (re.compile(r"^(/push/v1/api/household/plan)/\d{1,18}(?=/|$)"), r"\1/{row_id}")]


class PhoneApp(App):
    def bridge(self, req: dict[str, Any]) -> dict[str, Any]:
        plain = req.get("path", "").split("?", 1)[0]
        template = plain
        for pattern, repl in IDS:
            template = pattern.sub(repl, template)
        if req.get("kind") != "serverApi" or template == plain:
            return super().bridge(req)
        if (req["method"], template) not in self.allowed:
            return {"error": "refused"}
        self.carried.append(f"{req['method']} {template}")
        return self._answer(bare(self.admin.app).request(req["method"], req["path"], content=req.get("body"),
                                                         headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}))


def relay(script: str, app: App) -> str:
    """Run a page test against the real server; answers what it printed."""
    proc = subprocess.Popen(["node", script, "--relay"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    out: list[str] = []
    try:
        assert proc.stdout is not None and proc.stdin is not None
        for line in proc.stdout:
            if not line.startswith("@@ "):
                out.append(line)
                continue
            proc.stdin.write(json.dumps(app.handle(json.loads(line[3:]))) + "\n")
            proc.stdin.flush()
        proc.wait(timeout=300)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0, "".join(out) + (proc.stderr.read() if proc.stderr else "")
    return "".join(out)


def test_a_household_cooks_together_from_a_phone_and_the_web(https_client) -> None:
    admin = https_client
    switches(admin)
    sam = add_user(admin)
    household(admin)
    join(sam, code(admin))
    app = PhoneApp(admin, {"first": make_sync(sam)["token"]})
    out = relay(SCRIPT, app)
    assert "server kitchen (real server):" in out
    for route in ("POST /push/v1/api/preps/{prep_id}/eat", "POST /push/v1/api/batches/{batch_id}/serve", "PUT /push/v1/api/cooks/{cook_id}/items/{item_id}",
                  "POST /push/v1/api/cooks/{cook_id}/finish"):
        assert route in app.carried, route
    assert "POST /push/v1/api/household/plan/{row_id}/eat" in app.carried
    # Each person's log is their own: the owner ate nothing.
    assert sum(len(admin.get(f"/api/log?date={d}").json()["entries"]) for d in app_days()) == 0


def app_days() -> list[str]:
    from datetime import date, timedelta

    return [(date.today() + timedelta(days=n)).isoformat() for n in (0, 1)]


def test_without_a_server_the_phone_keeps_its_own() -> None:
    done = subprocess.run(["node", SCRIPT], capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "server kitchen:" in done.stdout and "checks passed" in done.stdout
