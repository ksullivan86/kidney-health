"""Siri on the phone's own log (design note 67): the page's rules, and what the iPhone app may and may not do around them."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
IOS = ROOT / "ios" / "KidneyHealth" / "Phone"
SHORTCUTS = (IOS / "AppShortcuts.swift").read_text(encoding="utf-8")
INTENTS = (IOS / "VoiceIntents.swift").read_text(encoding="utf-8")
TALK = (IOS / "VoiceTalk.swift").read_text(encoding="utf-8")
PAGE = (ROOT / "app/static/js/mock/voice.js").read_text(encoding="utf-8")
CARD = (ROOT / "app/static/js/views/siri.js").read_text(encoding="utf-8")


def _code(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(^|\s)//[^\n]*", r"\1", text)


@pytest.mark.parametrize("edition", ["kidney", "general"])
def test_the_page_rules(edition):
    """In both editions: this code is the same in Kidney Health and Feed Me."""
    assert shutil.which("node"), "Node.js 22 is needed (CLAUDE.md, Parity)"
    done = subprocess.run(["node", "--test", str(ROOT / "tests" / "js" / "voice.test.mjs")], capture_output=True, text=True, timeout=300, check=False,
                          env={**os.environ, "KH_TEST_EDITION": edition})
    assert done.returncode == 0, done.stdout + done.stderr


def _phrases() -> list[str]:
    provider = SHORTCUTS[SHORTCUTS.index("struct FoodShortcuts"):]
    return [p for group in re.findall(r"phrases: \[(.*?)\],\s*shortTitle", provider, flags=re.S) for p in re.findall(r'"([^"]*)"', group)]


def test_apples_limits():
    """At most ten App Shortcuts, each phrase names the app and holds one value at most."""
    assert 1 <= SHORTCUTS.count("AppShortcut(intent:") <= 10
    for phrase in _phrases():
        assert "\\(.applicationName)" in phrase, phrase
        assert phrase.count("\\(\\.$") <= 1, phrase


def test_the_app_shows_only_phrases_siri_knows():
    """js/views/siri.js lists what to say. Each one is a phrase of the iPhone app with a real value in its place."""
    values = {"food": r"(?:coffee|my usual breakfast|my planned lunch)", "topic": r"(?:protein|carbs|sodium|potassium)", "size": r"(?:a glass|a bottle)",
              "kind": r"(?:weight|blood pressure)", "paper": r"(?:receipt|recipe)"}
    patterns = []
    for phrase in _phrases():
        text = re.escape(phrase.replace("\\(.applicationName)", "{app}"))
        for name, value in values.items():
            text = text.replace(re.escape(f"\\(\\.${name})"), value)
        patterns.append(re.compile(text, re.I))
    shown = re.findall(r"say: \"([^\"]+)\"", CARD)
    assert len(shown) >= 10
    for words in shown:
        assert any(p.fullmatch(words) for p in patterns), words


def test_reading_the_log_needs_the_phone_unlocked():
    for name, policy in (("LeftTodayIntent", "requiresAuthentication"), ("UndoVoiceIntent", "requiresAuthentication"), ("LogFoodIntent", "alwaysAllowed")):
        body = INTENTS[INTENTS.index(f"struct {name}"):]
        assert f"authenticationPolicy: IntentAuthenticationPolicy = .{policy}" in body[:700], name
    assert "AppLock.shared.enabled || !UIApplication.shared.isProtectedDataAvailable" in TALK
    assert PAGE.count("if (req.locked) needsUnlock();") == 3  # the usual or planned meal, what is left, undo


def test_the_app_holds_no_rules_and_logs_nothing():
    for text in (_code(INTENTS), _code(TALK)):
        for word in ("URLSession", "Keychain", "print(", "NSLog", "os_log", "Logger(", "FileManager"):
            assert word not in text, word
    assert "openAppWhenRun" not in _code(INTENTS)


def test_siri_uses_no_ai_and_speaks_of_no_dose():
    code = _code(PAGE)
    refusal = [ln for ln in code.splitlines() if "insulin" in ln]
    assert len(refusal) == 1 and "stop('I only log food and drink. Nothing was saved.')" in refusal[0]
    code = code.replace(refusal[0], "").lower()
    for word in ("/api/ai", "/api/vision", "kh.ai.", "insulin", "dose", "bolus", "/api/foods/barcode", "openfoodfacts"):
        assert word not in code, word


def test_siri_knows_the_app_by_the_name_people_see():
    """The build names the bundle after its target, KidneyHealth, in both apps. Siri and the Shortcuts app get the brand's name."""
    from app import brand

    names = (IOS.parent / "en.lproj" / "InfoPlist.strings").read_text(encoding="utf-8")
    assert dict(re.findall(r'^(\w+) = "(.*)";$', names, flags=re.M)) == {"CFBundleDisplayName": brand.NAME, "CFBundleName": brand.NAME}
