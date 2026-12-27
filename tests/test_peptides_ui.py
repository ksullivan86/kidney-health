"""Peptide screens (js/views/peptides.js, design note 65): out of the way for people who do not use them, the sheet's fields, no amount
put in for the person, and the files the page and the offline cache load."""
from __future__ import annotations

import re
import shutil
import subprocess

import pytest

from test_glucose_ui import INDEX, STATIC, SW, section

VIEW = (STATIC / "js" / "views" / "peptides.js").read_text(encoding="utf-8")


def test_the_card_and_the_add_button_start_hidden_and_follow_show():
    tag = INDEX[INDEX.index('id="peptides-today"'):][:120]
    assert " hidden>" in tag and '<section class="card add-card" id="add-peptides" aria-labelledby="add-peptides-h" hidden>' in INDEX
    assert "card.hidden = !res.show" in VIEW and "addCard.hidden = !mine.length" in VIEW
    assert 'id="pf-peptide-log"' in INDEX and "'#pf-peptide-log'" in VIEW


def test_every_field_of_the_sheet_has_a_label():
    sheet = section('<dialog id="sheet-peptide"', "</dialog>")
    for element in ("name", "amount", "unit", "site", "date", "time", "note"):
        assert f'id="peptide-{element}"' in sheet, element
    for label in re.findall(r'<label for="([^"]+)"', sheet):
        assert f'id="{label}"' in sheet, label
    assert 'id="peptide-error" role="alert"' in sheet and "The app never suggests an amount." in sheet


def test_an_amount_goes_in_only_when_the_person_taps_it():
    """The amount box is filled in two places: from a log or dose the person tapped to open the sheet, and from an earlier dose they tap in it."""
    fills = [line.strip() for line in VIEW.splitlines() if "amountInput.value =" in line]
    assert len(fills) == 2
    assert fills[0].startswith("function fill(entry)") and fills[1] == "amountInput.value = start ? String(start.amount) : '';"
    assert VIEW.count("fill(d)") == 1 and "onclick: () => { fill(d); saveBtn.focus(); }" in VIEW


def test_add_shows_the_cards_without_a_visit_to_today_first():
    """The app opens on Add. The buttons for peptides and blood sugar used to wait until Today had been opened."""
    add = (STATIC / "js" / "views" / "add.js").read_text(encoding="utf-8")
    start = add[add.index("async function initAdd()"):add.index("runSearch();")]
    assert "KH.peptides.add()" in start and "KH.glucose.add()" in start
    page = section('id="view-add"', 'id="view-plan"')
    assert page.index('id="food-search"') < page.index('id="btn-quick"') < page.index('id="add-peptides"')  # food stays first


def test_log_again_repeats_the_last_dose_and_never_a_place_on_the_body():
    row = VIEW[VIEW.index("const SAME_PLACE"):VIEW.index("function placePicker(")]
    assert "const SAME_PLACE = ['nose', 'mouth', 'skin'];" in row
    assert "amount: p.last_amount, unit: p.last_unit, site: SAME_PLACE.includes(p.last_site) ? p.last_site : ''" in row
    assert "client_id: id" in row  # a tap repeated after a lost answer makes one log


def test_the_earlier_doses():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    out = subprocess.run([node, "--test", "tests/js/peptide_doses.test.mjs"], cwd=STATIC.parents[1], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout[-3000:]


def test_deleting_a_log_is_confirmed():
    """Undo, for the one logged a moment ago with one tap, is the only other way out."""
    assert "fresh.id === done.id" in VIEW and VIEW.index("const undo = act(") < VIEW.index("api.deletePeptide(done.id)")
    assert VIEW.count("api.deletePeptide(") == 2 and "KH.confirm.inline(" in VIEW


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
