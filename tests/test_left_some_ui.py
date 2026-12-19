"""The "Left some" screen (design note 52): the panel in the entry sheet, its wiring, and what Today shows."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
SW = (STATIC / "sw.js").read_text(encoding="utf-8")
LEFT = (STATIC / "js" / "views" / "left.js").read_text(encoding="utf-8")
CORE = (STATIC / "js" / "core.js").read_text(encoding="utf-8")


def test_the_panel_is_in_the_entry_sheet_for_saved_entries_only():
    sheet = INDEX[INDEX.index('<dialog id="sheet-entry"'):INDEX.index("</dialog>", INDEX.index('<dialog id="sheet-entry"'))]
    assert 'class="field span-2 edit-only left-some" id="entry-left-part" hidden' in sheet
    for id_ in ("entry-left-open", "entry-left-undo", "entry-left-g", "entry-left-same", "entry-left-other", "entry-left-q",
                "entry-left-save", "entry-left-cancel", "left-scale-open", "left-scale", "left-scale-status"):
        assert f'id="{id_}"' in sheet, id_
    assert 'id="entry-left-status" role="status" aria-live="polite"' in sheet
    assert "!entry.pending && typeof entry.version === 'string'" in LEFT, "an entry still waiting to sync has no leftover"


def test_the_script_is_loaded_after_the_scale_and_cached_for_offline():
    scripts = re.findall(r'<script[^>]*\ssrc="([^"]+)"', INDEX)
    assert scripts.index("js/views/add.js") < scripts.index("js/views/scale.js") < scripts.index("js/views/left.js")
    assert "'/js/views/left.js'," in SW


def test_it_sends_the_entry_version_and_is_never_queued_or_made_a_conflict_card():
    assert "leftSome: (id, b, base) => request('POST', `/api/log/${id}/left`, b, { ...conditionOn(base), base: undefined, noQueue: true })" in CORE
    assert "undoLeft: (id, base) => request('DELETE', `/api/log/${id}/left`, undefined, { ...conditionOn(base), base: undefined, noQueue: true })" in CORE
    assert "api.leftSome(e.id, body, e)" in LEFT and "api.undoLeft(e.id, e)" in LEFT


def test_enter_in_the_panel_never_saves_the_whole_entry():
    assert "if (ev.key !== 'Enter') return;\n      ev.preventDefault();" in LEFT


def test_nothing_here_treats_a_low_treatment_differently():
    assert "purpose" not in LEFT.split("*/", 1)[1]
    assert "hypo" not in LEFT


def test_today_shows_what_was_left():
    today = (STATIC / "js" / "views" / "today.js").read_text(encoding="utf-8")
    assert "h('span', { class: 'entry-servings' }, amount + leftText)" in today
