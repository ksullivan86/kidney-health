"""Every delete asks first (owner, 2026-12-19: "there needs to a user confirm when deleting anything").

A static check of the screens: each place that calls a DELETE route (directly, or through a file's own API wrapper such as
``A.remove`` or ``api.deleteMeal``) must sit inside a confirm question (``confirm.inline``, ``askAction`` or ``askFirst``)
opened a few lines above it. The few calls that are not a person deleting something are listed in ALLOWED, each with why."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIEWS = ROOT / "app" / "static" / "js" / "views"
LOOKBACK = 14  # lines between the question and the call it guards
ASKS = re.compile(r"confirm\.inline\(|askAction\(|askFirst\(")
WRAPPER = re.compile(r"^\s*(\w+): \([^)]*\) => request\('DELETE'")
DIRECT = re.compile(r"request\('DELETE'")

# (file, the wrapper or "request", why it needs no question)
ALLOWED = {
    ("ask.js", "deleteMeal"): "Undo of what Ask just saved: the person pressed Undo",
    ("ask.js", "deleteEntry"): "Undo of what Ask just saved: the person pressed Undo",
    ("guidance.js", "clearPreference"): "switching a Like or Less often mark off; it is a toggle, not a delete",
    ("two_step.js", "off"): "Cancel while setting two-step sign-in up: nothing is on yet",
    ("reminders.js", "removeDevice"): "turnOff(): the notifications switch, and Remove asks first",
    ("devices.js", "remove"): "its own question: Disconnect or Cancel, with a tick to delete the readings too",
    ("list_sync.js", "remove"): "its own question: Remove or Cancel (#set-lists-remove-yes)",
    ("make.js", "request"): "removeBatch(): called only from askFirst",
    ("settings.js", "deleteMe"): "the delete-account form: type your password and press Delete my account",
    ("settings.js", "deleteUser"): "the admin's delete form: type the username and press Delete account",
    ("settings.js", "deleteAdminKey"): "keyBox onRemove: keyBox asks first (Remove the stored key)",
    ("settings.js", "deleteMyKey"): "keyBox onRemove: keyBox asks first (Remove the stored key)",
    ("add.js", "deleteFood"): "saveFix(): the numbers were refused, so the copy it made a moment ago goes again",
    ("ask.js", "clearFoodPreference"): "Undo of a taste Ask just set: the person pressed Undo",
    ("peptides.js", "deletePeptide"): "Undo of what Log again just saved: the person pressed Undo; Delete asks first (test_peptides_ui.py)",
    ("left.js", "undoLeft"): "Undo of Left some: it puts the eaten amount back, nothing is deleted",
    ("recipe_edit.js", "dropPhoto"): "Save after Remove photo, which asked first; the photo goes only when the person saves",
    ("plan.js", "deleteMeal"): "deleteSavedMeal(): called only from confirmDeleteSavedMeal, which asks first",
}


CORE = ROOT / "app" / "static" / "js" / "core.js"
SHARED = {m.group(1) for line in CORE.read_text(encoding="utf-8").splitlines() if (m := WRAPPER.match(line))}  # KH.api


def calls(path: Path) -> list[tuple[int, str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    wrappers = SHARED | {m.group(1) for line in lines if (m := WRAPPER.match(line))}
    found = []
    for i, line in enumerate(lines):
        if WRAPPER.match(line):
            continue
        names = [w for w in wrappers if re.search(rf"\b(?:A|api|rt|KH\.api)\.{w}\(", line)]
        if DIRECT.search(line):
            names.append("request")
        for name in names:
            if not any(ASKS.search(x) for x in lines[max(0, i - LOOKBACK):i + 1]):
                found.append((i + 1, name))
    return found


def test_every_delete_on_the_screens_asks_first():
    missing = []
    for path in sorted(VIEWS.glob("*.js")):
        for line, name in calls(path):
            if (path.name, name) not in ALLOWED:
                missing.append(f"{path.name}:{line} {name}")
    assert not missing, "These delete without asking first: " + ", ".join(missing)


def test_the_allowed_list_has_no_stale_rows():
    seen = {(p.name, name) for p in VIEWS.glob("*.js") for _, name in calls(p)}
    assert set(ALLOWED) <= seen, set(ALLOWED) - seen
