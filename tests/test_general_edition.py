"""The general edition (Feed Me, design note 46): every profile reads as "No kidney disease", and kidney fields are not saved.

Kidney Health runs with ``brand.EDITION = "kidney"``; these tests switch it to ``"general"`` to check Feed Me's behaviour in the
shared code, on the server and in the demo's twin (js/mock/profile.js)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app import brand, profile

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def general(monkeypatch):
    monkeypatch.setattr(brand, "EDITION", "general")


def test_a_general_profile_has_no_kidney_disease(client, general):
    p = client.get("/api/profile").json()
    assert p["ckd_stage"] == "none" and p["ckd_stage_chosen"] is True and p["dialysis"] == "none"
    r = client.put("/api/profile", json={"ckd_stage": "4", "dialysis": "hemodialysis", "dialysis_days": [1, 3, 5],
                                         "transplant_date": "2025-01-01", "urine_output_ml": 500, "weight_kg": 70})
    assert r.status_code == 200, r.text
    p = client.get("/api/profile").json()
    assert p["weight_kg"] == 70
    assert {k: p[k] for k in profile.GENERAL_EDITION_PROFILE} == profile.GENERAL_EDITION_PROFILE
    s = client.get("/api/profile/suggested-targets").json()
    assert s["derived"]["mode"] == "general"


def test_the_kidney_edition_is_unchanged(client, monkeypatch):
    monkeypatch.setattr(brand, "EDITION", "kidney")  # Feed Me runs this test too
    client.put("/api/profile", json={"ckd_stage": "4"})
    assert client.get("/api/profile").json()["ckd_stage"] == "4"


def test_the_demo_twin_matches_the_server():
    assert shutil.which("node"), "Node.js is needed to run the demo's profile (CLAUDE.md, Parity)"
    script = r"""
