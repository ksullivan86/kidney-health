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
    # Add to pantry opens the scanner first (and photos when the AI can read them), like the icon's quick action.
    assert "if (P.canScan() || await P.photoOffered()) P.photo(trigger); else P.add(trigger);" in ADD_JS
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


PANTRY_JS = (STATIC / "js" / "views" / "pantry.js").read_text(encoding="utf-8")


def test_bulk_grocery_scan_reads_many_photos_one_at_a_time():
    # Owner, 2026-12-20: many photos of the shopping, sent as a batch that a small local AI can cope with, then one list with the
    # photo, colour for how sure the AI was, close matches, and try again or retake.
    assert "multiple: true" in PANTRY_JS and "capture: 'environment'" in PANTRY_JS
    assert "for (let k = 0; k < todo.length; k += 1)" in PANTRY_JS  # one photo at a time
    assert "btn('Try again', 'link-btn', () => readAll([ph]))" in PANTRY_JS
    assert "btn('Retake', 'link-btn'" in PANTRY_JS
    assert "sure-${it.confidence || 'none'}" in PANTRY_JS and "close matches:" in PANTRY_JS
    # Consent is asked like any photo before the first one is sent, and the pantry photo stays on the local AI.
    assert "KH.ai.withConsent('photos'" in PANTRY_JS and "uploadPhoto('pantry'" in PANTRY_JS


SWIFT_SCANNER = (STATIC.parents[1] / "ios" / "KidneyHealth" / "Phone" / "BarcodeScanner.swift").read_text(encoding="utf-8")


def test_add_many_keeps_the_camera_open_for_codes_and_photos():
    """Owner, 2026-12-21: "the camera shouldnt close and go back to the menu ... after use photo it should go back to take the next
    photo", and "we still need the code scanner for the pantry bulk add ... make sure this is easier to access". In the iPhone app
    Apple's camera stays open: each code is counted, Take photo adds a photo, Done answers with all of it. In a browser the Scan
    sheet opens again after each code until it is closed."""
    assert "func scan(photos: [String] = [], many: Bool = false)" in SWIFT_SCANNER
    assert 'let answer: [String: Any] = ["ok": true, "many": true, "codes": codes, "photos": shots]' in SWIFT_SCANNER
    assert "if self.many { for answer in answers { self.addCode(answer) } }" in SWIFT_SCANNER
    assert "if let last = lastRead, last.code == code, Date().timeIntervalSince(last.at) < 1.5 { return }" in SWIFT_SCANNER
    assert "self.many ? self.finishMany() : self.finish([\"error\": \"cancelled\"])" in SWIFT_SCANNER  # ✕ and swiping keep what was read
    assert "KH.mock.device.lookup({ kind: 'scanBarcode', many: true })" in SCAN_JS
    assert "if (pick && after) { pick = null; after(); }" in SCAN_JS  # the browser's loop ends when the scanner is closed
    assert "$('#sheet-scan').addEventListener('close', () => setTimeout(again, 0), { once: true });" in PANTRY_JS
    assert "const scanBtn = btn('Scan to add', 'primary', () => showPhoto(), { id: 'pantry-scan-add', hidden: !canScan() });" in PANTRY_JS
    # the same product scanned twice is two packs, and is looked up once
    assert "if (same) { same.count += 1; return null; }" in PANTRY_JS


def test_add_many_puts_ticked_things_in_one_place_and_adds_them_at_once():
    """Owner, 2026-12-21: "being able to group select some for the fridge and other for the cupboard"."""
    assert "'Put the ticked ones in:'" in PANTRY_JS
    assert "items.forEach((it, i) => { if (boxes[i][0].checked) { it.place = p; tags[i].textContent = PLACE_LABEL[p]; n += 1; } });" in PANTRY_JS
    assert "const addNow = btn('Add now', 'primary'" in PANTRY_JS and "btn('Check each one', 'secondary'" in PANTRY_JS
    # a product already in the pantry gets the packs added, not a second row
    assert "await request('PUT', `/api/pantry/${same.id}`, { ...pick(same), packs: Math.min(999, (same.packs || 0) + Math.max(1, d.packs)) });" in PANTRY_JS


def test_a_pantry_item_picks_its_food_from_the_name():
    """Owner, 2026-12-21: "why does it need to be linked? that seems like alot more work". The food is the scanned product's, the
    AI's sure match, or the top search result for the name as it is typed; it shows and can be changed."""
    assert "Link each one" not in PANTRY_JS and "Link it to a food" not in PANTRY_JS
    assert "try { found = (await KH.api.foods({ q, limit: 1 })).foods || []; } catch (e) { return; }" in PANTRY_JS
    assert "name.addEventListener('input', guess);" in PANTRY_JS
    assert "const foodOf = (it) => it.food_id || ((it.confidence === 'high' || it.confidence === 'medium')" in PANTRY_JS
    page = (STATIC / "js" / "views" / "pantry_page.js").read_text(encoding="utf-8")
    assert "Link each one" not in page
