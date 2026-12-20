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
