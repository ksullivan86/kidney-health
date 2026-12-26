"""The personalised-targets and lab-results UI (note 05 §4.8) stays wired to the server it fronts.

Static checks of ``app/static`` (no browser): every v0.3 profile field has a labelled control in the
Profile form, the choices offered match the server's enums, the Labs view offers every analyte, the
demo API (``js/mock/*``) answers every targets/labs route the server has, its field list matches the
model, and the admin settings list every ``targets.*`` key. The numbers themselves are checked by the
parity vectors (``tests/test_targets_vectors.py`` + ``node tests/js/run_vectors.mjs``); the flows by
``tools/e2e/parity.py`` (section 11), ``regress.py`` and ``sandbox.py``.
"""
from __future__ import annotations

import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

from app import labs, models, settings_registry, units
from app import profile as profile_module
from app import target_rules as R

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
JS = {p.relative_to(STATIC).as_posix(): p.read_text(encoding="utf-8") for p in (STATIC / "js").rglob("*.js")}


class _Form(HTMLParser):
    """Collects controls (tag, attrs) and label targets inside one element subtree."""

    def __init__(self) -> None:
        super().__init__()
        self.controls: list[dict[str, str]] = []
        self.label_for: set[str] = set()
        self.options: dict[str, list[str]] = {}
        self._select: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag in ("input", "select", "textarea"):
            self.controls.append({"tag": tag, **a})
        if tag == "label" and a.get("for"):
            self.label_for.add(a["for"])
        if tag == "select":
            self._select = a.get("id")
            self.options[self._select or ""] = []
        if tag == "option" and self._select is not None:
            self.options[self._select].append(a.get("value", ""))

    def handle_endtag(self, tag: str) -> None:
        if tag == "select":
            self._select = None


def _section(start: str, end: str) -> str:
    i = INDEX.index(start)
    return INDEX[i:INDEX.index(end, i)]


def _parse(html: str) -> _Form:
    form = _Form()
    form.feed(html)
    return form


PROFILE = _parse(_section('<section id="view-profile"', '<section class="card profile-settings"'))
LABS_HTML = _section('<section id="view-labs"', "</section>\n\n  <!-- =====")
LABS = _parse(LABS_HTML)


def test_every_v03_profile_field_has_a_labelled_control() -> None:
    names = {c.get("name") for c in PROFILE.controls}
    for field in models.PROFILE_V03_FIELDS:
        assert field in names, f"no control named {field!r} in the Profile form"
    for c in PROFILE.controls:
        if c.get("type") in ("radio",) or not c.get("id"):
            continue
        assert c["id"] in PROFILE.label_for, f"control #{c['id']} has no <label for>"


def test_profile_choices_match_the_server() -> None:
    assert PROFILE.options["pf-sex"] == list(R.SEXES[::-1][:1]) + ["female", "male"]  # "unspecified" first, then the two formulas
    assert sorted(PROFILE.options["pf-sex"]) == sorted(R.SEXES)
    radios = [c["value"] for c in PROFILE.controls if c.get("name") == "activity"]
    assert radios == ["", *R.ACTIVITIES]  # "" = not chosen (null): the server's default applies
    # each activity radio has a visible description (NASEM 2023 Table 7-1 in plain words)
    for value in R.ACTIVITIES:
        assert re.search(rf'<label class="choice" for="pf-act-{value}">.*?<span class="hint">[^<]+</span>', INDEX), value
    # the sex help text of note 05 §4.2, linked to the select
    assert 'aria-describedby="pf-sex-help"' in INDEX and "ask your clinician which to use" in INDEX


