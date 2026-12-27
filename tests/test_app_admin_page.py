"""Server administration from the iPhone app (owner, 2026-12-26: "i also dont see the admin settings in my app"), and the name the
setup fills in. ``tests/js/app_admin.mjs`` runs the page's side; ``tools/e2e/app_admin.py`` walks it in a browser."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"


def test_the_page_side() -> None:
    done = subprocess.run(["node", str(ROOT / "tests" / "js" / "app_admin.mjs")], capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]


def test_the_app_opens_the_servers_own_page_and_sends_no_token() -> None:
    app = (ROOT / "ios" / "KidneyHealth" / "Services" / "Devices.swift").read_text(encoding="utf-8")
    assert 'request["page"] as? String == "admin"' in app and "DeviceLinks.adminPage(SyncModel.shared.address)" in app
    page = app[app.index("private func openServerPage"):app.index("fileprivate func closed()")]
    assert "SFSafariViewController(url: url)" in page and 'url.scheme == "https"' in page
    assert "Authorization" not in page and "Bearer" not in page


def test_the_name_fields_ask_for_the_name_apple_offers() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    for field in ("setup-display", "reg-display", "pf-name"):
        tag = html[html.index(f'id="{field}"'):]
        assert 'autocomplete="name"' in tag[:tag.index(">")], field
    welcome = (STATIC / "js" / "views" / "welcome.js").read_text(encoding="utf-8")
    assert "autocomplete: 'name', value: p.name || accountName()" in welcome
