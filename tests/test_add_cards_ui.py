"""Add: a Plan a meal card and a Pantry card (owner, 2026-12-20).

Deciding what to eat lives in one card and the pantry in the other, so adding to the pantry is never mixed up with logging a
meal. The AI meal ideas and Describe a meal buttons sit in the Plan a meal card.
"""
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
ADD_JS = (STATIC / "js" / "views" / "add.js").read_text(encoding="utf-8")


def _section(card_id: str) -> str:
    start = HTML.index(f'id="{card_id}"')
    return HTML[start:HTML.index("</section>", start)]


def test_plan_card_holds_make_it_plan_and_the_ai_buttons():
    card = _section("add-plan-card")
    assert "Plan a meal" in card
    assert 'id="btn-make"' in card and 'id="add-plan-open"' in card
    assert 'id="ai-add-slot"' in card  # AI meal ideas and Describe a meal (js/views/ai.js renderAddSlot)


def test_pantry_card_adds_opens_and_searches():
    card = _section("add-pantry-card")
    assert 'id="add-pantry-add"' in card and "Add to pantry" in card
    assert 'id="btn-pantry"' in card and "Open pantry" in card
    assert 'id="add-pantry-q"' in card and 'role="search"' in card
    assert 'id="btn-make"' not in card and 'id="ai-add-slot"' not in card


def test_pantry_card_wiring():
    assert "$('#add-plan-open').addEventListener('click', () => router.show('plan'))" in ADD_JS
    # Add to pantry opens the camera first when the AI can read the photo, like the icon's quick action.
    assert "if (await P.photoOffered()) P.photo(trigger); else P.add(trigger);" in ADD_JS
    # Search goes to the Kitchen's pantry page with the words already in its search box.
    assert "KH.views.kitchen.go('pantry')" in ADD_JS and "$('#kp-q')" in ADD_JS


SCAN_JS = (STATIC / "js" / "scan.js").read_text(encoding="utf-8")


def test_new_food_is_a_guided_walk_that_starts_with_the_barcode():
    # Owner, 2026-12-20: "scan barcode, photos of label, ingredients, nutrition facts, one step at a time, review at end".
    assert "openQuick({ trigger: e.currentTarget, guide: true })" in ADD_JS
    assert "const barcode = guide && !gtin && !onSaved;" in ADD_JS  # a scanned code or the pantry skips step 0
    assert 'id="q-guide-bar-step"' in HTML and 'id="q-guide-scan"' in HTML and 'id="q-guide-type"' in HTML
    assert "guide.first = guided && barcode ? 0 : 1;" in SCAN_JS
    assert "labelPart.hidden = n < 2;" in SCAN_JS
    # The scanner takes over from step 0; an unknown code comes back to New food with the barcode filled in.
    assert "$('#q-guide-scan').addEventListener('click', () => { quickDlg.close(); open({ trigger: $('#btn-quick') }); });" in SCAN_JS