def test_conditional_treatment_fields_start_hidden_and_are_driven_by_dialysis() -> None:
    for field_id in ("pf-urine-field", "pf-uf-field", "pf-pdkcal-field", "pf-dialysis-days-field"):
        assert re.search(rf'id="{field_id}"[^>]*\bhidden\b', INDEX), field_id
    view = JS["js/views/profile.js"]
    for rule in ("$('#pf-dialysis-days-field').hidden = dialysis !== 'hemodialysis';", "$('#pf-urine-field').hidden = dialysis === 'none';",
                 "$('#pf-uf-field').hidden = dialysis !== 'peritoneal';", "$('#pf-pdkcal-field').hidden = dialysis !== 'peritoneal';",
                 "$('#pf-transplant-field').hidden = dialysis !== 'none';"):
        assert rule in view, rule
    assert "`Dry weight (${weightUnit}, after dialysis)`" in view  # note 05 §4.2: weight relabelled on dialysis, in the person's unit


def test_targets_editor_has_one_box_for_each_nutrient() -> None:
    assert "data-range-" not in INDEX
    for key in ("potassium_mg", "phosphorus_mg", "sodium_mg", "fluid_ml", "protein_g", "carbs_g", "calories_kcal", "fat_g", "sat_fat_g", "sugar_g",
                "fiber_g", "calcium_mg"):
        assert INDEX.count(f'data-target="{key}"') == 1
    assert "targets-both" not in INDEX  # one switch for all nutrients until 0.49.0; now each has its own
    view = JS["js/views/profile.js"]
    assert "if (key === 'fiber_g') return 'min';" in view  # FB-1: a goal to reach
    assert "onclick: () => switchBoth(key) }, 'Min/max')" in view
    today = JS["js/views/today.js"]
    assert "if (st.target == null && st.min != null) return goalBar(key, st);" in today
    assert "about ${fmtNum(st.target, key)}" in today  # protein min = max reads "about X"


def test_labs_view_offers_every_analyte_and_unit() -> None:
    view = JS["js/views/labs.js"]
    order = re.search(r"const ANALYTE_ORDER = GENERAL \? \['a1c'\]\s*: \[([^\]]+)\]", view).group(1)  # the kidney edition's list
    assert sorted(re.findall(r"'([a-z0-9_]+)'", order)) == sorted(units.ANALYTE_KEYS)
    for analyte in units.ANALYTE_KEYS:
        assert re.search(rf"\b{analyte}: '/learn/labs/[a-z0-9-]+/'", view), f"no handbook page for {analyte}"
        assert re.search(rf"\b{analyte}: '[^']+'", view[view.index("const ROLE"):view.index("const LEARN")]), f"no role line for {analyte}"
    for control in ("lab-analyte", "lab-value", "lab-unit", "lab-date", "lab-note"):
        assert control in LABS.label_for, control
    assert 'id="lab-echo" class="lab-echo" aria-live="polite"' in LABS_HTML  # the conversion is announced, not only shown
    assert 'id="labs-alert" class="lab-alerts" role="alert"' in LABS_HTML


def test_the_demo_answers_every_targets_and_labs_route() -> None:
    mocks = "\n".join(text for name, text in JS.items() if name.startswith("js/mock/"))
    registered = set(re.findall(r"route\('([A-Z*]+)', '([^']+)'", mocks))
    server = {(m, r.path) for r in labs.router.routes for m in r.methods} | {
        (m, r.path) for r in profile_module.router.routes for m in r.methods}
    for method, path in server:
        demo_path = re.sub(r"\{[a-z_]+\}", "{id}", path)
        assert (method, demo_path) in registered or ("*", demo_path) in registered, f"no demo route for {method} {path}"


def test_demo_profile_fields_match_the_model() -> None:
    mock = JS["js/mock/profile.js"]
    fields = re.search(r"const V03_FIELDS = \[([^\]]+)\]", mock).group(1)
    assert re.findall(r"'([a-z0-9_]+)'", fields) == list(models.PROFILE_V03_FIELDS)
    assert re.findall(r"'([a-z_]+)'", re.search(r"const LAB_FIELDS = \[([^\]]+)\]", JS["js/mock/labs.js"]).group(1)) == list(
        models.LabCreate.model_fields)


