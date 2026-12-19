"""The Journal (owner, 2026-12-19): the symptoms log also keeps day notes, mood, energy and sleep.

A note is text only and keeps no level. Mood, energy and sleep have three levels with their own words, 3 the best. Journal
rows never carry a red flag and never reach the visit summary, which lists symptoms only (``KH.symptomRules.summarise``).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app import symptoms as symptoms_module
from test_symptoms import body, day, make

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"


def test_a_note_needs_text_and_keeps_no_level(client):
    r = client.post("/api/symptoms", json={"date": day(0), "symptom": "note", "severity": 3, "note": "   "})
    assert r.status_code == 400 and "a note needs some text" in r.text
    made = make(client, "note", 3, note="Felt fine after the walk")
    assert (made["severity"], made["severity_label"], made["name"], made["red_flag"]) == (1, "", "Note", None)


@pytest.mark.parametrize("key,words", [("mood", ["Low", "OK", "Good"]), ("energy", ["Low", "OK", "Good"]),
                                       ("sleep", ["Poor", "OK", "Good"])])
def test_mood_energy_and_sleep_use_their_own_words(client, key, words):
    got = [make(client, key, level, day(level))["severity_label"] for level in (1, 2, 3)]
    assert got == words


def test_a_symptom_still_uses_mild_moderate_and_severe(client):
    assert [make(client, "tiredness", s, day(s))["severity_label"] for s in (1, 2, 3)] == ["Mild", "Moderate", "Severe"]


def test_journal_kinds_never_flag_and_the_server_and_browser_agree_on_the_words():
    assert set(symptoms_module.JOURNAL_KINDS) <= set(symptoms_module.SYMPTOM_NAMES)
    assert not set(symptoms_module.JOURNAL_KINDS) & set(symptoms_module.RED_FLAGS)
    engine = (STATIC / "js" / "engine" / "symptoms.js").read_text(encoding="utf-8")
    for key, levels in symptoms_module.LEVEL_LABELS.items():
        for word in levels.values():
            if word:
                assert f"'{word}'" in engine or f'"{word}"' in engine, (key, word)


def test_the_visit_summary_leaves_the_journal_out():
    engine = (STATIC / "js" / "engine" / "symptoms.js").read_text(encoding="utf-8")
    assert "isJournal" in engine
    summarise = engine[engine.index("function summarise"):]
    assert "isJournal(" in summarise[:summarise.index("\n  }\n")]


def test_the_card_and_sheet_say_journal():
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'id="symptoms-today-h" class="card-title">Journal</h2>' in index
    assert "Add to the journal" in index
    view = (STATIC / "js" / "views" / "symptoms.js").read_text(encoding="utf-8")
    assert "optgroup" in view and "'Journal'" in view and "'Symptom'" in view


def test_body_helper_accepts_a_note(client):
    assert body("note", 1, note="x")["note"] == "x"
