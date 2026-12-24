"""iCloud sync (design note 58): only food goes, never health information, and nothing is overwritten."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "app/static/js/mock/icloud_sync.js").read_text(encoding="utf-8")
RULES = (ROOT / "ios/KidneyHealthCore/Sources/KidneyHealthCore/CloudRules.swift").read_text(encoding="utf-8")
CARRIER = (ROOT / "ios/KidneyHealth/Services/CloudSync.swift").read_text(encoding="utf-8")


@pytest.mark.safety
def test_devices_stay_in_step_and_no_health_information_leaves():
    assert shutil.which("node"), "node is needed"
    done = subprocess.run(["node", str(ROOT / "tests/js/icloud_sync.mjs")], capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.safety
def test_the_page_and_the_app_hold_the_same_rule():
    assert re.search(r"const KINDS = \[([^\]]*)\]", PAGE).group(1) == "'food', 'meal', 'entry'"
    assert 'kinds: Set<String> = ["food", "meal", "entry"]' in RULES
    assert "!(kind === 'entry' && row.purpose)" in PAGE
    assert '"purpose"' not in RULES  # an entry's mark is not a field that may go
    assert "MAX_CHANGES = 100" in PAGE and "maxChanges = 100" in RULES
    assert "MAX_DATA = 200 * 1024" in PAGE and "maxData = 200 * 1024" in RULES


def test_the_app_uses_the_private_database_and_encrypted_fields_only():
    code = re.sub(r"//[^\n]*", "", CARRIER)
    assert "privateCloudDatabase" in code
    assert "publicCloudDatabase" not in code and "sharedCloudDatabase" not in code and "CKShare" not in code
    assert set(re.findall(r'(\w+)\["row\w+"\]', code)) == {"encryptedValues"}
    assert ".ifServerRecordUnchanged" in code and ".allKeys" not in code and ".changedKeys" not in code
    schema = (ROOT / "ios/cloudkit-schema.ckdb").read_text(encoding="utf-8")
    fields = set(re.findall(r"(\w+)\s+ENCRYPTED STRING", schema))
    assert fields == set(re.findall(r'encryptedValues\["(\w+)"\]', code)) and "_world" not in schema