def test_admin_settings_list_every_targets_key_and_preferences_offer_lab_units() -> None:
    settings_js = JS["js/views/settings.js"]
    group = settings_js[settings_js.index("['Personalised targets and lab results'"):]
    group = group[:group.index("]],")]
    keys = [d.key for d in settings_registry.all_settings() if d.key.startswith("targets.")]
    assert keys and all(f"'{k}'" in group for k in keys)
    assert '<select id="set-lab-units"' in INDEX and "'user.units.labs': sel.value" in settings_js


def test_the_demo_ships_with_lab_rules_off() -> None:
    """Note 05 §7 C10: until the clinical review, public demo instances run with targets.lab_rules_enabled off. The
    preview and ?mock=1 demo are the project's public demo (contract item 15): its admin starts with the switch off
    (and may turn it on like any admin); the very-high-potassium alert does not depend on it."""
    import json
    import shutil
    import subprocess

    assert shutil.which("node"), "Node.js 22 is needed to run the demo's settings (CLAUDE.md, Parity)"
    script = r"""
const fs = require('fs'); const vm = require('vm'); const path = require('path');
const root = process.argv[1];
const ctx = vm.createContext({ console });
vm.runInContext('globalThis.window = globalThis;', ctx);
for (const rel of ['app/static/js/engine/rules.js', 'app/static/js/engine/settings.js', 'app/static/js/mock/core.js', 'app/static/js/mock/settings.js'])
  vm.runInContext(fs.readFileSync(path.join(root, rel), 'utf8'), ctx, { filename: rel });
const KH = vm.runInContext('globalThis.KH', ctx);
const api = Object.create(KH.mock.MockApi.prototype);
const off = api._effectiveSetting('targets.lab_rules_enabled', 1);
api._settingsState().instance['targets.lab_rules_enabled'] = undefined;
delete api._settingsState().instance['targets.lab_rules_enabled'];
const reset = api._effectiveSetting('targets.lab_rules_enabled', 1);
console.log(JSON.stringify({ off, reset }));
"""
    out = subprocess.run(["node", "-e", script, str(ROOT)], capture_output=True, text=True, timeout=60, check=True).stdout
    got = json.loads(out)
    assert got["off"]["value"] is False and got["off"]["source"] == "instance", got
    assert got["reset"]["value"] is True, "back to the default (an admin's choice) the rules are on, as on a server"
    assert settings_registry.REGISTRY["targets.lab_rules_enabled"].default is True  # a real server's default is unchanged
    # The demo's suggestion reads the setting (and the alert is computed regardless, js/engine/targets.js).
    assert "lab_rules_enabled: !!get('targets.lab_rules_enabled')" in JS["js/mock/profile.js"]
    assert "The safety alert does not depend on targets.lab_rules_enabled" in JS["js/engine/targets.js"]
    # tools/e2e/parity.py section 11 compares the shipped values, then puts both sides at the default.
    parity = (ROOT / "tools" / "e2e" / "parity.py").read_text(encoding="utf-8")
    assert '"lab rules as shipped: on for a server, off for the demo", [True, False]' in parity


