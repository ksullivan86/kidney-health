"""How to use this page (js/views/help.js): every page has help, and the help names only buttons and parts the app still has."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
HELP_FILE = STATIC / "js" / "views" / "help.js"
HELP = HELP_FILE.read_text(encoding="utf-8")
TOPICS = HELP[HELP.index("const TOPICS = {"):HELP.index("// The topic for where the person is.")]
OTHER_JS = "\n".join(p.read_text(encoding="utf-8") for p in sorted((STATIC / "js").rglob("*.js")) if p != HELP_FILE)
APP = INDEX + OTHER_JS


def test_every_page_has_help() -> None:
    views = re.findall(r'<section id="view-([a-z]+)" class="view', INDEX)
    assert len(views) >= 10
    for view in views:
        wanted = "'kitchen/recipes': {" if view == "kitchen" else f"\n    {view}: {{ title:"
        assert wanted in TOPICS, view


@pytest.mark.parametrize("name", sorted(set(re.findall(r"\[\[(.+?)\]\]", TOPICS))))
def test_the_help_names_a_button_or_card_the_app_has(name: str) -> None:
    # Whole text only: between tags in the page, or a whole quoted string in a script.
    escaped = re.escape(name.replace("&", "AND")).replace("AND", "(?:&|&amp;)")
    assert re.search(rf"(?:>|'|\"|`)\s*(?:[+▶] )?{escaped}\s*(?:<|'|\"|`)", APP), name


@pytest.mark.parametrize("part", sorted(set(re.findall(r"(?:at|needs): '([#.][\w-]+)'", TOPICS))))
def test_show_me_points_at_a_part_the_app_has(part: str) -> None:
    if part.startswith("."):
        assert re.search(rf'class="[^"]*\b{re.escape(part[1:])}\b', INDEX), part
    else:
        assert f'id="{part[1:]}"' in INDEX or f"id: '{part[1:]}'" in OTHER_JS, part


def test_the_help_opens_from_the_header_and_never_by_itself() -> None:
    header = INDEX[INDEX.index('<header class="topbar">'):INDEX.index("</header>")]
    assert re.search(r'<button id="help-open"[^>]*aria-label="How to use this page"[^>]*data-signed-in hidden>', header)
    assert '<dialog id="sheet-help"' in INDEX
    assert HELP.count("open(e.currentTarget)") == 1 and "localStorage" not in HELP
    assert "'/js/views/help.js'" in (STATIC / "sw.js").read_text(encoding="utf-8")


def test_the_help_never_talks_about_dosing_and_puts_a_low_first() -> None:
    assert "Treat the low first and log it later." in TOPICS
    assert "It never gives insulin or medicine doses." in TOPICS
    assert not re.search(r"\bunits?\b of insulin", TOPICS)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_help_parses() -> None:
    subprocess.run(["node", "--check", str(HELP_FILE)], check=True)
