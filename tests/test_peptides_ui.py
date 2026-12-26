"""Peptide screens (js/views/peptides.js, design note 65): out of the way for people who do not use them, the sheet's fields, no amount
put in for the person, and the files the page and the offline cache load."""
from __future__ import annotations

import re

from test_glucose_ui import INDEX, STATIC, SW, section

VIEW = (STATIC / "js" / "views" / "peptides.js").read_text(encoding="utf-8")


def test_the_card_and_the_add_button_start_hidden_and_follow_show():
    tag = INDEX[INDEX.index('id="peptides-today"'):][:120]
    assert " hidden>" in tag and '<button class="btn secondary" type="button" id="btn-peptide" hidden>' in section('<div class="add-actions">', "</div>")
    assert "card.hidden = !res.show" in VIEW and "$('#btn-peptide').hidden = !res.show" in VIEW
    assert 'id="pf-peptide-log"' in INDEX and "'#pf-peptide-log'" in VIEW


def test_every_field_of_the_sheet_has_a_label():
    sheet = section('<dialog id="sheet-peptide"', "</dialog>")
    for element in ("name", "amount", "unit", "site", "date", "time", "note"):
        assert f'id="peptide-{element}"' in sheet, element
    for label in re.findall(r'<label for="([^"]+)"', sheet):
        assert f'id="{label}"' in sheet, label
    assert 'id="peptide-error" role="alert"' in sheet and "The app never suggests an amount." in sheet


def test_an_amount_goes_in_only_when_the_person_taps_it():
    """The amount box is filled in two places: when editing a log, and by the "Same as last time" button."""
    fills = [line.strip() for line in VIEW.splitlines() if "amountInput.value =" in line]
    assert len(fills) == 2
    assert fills[0].startswith("same.addEventListener('click'") and fills[1] == "amountInput.value = log ? String(log.amount) : '';"


def test_deleting_a_log_is_confirmed():
    assert VIEW.count("api.deletePeptide(") == 1 and "KH.confirm.inline(" in VIEW


def test_the_page_and_the_offline_cache_load_every_file():
    for part in ("engine", "mock", "views"):
        path = f"js/{part}/peptides.js"
        assert f'<script src="{path}"></script>' in INDEX and f"'/{path}'" in SW, path
    assert '<link rel="stylesheet" href="css/peptides.css">' in INDEX and "'/css/peptides.css'" in SW
    at = lambda path: INDEX.index(f'<script src="{path}"></script>')  # noqa: E731
    assert at("js/engine/peptides.js") < at("js/mock/peptides.js") < at("js/mock/import.js") < at("js/views/peptides.js")


def test_the_reminder_is_a_tick_on_the_peptides_own_card_and_never_states_an_amount():
    view = VIEW
    assert "' Remind me when it is due'" in view and "box.checked = !!p.remind_at;" in view  # off until asked for
    field = view[view.index("function reminderField("):view.index("function peptideCard(")]
    assert "last_amount" not in field and "amountText" not in field