def test_the_snack_carb_goal_can_be_set_and_is_used_on_today() -> None:
    """carbs_per_snack_g (note 06 §4.11) had no field (v0.3.0 review L11). Profile has one next to the per-meal goal
    (data-target, so it is read and filled like the others); a suggestion never blanks it (it does not suggest
    one); Today's snack line and the entry sheet's impact compare the snack with it (the server's alerts do too:
    tests/test_nutrients.py, the demo's twin: tests/test_unknown_values_twin.py)."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    field = re.search(r'<input id="tg-carbs_per_snack_g" ([^>]*)>', html)
    assert field and 'data-target="carbs_per_snack_g"' in field.group(1) and 'aria-describedby="tg-snack-hint"' in field.group(1)
    assert html.index('id="tg-carbs_per_meal_g"') < html.index('id="tg-carbs_per_snack_g"')
    assert '<label for="tg-carbs_per_snack_g">Carbohydrate per snack (g)</label>' in html
    profile = (STATIC / "js" / "views" / "profile.js").read_text(encoding="utf-8")
    assert "fillTargets(res.targets || {}, { onlyGiven: true });" in profile
    assert "if (onlyGiven && !(key in targets)) continue;" in profile
    today = (STATIC / "js" / "views" / "today.js").read_text(encoding="utf-8")
    assert "const perMeal = snackOwn ? snackGoal : perMealGoal;" in today
    core = (STATIC / "js" / "core.js").read_text(encoding="utf-8")
    assert "day.targets.carbs_per_snack_g" in core


def test_an_about_target_is_never_called_a_limit() -> None:
    """A range whose minimum equals its maximum ("about 56 g" of protein, note 05 §4.8) is a target, not a limit
    (v0.3.0 review L8: the plan's own day read "Protein 101 % Over limit"). Today's bar, the plan sheet's "The day
    with this plan" and the Plan week chips say "Near target" / "Above target"; the level and its colour stay
    the server's, because how far above "about" still counts as on target is a clinical decision
    (handbook/REVIEW.md, "Food targets")."""
    core = (STATIC / "js" / "core.js").read_text(encoding="utf-8")
    assert "const ABOUT_LEVEL_TEXT = { ok: 'OK', caution: 'Near target', over: 'Above target', unknown: 'Not complete' };" in core
    assert "Number(st.min) === Number(st.target)" in core and "isAboutTarget, levelTextFor" in core
    today = (STATIC / "js" / "views" / "today.js").read_text(encoding="utf-8")
    assert "about ? KH.ui.ABOUT_LEVEL_TEXT[lv]" in today
    guidance = (STATIC / "js" / "views" / "guidance.js").read_text(encoding="utf-8")
    after = guidance.split("function dayAfter(d)", 1)[1].split("\n  }\n", 1)[0]
    assert "KH.ui.levelTextFor(st, st.level || 'ok', k)" in after and "LEVEL_TEXT[" not in after
    plan = (STATIC / "js" / "views" / "plan.js").read_text(encoding="utf-8")
    assert "KH.ui.levelTextFor(st, level, key)" in plan
    # v0.3.1: a limit (potassium, sodium, phosphorus, fluid) is never an "about" target, even entered as min = max
    assert "KH.rules.NUT[key].role === 'limit'" in core and "const about = KH.ui.isAboutTarget(st, key);" in today
    review = (ROOT / "handbook" / "REVIEW.md").read_text(encoding="utf-8")
    assert 'An "about" target (minimum = maximum' in review


def test_lab_dates_read_like_the_rest_of_the_app() -> None:
    """Lab dates in the Labs view's spoken updates and in Profile's "Lab results used" read "Oct 7, 2026", never
    the ISO form (the server's notes already do: units.display_date)."""
    labs = (STATIC / "js" / "views" / "labs.js").read_text(encoding="utf-8")
    profile = (STATIC / "js" / "views" / "profile.js").read_text(encoding="utf-8")
    assert not re.search(r"\$\{(?:saved|r)\.taken_on\}", labs), "an ISO date is read out or labelled"
    assert "(${v.taken_on})" not in profile and "KH.kidney.displayDate(v.taken_on)" in profile


def test_fat_saturated_fat_and_sugars_have_a_target_and_fat_is_always_on_today():
    for box in ('data-target="fat_g"', 'data-target="sat_fat_g"', 'data-target="sugar_g"'):
        assert box in INDEX
    core = (STATIC / "js" / "core.js").read_text(encoding="utf-8")
    today = (STATIC / "js" / "views" / "today.js").read_text(encoding="utf-8")
    assert "const ALWAYS_SHOWN = GENERAL ? ['calories_kcal', 'carbs_g', 'protein_g', 'fat_g'] : ['fat_g'];" in core
    assert "ALWAYS_SHOWN.filter((k) => !keys.includes(k))" in today


def test_one_number_keeps_a_saved_range_and_its_meaning():
    runner = Path(__file__).parent / "js" / "one_target.test.mjs"
    result = subprocess.run(["node", str(runner)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_saving_the_profile_sends_only_what_changed():
    runner = Path(__file__).parent / "js" / "profile_save_changed.test.mjs"
    result = subprocess.run(["node", str(runner)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
