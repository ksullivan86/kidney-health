#!/usr/bin/env python3
"""Build ``data/foods.json`` (the builtin food database) from USDA SR Legacy.

How to regenerate
=================

    python3 scripts/build_food_db.py

That is all. The script:

1. downloads the USDA FoodData Central *SR Legacy* CSV release (April 2018,
   ~6 MB zip) into ``scripts/.cache/`` -- the download is skipped when the
   zip is already there, so re-runs are offline and take a few seconds;
2. reads ``food.csv``, ``nutrient.csv``, ``food_nutrient.csv``,
   ``food_portion.csv`` and ``measure_unit.csv`` straight out of the zip;
3. for every entry in ``scripts/curated_foods.py`` pulls the 12 nutrients the
   app tracks (per 100 g), scales them to the curated household serving,
   derives ``fluid_ml`` from the water content for foods flagged
   ``counts_as_fluid``, rounds (mg -> integer, g/kcal -> 1 decimal) and
   validates categories, flags, ids and the flag/nutrient invariants (a
   ``low_potassium_fruit`` serving must stay <= 200 mg potassium, a
   ``hypo_treatment`` serving <= 20 g carbohydrate);
4. writes ``data/foods.json`` in the shape defined in ARCHITECTURE.md, and the
   recipe import's words and weights (``scripts/recipe_ingredients.py``) as
   ``data/recipe_foods.json`` and ``app/static/js/engine/recipe_foods.js``, and
   prints a per-category count plus a few sanity checks against well-known
   values (banana potassium, milk phosphorus, ...).

It fails loudly (non-zero exit, clear message) if a curated ``fdc_id`` is not
in SR Legacy, a required nutrient is missing, a flag/category is misspelled,
or a sanity check is out of range. Sugars, fibre and saturated fat are allowed
to be ``null`` because SR Legacy lacks them for some foods.

Options::

    --version 2026-10-05.2   version string stored in the JSON (default: today + ".1").
                             The backend re-imports builtin foods only when this changes,
                             so bump the suffix when regenerating on the same day.
    --cache-dir DIR          where the zip is cached (default scripts/.cache)
    --out FILE               output path (default data/foods.json)
    --verbose                list every serving size that does not match a USDA portion

To add or change foods edit ``scripts/curated_foods.py`` (find fdc_ids by
searching ``food.csv`` descriptions -- never guess them), re-run this script and
commit both the script change and the regenerated ``data/foods.json``.

Entries in ``curated_foods.py`` that carry ``manual_nutrients`` (glucose tablets,
salt substitute ...) have no USDA record; they are written with
``fdc_id = -manual_id`` so they still get a stable, unique id for the backend's
upsert without ever colliding with a real USDA id.

Data source: USDA Agricultural Research Service, FoodData Central, SR Legacy
(2018-04), https://fdc.nal.usda.gov/download-datasets.html -- public domain.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import shutil
import ssl
import sys
import tempfile
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

sys.path.insert(0, str(REPO))
from app.recipe_import.parse import words_of  # noqa: E402
from curated_foods import CATEGORIES, CURATED_FOODS, FLAGS, ROLES  # noqa: E402
from recipe_ingredients import MARKS, NOTES, RECIPE_FOODS  # noqa: E402

ZIP_URL = "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip"
ZIP_NAME = "FoodData_Central_sr_legacy_food_csv_2018-04.zip"
# Two more USDA lists, for foods SR Legacy lacks (prosciutto, oat milk, coconut flour): the survey foods (FNDDS 2021-2023) and Foundation Foods.
MORE_ZIPS = ("FoodData_Central_survey_food_csv_2024-10-31.zip", "FoodData_Central_foundation_food_csv_2025-04-24.zip")

SOURCE = (
    "USDA FoodData Central, SR Legacy (April 2018 release), and for a few recipe foods the survey foods "
    "(FNDDS, October 2024 release) and Foundation Foods (April 2025 release), "
    "https://fdc.nal.usda.gov/ - public domain. Nutrients are per the listed "
    "household serving, scaled from the USDA per-100 g values. Entries with a "
    "negative fdc_id are not USDA records; their values come from product labels, "
    "and mirin's from Japan's Standard Tables of Food Composition (MEXT, 2023)."
)

# Registry key -> (SR Legacy nutrient id, expected unit). Order = output order.
NUTRIENTS = [
    ("calories_kcal", 1008, "KCAL"),
    ("protein_g", 1003, "G"),
    ("fat_g", 1004, "G"),
    ("sat_fat_g", 1258, "G"),
    ("carbs_g", 1005, "G"),
    ("fiber_g", 1079, "G"),
    ("sugar_g", 2000, "G"),
    ("sodium_mg", 1093, "MG"),
    ("potassium_mg", 1092, "MG"),
    ("phosphorus_mg", 1091, "MG"),
    ("calcium_mg", 1087, "MG"),
]
WATER_ID = 1051  # "Water", G -> fluid_ml for counts_as_fluid foods
NUTRIENT_KEYS = [k for k, _, _ in NUTRIENTS] + ["fluid_ml"]
NUTRIENT_IDS = {nid for _, nid, _ in NUTRIENTS} | {WATER_ID}
# SR Legacy does not report these for every food; null is acceptable.
OPTIONAL_IDS = {1258, 1079, 2000}
MG_KEYS = {"sodium_mg", "potassium_mg", "phosphorus_mg", "calcium_mg", "fluid_ml"}

# (fdc_id, nutrient key, min, max) per 100 g -- guards against a broken
# column/unit mapping. Values are from the USDA records themselves.
SANITY_PER_100G = [
    (173944, "potassium_mg", 330, 390, "Banana, raw"),
    (169098, "potassium_mg", 180, 220, "Orange juice, raw"),
    (171267, "potassium_mg", 125, 155, "Milk, 2%"),
    (171267, "phosphorus_mg", 80, 105, "Milk, 2%"),
    (168878, "potassium_mg", 25, 45, "Rice, white, cooked"),
]


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def fail(msg: str) -> None:
    log(f"ERROR: {msg}")
    sys.exit(1)


# --------------------------------------------------------------------- download
def ensure_zip(cache_dir: Path, name: str = ZIP_NAME) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / name
    url = ZIP_URL.replace(ZIP_NAME, name)
    if target.exists() and zipfile.is_zipfile(target):
        log(f"Using cached {target}")
        return target
    log(f"Downloading {url} -> {target}")
    ctx = ssl.create_default_context()  # honours SSL_CERT_FILE / system CA store
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler(),  # reads HTTPS_PROXY / NO_PROXY from the env
        urllib.request.HTTPSHandler(context=ctx),
    )
    req = urllib.request.Request(url, headers={"User-Agent": "kidney-health-build-food-db/1.0"})
    fd, tmp_name = tempfile.mkstemp(dir=cache_dir, suffix=".part")
    try:
        with opener.open(req, timeout=120) as resp, os.fdopen(fd, "wb") as out:
            shutil.copyfileobj(resp, out, 1 << 16)
        if not zipfile.is_zipfile(tmp_name):
            fail("downloaded file is not a zip archive (proxy or network problem?)")
        os.replace(tmp_name, target)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    log(f"Downloaded {target.stat().st_size / 1e6:.1f} MB")
    return target


# ------------------------------------------------------------------ zip readers
def open_member(zf: zipfile.ZipFile, basename: str):
    """Return a text reader for the CSV called ``basename`` wherever it sits in the zip."""
    matches = [n for n in zf.namelist() if n.rsplit("/", 1)[-1] == basename]
    if len(matches) != 1:
        fail(f"expected exactly one {basename} in the zip, found {matches}")
    return csv.DictReader(io.TextIOWrapper(zf.open(matches[0]), encoding="utf-8", newline=""))


def read_nutrient_units(zf: zipfile.ZipFile) -> None:
    units = {int(r["id"]): r["unit_name"].upper() for r in open_member(zf, "nutrient.csv")}
    for key, nid, unit in NUTRIENTS + [("fluid_ml (water)", WATER_ID, "G")]:
        if nid not in units:
            fail(f"nutrient id {nid} ({key}) is not in nutrient.csv")
        if units[nid] != unit:
            fail(f"nutrient {nid} ({key}) is reported in {units[nid]}, expected {unit}")


def read_foods(zf: zipfile.ZipFile, wanted: set[int]) -> dict[int, str]:
    found = {}
    for r in open_member(zf, "food.csv"):
        fid = int(r["fdc_id"])
        if fid in wanted:
            found[fid] = r["description"]
    return found


def read_food_nutrients(zf: zipfile.ZipFile, wanted: set[int]) -> dict[int, dict[int, float]]:
    per100: dict[int, dict[int, float]] = defaultdict(dict)
    wanted_s = {str(i) for i in wanted}
    # The survey file names a nutrient by its older number (208 is energy, 1008 here). Foundation Foods gives energy as 2048 or 2047.
    names = {r["nutrient_nbr"].removesuffix(".0"): int(r["id"]) for r in open_member(zf, "nutrient.csv") if int(r["id"]) in NUTRIENT_IDS}
    names |= {str(i): i for i in NUTRIENT_IDS}
    energy: dict[int, dict[str, float]] = defaultdict(dict)
    for r in open_member(zf, "food_nutrient.csv"):  # ~36 MB, streamed
        if r["fdc_id"] not in wanted_s or not r["amount"]:
            continue
        if r["nutrient_id"] in ("2047", "2048"):
            energy[int(r["fdc_id"])][r["nutrient_id"]] = float(r["amount"])
        elif r["nutrient_id"] in names:
            per100[int(r["fdc_id"])][names[r["nutrient_id"]]] = float(r["amount"])
    for fid, values in energy.items():
        per100[fid].setdefault(1008, values.get("2048", values.get("2047")))
    return per100


def read_portions(zf: zipfile.ZipFile, wanted: set[int]) -> dict[int, list[tuple[str, float]]]:
    units = {r["id"]: r["name"] for r in open_member(zf, "measure_unit.csv")}
    portions: dict[int, list[tuple[str, float]]] = defaultdict(list)
    wanted_s = {str(i) for i in wanted}
    for r in open_member(zf, "food_portion.csv"):
        if r["fdc_id"] not in wanted_s or not r["gram_weight"]:
            continue
        unit = units.get(r["measure_unit_id"], "")
        unit = "" if unit == "undetermined" else unit
        desc = " ".join(p for p in (r["amount"], unit, r.get("portion_description"), r["modifier"]) if p).strip()
        if r.get("portion_description"):  # a survey food: the words are there, and "modifier" is a code
            desc = r["portion_description"]
        portions[int(r["fdc_id"])].append((desc, float(r["gram_weight"])))
    return portions


# --------------------------------------------------------------------- helpers
def fmt_grams(g: float) -> str:
    return f"{g:.0f}" if float(g).is_integer() else f"{g:.1f}"


def round_value(key: str, value):
    if value is None:
        return None
    return int(round(value)) if key in MG_KEYS else round(value, 1)


def validate_entry(e: dict, seen_names: set, seen_ids: set) -> None:
    name = e.get("name")
    if not name or not isinstance(name, str):
        fail(f"entry without a name: {e!r}")
    if name in seen_names:
        fail(f"duplicate food name: {name!r}")
    seen_names.add(name)
    if e.get("category") not in CATEGORIES:
        fail(f"{name!r}: unknown category {e.get('category')!r}")
    bad = [fl for fl in e.get("flags", []) if fl not in FLAGS]
    if bad:
        fail(f"{name!r}: unknown flags {bad}")
    if "role" in e and e["role"] not in ROLES:
        fail(f"{name!r}: unknown role {e['role']!r} (one of {', '.join(ROLES)})")
    if not e.get("serving_desc"):
        fail(f"{name!r}: missing serving_desc")
    if not isinstance(e.get("serving_g"), (int, float)) or e["serving_g"] <= 0:
        fail(f"{name!r}: serving_g must be a positive number")
    has_fdc = "fdc_id" in e
    has_manual = "manual_nutrients" in e
    if has_fdc == has_manual:
        fail(f"{name!r}: needs exactly one of fdc_id / manual_nutrients")
    if has_manual:
        if not isinstance(e.get("manual_id"), int) or e["manual_id"] <= 0:
            fail(f"{name!r}: manual entries need a positive integer manual_id")
        unknown = set(e["manual_nutrients"]) - set(NUTRIENT_KEYS)
        if unknown:
            fail(f"{name!r}: unknown manual nutrient keys {sorted(unknown)}")
        if "counts_as_fluid" in e["flags"] and not e["manual_nutrients"].get("fluid_ml"):
            fail(f"{name!r}: counts_as_fluid manual entry must give fluid_ml")
        out_id = -e["manual_id"]
    else:
        if not isinstance(e["fdc_id"], int) or e["fdc_id"] <= 0:
            fail(f"{name!r}: fdc_id must be a positive integer")
        out_id = e["fdc_id"]
    if out_id in seen_ids:
        fail(f"{name!r}: duplicate id {out_id}")
    seen_ids.add(out_id)


def build_usda_entry(e: dict, descriptions: dict, per100: dict) -> dict:
    fid = e["fdc_id"]
    if fid not in descriptions:
        fail(f"{e['name']!r}: fdc_id {fid} is not in USDA's food.csv")
    amounts = per100.get(fid, {})
    scale = e["serving_g"] / 100.0
    nutrients = {}
    for key, nid, _unit in NUTRIENTS:
        if nid in amounts:
            nutrients[key] = round_value(key, amounts[nid] * scale)
        elif nid in OPTIONAL_IDS or key in e.get("unknown", ()):
            nutrients[key] = None
        else:
            fail(f"{e['name']!r} (fdc {fid}, {descriptions[fid]!r}): nutrient {nid} ({key}) is missing")
    if "counts_as_fluid" in e["flags"]:
        if WATER_ID not in amounts:
            fail(f"{e['name']!r} (fdc {fid}): flagged counts_as_fluid but SR Legacy has no water value")
        nutrients["fluid_ml"] = round_value("fluid_ml", amounts[WATER_ID] * scale)
    else:
        nutrients["fluid_ml"] = 0
    return finish_entry(e, fid, nutrients)


def build_manual_entry(e: dict) -> dict:
    src = e["manual_nutrients"]
    nutrients = {k: round_value(k, src.get(k, 0)) for k in NUTRIENT_KEYS}
    if "counts_as_fluid" not in e["flags"]:
        nutrients["fluid_ml"] = 0
    return finish_entry(e, -e["manual_id"], nutrients)


def finish_entry(e: dict, out_id: int, nutrients: dict) -> dict:
    out = {
        "fdc_id": out_id,
        "name": e["name"],
        "category": e["category"],
        "serving_desc": f"{e['serving_desc']} ({fmt_grams(e['serving_g'])} g)",
        "serving_g": e["serving_g"],
        "nutrients": {k: nutrients[k] for k in NUTRIENT_KEYS},
        "flags": list(e["flags"]),
        "kidney_notes": e.get("kidney_notes") or None,
    }
    if e.get("role"):
        out["role"] = e["role"]  # meal-guidance role override (app/guidance/rules.py role_of)
    return out


# Flags must agree with the numbers they are shown next to (ARCHITECTURE.md "Per-serving
# thresholds"): a "low-potassium fruit" badge next to a red potassium warning, or a hypo
# treatment that hides a whole can of sugar, is worse than no flag at all.
LOWK_MAX_POTASSIUM_MG = 200  # the app's "high" potassium line
HYPO_MAX_CARBS_G = 20  # a rescue portion is ~15 g fast carbs


def check_flag_invariants(foods: list[dict]) -> None:
    problems = []
    for f in foods:
        n = f["nutrients"]
        if "low_potassium_fruit" in f["flags"] and (n.get("potassium_mg") or 0) > LOWK_MAX_POTASSIUM_MG:
            problems.append(f"{f['name']!r}: low_potassium_fruit but {n['potassium_mg']} mg potassium per {f['serving_desc']}")
        if "hypo_treatment" in f["flags"] and (n.get("carbs_g") or 0) > HYPO_MAX_CARBS_G:
            problems.append(f"{f['name']!r}: hypo_treatment but {n['carbs_g']} g carbohydrate per {f['serving_desc']}")
    if problems:
        fail("flag/nutrient mismatch:\n  " + "\n  ".join(problems))


def check_portions(entries: list[dict], portions: dict, verbose: bool) -> None:
    """Report curated serving sizes that match no USDA household portion (informational)."""
    unmatched = []
    for e in entries:
        if "fdc_id" not in e:
            continue
        g = float(e["serving_g"])
        candidates = portions.get(e["fdc_id"], [])
        if not candidates:
            continue
        # accept exact portions, halves/quarters/doubles, and the 3 oz = 85 g convention
        ok = any(abs(g - w * m) <= max(0.6, 0.02 * w * m)
                 for _d, w in candidates for m in (1, 0.5, 0.25, 2, 0.75, 1.5, 3))
        if not ok and abs(g - 85) > 0.6 and abs(g - 28.35) > 0.6:
            unmatched.append((e["name"], g, candidates[:4]))
    log(f"Serving sizes not matching a listed USDA portion (hand-chosen gram weights): {len(unmatched)}")
    if verbose:
        for name, g, cands in unmatched:
            log(f"  {name}: {g} g; USDA lists " + "; ".join(f"{d}={w:g} g" for d, w in cands))


def recipe_entries() -> list[dict]:
    """The foods of ``recipe_ingredients.py`` that join the built-in list. All are only added to other food."""
    names = {r["new"][0] for r in RECIPE_FOODS if r["new"]}
    if unknown := sorted({n for group in (*MARKS.values(), NOTES) for n in group} - names):
        fail(f"recipe_ingredients.py marks foods it does not add: {unknown}")
    return [{"fdc_id": r["fdc_id"], "name": r["new"][0], "category": r["new"][1], "serving_desc": r["new"][2], "serving_g": r["new"][3],
             "flags": [*(flag for flag, names in MARKS.items() if r["new"][0] in names), "ingredient"], "kidney_notes": NOTES.get(r["new"][0]), "unknown": r["unknown"]}
            for r in RECIPE_FOODS if r["new"]]


CUP_KINDS = ("chopped", "diced", "cubes", "sliced", "shredded", "grated", "crumbled", "crushed", "mashed", "ground", "whole", "halves",
             "slivered", "packed", "leaves")
_PORTION = re.compile(r"^([0-9.]+) ?(cup|tablespoon|tbsp|teaspoon|tsp)s?\b(.*)$", re.IGNORECASE)


def measures_of(portions: list[tuple[str, float]]) -> dict[str, float]:
    """USDA's cup, tablespoon and teaspoon weights of a food: ``{"cup": 128, "cup grated": 110, "tsp": 2.6}``. ``cup`` is the first one
    USDA lists, or 16 tablespoons where it lists none; a tablespoon is 3 teaspoons where it lists only those."""
    out: dict[str, float] = {}
    for desc, grams in portions:
        m = _PORTION.match(desc)
        if can := re.match(r"^1 can\b", desc):
            out.setdefault(can.group(0)[2:], grams)
        if not m or "in shell" in desc or "with hulls" in desc:
            continue
        unit = {"tablespoon": "tbsp", "teaspoon": "tsp"}.get(m.group(2).lower(), m.group(2).lower())
        each = round(grams / float(m.group(1)), 2)
        out.setdefault(unit, each)
        if unit == "cup":
            for kind in CUP_KINDS:
                if re.search(rf"\b{kind}\b", m.group(3).replace("slices", "sliced").replace("shaved", "sliced")) and "unpacked" not in m.group(3):
                    out.setdefault(f"cup {kind}", each)
    if "cup" not in out:
        ounce = next((g / float(m.group(1)) for d, g in portions if (m := re.match(r"^([0-9.]+) fl oz\b", d))), None)
        if ounce:
            out["cup"], out["tbsp"] = round(ounce * 8, 1), round(ounce / 2, 2)
    if "tbsp" not in out and "tsp" in out:
        out["tbsp"] = round(out["tsp"] * 3, 2)
    if "cup" not in out and "tbsp" in out:
        out["cup"] = round(out["tbsp"] * 16, 2)
    return out


_MARKS = {"~": "near", "=": "close"}


def hardly_counts(food: dict) -> bool:
    """A serving of it adds almost nothing the app follows: a recipe line that names it without an amount can be left out."""
    n = food["nutrients"]
    limits = {"carbs_g": 5, "potassium_mg": 150, "phosphorus_mg": 100, "sodium_mg": 250}
    return (food["category"] in ("Fruits", "Vegetables", "Dairy & Alternatives", "Condiments & Sauces")
            and all(n[key] is not None and n[key] <= most for key, most in limits.items()))


def said_by_name(food: dict) -> dict:
    """What a food's own name says already. ``is``: a line may say it too ("fully cooked ham"). ``lean``: "full-fat" is another food.
    ``fresh``: not what a can holds. ``main``: meat or fish, which a recipe is about, so a line without an amount is asked about."""
    name = food["name"].lower()
    states = [word for word, said in (("cooked", r"cooked|roasted|boiled|baked"), ("canned", "canned"), ("dried", "dried|dry")) if re.search(said, name)]
    return {**({"is": states} if states else {}), **({"lean": True} if re.search(r"nonfat|low fat|part skim|reduced fat|2%|skim", name) else {}),
            **({"fresh": True} if re.search(r"\braw\b|frozen", name) and food["category"] in ("Vegetables", "Fruits") else {}),
            **({"main": True} if food["category"] in ("Meat, Poultry & Eggs", "Fish & Seafood") else {})}


def recipe_table(portions: dict[int, list[tuple[str, float]]], built: dict[int, dict]) -> dict:
    """``{"words": {"olive oil": fdc_id}, "near": {"mirin": fdc_id}, "close": {"panko": fdc_id}, "foods": {fdc_id: {"g": {...}, "trace": true, "cooked": 0.29}}}`` for the recipe import."""
    words: dict[str, tuple[str, int]] = {}
    foods: dict[str, dict] = {}
    own: dict[str, dict] = {}
    for r in RECIPE_FOODS:
        fid = r["fdc_id"]
        if str(fid) in foods:
            fail(f"recipe_ingredients.py lists {fid} twice")
        for phrase in r["words"]:
            key = " ".join(words_of(phrase))
            entry = (_MARKS.get(phrase[0], "words"), fid)
            if not key or words.get(key, entry) != entry:
                fail(f"recipe_ingredients.py: {phrase!r} ({key!r}) names both {words.get(key)} and {entry}")
            words[key] = entry
        grams = measures_of(portions.get(fid, []))
        if r["cup"]:
            grams["cup"] = r["cup"]
        for name, g in r["counts"].items():
            known = [w / (float(d.split()[0]) if re.match(r"[0-9.]+ ", d) else 1) for d, w in portions.get(fid, [])]
            if name not in r["also"] and not any(abs(g - k) <= max(0.06, 0.03 * k) for k in known):
                fail(f"recipe_ingredients.py: {fid} {name}={g} is not a USDA portion: {portions.get(fid)}")
            grams[name] = g
        foods[str(fid)] = {"g": dict(sorted(grams.items())), **({"trace": True} if r["trace"] else {"small": True} if hardly_counts(built[fid]) else {}),
                           **({"dry": True} if r["new"] and r["new"][0].startswith("Dry ") else {}), **{k: r[k] for k in ("cooked", "drained", "bone", "bones", "skin", "spoon", "tsp") if r[k]},
                           **said_by_name(built[fid])}
        for phrase, weights in r["own"].items():
            key = " ".join(words_of(phrase))
            if words.get(key, ("", 0))[1] != fid:
                fail(f"recipe_ingredients.py: own= weighs {phrase!r}, which is not a word for {fid}")
            own[key] = weights
    if lost := sorted(r[k] for r in RECIPE_FOODS for k in ("skin", "spoon", "tsp") if r[k] and str(r[k]) not in foods):
        fail(f"recipe_ingredients.py: skin= or spoon= names foods that are not in the table: {lost}")
    return {**{group: {k: fid for k, (name, fid) in words.items() if name == group} for group in ("words", "near", "close")}, "own": own, "foods": foods}


def write_recipe_table(table: dict) -> None:
    text = json.dumps(table, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
    (REPO / "data" / "recipe_foods.json").write_text(text + "\n", encoding="utf-8")
    (REPO / "app" / "static" / "js" / "engine" / "recipe_foods.js").write_text(
        "/* Generated by scripts/build_food_db.py from scripts/recipe_ingredients.py: the words recipes use for a food, and what a\n"
        "   kitchen measure of it weighs (USDA FoodData Central). The server reads the same table from data/recipe_foods.json. */\n"
        f"(() => {{ 'use strict'; const root = typeof window !== 'undefined' ? window : globalThis; (root.KH = root.KH || {{}}).recipeFoods = {text}; }})();\n", encoding="utf-8")


def run_sanity(per100: dict) -> None:
    ok = True
    for fid, key, lo, hi, label in SANITY_PER_100G:
        nid = next(n for k, n, _ in NUTRIENTS if k == key)
        value = per100.get(fid, {}).get(nid)
        status = "ok" if value is not None and lo <= value <= hi else "FAIL"
        ok &= status == "ok"
        log(f"sanity {label:22s} {key:14s} {value} per 100 g (expected {lo}-{hi}) {status}")
    if not ok:
        fail("sanity check failed - the nutrient mapping is probably broken")


# ------------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", default=f"{dt.date.today():%Y-%m-%d}.1")
    ap.add_argument("--cache-dir", type=Path, default=HERE / ".cache")
    ap.add_argument("--out", type=Path, default=REPO / "data" / "foods.json")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    curated = [*CURATED_FOODS, *recipe_entries()]
    seen_names: set = set()
    seen_ids: set = set()
    for e in curated:
        validate_entry(e, seen_names, seen_ids)
    wanted = {e["fdc_id"] for e in curated if "fdc_id" in e}
    listed = wanted | {-e["manual_id"] for e in curated if "manual_id" in e}
    unlisted = sorted(r["fdc_id"] for r in RECIPE_FOODS if r["fdc_id"] not in listed)
    if unlisted:
        fail(f"recipe_ingredients.py names foods that are not in the list and have no 'new' part: {unlisted}")

    zip_path = ensure_zip(args.cache_dir)
    with zipfile.ZipFile(zip_path) as zf:
        read_nutrient_units(zf)
        descriptions = read_foods(zf, wanted)
        log(f"Reading food_nutrient.csv for {len(wanted)} foods ...")
        per100 = read_food_nutrients(zf, wanted)
        portions = read_portions(zf, wanted)
    for name in MORE_ZIPS:
        rest = wanted - set(descriptions)
        with zipfile.ZipFile(ensure_zip(args.cache_dir, name)) as zf:
            descriptions |= read_foods(zf, rest)
            per100 |= read_food_nutrients(zf, rest)
            portions |= read_portions(zf, rest)
    if missing := sorted(wanted - set(descriptions)):
        fail(f"fdc_ids not found in food.csv: {missing}")

    run_sanity(per100)

    foods = []
    for e in curated:
        foods.append(build_usda_entry(e, descriptions, per100) if "fdc_id" in e else build_manual_entry(e))

    check_portions(curated, portions, args.verbose)
    check_flag_invariants(foods)
    write_recipe_table(recipe_table(portions, {f["fdc_id"]: f for f in foods}))

    doc = {"version": args.version, "source": SOURCE, "foods": foods}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, args.out)

    counts = Counter(f["category"] for f in foods)
    log(f"\nWrote {args.out} (version {args.version}): {len(foods)} foods")
    for cat in CATEGORIES:
        log(f"  {cat:24s} {counts.get(cat, 0):4d}")
    nulls = Counter(k for f in foods for k, v in f["nutrients"].items() if v is None)
    log(f"  null nutrient values: {dict(nulls) or 'none'}")

    by_id = {f["fdc_id"]: f for f in foods}
    log("\nPer-serving spot checks:")
    for fid, key in [(173944, "potassium_mg"), (169098, "potassium_mg"), (171267, "potassium_mg"),
                     (171267, "phosphorus_mg"), (168878, "potassium_mg")]:
        if fid in by_id:
            f = by_id[fid]
            log(f"  {f['name']:28s} {f['serving_desc']:24s} {key} = {f['nutrients'][key]}")


if __name__ == "__main__":
    main()
