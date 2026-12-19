"""Fill in from Apple Health (owner, 2026-12-19): Profile and the iPhone setup read the birth month, sex, height and weight once,
show them, and fill or save them only when the person says so. The app keeps nothing and writes nothing to Health."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
HELPER = STATIC / "js" / "views" / "health_profile.js"
SWIFT = (ROOT / "ios" / "KidneyHealth" / "HealthSource.swift").read_text(encoding="utf-8")
SERVICES = (ROOT / "ios" / "KidneyHealth" / "Services" / "FoodServices.swift").read_text(encoding="utf-8")
PROJECT = (ROOT / "ios" / "KidneyHealth.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")


def test_the_iphone_reads_four_things_once_and_keeps_nothing():
    reader = SWIFT[SWIFT.index("enum HealthProfile"):]
    assert "[HKCharacteristicType(.dateOfBirth), HKCharacteristicType(.biologicalSex), HKQuantityType(.height), HKQuantityType(.bodyMass)]" in reader
    assert "requestAuthorization(toShare: [], read: Self.readTypes)" in reader
    for word in ("UserDefaults", "Keychain", ".save(", "URLSession", "FileManager"):
        assert word not in reader, word
    assert '"%04d-%02d", year, month' in reader, "the birth month only, never the day"
    assert 'case "healthProfile":' in SERVICES and '"healthProfile": HealthProfile.available' in SERVICES
    asks = re.findall(r'INFOPLIST_KEY_NSHealthShareUsageDescription = "([^"]*)";', PROJECT)
    assert len(asks) == 2 and all("Fill in from Apple Health" in a and "birth month, sex and height" in a for a in asks)


CASES = [
    ({"ok": True, "birth_month": "1971-03", "sex": "female", "height_cm": 172.36, "weight_kg": 70.456, "weight_date": "2026-12-18"},
     {"birth_month": "1971-03", "sex": "female", "height_cm": 172.4, "weight_kg": 70.46, "weight_date": "2026-12-18"}),
    ({"ok": True}, {}),
    ({"ok": True, "birth_month": "1971-13", "sex": "other", "height_cm": 20, "weight_kg": 900}, {}),
    ({"ok": True, "birth_month": "1971-03-04", "sex": "male", "weight_kg": 80, "weight_date": "yesterday"}, {"sex": "male", "weight_kg": 80}),
    ({"error": "unavailable"}, None),
    (None, None),
]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_only_values_the_profile_can_take_are_kept():
    script = (
        "globalThis.window = globalThis; globalThis.KH = {}; require(process.argv[1]);"
        "console.log(JSON.stringify(JSON.parse(process.argv[2]).map((c) => KH.healthProfile.clean(c))));"
    )
    out = subprocess.run(["node", "-e", script, str(HELPER), json.dumps([c for c, _ in CASES])],
                         capture_output=True, text=True, check=True, timeout=60)
    assert json.loads(out.stdout) == [want for _, want in CASES]


def test_profile_shows_then_fills_and_never_saves_by_itself():
    assert 'id="pf-health-fill" hidden' in INDEX and 'id="pf-health-read">Fill in from Apple Health<' in INDEX
    assert 'id="pf-health-status" role="status" aria-live="polite"' in INDEX
    profile = (STATIC / "js" / "views" / "profile.js").read_text(encoding="utf-8")
    part = profile[profile.index("async function readHealth()"):profile.index("const healthBtn")]
    assert "Fill these in" in part and "setUnsaved(true)" in part and "saveProfile" not in part
    assert "const withWeight = $('#pf-dialysis').value === 'none';" in part, "on dialysis the box is the dry weight"


def test_the_setup_saves_them_only_while_ticked():
    welcome = (STATIC / "js" / "views" / "welcome.js").read_text(encoding="utf-8")
    assert "'Save these to my profile'" in welcome
    assert "if (fromHealth && healthFound.dataset.keep === '1') {" in welcome
    assert "delete fromHealth.weight_date;" in welcome


def test_the_script_is_loaded_before_profile_and_cached():
    scripts = re.findall(r'<script[^>]*\ssrc="([^"]+)"', INDEX)
    assert scripts.index("js/views/health_profile.js") < scripts.index("js/views/profile.js") < scripts.index("js/views/welcome.js")
    assert "'/js/views/health_profile.js'," in (STATIC / "sw.js").read_text(encoding="utf-8")
