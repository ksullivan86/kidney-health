"""Shopping lists in the iPhone app paired with a server (``js/mock/server_shopping.js``; design notes 53 and 58).

``tests/js/server_shopping.mjs`` checks the page with no server and with an older one. With ``--relay`` two devices of one person, which
shared their kitchen through iCloud, meet the real server: each request is carried to the real routes with a both-ways token, only
when it is on the app's allow-list. The phones are Sam's and the web app is the owner's, in one household.
"""
from __future__ import annotations

import subprocess

from conftest import add_user
from test_app_gateway import make_sync, switches
from test_household import code, join
from test_household import make as household
from test_server_changes_phone import ROOT
from test_server_kitchen_phone import PhoneApp, relay

SCRIPT = str(ROOT / "tests" / "js" / "server_shopping.mjs")


def test_two_devices_and_the_household_share_the_lists(https_client) -> None:
    admin = https_client
    switches(admin)
    sam = add_user(admin)
    household(admin)
    join(sam, code(admin))
    app = PhoneApp(admin, {"first": make_sync(sam)["token"]})
    assert "server shopping (real server):" in relay(SCRIPT, app)
    for route in ("PATCH /push/v1/api/shopping-lists/{list_id}/items/{item_id}", "POST /push/v1/api/shopping-lists/{list_id}/clear-ticked",
                  "POST /push/v1/api/pantry/use"):
        assert route in app.carried, route


def test_without_a_server_the_phone_keeps_its_own_lists() -> None:
    done = subprocess.run(["node", SCRIPT], capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "server shopping:" in done.stdout and "checks passed" in done.stdout
