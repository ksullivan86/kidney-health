"""The Add a receipt sheet (``app/static/js/views/receipt.js``, design note 53 step 4), checked from its source: it is offered
only when the server's own AI can read a receipt, a PDF is read on the device and only its text is sent, every line is checked
before it is saved, and the pantry walk carries the line's food. The price rules it uses are checked against the server by
``tests/data/prices_vectors.json``. No network."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
VIEW = (STATIC / "js" / "views" / "receipt.js").read_text(encoding="utf-8")
PANTRY = (STATIC / "js" / "views" / "pantry.js").read_text(encoding="utf-8")
PAGE = (STATIC / "js" / "views" / "pantry_page.js").read_text(encoding="utf-8")
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
SW = (STATIC / "sw.js").read_text(encoding="utf-8")
VISION = (ROOT / "app" / "vision.py").read_text(encoding="utf-8")


def test_the_sheet_exists_and_the_scripts_load_in_order_and_work_offline() -> None:
    assert 'id="sheet-receipt"' in INDEX and 'aria-labelledby="sheet-receipt-title"' in INDEX
    order = [INDEX.index(f'<script src="{p}"></script>') for p in
             ("js/engine/pdf_pages.js", "js/engine/pdf_text.js", "js/engine/prices.js", "js/views/pantry.js", "js/views/receipt.js",
              "js/views/pantry_page.js")]
    assert order == sorted(order)
    for path in ("/js/engine/prices.js", "/js/mock/prices.js", "/js/views/receipt.js"):
        assert f"'{path}'" in SW


def test_it_is_offered_only_when_the_servers_own_ai_can_read_one() -> None:
    assert "f.receipt_photo" in VIEW and "f.receipt_text" in VIEW
    assert "receipt.hidden = !(w.photo || w.text)" in PAGE
    assert "'Add a receipt'" in PAGE


def test_a_pdf_is_read_here_and_only_its_text_is_sent() -> None:
    pdf = VIEW[VIEW.index("async function pdfText"):VIEW.index("const textCall")]
    assert "KH.pdfPages.open(f)" in pdf and "KH.pdfText.pageText(await doc.text(n))" in pdf
    assert "doc.close()" in pdf  # let go of the file, read or not
    assert "MAX_TEXT = 20000" in VIEW and "MAX_RECEIPT_TEXT = 20_000" in VISION
    assert "`/api/ai/read-receipt-text" in VIEW


def test_reading_asks_for_consent_and_can_show_what_is_sent() -> None:
    assert VIEW.count("KH.ai.withConsent('photos'") == 2  # the photo and the text
    assert "KH.ai.uploadPhoto('receipt', blob, false)" in VIEW
    assert "'What will be sent?'" in VIEW and "KH.ai.showSent(" in VIEW


def test_every_line_is_checked_and_nothing_is_saved_without_a_tap() -> None:
    lines = VIEW[VIEW.index("function showLines"):VIEW.index("// Open the sheet")]
    for wanted in ("type: 'checkbox'", "'receipt-store'", "'receipt-day'", "'No food'", "Check at least one line."):
        assert wanted in lines, wanted
    save = lines[lines.index("const save = btn('Save prices'"):]
    assert "request('POST', '/api/prices', payload)" in save
    assert "source: 'receipt'" in save
    assert "R.toCents(" in save and "R.cleanText(" in save  # the same rules as the server, before it is sent
    assert lines.index("request('POST', '/api/prices'") > lines.index("const save = btn(")


def test_then_add_to_the_pantry_walks_each_line_with_its_food() -> None:
    assert "'Then add them to the pantry'" in VIEW
    assert "KH.views.pantry.receipt(st.trigger, st.home, st.items, drafts)" in VIEW
    assert "receipt: (trigger, home, items, drafts) => fromPage(" in PANTRY
    assert "from: 'receipt'" in PANTRY and "from your ${st.walk.from || 'photo'}" in PANTRY


def test_the_pantry_page_shows_the_last_price() -> None:
    assert "request('GET', '/api/prices/latest'" in PAGE
    assert "Last paid ${KH.priceRules.money(row.price_cents)}" in PAGE
    assert "$('#sheet-receipt')" in PAGE  # the page reloads when the sheet closes


def test_no_markup_from_strings() -> None:
    assert not re.search(r"innerHTML|insertAdjacentHTML|outerHTML", VIEW)
