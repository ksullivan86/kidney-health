"""iCloud sync (design note 58): only food goes, never health information, and nothing is overwritten."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "app/static/js/mock/icloud_sync.js").read_text(encoding="utf-8")
KITCHEN = (ROOT / "app/static/js/mock/icloud_kitchen.js").read_text(encoding="utf-8")
RULES = (ROOT / "ios/KidneyHealthCore/Sources/KidneyHealthCore/CloudRules.swift").read_text(encoding="utf-8")
CARRIER = (ROOT / "ios/KidneyHealth/Services/CloudSync.swift").read_text(encoding="utf-8")


@pytest.mark.safety
def test_devices_stay_in_step_and_no_health_information_leaves():
    assert shutil.which("node"), "node is needed"
    done = subprocess.run(["node", str(ROOT / "tests/js/icloud_sync.mjs")], capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.safety
def test_the_pantry_the_lists_and_the_prep_stay_in_step():
    done = subprocess.run(["node", str(ROOT / "tests/js/icloud_kitchen.mjs")], capture_output=True, text=True, timeout=600, check=False)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.safety
def test_the_page_and_the_app_hold_the_same_rule():
    assert re.search(r"const KINDS = \[([^\]]*)\]", PAGE).group(1) == "'food', 'meal', 'entry', 'symptom'"
    assert "NAMED = { food: 'food', meal: 'meal', entry: 'entry', symptom: 'note' }" in PAGE
    assert 'kinds: Set<String> = kitchen.union(["food", "meal", "entry", "note"])' in RULES
    kitchen = re.search(r"const KINDS = \[([^\]]*)\]", KITCHEN).group(1).replace("'", '"')
    assert f"kitchen: Set<String> = [{kitchen}]" in RULES
    assert "!(kind === 'activity' && row.entry && ctx.low.has(row.entry))" in KITCHEN  # what treated a low stays
    assert "!(kind === 'symptom' && row.symptom !== 'note')" in PAGE  # symptoms, mood, energy and sleep stay
    assert "!(kind === 'entry' && row.purpose)" in PAGE
    assert '"purpose"' not in RULES  # an entry's mark is not a field that may go
    assert "MAX_CHANGES = 100" in PAGE and "maxChanges = 100" in RULES
    assert "MAX_DATA = 200 * 1024" in PAGE and "maxData = 200 * 1024" in RULES


@pytest.mark.safety
def test_the_settings_that_may_go_are_the_same_list_and_hold_no_health_setting():
    page = (ROOT / "app/static/js/mock/icloud_settings.js").read_text(encoding="utf-8")
    keys = set(re.findall(r"^    '([a-z_.]+)': ", page[page.index("const KEYS = {"):], re.M))
    allowed = set(re.findall(r'"([a-z_.]+)"', re.search(r"static let settings: Set<String> = \[(.*?)\n    \]", RULES, re.S).group(1)))
    assert keys == allowed and len(keys) > 20
    prefixes = re.search(r"const PREFIXES = \[([^\]]*)\]", page).group(1).replace("'", '"')
    assert f"settingPrefixes = [{prefixes}]" in RULES
    for name in ("hypo", "grapefruit", "bp_goal", "weight_alarm", "target", "ckd", "dialysis", "diabetes", "key", "token", "url"):
        assert not [k for k in keys if name in k], name


def test_every_personal_setting_was_decided():
    """A new setting must be added to the list that syncs, or to the ones that stay on each device."""
    from app.settings_registry import REGISTRY

    page = (ROOT / "app/static/js/mock/icloud_settings.js").read_text(encoding="utf-8")
    stay = {"body.weight_alarm", "body.bp_goal"}  # health information
    server = {"ai.route_choice"}  # which of a server's AIs: only a paired server has them
    kept_by_the_page = {"ui.theme"}
    personal = {k for k, d in REGISTRY.items() if d.scope in ("user", "user_default")} - stay - server - kept_by_the_page
    for key in personal:
        if key == "guidance":
            fields = set(REGISTRY[key].model.model_fields) - {"hypo_dose_g", "no_grapefruit"}  # health: a low, a medicine
        elif key == "ai":
            fields = set(REGISTRY[key].model.model_fields)
        else:
            assert f"whole('{key}')" in page, key
            continue
        for field in fields:
            assert f"'{field}'" in page, f"{key}.{field}"


def test_the_app_uses_the_private_database_and_encrypted_fields_only():
    code = re.sub(r"//[^\n]*", "", CARRIER)
    assert "privateCloudDatabase" in code
    assert "publicCloudDatabase" not in code and "sharedCloudDatabase" not in code and "CKShare" not in code
    assert set(re.findall(r'(\w+)\["row\w+"\]', code)) == {"encryptedValues"}
    assert ".ifServerRecordUnchanged" in code and ".allKeys" not in code and ".changedKeys" not in code
    schema = (ROOT / "ios/cloudkit-schema.ckdb").read_text(encoding="utf-8")
    fields = set(re.findall(r"(\w+)\s+ENCRYPTED STRING", schema))
    assert fields == set(re.findall(r'encryptedValues\["(\w+)"\]', code)) and "_world" not in schema
