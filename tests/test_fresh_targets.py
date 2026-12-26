"""Targets saved on one device show on the other without a restart (owner, 2026-12-26). ``tools/e2e/sync_targets.py`` walks it in Chromium
with the real server, the web app and the iPhone app's page side by side."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"


def read(rel: str) -> str:
    return (STATIC / rel).read_text(encoding="utf-8")


def test_the_page_reads_the_profile_again():
    assert shutil.which("node"), "Node.js 22 is needed (CLAUDE.md, Parity)"
    done = subprocess.run(["node", "--test", str(ROOT / "tests" / "js" / "fresh.test.mjs")], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_files_are_in_the_shell_and_the_app():
    html, sw = read("index.html"), read("sw.js")
    assert html.index('src="js/views/profile.js"') < html.index('src="js/fresh.js"') < html.index('src="js/pull_sync.js"') < html.index('src="js/main.js"')
    assert "'/js/fresh.js'," in sw and "'/js/pull_sync.js'," in sw


def test_after_a_sync_the_app_takes_the_new_profile():
    assert "KH.fresh.here({ rows: true })" in read("js/main.js")


def test_saving_over_a_newer_target_asks_first():
    js = read("js/views/profile.js")
    save = js[js.index("sheets.onSubmit(profileForm"):]
    assert save.index("KH.fresh.read()") < save.index("showElsewhere(keys)") < save.index("api.saveProfile(body)")
    assert "Your profile was changed on another device" in js


def test_pull_to_sync_is_the_apps_and_says_what_did_not_sync():
    js = read("js/pull_sync.js")
    assert "KH.flags.DEVICE !== true" in js and "dialog[open]" in js
    assert "Your log synced, but your profile and targets did not." in js
    assert "Last synced, without the profile, targets or settings" in read("js/views/settings.js")
