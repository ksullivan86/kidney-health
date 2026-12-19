"""Blood sugar screens (js/views/glucose.js, design note 54): out of the way for people who do not use it, the sheet's fields,
and the files the page and the offline cache load."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
VIEW = (STATIC / "js" / "views" / "glucose.js").read_text(encoding="utf-8")
SW = (STATIC / "sw.js").read_text(encoding="utf-8")


def section(start: str, end: str) -> str:
    i = INDEX.index(start)
    return INDEX[i:INDEX.index(end, i)]


def test_the_cards_start_hidden_and_follow_show():
    for card in ('id="glucose-today"', 'id="glucose-trends"'):
        tag = INDEX[INDEX.index(card) - 80:INDEX.index(card) + 120]
        assert " hidden>" in tag, card
    assert "card.hidden = !res.show" in VIEW and "trendsCard.hidden = !res.show" in VIEW


def test_add_offers_blood_sugar_only_to_someone_who_uses_it():
    """Owner, 2026-12-19: "i dont like blood sugar being front and center when not everyone will use it". Add → Blood sugar
    follows `show` like the Today card; anyone else starts from Settings → Profile."""
    actions = section('<div class="add-actions">', "</div>")
    assert '<button class="btn secondary" type="button" id="btn-glucose" hidden>' in actions and "Blood sugar" in actions
    assert "if (addTab) addTab.hidden = !res.show;" in VIEW
    assert 'id="pf-glucose-log"' in INDEX and "Log a blood sugar reading" in INDEX
    assert "$('#pf-glucose-log')" in VIEW


def test_the_sheet_has_the_reading_unit_when_date_time_and_note():
    sheet = section('<dialog id="sheet-glucose"', "</dialog>")
    for element in ('id="glucose-value"', 'id="glucose-unit-mg"', 'id="glucose-unit-mmol"', 'id="glucose-context"', 'id="glucose-date"',
                    'id="glucose-time"', 'id="glucose-note"', 'maxlength="200"', 'id="glucose-error" role="alert"', 'type="submit" id="glucose-save"'):
        assert element in sheet, element
    for label in re.findall(r'<label for="([^"]+)"', sheet):
        assert f'id="{label}"' in sheet, label


def test_a_low_links_to_treating_a_low_and_never_blocks_a_save():
    assert "/learn/t1d/treating-a-low/" in VIEW and "G.isLow(" in VIEW
    assert "confirm(" not in VIEW.replace("KH.confirm.inline(", "")


def test_the_page_and_the_offline_cache_load_every_file():
    for path in ("js/engine/glucose.js", "js/mock/glucose.js", "js/views/glucose.js"):
        assert f'<script src="{path}"></script>' in INDEX, path
        assert f"'/{path}'" in SW, path
    assert '<link rel="stylesheet" href="css/glucose.css">' in INDEX and "'/css/glucose.css'" in SW
    tag = lambda path: INDEX.index(f'<script src="{path}"></script>')  # noqa: E731
    assert tag("js/engine/glucose.js") < tag("js/mock/glucose.js") < tag("js/views/glucose.js")
