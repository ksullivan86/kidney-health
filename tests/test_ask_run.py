"""Ask with no server, end to end in the page (design note 58): ``tests/js/ask_run.mjs`` with stand-ins for the app and its AIs."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.ai import chat, prompts

ROOT = Path(__file__).resolve().parents[1]
ASK_RUN = (ROOT / "app" / "static" / "js" / "mock" / "ask_run.js").read_text(encoding="utf-8")
OWN = json.loads((ROOT / "app" / "ai" / "own_key_prompts.json").read_text(encoding="utf-8"))["chat"]["system"]


@pytest.mark.safety
def test_ask_with_no_server():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    run = subprocess.run([node, str(ROOT / "tests" / "js" / "ask_run.mjs")], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr


def test_the_vectors_are_current():
    """tests/data/ask_vectors.json is what the server's own code answers now."""
    run = subprocess.run([sys.executable, str(ROOT / "tests" / "data" / "gen_ask_vectors.py"), "--check"], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


@pytest.mark.safety
def test_the_rules_sent_to_the_persons_own_ai_are_the_servers():
    """Word for word, except rule 14 and the end of rule 13, which name tools only a server has."""
    server = prompts.CHAT_SYSTEM_PROMPT
    assert OWN.startswith(server[:server.index("\n13. ")])
    assert server[server.index("\n15. "):] in OWN
    for tool in chat.OFFERED_TOOLS:
        assert (tool in OWN) == (tool not in chat.SERVER_TOOLS), tool
    assert "server" not in OWN[OWN.index("\n13. "):OWN.index("\n15. ")]


@pytest.mark.safety
def test_the_short_rules_keep_what_keeps_people_safe():
    text = " ".join(prompts.CHAT_SHORT_PROMPT.split())
    assert "Never give or suggest an insulin dose, a carbohydrate ratio or the dose of any medicine." in text
    assert "Never tell anyone to wait, skip or delay treating a low." in text
    assert "Never calculate, round or guess one." in text and "null means not known." in text
    # each step fromShort knows is a tool the prompt names, and the other way round
    steps = set(re.findall(r"^      ([a-z_]+): \(\) => ", ASK_RUN, re.M))
    assert steps == set(re.findall(r"^([a-z_]+): ", prompts.CHAT_SHORT_PROMPT, re.M))
    assert steps == set(chat.OFFERED_TOOLS) - chat.SERVER_TOOLS - {chat.PREFERENCE_TOOL}
    swift = (ROOT / "ios" / "KidneyHealth" / "Services" / "OnDeviceAI.swift").read_text(encoding="utf-8")
    cases = re.search(r"enum AskStep: String \{\s*case ([^}]+)\}", swift)
    assert cases and {c.strip() for c in cases[1].split(",")} == steps | {"answer"}