const fs = require('fs'); const vm = require('vm'); const path = require('path');
const root = process.argv[1];
const ctx = vm.createContext({ console });
vm.runInContext('globalThis.window = globalThis;', ctx);
const load = (rel) => vm.runInContext(fs.readFileSync(path.join(root, rel), 'utf8'), ctx, { filename: rel });
for (const rel of ['app/static/js/engine/rules.js', 'app/static/js/engine/settings.js', 'app/static/js/mock/core.js']) load(rel);
vm.runInContext('KH.util = KH.util || { todayStr() {}, addDays() {} };', ctx); // js/core.js, not needed here
load('app/static/js/mock/profile.js');
const KH = vm.runInContext('globalThis.KH', ctx);
console.log(JSON.stringify({ profile: KH.mock.GENERAL_EDITION_PROFILE, fields: KH.mock.KIDNEY_PROFILE_FIELDS }));
"""
    out = subprocess.run(["node", "-e", script, str(ROOT)], capture_output=True, text=True, timeout=60, check=True).stdout
    got = json.loads(out)
    assert got["profile"] == profile.GENERAL_EDITION_PROFILE
    assert got["fields"] == list(profile.KIDNEY_PROFILE_FIELDS)
    js = (ROOT / "app" / "static" / "js" / "mock" / "profile.js").read_text(encoding="utf-8")
    assert "KH.brand.edition === 'general' ? { ...generalEdition()," in js
    assert "p.diabetes_chosen === false ? { diabetes: 'none' } : {}" in js  # not chosen reads as no diabetes, as on the server
    assert "KH.brand.edition === 'general') for (const k of KIDNEY_PROFILE_FIELDS) delete data[k];" in js


def test_the_profile_screen_hides_the_kidney_choices_in_the_general_edition():
    js = (ROOT / "app" / "static" / "js" / "views" / "profile.js").read_text(encoding="utf-8")
    block = js[js.index("if (KH.brand && KH.brand.edition === 'general') {"):]
    block = block[:block.index("}\n")]
    for needle in ("'#pf-stage', '#pf-dialysis'", "#pf-transplant-field", "'Diabetes and gout'"):
        assert needle in block


def test_the_labs_screen_offers_only_hba1c_in_the_general_edition():
    js = (ROOT / "app" / "static" / "js" / "views" / "labs.js").read_text(encoding="utf-8")
    assert "const GENERAL = !!(KH.brand && KH.brand.edition === 'general');" in js
    assert "const ANALYTE_ORDER = GENERAL ? ['a1c']" in js
    assert "$('#kf-h').closest('section').hidden = true;" in js
    assert "if (!kf || GENERAL) return;" in js
    html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    for element_id in ("labs-intro", "pf-labs-intro", "pf-labs-h", "kf-h"):
        assert f'id="{element_id}"' in html


def test_a_general_profile_with_no_diabetes_choice_reads_as_no_diabetes(client, general):
    """Owner, 2026-12-19: Feed Me said "type 1 diabetes for now" and offered "Treating a low" to everyone."""
    p = client.get("/api/profile").json()
    if p["diabetes_chosen"] is False:
        assert p["diabetes"] == "none"
    assert client.put("/api/profile", json={"diabetes": "type2"}).status_code == 200
    p = client.get("/api/profile").json()
    assert p["diabetes"] == "type2" and p["diabetes_chosen"] is True
    today = (ROOT / "app" / "static" / "js" / "views" / "today.js").read_text(encoding="utf-8")
    assert "!(KH.brand && KH.brand.edition === 'general') && (p.ckd_stage_chosen === false" in today
    ai = (ROOT / "app" / "static" / "js" / "views" / "ai.js").read_text(encoding="utf-8")
    assert "id: 'ai-turn-on', onclick: turnOn }, 'Turn on AI')" in ai and "await api.updateMe({ opt_in: true })" in ai


def _carb_marks(client) -> set[str]:
    foods = client.get("/api/foods", params={"q": "banana"}).json()["foods"]
    assert foods
    return {w["nutrient"] for f in foods for w in f["warnings"]}


def test_carb_marks_are_only_for_people_with_diabetes(client, general):
    """Owner, 2026-12-24: without diabetes, carbs stay a number and an optional goal, with no red or yellow mark."""
    assert "carbs_g" not in _carb_marks(client)  # not said yet reads as no diabetes
    client.put("/api/profile", json={"diabetes": "type1"})
    assert "carbs_g" in _carb_marks(client)
    client.put("/api/profile", json={"diabetes": "none"})
    assert "carbs_g" not in _carb_marks(client)


def test_kidney_health_keeps_its_carb_marks(client, monkeypatch):
    monkeypatch.setattr(brand, "EDITION", "kidney")
    client.put("/api/profile", json={"diabetes": "none"})
    assert "carbs_g" in _carb_marks(client)


def test_a_care_team_page_uses_its_owners_diabetes(client, general):
    """The marks follow the person the page is about: ``_check_share`` fills the holder in again with the owner."""
    from app import carb_marks, sharing
    import inspect

    assert "carb_marks.use_person(conn, owner.id)" in inspect.getsource(sharing._check_share)
    assert carb_marks.shown() is True  # outside a request


def test_the_browser_twin_hides_carb_marks():
    script = r"""
const fs = require('fs'); const vm = require('vm');
const ctx = vm.createContext({ console }); vm.runInContext('globalThis.window = globalThis;', ctx);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
const R = ctx.KH.rules; const n = { carbs_g: 45, sodium_mg: 900 };
const keys = (kidney) => R.evaluateWarnings(n, [], '', true, kidney).map((w) => w.nutrient);
const out = { on: keys(false) }; out.changed = R.setCarbMarks(false); out.off = keys(false); out.kidney = keys(true);
process.stdout.write(JSON.stringify(out));
"""
    r = subprocess.run(["node", "-e", script, str(ROOT / "app/static/js/engine/rules.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert "carbs_g" in out["on"] and out["changed"] is True
    assert out["off"] == ["sodium_mg"] and "carbs_g" in out["kidney"]
