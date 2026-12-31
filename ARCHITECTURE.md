# Architecture & API Contract

This file is the contract that every component follows. Backend, frontend, food
database, and deployment are developed against it. If something here must change,
change this file first.

## Purpose

A self-hosted (Podman / Kubernetes) food log for one person living with chronic
kidney disease (CKD) **and type 1 diabetes**. The person logs what they eat; the app
totals the nutrients a renal diet restricts (potassium, phosphorus, sodium,
protein, fluid) and the ones a type 1 diabetic must count (carbohydrate per meal),
compares them to targets set with their dietitian, and warns when a single food or
the day's running total needs careful consideration.

Non-goals (v1): multi-user accounts (v0.3 adds accounts for a household: "M1 API"), insulin dose
calculation, medical advice.
The UI must say that targets come from the person's care team.

## Stack

* Python 3.12, FastAPI, Pydantic v2, SQLite (stdlib `sqlite3`, no ORM), uvicorn.
* Frontend: static `index.html` + plain scripts and styles (v0.3: `js/`, `css/`; "Frontend modules") served by FastAPI.
  **No build step, no CDN, no external requests from the browser.** Works offline on a LAN.
* One container image. All state lives in `DATA_DIR` (default `/data`) as `kidney.db`.
  File modes do not depend on the umask: `Settings.ensure_data_dir` makes `DATA_DIR` `0770` (and removes "other" access from an
  existing folder the process owns); `db.init_db` creates `kidney.db` at `0600` and `db.secure_database_files` sets it and its
  `-wal` and `-shm` files to `0600`, like `secret.key`, backups and exports. A mode the app cannot fix is a log warning, never a failed start.
* Tests: `pytest` with `httpx2` (Starlette `TestClient`; v0.3 moved the app from `httpx` to `httpx2`).

## Repository layout and file ownership

```
ARCHITECTURE.md             this contract
README.md                   overview, quick start, screenshots-less feature list
docs/diet-guide.md          the renal + type 1 diabetes diet write-up (research)
docs/research/*.md          research notes behind the guide
docs/deployment.md          Podman, Quadlet, Kubernetes (Talos) instructions
docs/network-allowlist.md   egress domains the project needs
app/__init__.py
app/main.py                 FastAPI app factory, static mount, routers, startup load
app/openapi_doc.py          the OpenAPI document made honest: operation ids, 400 not 422, the shared error shape, security schemes (design note 14)
app/api_version.py          API_VERSION, the integer that is raised on a breaking change ("The API document and GET /api/meta")
app/meta.py                 GET /api/meta: versions, what the signed-in person can use now, the nutrient registry, the meals
app/brand.py                the brand strings in one place: names, cookie names, token prefixes, CSRF value, DB filename, export format, user agents, HKDF labels ("Brand strings")
app/sharing.py              the Care team: share links, user name invites, roles and switches, /api/me/shares, /api/shared, the reads and the helpers' planned and eaten food and saved meals ("Sharing", "Care team")
app/care_suggestions.py     meal and swap suggestions from the Care team: /api/shared/{id}/suggestions, /api/me/suggestions ("Care team", note 29)
app/care_notes.py           notes from the Care team and replies: /api/shared/{id}/notes, /api/me/notes ("Notes from the Care team", note 37)
app/note_alerts.py          "you have a new note" by email or notification: /api/me/notes/alerts and its loop ("Notes from the Care team", note 37)
app/pairing.py              the iPhone app's pairing link in the QR code of a new device token: link() and the reference parse() ("Pairing the iPhone app")
scripts/gen_openapi.py      writes / --check docs/api/openapi.json, the checked-in OpenAPI document (docs/api/README.md)
app/config.py               settings from env and *_FILE secrets (v0.3: the full list is at its top; deploy/.env.example)
app/db.py                   sqlite connection helper; runs the ordered steps in app/migrations/ ("Database migrations")
app/models.py               Pydantic request/response models (shapes below)
app/nutrients.py            PURE FUNCTIONS: nutrient registry, daily status, alerts; also the import surface of the two modules below
app/nutrient_core.py        the registry, display rounding and number formatting that nutrients.py and rules_kidney.py share (note 14 §2.2)
app/rules_kidney.py         the kidney/T1D rule pack: per-serving thresholds, food_warnings, kidney_rating, meal-carb alerts, suggested targets
app/foods.py                food search/CRUD, builtin JSON import, USDA proxy
app/log.py                  log entries (eaten/planned), day/range/period summaries, mark-eaten, copy-day, clear-planned, CSV export
app/periods.py              PURE FUNCTIONS (v0.2): period averages, previous period, interdialytic interval, week bounds
app/meals.py                saved meals (templates), from-log, apply, shopping list (v0.2)
app/profile.py              profile + targets (+ dialysis days, week start)
app/data_import.py          import of a person's own export.json: POST /api/me/import ("Import of `export.json`")
app/static/index.html       shell; v0.3 scripts in js/ and styles in css/ ("Frontend modules" below)
data/foods.json             builtin food database (generated, committed)
scripts/build_food_db.py    downloads USDA SR Legacy CSV zip and writes data/foods.json
scripts/curated_foods.py    the curated list (fdc_id, display name, serving, category, flags)
tests/conftest.py           fixture food database + TestClient
tests/test_nutrients.py     pure rules incl. suggest_targets vs docs/research/targets_by_stage.json
tests/test_api.py
tests/test_periods.py       period maths
tests/test_planning.py      planned entries, saved meals, summary, shopping (API)
tests/test_migrations.py    v0.1 database upgrades in place
tests/test_food_db.py       invariants of the committed data/foods.json (flags vs numbers, guide records)
deploy/Containerfile        published image (Chainguard by digest); Containerfile.debian = CI-built fallback
deploy/compose.yaml         rootless compose (+ compose.caddy.yaml, compose.ai-ollama.yaml, compose.stt-whisper.yaml overlays)
deploy/quadlet/kidney-health.container
deploy/k8s/*.yaml (+ kustomization.yaml)   PSA restricted, NetworkPolicy, HTTPRoute
.github/workflows/ci.yml    pytest 3.12+3.14+3.15, JS parity, linters, image smoke test + Grype gate (never pushes)
.github/workflows/release.yml  build by digest -> scan -> sign/attest (public repo) -> tags (v0.3 decision 7)
.github/workflows/tag-release.yml  a merge that changes the version tags it and starts release.yml (decision 7)
.github/workflows/testflight.yml  by hand from main: build, cloud-sign and upload the iPhone app to TestFlight (note 15 step 3)
SECURITY.md, docs/security.md, docs/https.md, scripts/verify-image.sh   (v0.3, deploy owner)
CHANGELOG.md                user-facing changes per version (v0.3)
CONTRIBUTING.md, CODE_OF_CONDUCT.md, AGENTS.md   contributor rules and how-tos; Contributor Covenant 2.1; agents' short rules
docs/README.md, docs/maintainers.md, docs/ROADMAP.md   index of every doc; release process and repo settings; deferred work
.github/ISSUE_TEMPLATE/, .github/pull_request_template.md   issue forms (bug, feature, clinical correction) and the PR checklist
tools/e2e/                  harnesses run by hand: parity.py, sandbox.py, regress.py, device.py, journey.py (whole v0.3 story
                            on a real server), upgrade.py (v0.2 and v3 databases), learn.py, guidance_perf.py, mcp_smoke.py
                            (the assistant's MCP server over HTTP)
                            (+ khserver.py, replay_app.py = the app with USDA answered from tests/fixtures/usda, README.md)
pyproject.toml, requirements{,-dev}.in + .lock (hash-locked by scripts/lock.sh), .gitignore
```

Owners (parallel build): **food-db** owns `scripts/`, `data/`; **backend** owns
`app/*.py`, `tests/`; **frontend** owns `app/static/`; **deploy** owns `deploy/`,
`.github/`, `docs/deployment.md`; **research** owns `docs/diet-guide.md`,
`docs/research/`. Nobody else edits another owner's files.

## Nutrient registry (single source of truth: `app/nutrients.py`)

The registry and the display rounding are defined in `app/nutrient_core.py`; the kidney and type 1 diabetes rules
(thresholds, `food_warnings`, `kidney_rating`, the per-meal carbohydrate alerts, `suggest_targets`, the CKD, dialysis and
diabetes choices and the food flags) in `app/rules_kidney.py` (design note 14 §2.2). `app/nutrients.py` re-exports both,
so `from .nutrients import X` and `nutrients.X` name every one of them, as before.

Keys are used verbatim in JSON, in `data/foods.json`, in SQLite columns and in the UI.

| key              | label         | unit | role        |
|------------------|---------------|------|-------------|
| `calories_kcal`  | Calories      | kcal | goal        |
| `protein_g`      | Protein       | g    | range (min/max; CKD restricts, dialysis requires more) |
| `fat_g`          | Fat           | g    | info        |
| `sat_fat_g`      | Saturated fat | g    | info        |
| `carbs_g`        | Carbohydrate  | g    | track (type 1: counted per meal, daily goal) |
| `fiber_g`        | Fiber         | g    | info (goal) |
| `sugar_g`        | Sugars        | g    | info        |
| `sodium_mg`      | Sodium        | mg   | limit (max) |
| `potassium_mg`   | Potassium     | mg   | limit (max) |
| `phosphorus_mg`  | Phosphorus    | mg   | limit (max) |
| `calcium_mg`     | Calcium       | mg   | info (max)  |
| `fluid_ml`       | Fluid         | mL   | limit (max), only counted for foods with `counts_as_fluid` |

All food nutrient values are **per one serving** of the food (`serving_g` grams).
A log entry multiplies by `servings`.

### Per-serving thresholds (what makes a single food "needs careful consideration")

Returned as `warnings` on every food and log entry. Levels: `"medium"`, `"high"`.

| nutrient        | medium           | high                       | basis |
|-----------------|------------------|----------------------------|-------|
| potassium_mg    | 101–200 mg, or flagged `potassium_additive` with potassium not listed (`null`) | > 200 mg | renal dietitian low/medium/high potassium food convention; additive potassium is ~90 % absorbed (contract item 9) |
| phosphorus_mg   | 101–150 mg       | > 150 mg, or any food flagged `phosphate_additive` | NKF guidance; additive phosphorus is ~90–100 % absorbed |
| sodium_mg       | 141–400 mg       | > 400 mg                   | FDA "low sodium" ≤ 140 mg; 20 % DV ≈ 460 mg |
| carbs_g         | 15–30 g ("1–2 carb choices"), or flagged `high_gi` with < 15 g | > 30 g, or flagged `high_gi` with ≥ 15 g | type 1 carb counting; the GI upgrade needs one carb choice to act on (per-portion glycaemic load), so a condiment's 4 g is a note, not a red |
| protein_g       | 15–25 g          | > 25 g                     | large protein portion for restricted intake |

Flags (strings, set in curated data or by the user on custom foods):
`phosphate_additive`, `high_gi`, `counts_as_fluid`, `avoid_ckd` (e.g. star fruit),
`hypo_treatment` (fast carbs that are also low potassium, e.g. glucose tablets),
`low_potassium_fruit`, `processed`, and (v0.3) `potassium_additive`: set by the additive scan
(`app/additives.py`) on scanned and hand-entered foods that list a potassium salt such as potassium
chloride (E508) or potassium lactate (E326). With potassium unknown it gives the `medium` warning
"Contains a potassium additive; potassium not listed"; with potassium listed the normal thresholds
apply ("M2 API: barcode").
Two flags only steer meal guidance and give no warning: `ingredient` (flour, oil, salt: only ever added to
other food) and (v0.3) `alcohol` (beer, wine, spirits: with insulin, alcohol can cause lows hours later, ADA
Standards of Care 2026 §5, 5.18–5.19). Guidance never suggests either on its own: not in What fits, swaps,
built plans, the energy note, usual meals or AI ideas (a meal the person saved keeps its drink). The curated
beers, wines and spirits carry `alcohol`; Open Food Facts products tagged `en:alcoholic-beverages` and USDA
records with ≥ 0.4 g ethanol per 100 g (about 0.5 % by volume) or named "Alcoholic beverage, …" get it on
import; anyone can set it on a custom food.

Flags must agree with the serving they are shown next to (`scripts/build_food_db.py` and
`tests/test_food_db.py` enforce it): a `low_potassium_fruit` serving stays ≤ 200 mg potassium
(berries and grapes are served at ½ cup, pears as "1 small") and a `hypo_treatment` serving is a
rescue portion of ≤ 20 g carbohydrate (sodas at 4 fl oz, sports drink at 8 fl oz), because the
flag switches the carbohydrate warning off.

`avoid_ckd` always yields a `high` warning with the food's `kidney_notes` text.
`hypo_treatment` foods get **no carbohydrate warning** (neither the 15/30 g thresholds nor
the `high_gi` upgrade): fast carbohydrate is the point of treating a low and the diet guide
says hypo treatments are never warned against. Their potassium / phosphorus / sodium
warnings still apply so the lowest-potassium option can be chosen.

`kidney_rating` is computed, never stored: `"red"` if any high warning,
`"yellow"` if any medium, else `"green"`. In the general edition a food's carbohydrate marks show only to a person whose
profile says type 1, type 2 or other diabetes (`app/carb_marks.py`, set for each request; `KH.rules.setCarbMarks` in the browser). A
helper on the Care team sees the owner's marks. Kidney Health is unchanged.

### Daily status

For each nutrient with a target: `fraction = total / target`.
`level = "ok"` if fraction < `warn_fraction` (profile, default 0.8), `"caution"`
if `warn_fraction ≤ fraction ≤ 1.0`, `"over"` if > 1.0. For `protein_g` with a
`min`, also `"low"` if end-of-day and below min is **not** computed server-side —
just report `fraction` against max and include `min` so the UI can show the range.

### Suggested targets (`nutrients.suggest_targets(weight_kg, ckd_stage, dialysis, diabetes, height_cm=None)`, defined in `app/rules_kidney.py`)

*Rewritten in v0.3 (note 05; see "M2 API: targets and labs" at the end of this file and
`docs/targets-and-labs.md`).* Starting points only; the UI labels them "discuss with your care team"
and nothing is saved until the person saves the profile. The rules live in `app/targets.py` (pure,
`today` injected) with every number, source and note text in `app/target_rules.py`;
`suggest_targets()` (`app/rules_kidney.py`, importable as `nutrients.suggest_targets`) keeps its v0.2 signature and `{"targets", "notes"}` shape for existing
callers and applies the same rules without the v0.3 inputs. `dosing_weight()` (same module) returns the
**reference weight** `(kg, basis)`: per kg means per kg of a sex-neutral reference weight (KDOQI 2020
leaves the choice to the care team, 1.1.6): the actual weight between BMI 18.5 and 25 or without a
height, else KDOQI Table 5's adjusted weights on the BMI-25 / BMI-18.5 weight (`adjusted_above_bmi25`,
`adjusted_below_bmi18_5`, `actual`, `actual_no_height`), rounded to 0.1 kg. The first note always
states the weight basis.

Without the v0.3 inputs (`docs/research/targets_by_stage.json` holds these rows and
`tests/test_nutrients.py` compares the code with it row by row):

| stage / dialysis | protein g/kg (min–max) | potassium mg | phosphorus mg | sodium mg | fluid mL | kcal/kg | calcium mg |
|---|---|---|---|---|---|---|---|
| 1, 2 (no dialysis) | 0.8–1.0 | 4000 (informational) | 1000 | 2000 | null | 30 | 1000 |
| 3a | 0.8 with diabetes (0.6–0.8 without) | 4000 | 1000 | 2000 | null | 30 | 1000 |
| 3b | 0.8 with diabetes (0.6–0.8 without) | 3500 | 1000 | 2000 | null | 30 | 1000 |
| 4 | 0.8 with diabetes (0.6–0.8 without) | 3000 | 1000 | 2000 | null | 30 | 1000 |
| 5, no dialysis | 0.8 with diabetes (0.6–0.8 without) | 2500 | 900 | 2000 | null | 30 | 1000 |
| hemodialysis | 1.0–1.2 | 2500 | 1000 | 2000 | 1500 (1000 + ~500 urine) | 30 | 1000 |
| peritoneal | 1.0–1.2 | 3500 | 1000 | 2000 | 2000 | 30 | 1000 |

* protein_g: `{"min", "max"}`, each bound `round_half_up(g_per_kg × reference weight)`; with diabetes at
  stages 3a–5 without dialysis it is 0.8 g/kg (min = max, shown "about X g/day"), never lower (v0.3
  item 10; ADA 2026 Rec 11.3, KDIGO 2022 Rec 3.1.1, KDIGO 2024 Rec 3.3.1.1). Notes cite the published
  KDOQI 2020 numbering: protein 3.0.1–3.0.4, energy 3.1.1.
* potassium_mg: review ceilings; every potassium note ends with "Only restrict potassium if your blood
  potassium is high; your care team sets the number."
* calories_kcal: kcal/kg × reference weight, rounded to 10 kcal. carbs_g: round_half_up(cal × 0.45 / 4);
  carbs_per_meal_g: carbs / 4 rounded to 5 g (minimum 15). fiber_g: `{"min": round(14 × cal / 1000)}`
  (min only: shown as progress toward a goal, never "over").
* sodium_mg 2000; phosphorus_mg and calcium_mg as in the table; fluid_ml `null` (no limit) unless dialysis.

## Data model (SQLite)

```sql
CREATE TABLE IF NOT EXISTS profile (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  name TEXT NOT NULL DEFAULT '',
  weight_kg REAL,
  height_cm REAL,
  ckd_stage TEXT NOT NULL DEFAULT '3b',        -- '1','2','3a','3b','4','5'
  dialysis TEXT NOT NULL DEFAULT 'none',       -- 'none','hemodialysis','peritoneal'
  diabetes TEXT NOT NULL DEFAULT 'type1',      -- 'none','type1','type2'
  warn_fraction REAL NOT NULL DEFAULT 0.8,
  targets_json TEXT NOT NULL DEFAULT '{}',     -- {"potassium_mg": 2500, "protein_g": {"min": 42, "max": 56}, ...}
  dialysis_days_json TEXT NOT NULL DEFAULT '[]', -- v0.2: weekdays of dialysis sessions, 0=Mon .. 6=Sun, e.g. [0,2,4]
  week_start TEXT NOT NULL DEFAULT 'monday',   -- v0.2: 'monday' | 'sunday' (Plan view grid)
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS foods (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  brand TEXT,
  category TEXT,
  source TEXT NOT NULL,                        -- 'builtin','usda','custom'
  fdc_id INTEGER,
  serving_desc TEXT NOT NULL,                  -- "1 medium (118 g)"
  serving_g REAL NOT NULL,
  calories_kcal REAL, protein_g REAL, fat_g REAL, sat_fat_g REAL, carbs_g REAL, fiber_g REAL, sugar_g REAL,
  sodium_mg REAL, potassium_mg REAL, phosphorus_mg REAL, calcium_mg REAL, fluid_ml REAL,
  flags_json TEXT NOT NULL DEFAULT '[]',
  kidney_notes TEXT,
  hidden INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS foods_name ON foods(name);
CREATE UNIQUE INDEX IF NOT EXISTS foods_builtin_fdc ON foods(source, fdc_id) WHERE source='builtin';
CREATE TABLE IF NOT EXISTS log_entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL,                          -- 'YYYY-MM-DD' local date chosen by the client
  meal TEXT NOT NULL,                          -- 'breakfast','lunch','dinner','snack'
  food_id INTEGER NOT NULL REFERENCES foods(id),
  food_name TEXT NOT NULL,                     -- snapshot
  servings REAL NOT NULL,
  grams REAL,                                  -- optional, if the user entered weight
  note TEXT,
  status TEXT NOT NULL DEFAULT 'eaten',        -- v0.2: 'eaten' | 'planned'
  -- snapshot of nutrients for this entry (already multiplied by servings)
  calories_kcal REAL, protein_g REAL, fat_g REAL, sat_fat_g REAL, carbs_g REAL, fiber_g REAL, sugar_g REAL,
  sodium_mg REAL, potassium_mg REAL, phosphorus_mg REAL, calcium_mg REAL, fluid_ml REAL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS log_date ON log_entries(date);
CREATE TABLE IF NOT EXISTS meal_templates (   -- v0.2: saved meals
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  note TEXT,
  items_json TEXT NOT NULL,                    -- [{"food_id": 12, "servings": 1.5}, ...]
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);  -- e.g. foods_json_version, schema_version
```

**Migrations.** `CREATE TABLE IF NOT EXISTS` never adds columns to an existing
database. `app/db.py` keeps `meta.schema_version` and an ordered list of migration
steps; each step inspects `PRAGMA table_info(<table>)` and issues `ALTER TABLE ... ADD COLUMN`
only when the column is missing, so a v0.1 `kidney.db` upgrades in place on startup
and a fresh database gets the full schema. Never drop or rename columns.

Builtin foods are loaded from `data/foods.json` at startup (upsert by `fdc_id`
for `source='builtin'`; a `version` string in the JSON is stored in `meta` and the
import is skipped if unchanged). Fluid: `fluid_ml` is the water grams of the
serving for foods flagged `counts_as_fluid`, else 0.

## `data/foods.json` shape

```json
{
  "version": "2026-10-05.1",
  "source": "USDA FoodData Central, SR Legacy (April 2018 release) ...",
  "foods": [
    {
      "fdc_id": 173944,
      "name": "Banana, raw",
      "category": "Fruits",
      "serving_desc": "1 medium (118 g)",
      "serving_g": 118,
      "nutrients": {"calories_kcal": 105, "protein_g": 1.29, "fat_g": 0.39, "sat_fat_g": 0.13,
                    "carbs_g": 26.95, "fiber_g": 3.1, "sugar_g": 14.43, "sodium_mg": 1,
                    "potassium_mg": 422, "phosphorus_mg": 26, "calcium_mg": 6, "fluid_ml": 0},
      "flags": [],
      "kidney_notes": "High potassium; a renal dietitian usually suggests apples, berries or grapes instead."
    }
  ]
}
```

Categories (exact strings): `Fruits`, `Vegetables`, `Grains & Breads`,
`Dairy & Alternatives`, `Meat, Poultry & Eggs`, `Fish & Seafood`, `Legumes, Nuts & Seeds`,
`Beverages`, `Sweets & Snacks`, `Condiments & Sauces`, `Prepared & Fast Food`, `Diabetes supplies`.

## HTTP API (all JSON, prefix `/api`)

Errors: `{"detail": "message"}` with 400/404/409/503.

v0.3 request rules (`app/security.py`, note 01 §5.5 and §10, note 07 §4.8): an unknown `Host` is
`400 {"detail": "Unknown host"}` (localhost, IP literals, the `PUBLIC_URL` host and `ALLOWED_HOSTS`
pass); every unsafe `/api` request (POST/PUT/PATCH/DELETE) must send `X-Requested-With:
kidney-health` and a same-origin `Origin`/`Sec-Fetch-Site`, and cross-site or same-site `/api`
reads are refused, all with `403` (one exception: a top-level `GET` navigation to exactly `/api/auth/oidc/callback`,
`security.PROVIDER_RETURN_RE`, a sign-in provider's way back; "Sign-in with a provider" below); bodies over `MAX_BODY_BYTES` are `413`; `/api` responses are
`Cache-Control: no-store`; `/docs` and `/openapi.json` exist only with `ENABLE_API_DOCS=true` (the checked-in
`docs/api/openapi.json` needs neither: "The API document and `GET /api/meta`" below). The one
bearer-only paths, exactly `/mcp`, `/push/v1/body`, `/push/v1/check` and `/push/v1/sync` (`security.BEARER_PATHS`, "Assistant MCP server" and "Device tokens
and `/push/v1`" below), skip the cookie checks (`X-Requested-With`, `Sec-Fetch-Site`: they never read a cookie) but answer
`403` to a foreign `Origin` on every method.

### Health
* `GET /healthz` → `{"status":"ok","foods": <count>}`
* `GET /api/meta` (signed in) → the versions, what this person can use now, the nutrient registry and the meal names; see "The API document
  and `GET /api/meta`" below.

### Profile
* `GET /api/profile/earlier-targets` → `{targets, saved_at}`, `POST` puts them back (`app/earlier_targets.py`): lost targets from the server's own copies
* `GET /api/profile` → Profile
* `PUT /api/profile` body ProfileUpdate (any subset of fields) → Profile
* `GET /api/profile/suggested-targets` → `{"targets": Targets, "notes": [string]}` computed
  from the stored profile (400 if weight missing); v0.3 adds `rules`, `derived`, `missing_inputs`,
  `alerts` and the 422 refusals ("M2 API: targets and labs")

```json
Profile = {
  "id": 1, "name": "", "weight_kg": 70, "height_cm": null,
  "ckd_stage": "3b", "dialysis": "none", "diabetes": "type1",
  "ckd_stage_chosen": true, "diabetes_chosen": true,   // v0.3.1, schema step 8: false = "Not chosen yet"
  "warn_fraction": 0.8,
  "about_tolerance_pct": 0,   // v0.3.1, schema step 9: 0–10 % above an "about" target still on target
  "dialysis_days": [0, 2, 4],          // v0.2, weekdays 0=Mon..6=Sun; [] when not on hemodialysis
  "week_start": "monday",              // v0.2
  "targets": {
    "calories_kcal": 2100, "protein_g": {"min": 42, "max": 56}, "carbs_g": 236,
    "carbs_per_meal_g": 60, "sodium_mg": 2000, "potassium_mg": 2500,
    "phosphorus_mg": 900, "calcium_mg": 1000, "fluid_ml": null
  },
  "updated_at": "2026-10-05T12:00:00Z"
}
```
Every target may be a number, `{"min","max"}`, or `null` (= not tracked).

### Foods
* `GET /api/foods?q=<text>&category=<cat>&source=<src>&limit=25` → `{"foods":[Food]}`;
  with empty `q` returns most recently logged foods first (then alphabetical).
  Search: case-insensitive substring over `name` and `brand`; every whitespace-separated
  word must match; exact-prefix matches rank first. `q` is at most 200 characters (400 otherwise)
  and only the first 10 words are matched.
* `GET /api/foods/categories` → `{"categories":[string]}`
* `GET /api/foods/builtin` → `{"foods":[Food]}`: every builtin food that is not hidden, in id order, the same for
  everyone, with `ETag: "<data/foods.json version>-<hash of the answer>"`; `If-None-Match` with it → **304** and no
  body (note 02 §6 item 9, R5). Matched before `/api/foods/{id}`. `/api` stays `Cache-Control: no-store`: the device
  keeps the list and its ETag in its own storage (`js/offline.js`)
* `GET /api/foods/{id}` → Food
* `POST /api/foods` body FoodCreate → Food (source forced to `custom`)
* `PUT /api/foods/{id}` body FoodCreate → Food (409 if source is `builtin`; copy instead)
* `POST /api/foods/{id}/copy` → Food (new custom copy of a builtin, editable)
* `DELETE /api/foods/{id}` → 204 (409 if `builtin`; if referenced by log entries set `hidden=1` instead and still return 204)
* `GET /api/foods/usda/search?q=` → `{"foods":[{"fdc_id","description","data_type","brand","category"}]}`;
  503 `{"detail":"USDA_API_KEY not configured"}` if no key. Uses `https://api.nal.usda.gov/fdc/v1/foods/search`.
* `POST /api/foods/usda/import` body `{"fdc_id": 173944}` → Food (source `usda`, serving 100 g unless
  the USDA record supplies a household portion; nutrients mapped by USDA nutrient numbers:
  208/1008 kcal, 203/1003 protein, 204/1004 fat, 606/1258 sat fat, 205/1005 carbs, 291/1079 fiber,
  269/2000 sugar, 307/1093 sodium, 306/1092 potassium, 305/1091 phosphorus, 301/1087 calcium, 255/1051 water).
  Shared USDA upserts reserve a write lock before looking up the FDC id, so simultaneous imports reuse one row. The helper
  starts a write transaction only when the caller has none and never commits a surrounding assistant save.

```json
Food = {
  "id": 12, "name": "Banana, raw", "brand": null, "category": "Fruits", "source": "builtin",
  "fdc_id": 173944, "serving_desc": "1 medium (118 g)", "serving_g": 118,
  "nutrients": { ...all 12 keys, numbers or null... },
  "flags": [], "kidney_notes": "...", "hidden": false,
  "warnings": [ {"nutrient": "potassium_mg", "level": "high", "value": 422, "message": "High potassium: 422 mg per serving"} ],
  "kidney_rating": "red"
}
FoodCreate = { "name", "brand"?, "category"?, "serving_desc", "serving_g", "nutrients": {...subset...}, "flags"?: [], "kidney_notes"? }
```

v0.3 adds `source: "off"`, the `Food` fields `gtin`, `source_url`, `source_license`, `quality`, `additives`,
`ingredients_text`, and `gtin` / `ingredients_text` on `FoodCreate` and `POST /api/log/quick` ("M2 API: barcode").

### Log
* `GET /api/log?date=YYYY-MM-DD` → DaySummary
* `POST /api/log` body `{"date","meal","food_id","servings"?,"grams"?,"note"?}`
  (`servings` default 1; if `grams` given, servings = grams / serving_g) → Entry (201)
* `PUT /api/log/{id}` body any of `meal`, `servings`, `grams`, `note`, `date` → Entry (recomputes snapshot from the food;
  an entry that was logged by weight keeps its grams and re-derives servings from the food's *current* `serving_g`
  unless the body sets `servings`, so grams and servings always agree, as with copy-day). Optional header
  `If-Match: "<version>"`: a version that is not the entry's now answers **412** and changes nothing ("Offline edits and
  deletes" below)
* `DELETE /api/log/{id}` → 204; the same optional `If-Match`
* `POST /api/log/quick` body `{"date","meal","name","serving_desc"?,"serving_g"?,"nutrients":{...},"servings"?,"flags"?}`
  → Entry; creates a `custom` food then logs it.
* `GET /api/log/range?start=YYYY-MM-DD&end=YYYY-MM-DD` → `{"days":[{"date", "totals": {...}, "status": {...}}]}` (one item per day, including empty days; each `status` uses that day's own targets, `activity.targets_by_day`; `targets` holds the usual ones)
* `GET /api/log/export.csv?start=&end=` → CSV, one row per entry, all nutrient columns

```json
Entry = { "id": 5, "date": "2026-10-05", "meal": "breakfast", "food_id": 12, "food_name": "Banana, raw",
          "servings": 1, "grams": null, "note": null, "nutrients": {...multiplied...},
          "warnings": [...per-serving-style warnings evaluated on this entry's totals...],
          "kidney_rating": "red", "created_at": "...", "updated_at": "...",
          "version": "9f3a0c5d1e7b2468" }   // v0.4: a hash of the stored content; see "Offline edits and deletes"

DaySummary = {
  "date": "2026-10-05",
  "entries": [Entry],                       // ordered by meal (breakfast, lunch, dinner, snack) then created_at
  "totals": { ...12 nutrient keys... },
  "targets": Profile.targets,
  "status": { "potassium_mg": {"value": 1800, "target": 2500, "fraction": 0.72, "level": "ok"},
              "protein_g":    {"value": 40, "target": 56, "min": 42, "fraction": 0.71, "level": "ok"}, ... },
  "meals": { "breakfast": {"carbs_g": 45, "protein_g": 12, ... all keys ...}, "lunch": {...}, "dinner": {...}, "snack": {...} },
  "alerts": [ {"level": "caution"|"over", "nutrient": "potassium_mg", "message": "Potassium is at 85 % of today's limit (2125 / 2500 mg)"} ],
  "carb_tolerance_g": 10,   // v0.3.1: the person's guidance.carb_tolerance_g, used by the per-meal alerts
  "pattern_alerts": [ {"level": "over"|"caution", "nutrient": "potassium_mg",
                       "kind": "recent_days"|"interdialytic"|"weekly_average", "message": "..."} ]   // v0.3.1
}
```

**Running high (v0.3.1, `periods.pattern_alerts`).** `DaySummary` and each `/api/log/range` day carry
`pattern_alerts`, warnings that join the last few days with what is planned, for today and later days with
planned entries only, and only for a nutrient the plan adds. Each day stands for what was eaten before today
and for eaten + planned from today on (`log.pattern_inputs`; past plans never eaten do not count).
`recent_days` (level `over`): potassium, sodium or fluid over the limit with the plan, and over on at least 2
of the 3 days before. `interdialytic` (level `over`, hemodialysis with dialysis days set, instead of
`recent_days`): the interval's total with the plan over the limit × its days (a dialysis day itself is left to
its own alert). `weekly_average` (level `caution`): the average of the logged days among the last 7 (at least
3), with the plan, over the phosphorus or protein target (an "about" target with its tolerance). Messages name
up to 2 planned foods adding the most, summed per food name, never a low treatment. Every number compared is
the person's own target; the day counts are display rules marked for review in `handbook/REVIEW.md`. Twin:
`js/mock/log.js` (`patternAlerts`, `patternInputs`), compared by `tests/test_running_high.py`. Today shows them
first in the planned block; the Plan week marks the day ("Running high: potassium").

**Kidney-only profile (v0.3.1, part 1).** With `diabetes` "none" a meal has no carbohydrate goal:
`log.has_meal_carb_goals` is false, so `day_figures` sends no per-meal carbohydrate alert, eaten or planned (the
twin in `js/mock/log.js` does the same; `tests/test_kidney_only.py`). Today draws no carbohydrate line or
planned-carbs badge in the meal headers, Settings → Meal guidance explains instead of showing the
carbohydrate tolerance and the carbs taken for a low, and Profile hides the per-meal and per-snack carbohydrate
targets and names no carbohydrate per meal in the suggestion (every value is kept and saved unchanged). The day's carbohydrate is judged
like any nutrient. Before a diabetes type is chosen the app uses type 1, so the meal goals stay. The "Not
medical advice" note follows the profile too (part 2): Profile's note below the form hides its insulin clause
(`#pf-disclaimer-diabetes`) with the form's diabetes select, and Settings → About words the sentence from the
saved profile. **The AI prompts follow the profile too (part 3, `PROMPT_VERSION` 2026-10-15.3, now 2026-10-15.4 with the lab report task line; "Prompts, answers and the guard" below).** Still to do (ROADMAP): the owner's live golden-set run for the current version and the handbook framing.

**Tolerances (v0.3.1).** A meal's carbohydrate alert fires only when the meal is more than the person's
carbohydrate tolerance (`guidance.carb_tolerance_g`, 5–20 g, default 10; Smart et al. 2009/2012, note 06 F4,
the number meal guidance already uses) above its goal: "Dinner carbohydrate is more than 10 g over the
per-meal goal: 75 / 60 g". Carbohydrate of entries that treated a low (`purpose = "hypo"`) is left out of the
meal's goal, because treating a low is never warned against; it still counts in every total, and an alert that
fires anyway says "(not counting 15 g used to treat a low)". The day's carbohydrate and sugar alerts leave it out too (`log.LOW_KEYS`),
eaten and planned; potassium, phosphorus, sodium and fluid from the same entries count as usual. An "about" target (minimum = maximum once rounded,
such as protein "about 56 g") is `over` only above `Profile.about_tolerance_pct` (0–10 %, default 0 = the
number itself), in the day status, the projected status and the period summary (`level`, `days_over`); its
alerts name it "today's target". Limits and real ranges keep their line. `nutrients.over_at` /
`carb_tolerance` and their twins in `js/engine/rules.js` (`overAt`, `carbTolerance`) implement it;
`tests/test_tolerance.py` compares the server and the demo.

### Auth (optional)
*v0.2 only; replaced in v0.3 by accounts (see "M1 API" at the end of this file). `APP_PASSWORD`
is now imported once as the first admin's password and HTTP Basic is no longer accepted.*
If `APP_PASSWORD` is set, every route (including static) **except `GET /healthz`**
requires HTTP Basic auth with any username and that password (constant-time compare,
realm `kidney-health`). `/healthz` stays open so container and Kubernetes probes work;
it exposes only the food count. Otherwise no auth (LAN use behind a reverse proxy).

### Validation errors
Request validation failures return **400** with `{"detail": "<message>", "errors": [...]}`
(not FastAPI's default 422), so every error has the `detail` string shape above. `errors`
carries only `type`, `loc` and `msg`: since v0.3 the offending `input` (and `ctx`) is **never**
echoed, because it could be a password, API key or setup code (note 07 §9 N4). The OpenAPI document says the same
(`400`, shared `ValidationProblem`; FastAPI's own 422 is removed from it).

### Numeric bounds (`app/models.py`)
Every numeric request field rejects the JSON literals `NaN` / `Infinity` and has a ceiling, so
no stored snapshot can be infinite and no read can fail on one: `servings` ≤ 1000, `grams` ≤
100 000, `serving_g` 0.1–100 000, apply `scale` ≤ 100, nutrient values and targets ≤ 1 000 000,
ids ≤ 2⁶³ − 1 (a larger path or body id is a 404 / 400, never a 500). The status, alert and
period builders additionally treat a non-finite stored value as unknown (status `fraction`
`null`, level still `over` for +∞, no alert, 0 in period totals) and a non-finite target as
"not tracked", so a database written before these bounds existed stays readable.

## Frontend behaviour (app/static)

Mobile-first single page, five views switched client-side (no router library):

1. **Today** (default): date picker (prev/next day), the day's status bars for each
   targeted nutrient (color by level), per-meal sections with entries, each entry
   showing servings, carbs, K, P, Na and its kidney_rating dot; tap to edit servings /
   meal / delete. A prominent **meal carbohydrate total** for each meal (type 1), against
   `carbs_per_meal_g`; the snack against `carbs_per_snack_g` when set (Profile "Carbohydrate per
   snack"; the alerts too: `rules_kidney.meal_carb_alerts` says "over the snack goal").
   Alerts banner at top when any level is `caution`/`over`.
2. **Add food**: search box (debounced, `GET /api/foods?q=`), results show name, serving,
   kidney_rating dot and the key numbers; choosing one opens a sheet to pick meal,
   servings or grams, shows the warnings *before* saving. Buttons for "Quick add"
   (manual nutrients) and, when USDA is configured, "Search USDA". Only the newest search draws the list; when it fails, the
   list says "Could not search" with **Retry** under the new search's heading, in place of the old results
   (`tests/js/food_search_failed.test.mjs`). The USDA sheet shows only the
   answer to the newest search while it is open: an older search, or one from before the sheet was
   closed, is dropped, and an import that finishes after the sheet was closed says so in a toast
   without opening the entry sheet (`tests/js/usda_late_reply.test.mjs`).
   Each entry opening owns its serving-size reads, save/delete replies and offline-conflict navigation. Reopening never resets
   an outstanding write; the new draft stays editable with Save/Delete waiting. Submitted entry controls freeze while Close remains usable. Late metadata cannot alter a newer draft or unlock submitted fields. Quick add also keeps a
   reopened draft separate from the previous save and its field errors. Submitted writes may finish after closing; stale
   replies invalidate the day cache without closing the new draft or changing its view. Versions, untouched amounts and
   low-treatment purpose follow the existing offline rules.
3. **Trends**: last 14 days, one small inline-SVG bar chart per limited nutrient
   (K, P, Na, protein, carbs, fluid if set) with target line. Export CSV button.
4. **Profile & targets**: profile fields, targets editor, "Suggest targets" button
   (fills the form from `/api/profile/suggested-targets`, never auto-saves), warn_fraction,
   dialysis days (weekday checkboxes, shown when dialysis is hemodialysis), week start.
   Footer disclaimer: targets come from the person's nephrologist / renal dietitian.
5. **Plan** (v0.2): a 7-day grid starting at the profile's week start (7 columns on desktop,
   a vertical list of day cards on phones). Each day shows projected (eaten + planned) K, P, Na,
   protein, carbs and fluid (when targeted) as small chips colored by `projected_status` level,
   plus counts of planned/eaten items; tapping a day opens it in Today. Actions: "Copy day…"
   (POST /api/log/copy-day), "Plan a day…" and "Plan several days…" (1 to 60 days, design note 23; see the guidance
   frontend below), week navigation, a **Saved meals** section (list, create/edit/delete,
   "Add to a day" → POST /api/meals/{id}/apply with date + meal + status), and a **Shopping list**
   for the visible week (GET /api/plan/shopping) with checkboxes kept only in localStorage.

v0.2 changes to the other views:
* Today: planned entries render in their meal section with a dashed outline and a "planned"
  badge, are excluded from the meal's eaten totals but shown in a second line
  ("Planned: +32 g carbs"); each has a one-tap "Eaten" button (PUT status) and each meal has
  "Mark all eaten" (POST /api/log/mark-eaten) and "Save as meal" (POST /api/meals/from-log) and
  "Add saved meal". Status bars draw the projected total as a lighter extension of the bar with
  a marker, and `projected_alerts` show below the eaten alerts in a muted style
  ("If you eat what's planned…"). A compact **"Last 7 days"** strip at the bottom shows the
  average per logged day for K, P, Na, protein vs target (from GET /api/log/summary) so weekly
  trends are visible without leaving the page; when the profile is hemodialysis with dialysis
  days set, it also shows the "since last dialysis" accumulation for potassium and fluid.
* Add: an "Eaten / Planned" toggle in the entry sheet (default Eaten for today or past dates,
  Planned for future dates; the same two labels in the same order in every sheet that has the
  toggle). When Planned is selected the sheet is titled "Plan food" and its button reads
  "Plan for <meal>"; the toast after saving names the day when it is not today. The warnings
  block sits above the "For this amount" preview so it is visible on a phone without scrolling.
  A "Saved meals" shortcut list above the search results (`role="list"` of `role="listitem"`
  wrappers, each holding a plain `<button>`).
* Trends: the period-summary tag reads "weekly average" only for a 7-day range, otherwise
  "<n>-day average"; charts that cross a month boundary label the first bar of each month with
  the month name on a second axis line.
* Profile: "Suggest targets" first checks the form client-side (empty weight → "Enter your weight
  (kg) first…", weight or height differing from the saved profile → "Save profile first so the
  suggestion uses your weight and height") so the server's 400 is never shown; "Last saved" only
  appears once the profile holds a weight, height, name or target.
* Touch targets: on a coarse pointer or below 720 px every control (chips, segments, link
  buttons, checkboxes, `<summary>` toggles, saved-meal actions) is at least `--tap` (44 px) tall.
* Text size and keyboard: text sizes are in `rem` (the page is 16 px only when the browser's text size is the default), so
  the text follows the person's setting; at 200 % rows wrap and grids drop to fewer columns rather than scroll sideways.
  The page keeps `scroll-padding` for the sticky header and the phone tab bar, so a control reached with Tab is never under
  them. `tools/e2e/a11y.py` checks both, with names and contrast.
* Tab bar and page order: the phone tab bar is a size container (`tabbar`, `base.css`). Where its six words do not fit (200 %
  zoom is a 195 px window, or 200 % text) the tabs show only their icons, at least 24 px wide, and each word stays as the tab's
  name. `nav.tabs` comes after the header buttons in the page, so Tab reaches them first; from 720 px CSS `order` puts the
  tabs back after the app's name. Each screen has one `h1` (`sr-only` where the screen shows no title).
* Errors and announcements: a field error is tied to its field (`aria-invalid`, the message in `aria-describedby`): Profile and
  Labs through `KH.forms.fieldError`, the weight and blood pressure sheets through `showError(box, text, field)`. Live regions
  are written only when their text changes (the Today date, the Plan week); Sync now says one line in
  `#set-server-sync-live`; a new Ask answer is read once, by the conversation's `role="log"`.
* Field edges: the edge of a text field, select or textarea and the box of a hidden radio or checkbox (a row of choices,
  the weight's "when" boxes, the dialysis weekdays) use `--control-border` (`base.css`), at least 3:1 on `--bg`, `--surface`
  and `--surface-2` in both themes (WCAG 1.4.11). `--border` stays the light line of cards, lists and dividers.
  `tools/e2e/a11y.py` measures every edge in the browser, and the browser's own checkboxes and radios from their pixels;
  `tests/test_layout_ui.py` computes the same ratios from the tokens.
* Trends: a **Period summary** card at the top (same data as GET /api/log/summary for the
  selected range): per nutrient the average per logged day vs target with level color, days over,
  change vs the previous period, and the interdialytic block when applicable; the explanatory
  `notes` are shown once under the card.

Colors: green `#2e7d32`, yellow `#f9a825`, red `#c62828`, neutral grays; must pass
contrast on both light and dark (`prefers-color-scheme`). Fonts: system stack.
All strings in English. `fetch()` only to same-origin `/api/...`.

## v0.2 additions: meal planning and period summaries

### Why periods matter (drives the copy in the UI and `notes` in the API)
* Potassium, sodium and fluid act within the day: a day well over the limit is a risk on
  its own, there is no "banking" a low day against a high one. Between hemodialysis sessions
  they do accumulate until the next session, so for hemodialysis the app also totals them
  over the current interdialytic interval (the long weekend gap is the dangerous one).
* Phosphorus and protein are judged on the average over several days: serum phosphate and
  nutritional status reflect weeks of intake, so a weekly average above target matters more
  than one high day.
* Carbohydrate is counted per meal and per day for insulin; the weekly average is informational.

### Log entries gain `status`
* `POST /api/log` and `POST /api/log/quick` accept `"status": "eaten" | "planned"` (default `eaten`).
* `PUT /api/log/{id}` accepts `status`.
* `Entry` includes `"status"`.
* `POST /api/log/mark-eaten` body `{"date": "YYYY-MM-DD", "meal"?: Meal}` → `{"updated": n}`
  sets every planned entry of that day (or meal) to `eaten`.
* `POST /api/log/copy-day` body `{"from_date", "to_date", "meals"?: [Meal], "include"?: "all"|"eaten"|"planned" (default all), "status"?: "planned"|"eaten" (default planned)}`
  → `{"created": n, "entries": [Entry]}`; copies entries (snapshot recomputed from current foods) onto `to_date` with the given status. 400 if from_date == to_date.
* `POST /api/log/clear-planned` body `{"start", "end", "ids"?: [int] (1–2500)}` → `{"deleted": n}` (design note 23 §5): takes the
  planned food off `start`…`end` (at most `PLAN_DAYS_MAX` days, default 60; 400 for `end < start` or a longer range), or with
  `ids` only those entries (the Undo after "Add to plan"). Without `ids` it is a reset: every planned food of the days goes,
  also food planned by hand. Eaten food is never touched and a planned low treatment (`purpose: "hypo"`) stays. An id
  that is not one of the person's entries is 404 and nothing is deleted; one of theirs that is eaten, a low treatment or
  outside the range is left alone.

### DaySummary gains projection fields
```json
DaySummary += {
  "totals": {...eaten only...},
  "planned_totals": {...planned only...},
  "projected_totals": {...eaten + planned...},
  "status": {...on eaten totals...},
  "projected_status": {...same shape, on projected totals...},
  "meals": { "breakfast": {...eaten totals...}, ... },
  "planned_meals": { "breakfast": {...planned totals...}, ... },
  "alerts": [...on eaten...],
  "projected_alerts": [ {"level": "caution"|"over", "nutrient": "potassium_mg", "message": "If you eat what's planned, potassium reaches 104 % of today's limit (2600 / 2500 mg)"} ],
  "counts": {"eaten": 5, "planned": 2}
}
```
`entries` still contains both statuses, ordered by meal, then status (`eaten` before `planned`), then created_at.

### Range gains planned/projected per day
`GET /api/log/range` items become
`{"date", "totals", "planned_totals", "projected_totals", "status", "projected_status", "counts": {"eaten", "planned"}}`.

### Period summary
`GET /api/log/summary?start=YYYY-MM-DD&end=YYYY-MM-DD` (default: the 7 days ending today; max 366 days)
```json
PeriodSummary = {
  "start": "2026-09-29", "end": "2026-10-05", "days": 7,
  "logged_days": 5,                               // days with at least one eaten entry
  "nutrients": {
    "potassium_mg": {
      "role": "limit", "target": 2500,            // target: max for limits/ranges, goal for goals, null → key omitted
      "total": 11200, "average": 2240,            // average per LOGGED day (null when logged_days == 0)
      "fraction": 0.9, "level": "caution",        // average vs target with the profile's warn_fraction
      "days_over": 1, "max_day": {"date": "2026-10-03", "value": 3100},
      "previous_average": 2400, "change_pct": -6.7, // the same-length period immediately before; null when no data
      "assessment": "daily"                        // "daily" (K, Na, fluid, carbs) or "weekly_average" (P, protein, calories, calcium)
    }, ...
  },
  "goals": {                                      // targets with only a minimum (never "over")
    "fiber_g": {"target": 29, "average": 24, "fraction": 0.83, "days_reached": 2, "unknown_days": 0}
  },
  "interdialytic": null,                          // or, when dialysis == hemodialysis and dialysis_days non-empty:
  // { "since": "2026-10-03", "days": 3, "next": "2026-10-06",
  //   "nutrients": { "potassium_mg": {"total": 7200, "limit": 7500, "fraction": 0.96, "level": "caution"},
  //                  "sodium_mg": {...}, "fluid_ml": {...} } }
  "notes": ["Potassium, sodium and fluid are judged day by day ...", "Phosphorus and protein are judged on the weekly average ..."]
}
```
Interdialytic interval: `since` is the most recent dialysis weekday on or before `end`
(intake on a dialysis day counts toward the next session), `days = end - since + 1`,
`limit = per-day target × days`, `next` the next dialysis weekday after `end`.
Only eaten entries count. Include only nutrients that have a numeric target.

### Saved meals (templates), prefix `/api/meals`

The New/Edit, Add to a day, Save as meal and Copy day sheets keep replies attached to their opening. A late food
search cannot populate another draft; a completed save or deletion cannot close a newer sheet or navigate
to its earlier day. Submitted fields are disabled until the write answers, with Close and Cancel still available.
Reopening allows another draft, but the save button waits for the earlier write to finish, preventing a second
submission while its outcome is unknown. A failed write restores the submitted draft when it is still open.
* `GET /api/meals` → `{"meals": [MealTemplate]}` (alphabetical)
* `POST /api/meals` body `{"name", "note"?, "items": [{"food_id", "servings"}]}` → MealTemplate (201); 404 if a food id is unknown; 400 if items empty.
* `GET /api/meals/{id}` → MealTemplate; `PUT /api/meals/{id}` (same body) → MealTemplate; `DELETE /api/meals/{id}` → 204.
* `POST /api/meals/from-log` body `{"date", "meal", "name", "note"?}` → MealTemplate (201) built from that day's entries of that meal (both statuses); 400 if none.
* `POST /api/meals/{id}/apply` body `{"date", "meal", "status"?: "planned"|"eaten" (default planned), "scale"?: number > 0 (default 1)}` → `{"entries": [Entry]}` (201).

```json
MealTemplate = {
  "id": 3, "name": "Usual breakfast", "note": null,
  "items": [ {"food_id": 12, "food_name": "Egg white, cooked", "servings": 2, "serving_desc": "1 large (33 g)",
              "nutrients": {...scaled...}, "kidney_rating": "green", "hidden": false} ],
  "totals": {...12 keys...},
  "kidney_rating": "yellow",                      // worst item rating
  "servings_made": null, "steps": null, "source_url": null,   // a recipe (schema step 21, note 16 §5.1)
  "per_serving": {...12 keys...},                // totals ÷ servings_made (÷ 1 when null); null when no item lists it
  "unknown": {"phosphorus_mg": 1},               // how many items do not list a nutrient (only keys with a count)
  "created_at": "...", "updated_at": "..."
}
```
**Recipes** (note 16, schema step 21). `POST` and `PUT /api/meals` accept `servings_made` (> 0, ≤ 100), `steps` (at most 20
strings of at most 500 characters, trimmed, empty ones dropped, no control characters) and `source_url` (an `http` or `https`
link with a host and no password, at most 900 characters, never fetched; `""` is no link). A `PUT` that leaves one out keeps
the stored value, as for `meal_hint`; `null` clears it. The items of a recipe are for the whole pot: `apply` logs them times
`scale`, so one serving is `scale = 1 / servings_made`. What fits now (`context.load_saved_meals`, and the demo's twin) divides
each item by `servings_made`, so a recipe is judged and offered one serving at a time. Export and import carry the three fields;
`per_serving` and `unknown` are worked out again on read.
The **Add to a day** sheet asks for **Servings to add** for a recipe and starts at 1. It previews
that many recipe servings and sends the existing API multiplier `servings / servings_made`.
Ordinary saved meals retain **Scale** (1 = as saved). The API's whole-pot scale contract is unchanged.
The input limit also respects the API scale maximum for recipes whose Makes is less than 1.
The screens (Plan → saved meals): the editor has **Makes**, **Recipe
link** and **Cooking steps**; the list shows one serving's numbers for a recipe and hides a note equal to the old `save_recipe`
sentence; the New/Edit saved-meal preview also counts missing nutrients for its current ingredients,
showing **not listed** when none list the value and **≥** for partial totals. **Makes** scales known
amounts without changing missing counts; removing ingredients recalculates both.
**Fit to my targets** opens a sheet that calls `POST /api/guidance/fit-recipe` (default target: the recipe's `meal_hint`,
else the next meal today) and offers **Save as a new recipe** (`POST /api/meals`, name "<name> (fitted)", `servings_made` =
`servings_made ÷ serving_fraction` so one saved serving is the size that fits; when that is over 100 it is 100 and every amount is scaled down by the same factor instead) or **Replace this recipe** (`PUT`, after an inline
confirm with carbohydrate per serving before and after, with an Undo that `PUT`s the old body back).
Each Fit check and the carbohydrate confirmation show missing amounts as **not listed** and partial amounts with **≥** (a grey
`fit-unknown` row, never the green `fit-ok`), before and after each from their own `unknown`; a known zero stays 0.
Each write stays bound to the recipe and fit result that were confirmed. Undo stores the original
recipe id with its old body; a late Replace cannot attach Undo to a newly opened recipe. A late
copy save cannot close a newer Fit sheet or use its carbohydrate figures. Closing invalidates pending
fit reads, and changing the fit target dismisses any older Replace question. The demo answers the route
with `engine/guidance/recipes.js`, the twin of `app/guidance/recipes.py`, checked by the `fit_recipe` cases of
`tests/data/guidance_vectors.json`. **AI recipes** (note 16 phase 3, optional): when `GET /api/ai/status` says `features.recipes`,
Plan shows **Suggest recipes with AI** and the fit sheet **Rework with AI**; both open the AI sheet (`KH.ai.openRecipes` in
`js/views/ai.js`), which calls `POST /api/ai/recipes` through the consent flow of the feature `recipes` and shows each card with
**Save recipe** (`POST /api/meals` with the card's `body`, once), **Add to plan** (one serving as planned entries through
`POST /api/log/batch`) and **Dismiss**. The demo never offers them. AI idea and recipe screens discard old replies and errors
when their meal/date or recipe inputs change, or a newer request starts. Add actions keep the context of the request whose
answer was shown; an answer checked for one meal must not appear as checked for another.
A food referenced by a template may be hidden later; keep the item, return `hidden: true`, and
`apply` still works (the entry snapshot comes from the stored food row).

### Shopping list
`GET /api/plan/shopping?start=&end=` → `{"items": [{"food_id", "food_name", "serving_desc", "servings", "grams", "days": 3}]}`
aggregating **planned** entries in the range by food (servings summed; `grams = servings × serving_g`), ordered by name.
The same list can be sent to the person's own list app (`/api/list-sync`, "Your own list app" below), or opened at Instacart
(`/api/instacart`, "Open the shopping list at Instacart" below).


## Conventions

* Timestamps ISO-8601 UTC with `Z`. Dates `YYYY-MM-DD` as provided by the client.
* Round nutrient numbers to 1 decimal in responses (mg values to integers).
* Food rows store per-serving nutrients at that same precision, and `serving_g` to 1 decimal
  (custom, USDA and builtin alike; `data/foods.json` is already rounded), so a client that scales
  a food's shown values gets the numbers and warnings the saved entry gets.
* `python -m pytest` must pass with no network.
* `uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers` runs the server (v0.3: the app applies
  `X-Forwarded-*` itself, only from `TRUSTED_PROXIES`, so uvicorn must not); `DATA_DIR` default
  `./data-local` when running outside a container (gitignored), `/data` in the image.

---

# v0.3 contract: accounts, security, PWA, guidance, AI, barcode, personalised targets, handbook

Written 2026-10-05 after the research round. Everything above still holds unless this
section changes it. **The research notes in `docs/dev/research/` are the normative
specifications**; this section only fixes the cross-cutting decisions, resolves conflicts
between notes, assigns file ownership, and fixes interface names so parallel builders do not
collide.

## Specs and precedence

| Area | Spec |
|---|---|
| Rootless, image, runtime flags, k8s, supply chain, app security middleware | `docs/dev/research/01-rootless-and-security.md` |
| Home-screen install (PWA), service worker, offline, HTTPS guide | `02-ios-pwa.md` |
| Barcode, Open Food Facts, USDA branded, label/plate photos | `03-barcode-and-photo.md` |
| Optional AI (OpenAI-compatible, Ollama, Hermes, OpenRouter, ...) | `04-optional-ai.md` |
| Personalised targets (age, sex, activity, labs, eGFR) | `05-personalized-targets.md` |
| Rule-based meal guidance | `06-meal-guidance.md` |
| Accounts, sessions, settings, secrets, audit, export | `07-accounts-settings-secrets.md` |
| Patient handbook site (`/learn`) | `08-handbook-site.md` |

When notes disagree, apply in this order: (1) this section; (2) the "Security review" and
"Fact-check" sections appended to a note override that note's earlier text; (3) note 07 for
anything about identity, settings or secrets; (4) note 01 for anything about headers, CSP,
proxies, the image and CI; (5) the note that owns the feature.

## Conflict resolutions and owner decisions

1. **Guidance lives in the package `app/guidance/`** (note 06 layout). Note 04's `app/guidance.py`
   means that package. AI lives in the package `app/ai/` (note 04 layout).
2. **Settings and secrets:** one registry (`app/settings_registry.py`, `app/settings_store.py`)
   and one credential resolver (`app/crypto.py`, `app/credentials.py`) from note 07. Notes 03, 04
   and 06 register their keys there; no other settings store. Env names follow note 07 and the
   security review: `AI_PRIVATE_HOSTS` (not `ALLOW_PRIVATE_AI_HOSTS`), `ALLOWED_HOSTS`,
   `PUBLIC_URL`, `TRUSTED_PROXIES`, `TRUSTED_PROXY_SECRET_FILE`.
3. **Identity interface (fixed names):** `app/auth/deps.py` exports `current_user`,
   `CurrentUser`, `require_admin`, `AdminUser`, `require_recent_auth`. `User` is a frozen
   dataclass in `app/auth/models.py` with at least `id: int`, `username: str`, `role:
   Literal["admin","user"]`, `status: str`, `display_name: str | None`. Every data router uses
   `dependencies=[Depends(current_user)]`, and every query takes `user.id` explicitly. Not found
   and not yours are both **404**.
4. **HTTP client:** move the whole app from `httpx` to **`httpx2`** (Starlette's TestClient now
   warns about `httpx`; note 04 F14). No `openai` SDK.
5. **New runtime dependency:** only `cryptography` (note 07 §4.2). Locks with hashes via
   `pip-compile --generate-hashes` (`requirements.in` → `requirements.lock`, same for dev).
   Install with `--require-hashes`. Dependabot cannot read or regenerate `*.lock` files (it handles
   only `.txt`/`.in` requirement files), so `.github/workflows/refresh-locks.yml` runs
   `scripts/lock.sh --upgrade` weekly with a 7-day cooldown (`PIP_UPLOADED_PRIOR_TO=P7D`) and opens a
   pull request; Dependabot's pip ecosystem covers only `/.github`.
6. **Base image:** Chainguard Python pinned by digest for `deploy/Containerfile`, plus
   `deploy/Containerfile.debian` as the fallback (note 01 §5.1). CI tests on **Python 3.12, 3.14 (the Debian
   fallback) and 3.15 (the image's Python at the time of writing)**. The app must stay compatible with 3.11+.
   The handbook build stage temporarily stays on a 3.14 digest (PyYAML has no cp315 wheel; wheels only, so
   the dev lock also leaves PyYAML out on 3.15 and the two YAML-reading test files skip there).
7. **Image tags:** pushes to `main` publish `:edge` and `:sha-<short>`; `v*` tags publish
   `:latest`, `:X.Y.Z`, `:X.Y`. Signing, SBOM and provenance per note 01 §5.4; attestation steps
   that need a public repo are gated on `github.event.repository.private == false`. *(M1 review:)*
   the repository variable `HOLD_LATEST=true` keeps `:latest` where it is on a `v*` tag. v0.2's
   Quadlet unit tracked `:latest` with `AutoUpdate=registry` and a shell `HealthCmd`, which loops
   (kill, restart) under the shell-less v0.3 image. **Owner decision (2026-10-06): no hold.**
   `:latest` moves to v0.3.0 when it is tagged and `HOLD_LATEST` stays unset; v0.2 hosts are
   protected by the upgrade warnings in CHANGELOG.md, README.md and docs/deployment.md (replace the
   v0.2 `.container` file with the v0.3 one before the update). The variable remains for a future
   release that needs a hold (`docs/maintainers.md`). **Owner decision (2026-10-31): releases tag
   themselves.** `.github/workflows/tag-release.yml` runs when a push to `main` changes `pyproject.toml`:
   if the version in it has no `v*` tag yet, it creates the GitHub release (the CHANGELOG section as notes,
   which also makes the tag) and starts `release.yml` on that tag with `workflow_dispatch` (a tag made by a
   workflow starts no workflow by itself). The gate is the pull request into `main` that changes the
   version; the signing identity stays `release.yml@refs/tags/vX.Y.Z`.
8. **Open Food Facts** is **off by default** (`food.off_enabled=false`); the admin turns it on in
   Settings, and the first-run setup screen offers a checkbox for it.
9. **`potassium_additive` flag** (note 03 R5): a **medium** warning ("contains a potassium
   additive; potassium not listed") when potassium is unknown; normal thresholds when it is
   listed. Marked for clinical review in the handbook's review list. Not a high warning.
10. **Protein for diabetes at G3a–G5 without dialysis: 0.8 g/kg floor** (note 05 fact-check H1).
    `docs/research/targets_by_stage.json`, `docs/diet-guide.md` and the v0.2 tests are updated to
    match; the old 0.6 lower bound remains only for `diabetes: none` with the supervision note.
11. **Handbook text licence:** CC BY-NC-SA 4.0 (code stays PolyForm Noncommercial 1.0.0). Every
    handbook page shows a "draft, not yet reviewed by a clinician" banner until a named reviewer
    signs it off in front matter.
12. **Links into the handbook** use `/learn/...` (not `/handbook/...`); note 08 §4.10 owns the slug
    list (`app/guidance/topics.py` reads it).
13. **Hermes:** the `hermes` AI preset is supported only against a dedicated tool-free Hermes
    Agent profile (note 04 F1 + security review); the app probes it and refuses otherwise. Users
    who only want a Hermes *model* use the `ollama` or `openrouter` presets.
14. **`AUTH_MODE` default `local`.** `APP_PASSWORD` is deprecated and imported once (note 07).
15. **Preview/demo mode remains a supported feature** (it powers the claude.ai preview and lets
    contributors try the UI without a server). Its twins of server logic must stay in parity
    (see "Frontend modules" below).

## Database migrations

Move schema evolution into `app/migrations/` with one module per step, applied in order by
`app/db.py` and recorded in `meta.schema_version`. Each step is idempotent (checks
`PRAGMA table_info` before `ALTER TABLE`). Fixed numbering so parallel builders do not collide:

| Step | Module | Owner (milestone) | Content |
|---|---|---|---|
| 1, 2 | `m001_base.py`, `m002_planning.py` | backend-core (M1) | v0.1 schema and v0.2 additions, moved verbatim from `db.py` |
| 3 | `m003_accounts.py` | backend-core (M1) | note 07 §4.4 schema v3 (users, sessions, invites, user_profiles, `user_id` columns + triggers, settings tables, secrets, audit, login throttling) + automatic `kidney.db.pre-v3.bak` |
| 4 | `m004_targets_labs.py` | targets (M2) | note 05 §4.6 (profile columns on `user_profiles`, `lab_results`) |
| 5 | `m005_guidance_log.py` | guidance (M2) | note 06 §4.11 (`log_entries.purpose`, `meal_templates.meal_hint`, food preferences) **and** note 02 R5 `log_entries.client_id` + unique index (offline outbox) |
| 6 | `m006_ai.py` | ai (M2) | note 04 (AI provider settings, usage/quota and audit tables with `ON DELETE CASCADE`) |
| 7 | `m007_barcode.py` | barcode (M2) | note 03 R6 (food `gtin`, `source='off'`, `barcode_cache`, attribution fields) |
| 8 | `m008_profile_chosen.py` | v0.3.1 | "Not chosen yet": `user_profiles.ckd_stage_set_at`, `diabetes_set_at` (`docs/dev/plans/v0.3.1.md` item 1) |
| 9 | `m009_about_tolerance.py` | v0.3.1 | `user_profiles.about_tolerance_pct` (`docs/dev/plans/v0.3.1.md` item 2) |
| 10 | `m010_api_tokens.py` | assistant step 1 | `api_tokens`: assistant access tokens, hashes only (`docs/dev/plans/assistant-step1.md` part A; "Assistant access tokens" below) |
| 11 | `m011_assistant_request_keys.py` | assistant step 1 | `assistant_request_keys`: the duplicate guard of `log_food` and `save_recipe`, hashes only ("Retries" under "Assistant MCP server" below) |
| 12 | `m012_ai_consent_chat.py` | assistant step 2 | `ai_consents.purpose` accepts `chat` (table rebuilt; `docs/dev/plans/assistant-step2.md`; "Ask chat" above) |
| 13 | `m013_assistant_ask_keys.py` | assistant step 2, part C | `assistant_ask_keys`: the duplicate guard of the Ask chat's saves, hashes only ("Saving from the chat" below) |
| 14 | `m014_ai_consent_voice.py` | assistant step 2, part B | `ai_consents.purpose` accepts `voice` (table rebuilt from its stored definition; "Voice input" below). |
| 15 | `m015_symptoms.py` | symptoms log | `symptoms`: a person's symptoms by date and severity, no list of keys in the table ("Symptoms log" below). |
| 16 | `m016_ai_consent_labs.py` | lab report photos | `ai_consents.purpose` accepts `labs` (table rebuilt from its stored definition; "Lab report photos" below). Needs step 15 in place (the numbering has no gaps). |
| 17 | `m017_food_preference_source.py` | food preferences | `food_preferences.source` (`person` or `ask`, back-filled `person`; `assistant` later, code only) and `updated_at` (back-filled `created_at`); `preference` takes `like`, `less`, `not_for_me`, `neutral`, still without a `CHECK` ("Food preferences" under "M2 API: guidance" below). |
| 18 | `m018_body_measurements.py` | weight and blood pressure | `weights` and `blood_pressures`: a person's weighings and readings by date, kilograms and mmHg, a `source_key` an import de-duplicates on, no `CHECK` on a context or a source ("Weight and blood pressure" below). |
| 19 | `m019_body_token.py` | phone push (note 12) | `weights.api_token_id` and `blood_pressures.api_token_id` (`REFERENCES api_tokens(id) ON DELETE SET NULL`, NULL for every earlier row) and two partial indexes `(user_id, api_token_id) WHERE api_token_id IS NOT NULL`; no `(user_id, date, time)` index (step 18's `(user_id, date)` serves the same-reading check) ("Device tokens and `/push/v1`" below). |
| 20 | `m020_ai_env_slots.py` | two AI providers from the environment | `ai_providers.env_slot` (`main` or `cloud`; the row locked today becomes `main`) and `ai_providers.upstream` (who a proxy forwards to, at most 60 characters); the one-locked-row unique index is replaced by one locked row per slot ("Environment providers: main and cloud" under "M2 API: AI and photos" below). |
| 21 | `m021_recipes.py` | recipes (note 16) | `meal_templates.servings_made` (REAL, > 0 and ≤ 100, NULL = a plain saved meal of one serving), `steps_json` (a JSON list of strings) and `source_url` (≤ 900 characters, never fetched). A note that is exactly the sentence `save_recipe` wrote (`Makes N serving(s).` with or without ` Source: <link>`) fills `servings_made` and `source_url`; the note itself is left alone and any other note leaves the columns NULL. |
| 22 | `m022_totp.py` | two-step sign-in (note 17) | `totp_factors` (one row per person who started or turned it on: `secret_enc` sealed with the keyring, purpose `totp`, owner the person; `key_id`; `enabled_at`, NULL until the first code; `last_step`, so each code works once) and `totp_recovery_codes` (`code_hash`, the 32-byte SHA-256 of a code, and `used_at`). Both `ON DELETE CASCADE`. Nobody has it on after the upgrade. |
| 24 | `m024_shares.py` | read-only sharing (note 19) | `shares`: a share link until it is accepted (`code_id`, the SHA-256 `verifier_hash`, `expires_at`), then a share (`grantee_user_id`, `accepted_at`; the link's fields cleared); `owner_user_id`, `areas` (a JSON list of `food`, `labs`, `body`, `symptoms`), `ended_at` and `ended_by` (`owner`, `grantee`, `admin`, `replaced`), `last_viewed_at`. `CHECK`s keep the two states apart and forbid sharing with yourself. `ON DELETE CASCADE` on both accounts. Nobody shares anything after the upgrade. |
| 25 | `m025_share_time_limit.py` | a share can end on a date (note 19 §11) | `shares.lasts_days` (1 to 365, or NULL: until stopped) and `shares.ends_at` (set on accept). Existing rows get NULL in both and last until stopped, as before. |
| 26 | `m026_oidc.py` | sign-in with a provider (note 24) | `oidc_links` (`user_id` `ON DELETE CASCADE`, `issuer`, `subject` (the `sub` claim, 1 to 255 characters), `email`, `created_at`, `last_used_at`; `UNIQUE (issuer, subject)` and `UNIQUE (user_id, issuer)`; no token is ever stored) and `sessions.signed_in_with` (`oidc` or NULL; NULL for every earlier session). Nobody is linked after the upgrade. |
| 27 | `m027_care_team.py` | the Care team (note 25 §4) | `shares.role` (`viewer` or `care_helper`, default `viewer`: every existing share becomes a Viewer), `shares.helper_changes` (JSON `{day, added, changed, removed}` or NULL), `log_entries.added_by_user_id` (`ON DELETE SET NULL`; set only when a Care helper adds a planned entry) and a new table `care_invites` (`owner_user_id`, `invitee_user_id` NULL when no active account had the name, `username` as typed, `areas`, `role`, `lasts_days`, `created_at`, `expires_at`, `answered_at`, `answer` (`accepted`, `declined`, `cancelled`, `replaced`), `share_id`; `ON DELETE CASCADE` on both accounts; never yourself). Nothing else changes. |
| 28 | `m028_test_accounts.py` | test accounts (note 26 §4) | `users.is_test_account` (0 or 1, default 0: every existing account is real), two triggers that refuse a row with `role = 'admin'` and `is_test_account = 1` (insert or update), and a new table `feedback` (`user_id` `ON DELETE SET NULL`, `username` kept as text, `screen`, `trying`, `happened`, `useful` (`yes`, `somewhat`, `no` or NULL), `unsafe`, `app_version`, `created_at`, `done_at`, `done_by`). Nothing else changes. |
| 29 | `m029_connected_devices.py` | connected devices (note 27 §3) | two new tables: `device_connections` (`user_id` `ON DELETE CASCADE`, `provider`, `external_user_id`, `tokens_enc` (access and refresh token sealed with the keyring, purpose `device:<provider>`, owner the person), `key_id`, `access_expires_at`, `scopes`, `status` (`active` or `needs_reconnect`), `sync_cursor`, `last_sync_at`, `last_success_at`, `last_error`, `next_sync_after`; `UNIQUE (user_id, provider)` and `UNIQUE (provider, external_user_id)`) and `device_imports` (the ledger: `user_id`, `provider`, `external_id`, `kind`, `row_id`, `imported_at`; primary key `(user_id, provider, external_id)`). Imported rows go into `weights` and `blood_pressures` with `source = 'withings'`. Nothing else changes. |
| 30 | `m030_activity.py` | Whoop, activity and recovery (note 28 §5) | three new tables: `activity_days` (`user_id` `ON DELETE CASCADE`, `date`, `source`, `source_key` (`whoop:cycle:<id>`), `kcal`, `strain`, `recovery_pct`, `resting_hr`, `hrv_ms`, `sleep_minutes`, `sleep_performance_pct`, `finished`, `started_at`; `UNIQUE (user_id, date, source)` and `UNIQUE (user_id, source_key)`), `activity_workouts` (`date`, `start_time`, `end_time`, `minutes`, `sport`, `kcal`, `strain`, `source`, `source_key` `whoop:workout:<uuid>`; `UNIQUE (user_id, source_key)`) and `activity_extra` (`user_id` primary key, `enabled`, `share_pct` 10–100, `ceiling_kcal` 50–3000 or NULL). `shares` and `care_invites` are rebuilt from their stored definitions with `json_array_length(areas) BETWEEN 1 AND 5` (the area `activity`); every row stays and the invite → share links are restored after `DROP TABLE shares` set them NULL. `BACKUP_BEFORE`. |
| 32 | `m032_list_sync.py` | your own list app (note 30 §4) | new table `list_sync` (`user_id` primary key `ON DELETE CASCADE`, `app`, `base_url`, `list_id`, `list_name`, `key_enc` (the person's key sealed, purpose `list-sync`), `key_id`, `last_test_at`, `last_test_error`, `last_sent_at`, `last_sent_count`, `created_at`, `updated_at`). No CHECK on `app`. Recipe import needs no table. |
| 31 | `m031_care_team_full.py` | the full Care team (note 29 §6) | `shares` and `care_invites` each gain four switches, `INTEGER NOT NULL DEFAULT 0 CHECK (… IN (0, 1))`: `may_plan`, `may_log`, `may_use_saved_meals`, `may_suggest`. When the columns are first added, a `care_helper` row gets `may_plan = 1`, so every share keeps its meaning. The `role` column of step 27 stays with its `CHECK`; the app writes it `care_helper` exactly when `may_plan` is on. New table `care_suggestions` (`share_id` `ON DELETE CASCADE`, `owner_user_id` and `from_user_id` `ON DELETE CASCADE`, never the same; `date`, `meal`, `items_json` a JSON list of 1 to 30, `note` at most 280 characters, `created_at`, `expires_at`, `answered_at`, `answer` (`accepted`, `declined`, `expired`, `ended`)). |
| 33 | `m033_ai_route_choice.py` | a person may choose the server's local or cloud AI (note 32) | `users.can_choose_ai` (`INTEGER NOT NULL DEFAULT 0 CHECK (… IN (0, 1))`): an admin's tick in Server administration → Users. Every existing account starts without it. The person's choices are the personal setting `ai.route_choice`, not a column. |
| 34 | `m034_reset_email.py` | password reset by email (note 34) | `users.email` (TEXT, NULL, at most 320 characters, stored lower case) and `users.email_confirmed_at`; unique index `users_email_confirmed` on `email` for confirmed addresses only (an address typed but not confirmed blocks nobody); `email_tokens` (id, user_id `ON DELETE CASCADE`, the address it was sent to, SHA-256 of the verifier, 24 h, single use): the confirmation links, in their own table because `auth_tokens.purpose` has a CHECK. Every existing account starts without an address. |
| 35 | `m035_reminders.py` | reminders by phone notification (note 35) | two new tables, both `user_id` `ON DELETE CASCADE`: `push_subscriptions` (`endpoint` UNIQUE, `p256dh`, `auth` (base64url), `user_agent`, `created_at`, `last_ok_at`, `last_error`) and `reminders` (`kind` CHECK `log_meal`, `plan_tomorrow` or `weigh_in`; `meal` CHECK the four meals or NULL; `time_local` `HH:MM`; `days` bitmask 1–127, bit 0 Monday; `time_zone` (IANA, `''` = the server's time); `enabled`; `created_at`; `last_sent_on`). Nothing else changes. |
| 36 | `m036_care_notes.py` | notes from the Care team (note 37 §8) | `shares` and `care_invites` each gain `may_note` (`INTEGER NOT NULL DEFAULT 0 CHECK (… IN (0, 1))`); every existing share starts with it off and the `role` column stays (a Clinician is stored `viewer`). `shares.view_hours` (TEXT, JSON `{hour, areas, last}`): the hourly look rows of a share with notes on (note 37 §6), a counter like `helper_changes`. New table `care_notes` (`owner_user_id` `ON DELETE CASCADE`; `author_user_id` and `share_id` `ON DELETE SET NULL`, so the person keeps a note when the author's account goes; `author_name`; `area` one of the five or NULL; `about_date`; `body` 1 to 1,000 characters; `version`, `created_at`, `edited_at`, `read_at`; never the same person on both sides; an edit never after the read). Indexes on the owner, the share and the author. It does not use step 35's tables, so it runs the same after 34 or 35. |
| 37 | `m037_app_sync.py` | the iPhone app sends to a server (note 38 §5.5, step 4) | New table `app_sync_rows`: one receipt for each row the iPhone app sent with an app token (`POST /push/v1/sync`). `user_id` `ON DELETE CASCADE`; `api_token_id` `ON DELETE SET NULL` (a purged token keeps its receipts); `kind` CHECK `food`, `entry`, `lab`, `symptom`, `weight` or `reading`; `client_id` (36 characters, the phone's UUID); `row_id` (the row in that kind's table; no foreign key, and every one of those tables uses `AUTOINCREMENT`, so an id is never reused); `added` CHECK 0 or 1 (1: this token added the row; 0: it was already here); `created_at`. `UNIQUE (user_id, kind, client_id)`. Indexes on `(api_token_id, created_at)` and `(user_id, kind, row_id)`. Nothing else changes; not in the export ("Device tokens and `/push/v1`" below). |
| 38 | `m038_change_feed.py` | the iPhone app syncs both ways (note 39 §8.2, §8.4, step 5) | `client_id` on `foods` (owned rows), `meal_templates`, `lab_results`, `symptoms`, `weights` and `blood_pressures`, unique per person; tables `sync_changes` and `sync_purged` and their triggers ("The change feed" below). |
| 39 | `m039_log_food_index.py` | faster food search (perf) | Index `log_user_food_created` on `log_entries(user_id, food_id, created_at)`, so food search's "last logged" order reads the index alone instead of the whole log. No table or value changes; on a large log the first start takes a moment to build it. |
| 23 | `m023_passkeys.py` | passkeys (note 18) | `passkeys` (one row per passkey: `credential_id` BLOB, unique, 1 to 1,023 bytes; `public_key`, the COSE key as sent; `alg`; `user_handle`, 32 random bytes shared by one person's passkeys; `sign_count`; `name`; `backed_up`; `created_at`; `last_used_at`). `ON DELETE CASCADE`. Nothing is sealed: a public key is not a secret. Nobody has a passkey after the upgrade. |
| 64 | `m064_note_replies.py` | replies to notes and note alerts (note 37 §11) | `care_notes` is rebuilt with `reply_to` (the note a reply answers, `ON DELETE CASCADE`); a reply's author is its owner, a note's never is. New table `note_alerts`, one row per person who chose: `email` and `push` (0/1), and for each the next time it may go out and the last time it looked. |
| 65 | `m065_swap_suggestions.py` | a food swap as a suggestion | `care_suggestions.swap_json`: `{entry_id, food_id, name, servings, serving_desc}` of the planned food a swap would replace, NULL for a meal. |

## Backend file ownership

| Milestone / owner | Files |
|---|---|
| M1 backend-core | `app/config.py`, `app/db.py`, `app/migrations/**` (steps 1–3), `app/security.py`, `app/auth/**`, `app/settings_registry.py`, `app/settings_store.py`, `app/crypto.py`, `app/credentials.py`, `app/audit.py`, `app/account.py` (export/delete), `app/admin.py` (CLI), `app/healthcheck.py`, `app/pwa.py` (note 02 R6: `/sw.js`, manifest/icon headers), `app/main.py`, `app/models.py`, user scoping edits in `app/foods.py`, `app/log.py`, `app/meals.py`, `app/profile.py`, `app/periods.py`; `requirements*.in/.lock`, `pyproject.toml`, `scripts/lock.sh`; `tests/**` except frontend-owned tests |
| M1 deploy | `deploy/**`, `.github/**`, `.hadolint.yaml`, `.dockerignore`, `scripts/verify-image.sh`, `SECURITY.md`, `docs/security.md`, `docs/https.md`, `docs/deployment.md`, `docs/network-allowlist.md` |
| M1 frontend | `app/static/**`, `scripts/build_preview.py`, `scripts/build_icons.py`, `requirements-tools.txt`, `tests/test_preview_build.py`, `tests/js/**`, `docs/install-on-your-phone.md` |
| Handbook (parallel) | `handbook/**`, `scripts/build_handbook.py`, `tests/test_handbook_content.py` |
| M2 targets | `app/targets.py`, `app/target_rules.py`, `app/kidney_function.py`, `app/units.py`, `app/labs.py`, `app/migrations/m004_*`, `suggest_targets` wrapper in `app/rules_kidney.py`, profile fields in `app/profile.py`, `docs/research/targets_by_stage.json`, `docs/diet-guide.md`, its tests |
| M2 guidance | `app/guidance/**`, `data/combos.json`, `app/migrations/m005_*`, `POST /api/log/batch` + `purpose`/`client_id` handling in `app/log.py`, `scripts/bench_guidance.py`, `docs/guidance.md`, `tests/guidance/**` |
| M2 ai | `app/ai/**`, `app/vision.py`, `app/imagecheck.py` (photo routes and checks, moved here from barcode-vision so all AI-dependent code is together), `app/migrations/m006_*`, `app/migrations/m020_*`, AI settings keys, `docs/ai.md`, the "Photos" section of `docs/barcode-and-photos.md`, `deploy/compose.ai-ollama.yaml`, `scripts/ai_eval.py`, `docs/dev/ai-eval/`, its tests and fixtures (`tests/test_ai_*.py`, `tests/test_vision_api.py`, `tests/test_imagecheck.py`, `tests/ai_golden/`, `tests/fixtures/ai/`) |
| M2 barcode | `app/gtin.py`, `app/additives.py`, `app/off.py`, `app/barcode.py`, `app/migrations/m007_*`, barcode/source fields in `app/foods.py`, flag + warning rule in `app/rules_kidney.py`, `docs/barcode-and-photos.md` (except "Photos"), their tests and fixtures |
| Symptoms | `app/symptoms.py`, `app/migrations/m015_*`, `SymptomCreate` and the other `Symptom*` models in `app/models.py`, `symptoms` in `app/account.py` and `app/data_import.py`, `js/engine/symptoms.js`, `js/mock/symptoms.js`, `js/views/symptoms.js`, `css/symptoms.css`, `tests/data/gen_symptoms_vectors.py`, `tests/data/symptoms_vectors.json`, `tools/e2e/symptoms.py` |
| Weight and blood pressure | `app/body.py` (router, pure functions, `RED_FLAGS`), `app/migrations/m018_*`, the `Weight*`, `BloodPressure*` and `Body*` models in `app/models.py`, `weights` and `blood_pressures` in `app/account.py` and `app/data_import.py`, the `user.units.weight`, `body.weight_alarm` and `body.bp_goal` keys (`WeightAlarm`, `BpGoal`) in `app/settings_registry.py`, the `body_batch` limit in `app/auth/ratelimit.py`, `js/engine/body.js`, `js/mock/body.js` (and the sample data in `js/mock/seed.js`), the `body*` helpers in `js/core.js`, `tests/test_body*.py`, `tests/test_migration_m018.py`, `tests/data/gen_body_vectors.py`, `docs/body.md`; Part B, the screens: `js/engine/body_ui.js` (`KH.bodyUi`), `js/views/body.js` (`KH.body`: Today, the sheets, the Settings section, the Profile hints), `js/views/body_trends.js` (`KH.bodyTrends`), `css/body.css`, the cards, sheets and `#set-body` in `index.html`, the body section of `js/engine/visitprep.js` and `js/views/visit.js`, `handbook/docs/app/weight-and-blood-pressure.md`, `tests/test_body_ui*.py`, `tests/js/body_ui_runner.mjs`, `tools/e2e/body.py` |
| Offline edits and deletes | `entry_version`, `version_matches`, `require_current_version` and the `If-Match` handling of `PUT` / `DELETE /api/log/{id}` in `app/log.py`, `Entry.version` in `app/models.py`, `entry_fields` in `app/account.py` (the export has no `version`), `version` accepted by `app/data_import.py`, the edit and delete items of the outbox in `js/offline.js`, `intercept` / `onConflict` / `ifMatch` in `js/core.js`, the editable waiting entries in `js/views/today.js` and `js/views/add.js`, the conflict card in `css/device.css`, `entryVersion` / `versionMatches` and the 412 in `js/mock/log.js` (`header` in `js/mock/core.js`), `tests/test_log_if_match.py`, `tests/test_entry_version_vectors.py`, `tests/test_offline_edits_ui.py`, `tests/data/gen_entry_version_vectors.py`, `tests/data/entry_version_vectors.json`, `tests/js/outbox_changes.mjs`, `tests/js/outbox_inflight.test.mjs` with `tests/test_outbox_inflight.py` (changes made while a send is on its way), the `changes` section and steps 5b to 5d of the `outbox` section of `tools/e2e/device.py` |
| Keep my data in this browser (demo) | `app/static/js/mock/persist.js`, `mock/export.js`, `mock/import.js`, `js/views/demo_local.js`, `css/demo-local.css`, `#sheet-demo-local` and the banner button in `index.html`, `seed` and `onWrite` in `js/mock/core.js`, `FdcId` in `app/data_import.py`, `tests/data/gen_import_vectors.py`, `tests/data/import_vectors.json`, `tests/js/fake_idb.mjs`, `tests/js/demo_local_storage.mjs`, `tests/test_demo_local_ui.py`, `tests/test_demo_local_storage.py`, `tests/test_import_vectors.py`, `tools/e2e/demo_local.py`, `docs/demo.md` |
| Visit prep | `js/engine/visitprep.js`, `js/views/visit.js`, `css/visit.css`, the `#view-visit` section and the Trends link in `index.html`, `visit` in `VIEWS` (`js/core.js`), `KH.symptoms.flagEl`, `tests/test_visit_prep_*.py`, `tests/js/visitprep_runner.mjs`, `tools/e2e/visitprep.py` (no route, no table, no server code) |
| Assistant step 1 | `app/auth/api_tokens.py` (tokens, `/api/me/tokens`, the bearer dependency), `app/migrations/m010_*` and `m011_*`, the `assistant.enabled` key, Settings → Assistant access in `js/views/settings.js`, `app/mcp/**` (the MCP server, part B; `log_food` and `save_recipe`, part C) with `log.day_summary`, `log.insert_logged`, `foods.usda_search_records`, `foods.add_usda_food` and `security.BEARER_PATHS`, `docs/assistant.md`, `tests/test_api_tokens.py`, `tests/test_migration_m010.py`, `tests/test_migration_m011.py`, `tests/test_mcp.py`, `tests/test_mcp_write.py`, `tools/e2e/mcp_smoke.py` |
| Phone push (design note 12; note 38 §5.5) | `app/push.py` (`POST /push/v1/body`, `DELETE /api/me/tokens/{id}/body-rows`), `app/app_sync.py` (`POST /push/v1/sync`), `app/migrations/m037_app_sync.py`, `tests/test_app_sync.py`, `tests/test_migration_m037.py`, the device family in `app/auth/api_tokens.py`, `TokenCreate.family` in `app/auth/schemas.py`, the `push.enabled` key (`app/settings_registry.py`, `js/engine/settings.js`, the "Phone shortcuts" group of `js/views/settings.js`), `app/migrations/m019_body_token.py`, `context_for`, `is_watch_source`, `known_weight_marks` / `known_reading_marks` and `via` in `app/body.py`, `shortcut` in `BodySourceKey`, `security.BEARER_PATHS`, `docs/push.md`, `tests/test_push.py`, `tests/test_device_tokens.py`, `tests/test_migration_m019.py`, `context_cases` / `watch_cases` in `tests/data/body_vectors.json` |
| iPhone app sends to a server (note 38 step 4, the phone side) | `app/static/js/mock/server_sync.js`, `serverSyncBlock` in `js/views/settings.js`, `ios/KidneyHealth/Services/ServerSync.swift`, the server kinds in `FoodServices.answer`, `Settings.syncURL` in `ios/KidneyHealthCore/Sources/KidneyHealthCore/Sync.swift`; tests `tests/js/server_sync.mjs`, `tests/test_server_sync_phone.py`, the step 4 check in `tests/test_ios_app.py`, Send now in `tools/e2e/device_mode.py` |
| iPhone app syncs both ways (note 39 steps 6 and 7, the phone side) | `app/static/js/mock/server_changes.js`, `serverChangesParts` in `js/views/settings.js`, the sync routes in `ios/KidneyHealthCore/Sources/KidneyHealthCore/ServerAPI.swift`; tests `tests/js/server_changes.mjs`, `tests/test_server_changes_phone.py`, `ServerAPITests.swift`, `sync_walk` in `tools/e2e/device_mode.py` |
| iPhone app writes eaten food to Apple Health (owner, 2026-12-17) | `KHDevice.eatenEntries` in `app/static/js/mock/device.js`, `ios/KidneyHealthCore/Sources/KidneyHealthCore/HealthWrite.swift` (the nutrient list, meal times, tags, what to change), `ios/KidneyHealth/HealthWriter.swift` (one switch per nutrient, off at first; last 7 days; only the app's own food is read back or deleted; runs on open and after each save), **Send to Apple Health** in `ContentView.swift`; tests `HealthWriteTests.swift`, `tests/test_ios_app.py`, section 5b of `tests/js/device_mode.mjs` |
| iPhone app pairing (design note 15 §4.3) | `app/pairing.py`, `pair_url` in `create_my_token` (`app/auth/api_tokens.py`), `brand.PAIRING_SCHEME`, `pushPairBox` in `js/views/settings.js` with `KH.twoStep.qrSvg`, `ios/KidneyHealthCore/Sources/KidneyHealthCore/Pairing.swift`, `ios/KidneyHealth-Info.plist`, `.onOpenURL` and the pairing alert in `ios/KidneyHealth/ContentView.swift`; tests `tests/test_pairing.py`, `tests/data/pairing_vectors.json`, `PairingVectorTests.swift` |
| Read-only sharing (design note 19) | `app/sharing.py` (`/api/me/shares`, `/api/shared`, the `shared_owner(area)` check), `app/migrations/m024_shares.py`, `app/migrations/m025_share_time_limit.py`, `sharing.enabled` (`app/settings_registry.py`, `js/engine/settings.js`), the `share.*` audit actions, `shares` and `DELETE /api/admin/users/{id}/shares` in `app/auth/admin_api.py`; screens: `js/views/sharing.js` (Settings block, the `#/share/<code>` sheet, `KH.sharing.reads`), the shared mode of `js/views/visit.js`, the People badge and End sharing in `js/views/settings.js`, the demo's answers in `js/mock/auth.js`; tests `tests/test_sharing.py`, `tests/test_migration_m024.py`, `tests/test_migration_m025.py`, `tests/test_sharing_ui.py`, `tools/e2e/sharing.py` |
| The full Care team (design note 29) | `app/sharing.py` (switches, `PRESETS`, `role_of`, `PUT /api/me/shares/{id}/switches`, the `care_*` checks, eaten food, saved meals), `app/care_suggestions.py`, `app/migrations/m031_care_team_full.py`, `meals.apply_template`, export key `care_suggestions`; screens: the switches in `js/views/sharing.js`, `js/views/careplan.js`, `js/views/suggestions.js` (`#plan-suggestions`); demo `js/mock/care.js`; tests `tests/test_care_team_full.py`, `tests/test_care_swaps.py`, `tests/test_migration_m031.py`, `tests/data/care_vectors.json` (`gen_care_vectors.py`), `tests/js/care_demo.mjs`, `tools/e2e/sharing.py` |
| Notes from the Care team (design note 37) | `app/care_notes.py`, `app/sharing.py` (`may_note`, the `clinician` preset, `care_noter`, `notes_enabled`, hourly looks), `app/migrations/m036_care_notes.py`, replies and alerts `app/note_alerts.py`, `app/migrations/m064_note_replies.py`, `mail.note_letter`, setting `care_notes.enabled`, export key `care_notes`; screens: `js/views/notes.js` (`#notes`, the Today card, the Visit prep line, `#sheet-note`), the Clinician role and switch in `js/views/sharing.js`; demo `js/mock/care.js`; the iPhone app `js/mock/server_care.js` (tests `tests/js/server_care.mjs`, `tests/test_server_care_phone.py`, `care_walk` in `tools/e2e/device_mode.py`); tests `tests/test_care_notes.py`, `tests/test_note_replies.py`, `tests/test_note_alerts.py`, `tests/test_care_notes_ui.py`, `tests/js/notes_ui.test.mjs`, `tests/js/care_notes_demo.test.mjs`, `tests/data/care_vectors.json` (`care_notes`), `tools/e2e/clinician_notes.py` |
| The Care team (design note 25) | `app/sharing.py` (`role`, `POST /api/me/shares/invite`, `DELETE /api/me/shares/invites/{id}`, `PUT /api/me/shares/{id}/role`, `POST /api/shared/invites/{id}/accept\|decline`, the `care_helper` check and the Care helper routes), `app/migrations/m027_care_team.py`, `added_by` in `app/log.py` and `Entry`, the `care.*` audit actions; screens: Settings → Care team (`#set-care`, `js/views/sharing.js`), Profile → Open Care team, "Added by" in `js/views/today.js`, Planning for on the Plan tab (`js/views/careplan.js`), the demo's sample Care team in `js/mock/care.js`; tests `tests/test_care_team.py`, `tests/test_care_team_ui.py`, `tests/js/care_demo.mjs`, `tools/e2e/sharing.py` |
| Two-step sign-in (design note 17) | `app/auth/totp.py` (RFC 6238, recovery codes, storage), `app/auth/totp_api.py` (`/api/me/totp*`), `_second_step` and the reset-link rule in `app/auth/routes.py`, `LoginBody.code` and `TotpCodeBody` in `app/auth/schemas.py`, `DELETE /api/admin/users/{id}/totp` and `two_step` in `app/auth/admin_api.py`, `remove-two-step` in `app/admin.py`, the `totp.*` audit actions, `totp_factors.secret_enc` in `crypto.ENCRYPTED_COLUMNS`, `app/migrations/m022_totp.py`; screens: `js/views/two_step.js` (Settings block, QR code from the vendored `qrcode-generator`), the code field of `#form-login` and the totp_required answers in `js/views/auth.js`, the People badge and removal in `js/views/settings.js`, the demo's answers in `js/mock/auth.js`; tests `tests/test_totp.py`, `tests/test_migration_m022.py`, `tests/test_two_step_ui.py`, `tools/e2e/two_step.py` |
| Passkeys (design note 18) | `app/auth/webauthn.py` (the WebAuthn checks for a Relying Party, a CBOR reader and COSE keys, on `cryptography` only), `app/auth/passkeys.py` (storage, the in-memory challenges), `app/auth/passkeys_api.py` (`/api/me/passkeys*`, `/api/auth/passkey*`), `passkey_challenges` in `app/auth/context.py`, `passkeys` in `GET /api/auth/status`, `DELETE /api/admin/users/{id}/passkeys` and `passkeys` in `app/auth/admin_api.py`, `remove-passkeys` in `app/admin.py`, the `passkey.*` audit actions, `app/migrations/m023_passkeys.py`; screens: `js/views/passkeys.js` (Settings block, `KH.passkeys.signIn`), the passkey button of `#form-login` in `index.html` and `js/views/auth.js`, the People badge and removal in `js/views/settings.js`, the demo's answers in `js/mock/auth.js`; tests `tests/test_webauthn.py` (with `tests/data/webauthn_w3c_vectors.json`), `tests/webauthn_support.py`, `tests/test_passkeys.py`, `tests/test_migration_m023.py`, `tests/test_passkeys_ui.py`, `tools/e2e/passkeys.py` |
| Sign-in with a provider (design note 24) | `app/auth/oidc.py` (discovery, the JWKS cache, PKCE, the token exchange through `app/egress.py`, the JWS and claim checks on `cryptography` only, the in-memory `FlowStore`), `app/auth/oidc_api.py` (`/api/auth/oidc/*`, `/api/auth/reauth/oidc`, `/api/me/oidc*`, the account rules, `status_view`, `about_view`), `OidcEnv` in `app/config.py`, the `auth.oidc.*` keys (`app/settings_registry.py`, `js/engine/settings.js`), `app/migrations/m026_oidc.py`, `signed_in_with` in `app/auth/sessions.py`, the OIDC exemption in `deps.two_step_required`, `security.PROVIDER_RETURN_RE`, `brand.OIDC_COOKIE*` and `USER_AGENT_OIDC`, `DELETE /api/admin/users/{id}/oidc`, `oidc_links` and `oidc` in `app/auth/admin_api.py`, the `oidc.*` audit actions; screens: `js/views/oidc.js` (`KH.oidc`: the buttons, Settings → Linked sign-in, the result sentences), the `#login-oidc`, `#register-oidc` and `#reauth-oidc` blocks of `index.html`, the People badge and removal and About lines in `js/views/settings.js`, the demo's answers in `js/mock/auth.js`; tests `tests/oidc_support.py` (a fake provider), `tests/test_oidc.py`, `tests/test_oidc_providers.py` (two providers at once, `OIDC_ONLY`), `tests/test_oidc_ui.py`, `tests/test_migration_m026.py`, `tools/e2e/oidc.py` |
| Reminders (design note 35) | `app/webpush.py` (VAPID, RFC 8291 encryption, the push-host list, `Sender`), `app/reminders.py` (`/api/reminders`, the loop), `app/migrations/m035_reminders.py`, `RemindersEnv` in `app/config.py`, `brand.USER_AGENT_PUSH`, the `push` and `notificationclick` handlers in `app/static/sw.js`, `js/views/reminders.js`, `js/mock/reminders.js`, `#set-reminders` in `index.html`, `docs/reminders.md`, `tests/test_webpush.py`, `tests/test_reminders*.py`, `tests/test_migration_m035.py`, `tools/e2e/reminders*.py` |
| API document and meta (design note 14, changes 2 and 4) | `app/openapi_doc.py` (operation ids, errors, security schemes; wired in `app/main.py` with `generate_unique_id_function` and `openapi_doc.install`), `app/api_version.py`, `app/meta.py` (`GET /api/meta`) with `status_view` in `app/ai/routes.py` and `providers_available` in `app/barcode.py`, `scripts/gen_openapi.py`, `docs/api/**`, `js/mock/meta.js`, `tests/test_openapi_snapshot.py`, `tests/test_meta.py`, `tests/data/gen_meta_vectors.py`, `tests/data/meta_vectors.json`, the meta section of `tools/e2e/parity.py` |
| Brand strings (design note 14, change 3) | `app/brand.py` and the modules that import it (every one that names a cookie, a token prefix, the CSRF value, the database file, the export format, a User-Agent, an HKDF label or a logger), `js/engine/brand.js` (`KH.brand`; registered in `index.html` and `sw.js`) and the scripts that read it, `tests/test_brand.py` |
| Assistant step 2 | `app/ai/chat.py`, `ChatStep` in `app/ai/schemas.py`, the chat prompt in `app/ai/prompts.py`, `guard.MEDICINE_NAMES`, `POST /api/ai/chat` in `app/ai/routes.py`, `app/migrations/m012_*`, the `ai.chat_enabled` key, `js/views/ask.js`, `css/ask.css`, the Ask tab and view in `index.html`, `scripts/ai_eval.py --chat`, `docs/dev/plans/assistant-step2.md`, `tests/test_ai_chat.py`, `tests/test_ai_chat_checks.py`, `tests/test_migration_m012.py`, `tests/test_ask_ui.py`; part C (saving from the chat): `app/ai/chat_save.py`, `app/migrations/m013_*`, the `ai.allow_trusted_saves` key and `trust` in the person's `ai` setting, the `Asker` identity in `app/mcp/tools.py`, `ask_key_hash` in `app/mcp/request_keys.py`, `ai.trust_changed` in `app/audit.py`, the trust choice and warning sheet in `js/views/ai.js`, the cards in `js/views/ask.js`, `tests/test_ai_chat_save.py`, `tests/test_migration_m013.py` |
| Assistant step 2, part B (voice) | `app/ai/stt.py`, `app/ai/voice.py` (`POST /api/ai/transcribe`, the admin test), `send_json(content=...)` in `app/ai/transport.py`, `AiEnv.stt_*` and `max_audio_bytes` in `app/config.py`, the `ai.voice_enabled` key, `app/migrations/m014_*`, `Permissions-Policy: microphone=(self)` in `app/security.py`, `js/views/ask-voice.js`, `css/ask-voice.css`, the Speech to text panel and the voice consent text in `js/views/ai.js`, `deploy/compose.stt-whisper.yaml`, `tools/e2e/ask_voice.py`, `tests/test_ai_voice.py`, `tests/test_migration_m014.py`, `tests/test_ask_voice_ui.py`, `tests/test_deploy_stt.py` |
| M3 integration | `app/handbook.py` (`/learn` mount), README, `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, `docs/README.md`, `docs/maintainers.md`, `docs/ROADMAP.md` (each feature owner appends its own section), `.github/ISSUE_TEMPLATE/**`, `.github/pull_request_template.md`, `tools/e2e/**` |

Shared files (`app/main.py`, `app/models.py`, `app/nutrients.py`, `app/rules_kidney.py`) may be touched in M2 only for
the listed additions; each M2 owner registers its router in `app/main.py` with one import line and
one `include_router` line and its settings keys in `app/settings_registry.py`.

## Frontend modules (M1 restructure)

`KH.loadProfile` and `KH.loadMeals` share pending reads within each cache. A forced refresh supersedes older reads;
an earlier response or error cannot overwrite a completed save or a newer refresh. `KH.invalidateMeals` clears the meal
cache and its pending read; `KH.invalidateSharedCaches` does the same for Profile and meals after an import, including when
the cache was already empty. Invalidated readers converge on the current read. Both load helpers always return promises.

`app/static/app.js` is split into plain scripts (no bundler, no ES module imports, so the preview
build can inline them in order). All code hangs off one namespace `window.KH`:

```
app/static/
  index.html            shell only: no inline script or style attributes (CSP), placeholders for every view/sheet
  theme-init.js         loaded in <head> (was the inline theme script); keeps the first script error for js/main.js
  manifest.webmanifest, apple-touch-icon.png, icons/, sw.js (template), vendor/ (M2)
  css/base.css, css/<view>.css
  js/core.js            KH.h/s/$, KH.api (fetch wrapper: X-Requested-With, 401 → sign-in, toasts), state, router, sheets, confirm,
                        KH.forms (server "<field>: <message>" errors under their field, aria-describedby + aria-invalid)
  js/layout.js          KH.layout: Arrange this page. Moves and hides a page's cards (Today first), saved per person in the
                        browser's storage (key kdl-layout:<user id>:<page>, order and hidden ids only), memory when blocked.
                        A card marked keep moves but never hides (Today's Meal ideas, which holds Treating a low)
  js/engine/rules.js    warnings, ratings, rounding, number formatting (twin of app/nutrients.py, app/nutrient_core.py and app/rules_kidney.py)
  js/engine/settings.js settings registry + precedence (twin of app/settings_registry.py / settings_store.py)
  js/engine/targets.js, js/engine/kidney_function.js        (M2 targets: KH.targets twin of app/targets.py + target_rules.py;
                        KH.kidney twin of app/units.py + app/kidney_function.py; kidney_function.js loads first)
  js/engine/lab_import.js  (v0.3.1: KH.labImport, the CSV reader of Lab results → Import from a spreadsheet; browser only,
                        no Python twin; tests/data/lab_import_vectors.json; loads after kidney_function.js)
  js/engine/fhir_labs.js  (v0.4: KH.fhirLabs, the reader of Lab results → Import from Apple Health, FHIR clinical-records files; browser
                        only, no Python twin; tests/data/fhir_labs_vectors.json; loads after lab_import.js) and js/views/lab_fhir.js (KH.labFhir, its
                        card and review table, after lab_photo.js; "Lab results from Apple Health clinical records" under "M2 API: targets and labs")
  js/engine/apple_health.js  (note 10 part C: KH.appleHealth, the reader of the Health app's export.xml for weights and blood pressure, streamed as text, no XML parser;
                        browser only, no Python twin; tests/data/apple_health_vectors.json; loads right after rules.js) and js/views/body_import.js (KH.bodyImport.open(),
                        the sheet #sheet-body-import: review, period, watch readings unticked, per-day trimming, batches; "Weight and blood pressure" below)
  js/engine/ccda_labs.js  (v0.4: KH.ccdaLabs, the reader of Lab results → Import from a patient portal file, a C-CDA XML health summary parsed in the
                        browser; browser only, no Python twin; tests/data/ccda_labs_vectors.json; reuses KH.fhirLabs's LOINC table, units, day rule and
                        collector, so it loads after fhir_labs.js) and js/views/lab_ccda.js (KH.labCcda, its card, after lab_fhir.js, whose review table
                        it draws; "Lab results from a patient-portal C-CDA file" under "M2 API: targets and labs")
  js/engine/pdf_pages.js  (note 13: KH.pdfPages, the pages of a PDF lab report drawn on the device as JPEGs with the vendored pdf.js in a module
                        Worker under the Trusted Types policy kh-pdf; browser only, no Python twin; tests/js/pdf_pages_page.mjs; read by js/views/lab_photo.js;
                        "PDFs" under "Lab report photos")
  js/engine/guidance/*.js   (M2 guidance) KH.guidanceEngine, the browser twin of app/guidance/ (rules, messages,
                        budget, score, fits, swaps, planner, insights, hypo: one file per Python module, loaded in that order)
  js/engine/brand.js    KH.brand: the strings the page uses (CSRF header value, IndexedDB name, export format, names), the twin of app/brand.py; the last engine file, loaded just before core.js
  js/mock/core.js       MockApi with a route table: KH.mock.route(method, pattern, handler)
  js/mock/<feature>.js  feature twins register their routes (M1: auth/settings; M2: labs, guidance, barcode fixtures)
  js/views/today.js, add.js, plan.js, trends.js, profile.js, settings.js, auth.js   (M1)
  js/views/labs.js, guidance.js                                                    (M2)
  js/views/visit.js     Visit prep (#visit, no tab; opened from Trends): the one-page summary to print ("Visit prep" below); js/engine/visitprep.js:
                        KH.visitPrep, its pure parts; css/visit.css: the page and its print rules
  js/views/symptoms.js  KH.symptoms: the Symptoms card on Today, its add / edit sheet and the Trends list (symptoms log); today.js and
                        trends.js call KH.symptoms.today(date) and KH.symptoms.trends(start, end)
  js/engine/symptoms.js KH.symptomRules: the browser twin of app/symptoms.py (list, severities, limits, the handbook's red flags, the API shape) and
                        the Trends grouping; tests/data/symptoms_vectors.json. js/mock/symptoms.js: the demo's /api/symptoms routes. css/symptoms.css
  js/engine/body.js     KH.bodyRules: the browser twin of the pure part of app/body.py (kg and lb, the weight-gain alarm, the 7-day blood pressure means, the
                        six-month change, the handbook's words, the summary); tests/data/body_vectors.json. js/mock/body.js: the demo's /api/body routes
                        (weight and blood pressure log)
  js/engine/body_ui.js  KH.bodyUi: what the weight and blood pressure screens are made of (entry, echoes, words, chart scales, table rows); js/views/body.js: KH.body,
                        the Today card, the two sheets, Settings → Weight and blood pressure and the Profile hints; js/views/body_trends.js: KH.bodyTrends, the charts.
                        css/body.css; today.js, trends.js, settings.js, profile.js and visit.js call them (weight and blood pressure log, Part B)
                        labs.js: the Lab results view (#labs, no tab; opened from Profile) and KH.labs (helpers Profile uses)
                        guidance.js: KH.guidance, the meal guidance UI (M2 guidance; see "M2 API: guidance" → Frontend)
  css/labs.css          Lab results view, the potassium safety banner, Profile's lab summary (M2 targets)
  js/mock/labs.js       demo /api/labs routes (M2 targets); js/mock/profile.js answers the v0.3 profile fields and suggestion
  css/guidance.css      What fits now, the Meal ideas and insight cards, the guidance sheet, swap ideas, Settings → Meal guidance
  js/mock/guidance.js   demo /api/guidance/* routes over KH.guidanceEngine; js/mock/log.js answers POST /api/log/batch,
                        purpose and client_id; js/mock/meals.js answers meal_hint
  js/pwa.js (M1)        KH.pwa: service worker, update toast, the install panel, and (note 02 R10) the iPhone/iPad Home
                        Screen tip `#install-tip`, shown once after the third signed-in visit (`countVisit`; localStorage
                        `kdl-visits` / `kdl-install-tip`, never health data)
  js/offline.js         KH.offline + KH.net (M2 offline outbox; see "M2: the offline outbox"): IndexedDB `kdl`, the
                        outbox, saved copies of recent days, the header sync badge, Settings → This device list, sign-out sheet
  js/scan.js, css/device.css   KH.scan (M2 barcode; see "M2 API: barcode" → Frontend): the Scan sheet (native
                        BarcodeDetector, else the vendored decoder), Quick add's label photo and ingredients, provenance
  js/engine/textclean.js, gtin.js, additives.js, off.js    (M2 barcode) KH.textclean / KH.gtin / KH.additives / KH.off,
                        twins of app/textclean.py, app/gtin.py, app/additives.py and app/off.py's texts (in that order)
  js/engine/aiguard.js  KH.aiguard: app/ai/guard.py's fold + BLOCKLIST (same pattern and look-alike table), used only to
                        mask the raw provider answer in Settings → AI activity (tests/test_ai_guard_twin.py)
  js/mock/barcode.js    demo POST /api/foods/barcode (three recorded Open Food Facts products); js/mock/foods.js answers
                        gtin, ingredients_text and the v0.3 Food fields
  vendor/barcode-detector-3.2.2/ponyfill.iife.js, vendor/zxing-wasm-3.1.3/zxing_reader.wasm   the WASM barcode
                        reader (MIT, ZXing-C++ Apache-2.0), pinned by SHA-256 in vendor/README.md (scripts/vendor_barcode.py)
  vendor/pdfjs-dist-6.4.299/pdf.min.mjs, pdf.worker.min.mjs, LICENSE   pdf.js (Apache-2.0, the legacy build), imported and started as a Worker
                        by js/engine/pdf_pages.js on the first lab report PDF only; not in sw.js's shell list; same pins and script
  js/views/help.js      KH.help: "How to use this page", the ? in the header (see "How to use this page")
  js/learn.js           KH.learn: links into the handbook at /learn (M3; see "M3: the handbook at /learn")
  js/views/ai.js, css/ai.css   KH.ai: the optional AI UI (M2 ai; see "M2 API: AI and photos" → Frontend)
  js/views/ai_routing.js   KH.aiRouting: Server administration's "Which AI does each feature use?" table and a person's
                        "where each feature runs" lines (privacy tiers, tier 1; see "Privacy tiers: roles and routing")
  js/views/ask.js, css/ask.css   the Ask screen: a sixth tab shown only when GET /api/ai/status says features.chat (assistant
                        step 2; see "Ask chat"); in the demo the tab shows a note and no input; the cards for a save and for a
                        taste (Remember, Cancel, Undo; see "Saving from the chat")
  js/mock/ai.js         demo answers: a server with AI off (GET /api/me/ai; /api/ai/* and /api/vision/* 404)
  js/mock/handbook.js   demo answer for GET /api/handbook (none; the Pages demo links to the handbook beside it)
  js/mock/meta.js       demo answer for GET /api/meta (nothing optional switched on; the registry from js/engine/rules.js; tests/data/meta_vectors.json)
  js/main.js            boot; hides "The app did not start" once a screen shows (below)
```

**"The app did not start"** (`#boot-fail`, the first child of `<main>`). Every view is `hidden` until the scripts boot, so a
script that never arrives (a VPN that drops large packets, a blocker) or throws used to leave only the header. The notice
needs no script: `css/base.css` keeps it `visibility: hidden` and a zero-length animation with an 8 s delay makes it visible,
a step and not a fade, kept under reduced motion (`!important` on the class outranks the reduced-motion `*` rule). It holds a
plain **Reload** link to `/` and a link to the handbook's "Only the header shows over a VPN". `js/main.js` runs the whole boot
in try/catch: when `KH.auth.boot()` shows a sign-in screen or the first view shows, it sets `hidden` for good; when boot
throws or rejects, it shows the notice at once (`.boot-fail-now`) with "The app could not start: <reason>". The reason is the
page's first script error, which `theme-init.js` keeps in `window.KDL_BOOT_ERROR`, else the boot's own error. Tests: `tests/test_boot_fail.py`, `tests/js/boot_fail.test.mjs`,
`tools/e2e/boot_fail.py`.

`scripts/build_preview.py` inlines the `<link rel="stylesheet">` and `<script src>` tags of
`index.html` in document order. With `--pages DIR` (v0.3.1) it writes the same demo as a static site for
GitHub Pages instead: the stylesheets and scripts as files under their own paths, `index.html` with the
app's policy (`CSP_DIRECTIVES` of `app/security.py`, read from the source, less `frame-ancestors`) as a
`<meta http-equiv="Content-Security-Policy">` before anything it governs, no inline script (the food
database is an `application/json` block), and `preview-flag.js`, which sets `window.KDL_PREVIEW` and
`window.KDL_DEMO_HANDBOOK` (`{url: "../", links: APP_LINKS}`, the table of `app/guidance/topics.py` that
`GET /api/handbook` also serves): `js/mock/handbook.js` then answers like a server with
`HANDBOOK_PUBLIC_URL` set to the handbook one level up, so the demo's Learn links work. The absolute
paths of the markup become relative (`/learn/…` → `../…`, `/` → `./`; anything else absolute stops the build). The
handbook Pages workflow builds it into `site/demo/` before the link check, and the Pages handbook's
announce bar links to it (`extra.demo_link` in `handbook/mkdocs.pages.yml`; empty in the `/learn` copy). **Parity rule:** every JS twin of server logic (`js/engine/*`,
`js/mock/*`) is checked against the server by shared vector files in `tests/data/*.json`, run by
pytest on the Python side and by `node tests/js/run_vectors.mjs` on the JS side (CI runs both).
`tests/data/README.md` describes each vector file and how to replay it in another client.
The mock routes as a whole are checked against a real, signed-in server by `tools/e2e/parity.py`
(run by hand; see `tools/e2e/README.md`).
In demo/preview mode the user is a signed-in demo admin; AI, Open Food Facts and USDA calls
answer "available in the installed app" except for a few recorded barcode fixtures.
The demo's state is in memory unless the person turns on **Keep my data in this browser** (IndexedDB, demo build only; see that section at the end of this file).

### Sign-in screens and Settings (M1)

* **Boot** (`js/main.js` → `KH.auth.boot()` in `js/views/auth.js`): `GET /api/auth/status` decides
  between the first-run **setup** screen (setup code from the server log, the first admin, and the
  "Look up barcodes with Open Food Facts" box that sets `food.off_enabled`), **sign-in**, the
  **invite** and **reset** screens (`#/invite/<token>`, `#/reset/<token>`; the page moves the token
  out of the address bar at once, into memory and this tab's `sessionStorage` so a reload keeps the link
  usable, and drops it after use; the reset screen asks `POST /api/auth/reset/info` whose account it
  is and shows the username in a read-only `autocomplete="username"` field, with welcome wording for
  an account an admin created), the **new password** screen (`must_change_password`), the proxy
  "Sign in again" screen (`/?reauth=1`), and the app. Tabs and the header gear carry
  `data-signed-in` and stay hidden until someone is signed in. An error about one field is also
  shown under that field (`.field-error`, linked with `aria-describedby`; a `field: ` prefix in the
  server's message is dropped), because the screen's alert region sits above the fold on a phone. `AUTH_MODE=none` shows a red banner;
  plain HTTP shows a yellow note, and `https_required` a red one.
* **API hooks** (`js/core.js`, one error path for the server and the demo API): `401` → sign-in
  screen, then back to the same view (a different person → a fresh page); `403 reauth_required` →
  the "Enter your password again" sheet, `POST /api/auth/reauth`, and the request is sent again
  once; `403 password_change_required` → new-password screen; `503 setup_required` → setup screen;
  `409 user_changed` → the page reloads as the person now signed in ("One person per page" below).
  `KH.download()` saves the export zip through the same path.
* **Sign-out** warns about unsynced offline entries when `KH.offline` exists (M2), also another person's (counted, never
  shown), calls `POST /api/auth/logout`, follows `redirect` (proxy `PROXY_LOGOUT_URL`), else reloads the page, and tells the
  browser's other tabs (they reload). Without a connection it says "Signing out needs a connection to your server." and
  changes nothing.
* **Settings view** (`#settings`, no tab; header gear and Profile → Open Settings;
  `js/views/settings.js`): Account (name, password, two-step sign-in from `js/views/two_step.js` (note 17), passkeys from `js/views/passkeys.js` (note 18), signed-in devices, export zip, delete account,
  recent activity, sign out), Care team (its own section after Account, from `js/views/sharing.js`, notes 19 and 25), Preferences (theme saved as `ui.theme`, week start saved with the
  profile, units for lab results), Food data (own USDA key, shared-key status, Open Food Facts
  consent), AI ideas (placeholder `#set-ai-slot` for M2), This device (install, offline, storage,
  connection, version, clear offline data; `js/pwa.js` supplies the device state), Admin (admins
  only: a link to Server administration) and About & privacy (licences). Every setting shows its source ("Set by the server
  (ENV), locked" / your choice / admin / app default). Keys are write-only: an empty password
  field, "Set · ends in 9xQz · updated Oct 3", Replace / Remove, never a value from the server.
  The key buttons are **Test and save** and **Save**: `PUT /api/me/keys/{p}` stores the key whatever
  the test says, so a test-only button would mislead. The theme and Install panel moved here from Profile.
  The sign-in screen never hints at an account name (an upgraded v0.2 server's admin is `admin` or
  `ADMIN_USERNAME`; the server log, CHANGELOG and `docs/accounts.md` tell the operator): a public page
  must not reveal who has an account.
  Signed-in devices (`loadDevices`) draws only its newest load, so a slow older list cannot show a device that was signed out
  since (`tests/js/devices_loading.test.mjs`).
* **Server administration** (v0.3.1; `#admin`, no tab; the header shield `#admin-open`, which
  `js/views/auth.js` shows only for `role = "admin"` through `data-admin-only`, and Settings → Admin;
  drawn by `js/views/settings.js`): People (accounts, invites and one-time links), Server settings,
  Shared keys, Usage, Activity log, About this server, and AI providers (`KH.ai.renderAdmin`, moved out
  of Settings → AI ideas), with jump chips like Settings'. A member who opens `#admin` sees a one-line
  note and the page makes no `/api/admin` request; the server's `require_admin` is the real guard
  (`tests/test_admin_page.py`). When two loads overlap (a second tap on the shield while the first
  waits), only the newest builds the page, so each part is there once (`tests/js/admin_frame.test.mjs`).

## Milestones

* **M1 foundation:** accounts, settings, secrets, security middleware, migrations framework,
  scoping, admin CLI, healthcheck, PWA shell, frontend restructure + sign-in/setup/settings UI,
  rootless/hardened deploy assets, CI/release pipeline. Handbook writing runs in parallel.
* **M2 features:** personalised targets + labs + eGFR; guidance engine; AI; barcode/photo;
  offline outbox; their UI and mock twins.
* **M3 integration:** `/learn` mount and handbook build in the image, contributor docs, e2e
  harnesses in `tools/e2e/`, full review, preview rebuild, PR.

M2 and M3 run as one build (owner's decision, 2026-10-06): one integration pass, one review,
then a single **v0.3.0** release containing M1, M2, M3 and the handbook.

**Status (2026-10-07): v0.3.0 is complete.** Built, integrated, reviewed, and every confirmed review
finding fixed with tests (CHANGELOG.md 0.3.0, "Fixes from the release review"). What this build could
not verify (real phones, live AI providers, a Raspberry Pi, clinical sign-off) is listed under "Known
limitations" there, the checks a maintainer runs before tagging are in `docs/maintainers.md`
("Checks before the tag"), and everything deferred or left open, with its owner, is in
`docs/ROADMAP.md`. The build agents' progress notes were condensed into those files and removed
(`docs/dev/progress/README.md`).

**Status (2026-10-22): v0.4.0 is prepared.** Everything merged after v0.3.0 ships in it: no v0.3.1 was ever tagged, so the
"v0.3.1" batch (tolerances, "Not chosen yet", the admin page, running high, the Pages demo, the CSV lab import), the assistant
(tokens, MCP, Ask, voice, saving), symptoms and visit prep, the health-data imports, offline edits, privacy tiers, food
preferences and the Python 3.15 image. What it could not verify is listed under "Known limitations" in CHANGELOG.md 0.4.0, the
checks a maintainer runs before tagging are in `docs/maintainers.md`, and everything deferred or left open, with its owner, is in
`docs/ROADMAP.md`. The progress notes of this build were condensed into those files and removed
(`docs/dev/progress/README.md`).

**Unreleased (2026-11-12):** reminders by phone notification (note 35, schema step 35), off until `REMINDERS_ENABLED`.

**Status (2026-12-07): v0.26.4 is prepared.** Faster with a large log, one person per page on a shared browser, safer
file readers and fixes in the iPhone app. Schema step 39 (an index); no new server setting. **v0.26.3**: Importing labs or Apple Health data with more than 1,000 rows adds all
of them, and a few small fixes. No schema step and no new server setting. **v0.26.2**: Food search shows the food itself
first, and a plural finds the singular. No schema step and no new server setting. **v0.26.1**: Fixes from checking the iPhone app screen by screen: no Delete my account or
sign-in parts on the phone, plain words where there is no server, an open Ask screen that turns on after the first sync, and no
saving or checking the server every few seconds. No schema step and no new server setting. **v0.26.0**: The iPhone app does what the web app does, with or without a server: Ask
by voice, the handbook inside the app, reminders, Care team notes, AI order, swaps and day plans, recipe import from a web
page, Withings and Whoop, and the same export `.zip` as a server. No schema step and no new server setting. **v0.25.0**: The iPhone app runs with no server (note 38: storage, food services, Apple
Health into the phone's log, the iPhone's own AI, native scanners, Home Screen shortcuts) and with your own server both ways
(note 39: the both-ways token and its gateway, the change feed with schema steps 37 and 38, sync with conflict cards, profile
and targets from the server, recipe import, Instacart and lists). **v0.24.1**: The iPhone app is called Kidney Health everywhere (bundle ID
`io.github.ksullivan86.kidneyhealth`, pairing links `kidneyhealth://`), goes to TestFlight by a workflow, and says the whole path to a
phone token; design note 38 (the iPhone app without a server) is decided. **v0.24.0**: Reminders by phone notification (note 35, schema step 35, `REMINDERS_ENABLED`),
reading the text of a lab PDF on the local AI (note 36, no schema step), and Care team notes, phase 1 (note 37, schema step 36,
`CARE_NOTES_ENABLED`); all off by default. **v0.23.0**: password reset by email (note 34, schema step 34), off until `EMAIL_ENABLED`;
an Ask retry that races its first save reports that save; device sign-in shares `sessions.is_live`. **v0.22.3**: fifteen audit fixes: writes recheck access and trust inside their write lock
(assistant and phone tokens, Ask, device sign-in, provider account actions), imports and daily limits are serialised, and every
sheet keeps late replies with the opening that sent them while still saying when an earlier save failed. **v0.22.2**: the owner's four choices from the sharing and passkey review (a reset link removes
passkeys; no Care team member's network in the owner's activity; an admin's End sharing on both sides; the note line on the share
form), checkbox rows that wrap at 200 % text, and `tools/e2e/everything.py`, every recent feature on at once. **v0.22.1**: fixes for answers that arrive late: the shopping sheets, connected devices, recipe
import, Care team plans and list-app settings each keep a late reply with the request that made it, and new base images.
**v0.22.0**: open the shopping list at Instacart (note 33): off by default, with
`INSTACART_ENABLED` and the server's key in `INSTACART_API_KEY_FILE`; only the food names and amounts leave the server. See
[docs/instacart.md](docs/instacart.md). **v0.21.1**: the AI activity log keeps no request or reply text by default
(`ai.audit_retention_days` 0). **v0.21.0 (2026-11-01)**: Chosen people pick the server's local or cloud AI (note 32,
schema step 33): with `AI_PERSON_ROUTE_CHOICE_ENABLED` on, a person an admin ticked in Server administration → Users chooses, per AI
feature, the server's local AI, its cloud AI or the server default. An admin's `off`, the local-only lab report photos, consent and the
privacy filter are unchanged. See "A person's own choice of the server's local or cloud AI" below.

**v0.20.0 (2026-10-31)** adds the privacy filter (note 31, ROADMAP "Privacy tiers", tier 2):
names, places, dates and other identifiers are taken out of every request to a cloud AI and put back into its reply; requests
to the local AI and the local-only rule for lab reports are unchanged. See "Privacy tiers, tier 2: the privacy filter" below.

**v0.19.0 (2026-10-31)** adds your own list app and recipe import (note 30, schema
step 32): send the Plan's shopping list to a person's own Grocy, KitchenOwl or Mealie (`/api/list-sync`, off until
`LIST_SYNC_ENABLED`; home addresses only through `LIST_SYNC_ALLOWED_HOSTS`), and import a recipe from pasted ingredients (always)
or a web page the server reads (`/api/recipe-import`, pages off until `RECIPE_IMPORT_ENABLED`); see "Your own list app" and
"Recipe import" below; CHANGELOG.md "Unreleased".

**v0.18.0 (2026-10-31)** adds the full Care team (note 29, schema step 31): per-person switches with Viewer, Care
helper and Caregiver as presets, a Caregiver who logs eaten food, saved meals for helpers, and meal suggestions; see "The full Care
team" below; CHANGELOG.md 0.18.0. **v0.17.0 (2026-10-31)** adds Whoop, Activity and recovery and the active-day calorie extra (note 28, schema step 30, `/api/activity`, off until `DEVICES_ENABLED` and
`WHOOP_ENABLED`; the active-day calorie extra off until the person turns it on); see "Activity and recovery" below; CHANGELOG.md
0.17.0. **v0.16.0 (2026-10-31)** adds Connected devices and Withings (note 27, schema step 29, `/api/devices`, off until `DEVICES_ENABLED` and
`WITHINGS_ENABLED`); see "Connected devices" below; CHANGELOG.md 0.16.0. **v0.15.0 (2026-10-31)** adds several sign-in providers at once (`OIDC_PROVIDERS`, up to four),
`OIDC_ONLY`, and tokens that never expire (`tokens.allow_never_expiring`); note 24 §13, no schema step; CHANGELOG.md 0.15.0.
**v0.14.0 (2026-10-31)** It adds the Care team (note 25, schema step 27: invites by user name, the
Viewer and Care helper roles, "Planning for"), test accounts with Send feedback and Reset (note 26, schema step 28, off until
`TEST_ACCOUNT_ENABLED`), and clearer AI names (Ask AI, AI features, Outside AI apps); CHANGELOG.md 0.14.0. **v0.13.0
(2026-10-30)** adds sign-in through an OpenID Connect provider such as Authentik or
Google (note 24, schema step 26, `/api/auth/oidc/*`, off until `OIDC_ENABLED`); CHANGELOG.md 0.13.0. **v0.12.1 (2026-10-30)** adds the owner's answers to note 23 (§12): plans of up to 60 days (`PLAN_DAYS_MAX`,
`PLAN_DAYS_AI_MAX`), meals and items that may repeat (`repeat_meals`, `/api/guidance/repeat-ok`), an optional snack, today's
past meals (`skip_first_day`), one set of targets on dialysis days, and `repeat_ok` in the meal prompts (`PROMPT_VERSION`
2026-10-30.1); `RULES_VERSION` 2026-10-30.2; no schema step.

**Status (2026-10-30): v0.12.0 is prepared.** It plans several days at once (note 23: `POST /api/guidance/plan-days`,
`POST /api/log/clear-planned`; no schema step), makes AI ideas and recipes that are only too big smaller (`portions_lowered`,
`PROMPT_VERSION` 2026-10-29.1), keeps offline changes made while an entry syncs, shows a notice when the app does not start,
and makes text size, keyboard use and field edges accessible; CHANGELOG.md 0.12.0. **v0.11.0** made daily logging easier to trust ("not listed" and "≥" in every
suggestion, late answers that no longer jump in, failed saves that keep the sheet), sends no dose or lab question to the AI
(`medicine_question`), lets a share end on a date and show Trends (schema step 25), and adds `BACKUP_REMINDER_DAYS` and
`app.admin record-backup`; CHANGELOG.md 0.11.0. **v0.10.0** added read-only sharing (note 19, schema step 24), passkeys for re-entry and in
the sign-in box's autofill (note 18 §10), QR pairing for the iPhone app and first values from the environment (note 20); CHANGELOG.md
0.10.0. **v0.9.0** added two-step sign-in (note 17, schema step 22), "Admins must use two-step
sign-in" (`auth.require_two_step_admins`) and passkeys (note 18, schema step 23); CHANGELOG.md 0.9.0. **v0.8.0** added recipes from AI (note 16 phase 3: the feature `recipes`,
`POST /api/ai/recipes`, steps behind `ai.recipe_steps`; no schema step; CHANGELOG.md 0.8.0). **v0.7.0** added recipes and "Fit to my targets" (note 16 phases 0 to 2, schema
step 21, `POST /api/guidance/fit-recipe`, the twin `engine/guidance/recipes.js`; CHANGELOG.md 0.7.0). **v0.6.0** added a cloud AI from the environment (`AI_CLOUD_*`, schema step 20), a chain of
companies in `AI_CLOUD_UPSTREAM`, "How well each AI is doing", the answer before "nothing fits" and the access fixes from the audit
(CHANGELOG.md 0.6.0). **v0.5.0:** everything merged after v0.4.0 shipped in it: weight and blood pressure (schema
step 18, `/api/body`, the screens and the Health app import), the imports that take the `.zip` itself, lab results from a PDF
report, phone shortcuts (device tokens, `POST /push/v1/body`, schema step 19), the assistant's taste tool behind the
`assistant:prefs` scope, the checked-in OpenAPI document and `GET /api/meta`, the brand strings in one place, the kidney rules
in their own module, and the screen fixes. What it could not verify is listed under "Known limitations" in CHANGELOG.md 0.5.0,
the checks a maintainer runs before tagging are in `docs/maintainers.md`, and everything deferred or left open, with its owner,
is in `docs/ROADMAP.md`. The progress notes of this build were condensed into those files and removed
(`docs/dev/progress/README.md`).

## M1 API

Built in M1 (backend-core accounts) from note 07 §4.4–§4.17 and its §9 security review, plus the
identity items of note 01 §10. Code: `app/auth/` (`deps`, `routes`, `me`, `admin_api`, `sessions`,
`throttle`, `passwords`, `policy`, `proxy`, `tokens`, `ratelimit`, `bootstrap`), `app/account.py`
(export, deletion), `app/admin.py` (CLI), schema step `app/migrations/m003_accounts.py`.

### Identity and request rules

* **Modes** (`AUTH_MODE`): `local` (default; username + password, cookie session), `proxy` (identity
  from `TRUSTED_PROXY_USER_HEADER`, only from `TRUSTED_PROXIES` with a matching `X-Proxy-Secret`;
  `TRUSTED_PROXY_SECRET_FILE` is required and `0.0.0.0/0`/`::/0` are refused at start-up), `none`
  (no sign-in: every request is user 1, an admin; `GET /api/auth/status` says `"no_login": true` so
  the UI shows a red banner).
* **Every `/api` route needs a signed-in, active person** except `GET /api/auth/status`,
  `POST /api/auth/{login,setup,register,reset,reset/info}`, the passkey sign-in (`POST /api/auth/passkey/options`, `POST
  /api/auth/passkey`) and the provider's routes (`GET /api/auth/oidc/start`, `GET /api/auth/oidc/callback`, `POST
  /api/auth/oidc/invite`; 404 unless sign-in with a provider is on). A bearer token is never a sign-in here: the
  `Authorization` header is read only by the two bearer surfaces, `/mcp` and `/push/v1` (`/push/v1/body` and its check, `/push/v1/sync`, and for the iPhone app both ways `/push/v1/about` and the gateway `/push/v1/api/<path>`; "Assistant access tokens" and "Device tokens and `/push/v1`" below). **The gateway** (design note 39 §5.2) runs the `/api/<path>` route of a short allow-list as the owner of a device token with `app:sync`: the request never reaches `/api` with a cookie or the `Authorization` header, `current_user` answers the token's owner with the role `user` (never an admin) only because the gateway's middleware put a `GatewayCaller` in the request's internal state, `require_admin` and `require_recent_auth` refuse it, and every other rule of the route (scoping, 404, limits) is unchanged. Anonymous → `401 {"detail": "Sign in required"}`
  (dependencies run before body validation, so an invalid body is still 401). Admin routes →
  `403 {"detail": "Admins only"}` for others. `tests/test_auth_coverage.py` checks every route,
  including ones hidden from the OpenAPI schema.
* **Before first-run setup** every protected route and login/register/reset answer
  `503 {"detail": "Setup required", "setup_required": true}`.
* **`must_change_password`**: every route except `POST /api/me/password` and `POST /api/auth/logout`
  answers `403 {"detail": "Choose a new password first", "password_change_required": true}`.
* **One person per page** (`current_user`, `app/auth/deps.py`): the web app sends `X-Expected-User: <id>` (the person its page
  was opened for) on every `/api` request but `/api/auth/*`. When the session is now someone else's (another tab of the same
  browser signed out and in as another person) the answer is `409 {"detail": "Someone else is signed in on this browser now.
  …", "user_changed": true}` and nothing is read or changed; `js/core.js` then starts the page again (`KH.auth.onUserChanged`).
  Without the header nothing changes (the iPhone app, scripts, the assistant). Signed out stays a 401.
* **Re-authentication**: sensitive routes need the password entered on this session within
  `REAUTH_MINUTES` (10), else `403 {"detail": "Please enter your password again", "reauth_required":
  true}`; the client calls `POST /api/auth/reauth` and retries once. Signing in counts as entering
  the password. Proxy and none modes have no local password and skip this check. Marked *(re-auth)*
  below.
* **Scoping**: every query takes the signed-in person's `user.id`; not found and not yours are both
  **404**. Admins have no route that reads another person's log, foods, meals, profile or keys.
* **Sessions**: opaque `<selector>.<verifier>` (SHA-256 of the verifier stored). Cookie
  `__Host-kh_session` (`Secure; HttpOnly; SameSite=Lax; Path=/`) when the effective scheme is
  HTTPS, `kh_session` (same, without `Secure`) on plain HTTP; each scheme reads only its own name.
  30 days absolute (`SESSION_MAX_DAYS`), 14 days idle (`SESSION_IDLE_DAYS`); a new session id at
  sign-in, password change and role change. A one-year device cookie (`__Host-kh_device` /
  `kh_device`, `SameSite=Strict`) lets the owner's device skip that account's sign-in delay.
* **Plain HTTP** (`ALLOW_INSECURE_HTTP`, unset = automatic): sign-in, setup and registration over
  non-loopback plain HTTP are allowed while the server has at most one active account (counting the
  one being created); otherwise `400 {"detail": "HTTPS required…", "https_required": true}`. Open
  registration always needs HTTPS.
* **Throttling**: per account name (5 free failures, then 30 s doubling to 15 min, `429` with
  `Retry-After`), per client IP (`LOGIN_IP_MAX_FAILURES` in 10 min → 10-min block; on sign-in every
  refusal counts: a wrong password, the name-delay `429` and `400 https_required`; plus at most 30
  sign-in attempts per minute; IPv6 addresses count per /64, IPv4-mapped ones as IPv4; skipped for
  `TRUSTED_PROXIES` and rootless gateway addresses), 60 sign-ins per minute instance-wide (taken
  only after those cheap checks, right before the hash; queued up to 5 s, then `503`), 2 password
  hashes at a time (`503` + `Retry-After: 1`), 100 consecutive failures lock the account (an admin
  reset link or the CLI unlocks it). `POST /api/auth/login` is an `async` route: both waits are
  awaited on the event loop and only the database work and the hash run in worker threads, so a
  sign-in flood never ties up the thread pool other routes need. Unknown, disabled and locked
  accounts get the same answer after the same single hash. Other limits (`app/auth/ratelimit.py`):
  open registration 3/hour per IP (per /64), key tests 10/hour, exports 10/hour.
* **Last-admin rule**: the check and the write that depends on it run in one `BEGIN IMMEDIATE`
  transaction (`PATCH`/`DELETE /api/admin/users/{id}`, `DELETE /api/me`), so two admins removing each
  other at once leave one admin.
* **Errors** keep the `{"detail": "…"}` shape and may add keys: `reauth_required`, `setup_required`,
  `password_change_required`, `https_required`, `retry_after`, `field`, `problems` (password policy
  messages), `reason` (USDA key resolution), `locked_by_env`.
* **`X-KDL-Version`** (note 02 §5, §6 item 9): every `/api` response, errors included, carries the
  shell version (`app/pwa.py` `ApiVersionMiddleware`; the same 12-hex hash as `/sw.js`). The page asks its
  controlling worker for the version it was served from (`postMessage('VERSION')` → `{type: "kdl-version",
  version}`), `KH.api` passes every answer's header to `KH.pwa.versionSeen`, and on a difference the page
  fetches the new worker at once, whose install shows the "Update ready · Reload" toast. A page nobody has used yet, or one in the background with nothing typed and no dialog
  open, reloads by itself instead, at most once in ten minutes (`applyQuietly` in `js/pwa.js`). An open tab looks for an update every 15 minutes. API changes stay
  additive, so the old shell keeps working until the person reloads (a change that is not additive raises `API_VERSION`: "The API document and
  `GET /api/meta`").

```json
Me = {"id": 1, "username": "mum", "display_name": "Mum", "role": "admin",
      "auth_source": "local", "must_change_password": false, "created_at": "2026-10-06T08:00:00.000000Z"}
```

### `/api/auth`

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/auth/status` | public | → `{setup_required, auth_mode, registration ("invite"\|"closed"\|"open"\|"disabled"), insecure_http, https_required, password_min_length, password_max_length (128), instance_name, user: Me\|null, logout_url, no_login, passkeys, oidc: {enabled, label, providers: [{id, label}], only, password}, email_reset}`; `email_reset` is true when the sign-in page offers "Forgot your password?" (`EMAIL_ENABLED`, local sign-in, no `OIDC_ONLY`; note 34); `passkeys` is true in local mode when this address is a name, not an IP address (the sign-in page then offers a passkey, note 18); `oidc` says whether the sign-in page shows provider buttons, one per provider with its words (`label` is the first one's; never an issuer or client ID; note 24), whether `OIDC_ONLY` is on, and `password`: `on`, `off` (`OIDC_ONLY`) or `test_accounts` (`OIDC_ONLY` while the test accounts are on: only they use the password form; note 24 §13) |
| `GET /api/auth/oidc/start` | public | `?provider=<id>` (`default` for the provider of `OIDC_ISSUER`, else its name in `OIDC_PROVIDERS`; left out, the first; not in use: 404) → `303` to that provider's authorization endpoint (`response_type=code`, `scope`, `state`, `nonce`, `code_challenge` S256, `redirect_uri` = `<PUBLIC_URL>/api/auth/oidc/callback`, or `…/callback/<name>` for a named provider) and the cookie `__Host-kh_oidc` (`kh_oidc` on plain HTTP; `HttpOnly`, `SameSite=Lax`, `Path=/`, 10 minutes) whose hash is kept with the flow (in memory, single use, 10 minutes). Counts toward the per-address sign-in attempts, `oidc_start` (30 a minute) and `oidc_start_all` (300 a minute for everyone, per provider); at
most 10 flows wait per address (per person for link and re-entry) across providers and 10,000 in all, an equal share per provider, beyond which a start is refused (`full`, or `503`
"Too many sign-ins started. Try again soon." on the JSON starts) and nothing waiting is dropped; a blocked address, a provider that cannot be reached or a check that fails is a `303` to `/#/oidc/<word>` (`/#/oidc/<word>/<name>` for a named provider). 404 unless `AUTH_MODE=local` and `OIDC_ENABLED` (note 24 §3) |
| `GET /api/auth/oidc/callback`, `GET /api/auth/oidc/callback/{name}` | public | The first provider's way back, and a named provider's (note 24 §13); a flow started with another provider is not taken (it stays waiting, `expired`, nothing counted). `?code&state[&iss][&error]` → `303` to `/` with a session (as a password sign-in, `sessions.signed_in_with = 'oidc'`, no two-step code; audit `login.succeeded` with `via: oidc`) or to `/#/oidc/<word>` (`oidc.RESULTS`: `failed`, `expired`, `cancelled`, `unavailable`, `busy`, `no_account`, `domain`, `disabled`, `taken`, `name`, `invite`, `https`, `wrong_account`, `linked`, `confirmed`); every refusal of a flow this browser started, but `cancelled`, counts against the address (an unknown state or a cookie that does not match counts nothing and leaves the cookie), and one about a known account is audited `login.failed` with `via: oidc` and a `reason` word. The flow must be this browser's (the cookie), `iss` (when sent) the issuer; the code is exchanged through `app/egress.py` (no redirects, 10 s, 256 KiB) and only the ID token is read: RS256/384/512, PS256/384/512, ES256/384 or EdDSA, the key from the JWKS by `kid` (fetched again for an unknown one at most once a minute), `iss`, `aud` (and `azp`), `exp`/`iat` with 60 s of skew, `nonce`, `sub`. Account rules, in order: allowed domains, a known `(issuer, sub)` link, an invite flow, linking by email, sign-up, else `no_account` (note 24 §6) |
| `POST /api/auth/oidc/invite` | public + invite token | `?provider=` as for the start; `{token}` → `{url}` (and the flow cookie): the account is made at the callback with the invite's role, the invite used then; 400 not valid (counts as a per-IP failure), 403 registration closed, 400 HTTPS required |
| `POST /api/auth/reauth/oidc` | user (local, linked) | `?provider=` (left out: the first provider this person linked) → `{url}` for a flow with `prompt=login` and `max_age=0`; the callback marks this session re-entered when the same session comes back, the `(issuer, sub)` is this person's link and `auth_time` is no older than the flow; 409 without a link to that provider's issuer |
| `POST /api/auth/setup` | public + setup code | `{code, username, display_name?, password, off_enabled?}` (proxy mode: `{code}`, identity from the header) → `{user: Me}`; claims user 1 (keeps the migrated data), signs in. 400 wrong/expired code, 409 already set up. 404 in none mode |
| `POST /api/auth/login` | public | `{username, password, code?}` → `{user: Me, notice}` + cookies; with two-step sign-in on (note 17 §5), the right password and no `code` is a 401 `{detail, totp_required: true, field: "code"}` that is not counted, a wrong code the same 401 counted as a failed sign-in (audit `login.failed` with `via: "code"`), and a recovery code signs in once with a `notice` saying how many are left; 401 `{"detail": "Username or password is incorrect"}`, 429, 400 HTTPS required. 404 in proxy/none mode. With `OIDC_ONLY`, 403 `{detail, oidc_only: true}` before any work for every name but a test account's (the same answer for an unknown name; note 24 §13.2). `notice` (N12): "Your password was reset with a link from an admin on …" once, at the first password sign-in after an admin's reset link changed the password (compared with the newest `login.succeeded` audit event, not `last_login_at`, which the reset's own sign-in updates) |
| `POST /api/auth/logout` | user | → `{ok: true, redirect?}` (proxy: `PROXY_LOGOUT_URL`); deletes the session, expires both cookie names, `Clear-Site-Data: "cache", "storage"` |
| `POST /api/auth/register` | public + invite token (or open mode) | `{token?, username, display_name?, password}` → 201 `{user: Me}`, signed in. 403 closed/no invite, 400 bad token, 409 username taken; 403 `{oidc_only: true}` with `OIDC_ONLY` (an invite is redeemed with a provider) |
| `POST /api/auth/reset` | public + reset token | `{token, password}` → `{user: Me}`; claims the single-use link first (two racing requests: one 200, one 400), signs out every other session, voids the account's other open links, removes every passkey (audit `passkey.removed`, the owner's choice of 2026-11-06) and every link to a sign-in provider (audit `oidc.unlinked` with `via` and `count`, since 0.26.2; not with `OIDC_ONLY`, where the new password cannot sign in), clears `locked`, activates a new account. With two-step sign-in on it sets the password but does not sign in: `{user: null, totp_required: true}` |
| `POST /api/auth/reset/info` | public + reset token | `{token}` → `{username, display_name, new_account, expires_at}` for the page the link opens (the owner of an admin-created account never saw its username); 400 (counts as a per-IP failure) when the link is not valid. 404 in proxy/none mode |
| `POST /api/auth/forgot` | public | `{username}` → **always** `202 {detail: "If that account has a confirmed email, a link is on its way. It works for 1 hour."}` (note 34). For an active local account (not a test account) with a confirmed email: voids the account's open reset links, makes a reset link (`auth_tokens` purpose `reset`, `note: "email"`, `created_by` the account, 1 h) and emails `<PUBLIC_URL>/#/reset/<token>` after answering; audit `user.reset_link_issued` (`via: email`). 10 an hour per address (`forgot_ip`, 429); 3 an hour per typed name (`forgot_account`, counted for any name, then the same 202 and nothing sent). 404 unless `EMAIL_ENABLED` and `AUTH_MODE=local`; 403 `{oidc_only: true}` with `OIDC_ONLY`. A reset with such a link audits `user.password_changed` `via: email_link` |
| `POST /api/auth/email/confirm` | public + confirmation token | `{token}` → `{ok: true, username}`: confirms the address the link was sent to (`users.email_confirmed_at`), single use, deletes the account's other confirmation links; audit `email.confirmed`. 400 (a per-IP failure) when the link is wrong, used, older than 24 h or for an address the person has changed since; 409 when another account confirmed that address first. Does not sign in. 404 unless email is on |
| `POST /api/auth/passkey/options` | public | → `{challenge_id, publicKey: {challenge, rpId, timeout, userVerification: "required", allowCredentials: []}}` for `navigator.credentials.get`; a single-use challenge for 5 minutes, kept in memory. 30 a minute per address (`passkey_options`); the per-address sign-in block and HTTPS rule apply. 404 in proxy/none mode (note 18 §5) |
| `POST /api/auth/passkey` | public | `{challenge_id, credential}` (the `PublicKeyCredential.toJSON()` of the answer) → `{user: Me, notice}` + cookies, as a password sign-in but without the two-step code. Every failed check is the same 401 `"That passkey did not work. Try again, or sign in with your password."`, counted against the address (audit `login.failed` with `via: "passkey"` when the passkey is known); a signature counter that did not go up is refused and audited `passkey.counter_went_back`. Success: audit `login.succeeded` with `via: "passkey"`. 404 in proxy/none mode |
| `POST /api/auth/reauth/passkey/options` | user (local) | → `{challenge_id, publicKey}` for `navigator.credentials.get` listing only this person's passkeys (`allowCredentials`), with a challenge tied to them. 409 with no passkey; 30 a minute (`passkey_options`). Note 18 §10 |
| `POST /api/auth/reauth/passkey` | user (local) | `{challenge_id, credential}` → `{ok: true, reauth_until}`, as `/api/auth/reauth` with a password: only this person's own passkey counts, with the checks of a passkey sign-in. A failure is 403 `"That passkey did not work. Try again, or type your password."` and counts toward the same five failures as a wrong password (the fifth signs the device out: 401); audit `login.failed` with `via: "passkey_reauth"` |
| `POST /api/auth/reauth` | user (local) | `{password}` → `{ok: true, reauth_until}`; wrong → 403; 5 wrong in a row revoke the session (401) |

Usernames (local): 3–64 of `a-z 0-9 . _ @ + -` after NFKC + casefold (stored as typed for display).
Passwords: 15–128 code points (`PASSWORD_MIN_LENGTH`, 8–64), NFC, no composition rules; refused when
on the blocklist (10,000 most common NCSC entries ≥ 8 characters), equal to the username, display
name or app/instance name, one repeated character or a straight keyboard/alphabet/digit run;
optional HIBP check (`PASSWORD_BREACH_CHECK`, off by default; the k-anonymity range API through
`app/egress.py`'s `CheckedTransport`, no redirects, `trust_env=False`). Tokens in links travel in the URL fragment:
`/#/setup`, `/#/invite/<id>.<verifier>`, `/#/reset/<id>.<verifier>`; links are built from
`PUBLIC_URL` (else the request's origin).

### `/api/me`

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/me` · `PATCH /api/me` | user | → Me; PATCH `{display_name}` |
| `DELETE /api/me` | user + password | `{password, confirm: "DELETE"}` → 204, cookies cleared, `Clear-Site-Data`; an account with no password (made through the provider, note 24 §8) needs a recent re-entry instead (`403 reauth_required` otherwise); 409 for the last active admin, and always 409 with `AUTH_MODE=none` (every request is user 1; start-up also recreates a missing user 1 in that mode). Deletes the account and everything it owns (cascade), after deleting the unused invites and links it created |
| `POST /api/me/password` | user (local) | `{current_password, new_password}` → `{user: Me}`; signs out other devices, voids open reset links for the account, renews this session |
| `GET /api/me/email` | user | → `{available, reason ("off"\|"mode"\|"test_account"\|null), email, confirmed, confirmed_at}`: the person's own address (note 34); nobody else is ever shown it |
| `PUT /api/me/email` | user *(re-auth)* | `{email}` → the same shape plus `{sent, message}`: saves the address lower case, not confirmed, voids older confirmation links and the reset links sent by email, and emails a confirmation link (`<PUBLIC_URL>/#/confirm-email/<token>`, 24 h); `sent: false` with a sentence when the mail server refused (the address is kept). The same confirmed address again: nothing changes. 400 `field: email` for an address `app/mail.check_address` refuses; 409 email off or a test account; 404 outside local sign-in; 5 an hour per person (`email_confirm`). Audit `email.set` |
| `DELETE /api/me/email` | user | → 204: removes the address and its links (no email, no re-auth needed); audit `email.removed` when there was one |
| `GET /api/me/totp` | user | → `{available, enabled, enabled_at, recovery_codes_left, required}` (never the secret); `available` is false outside local mode and for a proxy account; `required` is true for an admin while `auth.require_two_step_admins` is on |
| `POST /api/me/totp/setup` | user (local) *(re-auth)* | → `{secret, uri, issuer, account, digits: 6, period: 30}`: a new pending secret (the only time it leaves the server; replaces an unfinished one). `uri` is the `otpauth://totp/…` link for a QR code. 409 when on |
| `POST /api/me/totp/enable` | user (local) *(re-auth)* | `{code}` → `{recovery_codes: [10], signed_out: n, enabled, enabled_at, recovery_codes_left}`: on when the code is right for the pending secret (that step counts as used); the other sessions are signed out; audit `totp.enabled`. 400 wrong code (`field: code`), 409 nothing pending or already on, 429 after 10 tries in 15 minutes (`totp_enable`) |
| `POST /api/me/totp/recovery-codes` | user (local) *(re-auth)* | → `{recovery_codes: [10], …status}`: a new set, the old one void; audit `totp.recovery_codes_renewed`. 409 when off |
| `DELETE /api/me/totp` | user (local) *(re-auth)* | → 204: off (or an unfinished setup dropped), recovery codes deleted, sessions kept; audit `totp.disabled` (`via: self`) when it was on |
| `GET /api/me/passkeys` | user | → `{available, usable, reason, passkeys: [{id, name, created_at, last_used_at, backed_up}], max: 10}` (never a key or credential ID); `usable` is false, with `reason`, when the server is opened by an IP address |
| `POST /api/me/passkeys/options` | user (local) *(re-auth)* | → `{challenge_id, publicKey}` for `navigator.credentials.create`: the RP (`PUBLIC_URL`'s host, else this request's), the person's user handle, ES256/EdDSA/ES384/ES512/RS256, `residentKey: "required"`, `userVerification: "required"`, `attestation: "none"`, the person's passkeys as `excludeCredentials`. 409 at 10 passkeys or on an IP address; 30 a minute (`passkey_options`) |
| `POST /api/me/passkeys` | user (local) *(re-auth)* | `{challenge_id, name?, credential}` → 201 the new item: the WebAuthn §7.1 checks (`app/auth/webauthn.py`); audit `passkey.added`. 400 with the reason when a check fails or the challenge is used, old or someone else's; 409 at 10 or when the passkey is already stored |
| `PATCH /api/me/passkeys/{id}` | user (local) | `{name}` → the item; 404 if not yours |
| `DELETE /api/me/passkeys/{id}` | user (local) *(re-auth)* | → 204; audit `passkey.removed` (`via: self`); 404 if not yours |
| `GET /api/me/oidc` | user | → `{available, enabled, label, providers: [{id, label, linked}], links: [{id, provider (the issuer's host), provider_id, name, email, created_at, last_used_at, current}], can_link, has_password, passkeys}` (`provider_id` and `name` are null, and `current` false, for a provider no longer in use; `can_link`: a provider in use is not linked yet) (never a subject or a token); works while sign-in with a provider is off, for a link left from before |
| `POST /api/me/oidc/link` | user (local) *(re-auth)* | `?provider=` as for the start → `{url}` (and the flow cookie); the callback links only when this same session comes back and that provider account is not linked to someone else (`taken`); audit `oidc.linked` (`via: settings`). Linking and re-auth callbacks expire if a password change is required before completion. 409 when already linked to this issuer; 404 unless it is on |
| `DELETE /api/me/oidc/{id}` | user (local) *(re-auth)* | → 204; audit `oidc.unlinked` (`via: self`). 409 when it is the last way in (no password, no passkey, no other link); 404 if not yours |
| `GET /api/me/shares` | user | → `{enabled, notes, areas, roles, max: 10, sharing: [{id, name, username, areas, since, until, last_viewed_at, last_viewed_area, active, role, may_plan, may_log, may_use_saved_meals, may_suggest, may_note, helper_changes}], codes: [{id, areas, days, created_at, expires_at, role}], invites: [{id, username, areas, role, days, created_at, expires_at}]}` (never a link); `enabled` false while `sharing.enabled` is off; 404 in `AUTH_MODE=none` |
| `POST /api/me/shares` | user *(re-auth)* | `{areas, days?, role?}` (`role` `viewer` by default; `care_helper` adds `food`) (1 to 5 of `food`, `labs`, `body`, `symptoms`, `activity` (step 30); `days` 1 to 365 makes the share end that long after it is accepted, absent or null: until stopped) → 201 `{code, link}`: `/#/share/<id>.<verifier>`, shown only here, works once for 7 days; 409 at 5 unused links or 10 shares; audit `share.code_created` |
| `DELETE /api/me/shares/{id}` | user | → 204: stops a share (audit `share.ended`, `by: owner`) or cancels a link (`share.code_cancelled`); 404 if not yours or already ended |
| `POST /api/me/shares/invite` | user *(re-auth)* | `{username, areas, days?, role?}` → 201 `{id, username, areas, role, days, created_at, expires_at}`, the **same answer whether or not the name is an active account** (note 25 §3); a second invite to the same name replaces the first; 400 your own name; 409 at 5 waiting invites or 10 shares; 20 tries an hour per account and address (`care_invite`); audit `care.invited` (no name) |
| `DELETE /api/me/shares/invites/{id}` | user | → 204: cancels a waiting invite; audit `care.invite_cancelled`; 404 if not yours, answered or lapsed |
| `PUT /api/me/shares/{id}/role` | user | `{role}` (`viewer`, `care_helper`, `caregiver`) → the share as `GET /api/me/shares` lists it; sets the four switches to the preset (note 29 §2); a role that plans or logs adds `food`; audit `care.role_changed`; 404 if not yours or ended |
| `PUT /api/me/shares/{id}/switches` | user | `{areas?, may_plan?, may_log?, may_use_saved_meals?, may_suggest?}` (strict booleans; only what is sent changes) → the share; any switch on adds `food`; `role` is worked out (`custom` when no preset matches); audit `care.switches_changed`; 404 if not yours or ended |
| `GET /api/me/suggestions` | user | → `{enabled, suggestions: [{id, share_id, from_name, date, meal, items: [{food_id, name, serving_desc, servings, available}], note, swap, created_at, expires_at, answer, answered_at, fit: {totals, unknown, day_status}}]}`, the open ones, oldest day first; `swap` is null, or `{name, serving_desc, servings, planned}` for a food swap; `enabled: false` and `[]` while sharing is off (never 404, so the Plan tab never fails a request) |
| `POST /api/me/suggestions/{id}/accept` | user | → `{entries, skipped}`: one planned entry of the person's own per food they can still use; a swap also deletes the planned food it replaces, in the same step; 409 when none is left or the swapped food is not planned there any more; audit `suggestion.accepted`; 404 if not yours or not open |
| `POST /api/me/suggestions/{id}/decline` | user | → 204; audit `suggestion.declined`; 404 if not yours or not open |
| `GET /api/me/notes?before=&limit=` | user | → `{enabled, unread, notes: [{id, from: {name, removed}, area, date, body, version, created_at, edited_at, read_at, can_reply, replies: [{id, body, version, created_at, edited_at, read_at}]}], new_replies: [{share_id, name, count}]}`: notes from your Care team, newest first, at most 50 a page (`before`: the last `id` you have); `can_reply`: the writer can still read an answer; `new_replies`: unread answers to notes you wrote; `enabled: false`, `unread: 0` and `[]` while notes or sharing are off and in `AUTH_MODE=none` (never 404, so Today never fails a request) |
| `POST /api/me/notes/{id}/read` | user | `If-Match: "<version>"` (428 without) → 204; already read is 204; a version that is not the note's now is 412 `{detail, current}`; no audit row |
| `DELETE /api/me/notes/{id}` | user | → 204, read or not, with your replies to it; gone for the author too; audit `care_note.deleted` (target the note, no text); 404 if not yours |
| `POST /api/me/notes/{id}/replies` | user | `{body}` → 201 the reply. 400: empty, over 1,000 characters, or the text check; 409 before you read the note, when its writer cannot read answers now, or at 500 notes and replies; 429 at 10 replies to one person in 24 hours; audit `care_note.replied` (target the writer, no text) |
| `PUT /api/me/notes/{id}/replies/{reply_id}` | user | `If-Match` (428, 412) `{body}` → the reply; only while unread (409) |
| `DELETE /api/me/notes/{id}/replies/{reply_id}` | user | → 204, read or not; audit `care_note.reply_deleted` |
| `GET /api/me/notes/alerts` | user | → `{enabled, email: {on, available, reason}, push: {on, available, devices}}`; `reason` is `off` (the server has no email), `no_address` or null |
| `PUT /api/me/notes/alerts` | user | `{email?, push?}` → the same; turning one on needs it available (409); audit `note_alerts.changed`; 404 while notes are off and for test accounts |
| `GET /api/me/sessions` | user | → `{sessions: [{id, created_at, last_seen_at, expires_at, user_agent, ip_prefix, current}]}` |
| `DELETE /api/me/sessions/{id}` | user | → 204 (404 if not one of yours) |
| `POST /api/me/sessions/revoke-others` | user *(re-auth)* | → `{revoked: n}` |
| `GET /api/me/settings` · `PATCH /api/me/settings` | user | → `{settings: {key: {value, source ("env"\|"user"\|"instance"\|"default"), editable}}}`; PATCH `{key: value \| null}` (null = back to inherited); 400 invalid/unknown, 403 not a personal key, 409 locked by env |
| `GET /api/me/keys` | user | → `{providers: [KeyItem]}` |
| `PUT /api/me/keys/{provider}` | user *(re-auth)* | `{api_key, test?}` → KeyItem (+ `test: "ok"\|"rejected"\|"unreachable"`); 8–512 printable ASCII, no spaces; 403 when personal keys are off |
| `DELETE /api/me/keys/{provider}` | user *(re-auth)* | → 204 |
| `GET /api/me/usage` | user | → `{days: 30, usage: [{provider, scope, today, last_30_days}], by_day: [...]}` |
| `GET /api/me/activity?before=&limit=` | user | → `{events: [AuditEvent]}` (own sign-in, session, password, key and export events: events about the person's account, whoever acted, and their own actions except those on another account) |
| `GET /api/me/tokens?family=` | user | `family` is `assistant` (default, so the Assistant access screen is unchanged) or `device` (else 400) → `{family, enabled, max_active: 5, expiry_days: [30, 90, 365, "never"], default_expiry_days: 90, never_allowed, tokens: [TokenItem]}` (`"never"` only while `tokens.allow_never_expiring` is on; a TokenItem has `never_expires`, and `expires_at: null` when it is true) for that family only; `enabled` is that family's switch (`assistant.enabled` / `push.enabled`); works while it is off. A device token's item also holds `kind` (`shortcut` or `app`) and `sent: {weights, readings}`; an app token's `sent` also has `entries`, `foods`, `labs` and `symptoms` ("Assistant access tokens", "Device tokens and `/push/v1`") |
| `POST /api/me/tokens` | user *(re-auth)* | `{name, expires_in_days?: 30\|90\|365\|"never", can_log?: bool = false, can_prefs?: bool = false, family?: "assistant"\|"device" = "assistant", kind?: "shortcut"\|"app"}` → 201 TokenItem + `token` (the only time it is sent); `can_log` adds the scope `assistant:log` (save food and recipes) and `can_prefs` the scope `assistant:prefs` (remember tastes: `set_food_preference`), two separate choices, neither giving the other (both give `assistant:read`); both are a 400 for a device token. A device token's `kind` is `shortcut` (default: the one scope `body:write`) or `app` (`body:write` and `app:add`, note 38 §5.5); `kind` is a 400 for an assistant token; 409 that family's switch is off, 400 five active **in that family**, 429 after 20 in an hour (both families together) |
| `DELETE /api/me/tokens/{id}` | user | → 204 (also while the switch is off; an ended token: no change); 404 if not yours |
| `DELETE /api/me/tokens/{id}/body-rows` | user | "Delete what it sent": → `{deleted: {weights, readings}}` after deleting every weight and reading the person's **device** token `id` sent (`api_token_id`), nothing else; for an app token also `{entries, labs, symptoms, foods}`: the rows its receipts say it added (`app_sync_rows`, `added = 1`), and its own foods that nothing of the person's uses any more; works for a revoked or expired token still listed; audit `body.token_rows_deleted`; 404 if not yours, not a device token or already purged |
| `GET /api/me/export.zip` | user *(re-auth)* | → `application/zip` (`Content-Disposition: attachment; filename="kidney-health-<username>-<date>.zip"`, `Cache-Control: no-store`) with `export.json`, `log.csv`, `foods.csv`, `meals.csv`, `labs.csv`, `symptoms.csv`, `weights.csv`, `blood_pressure.csv`, `activity.csv`, `workouts.csv`, `pantry.csv`, `README.txt`; no passwords, sessions or keys |
| `POST /api/me/import?dry_run=&merge=&replace_profile=` | user *(re-auth)* | body: the `export.json` file as `application/json` (up to `MAX_IMPORT_BYTES`, 16 MiB, for this path only) → the report below; 400 the file is refused (naming the record kind and position), 409 the account has data and `merge` was not set, 413 too large, 415 not JSON, 429 after 20 in an hour. See "Import of `export.json`" |

```json
KeyItem = {"provider": "usda", "label": "USDA FoodData Central",
           "own": {"set": true, "last4": "9xQz", "updated_at": "…"},          // or {"set": false}; {"set": true, "status": "unreadable"} after a lost SECRET_KEY
           "shared": {"available": true, "remaining_today": 187, "daily_limit": 200},
           "user_keys_allowed": true, "effective": "own" | "shared" | "none"}
export.json = {"format": "kidney-health-export", "version": 1, "exported_at", "app_version",
               "user": {username, display_name, created_at}, "profile", "settings", "log_entries",
               "custom_foods", "linked_foods", "meal_templates", "lab_results",
               "symptoms",           // [{id, date, symptom, label, severity, note, created_at}] oldest day first (schema step 15); an optional list added to version 1
               "weights",            // [{id, date, time, kg, context, note, source, source_key, created_at, updated_at}] oldest day first (schema step 18); optional, likewise
               "blood_pressures",    // [{id, date, time, systolic, diastolic, pulse, context, note, source, source_key, created_at, updated_at}] (schema step 18); optional, likewise
               "ai_audit", "activity",
               "food_preferences",   // [{food_id, name, preference, created_at, source, updated_at}] (schema steps 5 and 17): preference like | less | not_for_me | neutral, source person | ask | assistant
               "ai_usage", "ai_consents", "ai_provider",   // AI (schema step 6), see "Data, export, deletion and retention"
               "builtin_foods"}      // [{id, name, fdc_id}]: the built-in foods the person's entries, meals and food preferences use (import)
// linked_foods items: {id, name, source, fdc_id, linked_at, gtin, food}; food = the whole record, shaped like a custom_foods item (import)
// log_entries items: the API's Entry without "version" (it is worked out from the content, so a new export stays importable by an older
//   server); the import accepts and ignores a "version" key
```

### Import of `export.json` (`POST /api/me/import`, `app/data_import.py`)

The body is the exact JSON file the export wrote. The browser (`js/views/settings.js`, Settings → Account → Your
data → Import from a file) takes the export `.zip` itself or the `export.json` inside it (a `.zip` is opened on the device and
only its `export.json` is read, up to 16 MiB: see "Reading a .zip in the browser" below; the server never gets an archive),
leaves out the sections the import never reads (`user`, `ai_audit`,
`activity`, `ai_usage`, `ai_consents`, `ai_provider`), calls it with `dry_run=1`, shows the report and imports
with a second call. Both calls need the password entered recently, the app header (CSRF) and the signed-in
person; they act on that person only (`user.id`), never on a name or id in the file.

The Import button belongs to the checked file and options. Changing a choice disables the previous button
until the new check returns. During the actual import, file selection, options and Cancel are disabled; a
write already sent cannot be cancelled. On failure the reviewed file and choices remain available. Cancel
still forgets a preview and invalidates an outstanding dry run.

* **Reading the file** (`parse_export`, nothing is written until all of it is good). `json.loads` refuses NaN,
  Infinity, numbers beyond a float and whole numbers beyond 2^53 (what a browser holds exactly). `format` must be `kidney-health-export` and `version` `1` (others: 400 with
  the version named). Then pydantic models with `extra="forbid"`, strict types and bounded lists and strings, built
  on the API's own limits and validators (`FoodCreate`'s bounds and `validate_nutrients`/`validate_flags`/
  `validate_gtin`, `LogCreate`'s servings, grams, date and 500-character note, `MealTemplateCreate`'s name and
  note, `LabCreate` for every lab result, `ProfileUpdate` for the profile with its targets, the settings
  registry's own models for the settings), so an imported record is never one the API would refuse. Lists are
  capped (30,000 entries, 5,000 own foods, 5,000 linked foods, 1,000 saved meals of at most 100 foods, 5,000 labs,
  1,000 food preferences, 200 settings). Timestamps must be real UTC times from 2000 to tomorrow. A source address
  must be an Open Food Facts product page or the FoodData Central address, a licence one the app writes. The first
  problem refuses the whole file: `400 {"detail": "The file was not imported. log_entries[17].servings: …", "kind":
  "log_entries", "index": 17}`; messages are cut at 200 characters and never repeat a value. Food ids must be
  unique across `custom_foods`, `linked_foods` and `builtin_foods`. Top-level keys the export does not write are
  refused. `user`, `ai_audit`, `activity`, `ai_usage`, `ai_consents` and `ai_provider` are accepted and **never read**.
* **Never imported, even if present:** the `user` section, passwords, sessions, assistant tokens, AI keys, providers,
  consents and usage, AI and sign-in activity, other people's data, instance settings, and the personal settings that
  are consents (`food.off_consent`, `ai`). Ids are never taken from the file. The ids of entries, saved meals and labs
  are dropped; `client_id` is dropped (a replay token of the device that made it).
* **Foods first** (`Importer.resolve_foods`), each file id mapped to an id here: an own food equal to one the person
  already has (name, brand, category, serving, values, flags, notes, barcode, hidden) is reused, else inserted by
  `foods.insert_food` after the additive scan of `POST /api/foods`; a linked USDA food (`fdc_id`) or Open Food Facts
  food (barcode) is linked with `foods.link_food` when this server has the same shared row (and its name, or serving
  weight when the file has the record, agrees), otherwise it is kept as an own food made like `POST
  /api/foods/{id}/copy` when the file carries its record, and otherwise reported as skipped. **A shared row is never
  created from a file.** A built-in food is found by `builtin_foods[].fdc_id` (or its name when it has none); in a file
  without `builtin_foods` an id that the file describes nowhere is tried as a built-in food id, and must carry one of
  the names the file gives it. Only `source = 'builtin'` rows are ever matched by id.
* **Then** entries (`insert_entry` with the file's `created_at`/`updated_at`, `purpose` kept as it was, `grams`
  dropped for a food whose serving weight does not describe its values), saved meals (`insert_template`; a food that
  cannot be matched is dropped from the meal, listed, and named in the meal's note ("Imported without 1 food that
  could not be matched: …") so its totals never read as complete; a meal left with none is skipped), labs (the canonical value
  recomputed from `entered_value` and `entered_unit`), food preferences (`like`, `less`, `not_for_me` or `neutral`
  with the file's `source` and `updated_at`; a file from before schema step 17 has neither, and its rows import as
  `person`, changed when made; the app's limits are 1,000 in all and 500 "Not for me"). **The nutrient numbers
  of an entry are recomputed from its food and servings, never taken from the file.** An entry, saved-meal food or
  food preference that cannot be matched is skipped and listed (kind, position, a short label and the reason).
* **Duplicates.** If the account has any log entry, own food, saved meal, lab result, symptom, weight or blood pressure reading and `merge` is not set, nothing is
  imported: a dry run answers `200` with `can_import: false` and `blocked: {code: "account_not_empty", existing}`, the
  import `409`. With `merge=1` what is already there is left out, counted against what the account had before the
  import (so a file with the same entry twice adds one when the account has one): an entry by (date, meal, food,
  servings, grams, status, created time), an own food as above, a saved meal by (name, note, slot, foods and servings),
  a lab result by (test, date, value as shown), a weight or blood pressure reading that came from an import by its `source_key` (a typed one by
  its date, time, numbers, context and note; a 21st weight or 31st reading of a day is skipped and listed), a food preference (by food, whatever
  its value) and a shared-food link by their keys. There is no "replace my data" mode: the choices are the ones above.
* **Profile.** Only with `replace_profile=1` (default off): the profile fields, the targets (replaced, not merged;
  `profile.apply_profile_changes`, the body of `PUT /api/profile`; a stage or diabetes type the file marks "not chosen
  yet" stays unchosen) and the settings `guidance`, `ui.theme`, `user.units.labs`, `food.scan_prefer_camera`, `user.units.weight`,
  `user.units.height`, `body.weight_alarm` and `body.bp_goal` (the last two are the numbers the person's care team gave them; validated by the registry; a locked one
  is skipped and listed). They are clinical settings the person may have
  agreed with their care team on this server.
* **One transaction.** After parsing, `BEGIN IMMEDIATE`, then everything above, then (import only) the audit row and
  `COMMIT`; any error rolls back. A dry run does the same work and rolls it back, so its answer is exactly what the
  import would do and it writes nothing (no row, no id, no revision). A locked database answers 503.
* **Report** (both calls): `{dry_run, imported, can_import, blocked, file: {format, version, exported_at, app_version,
  records}, options: {merge, replace_profile}, counts: {log_entries, custom_foods, shared_foods_kept_as_own,
  shared_foods_linked, built_in_foods_matched, meal_templates, lab_results, symptoms, weights, blood_pressures, food_preferences, profile, settings},
  already_there: {…}, skipped: {total, shown (≤ 100 of {kind, index, label, reason}), by_kind, more}, not_selected,
  not_imported, rule}`.
* **Activity.** One `data.imported` row (user-visible) with `log_entries`, `custom_foods`, `meal_templates`,
  `lab_results`, `symptoms`, `weights`, `blood_pressures`, `food_preferences`, `merge` and `profile`: counts only, no content.
* **Size and cost.** `MAX_IMPORT_BYTES` (16 MiB) is registered with `security.register_body_limit` for exactly
  `/api/me/import`; every other path keeps `MAX_BODY_BYTES`. Measured: a year at eight entries a day is 3.5 MB as
  the export writes it (2.2 MB minified); a 15 MB file with 13,000 entries imports in about 1.5 s and needs about
  90 MB of extra memory (the shipped containers are limited to 512 MB). Twenty requests per person per hour
  (`import` in `app/auth/ratelimit.py`), dry runs included.
* **Tests:** `tests/test_data_import.py` (round trip into a fresh server, dry run writes nothing, all or nothing,
  extra fields, version, NaN, 413, secrets in a crafted file, another person's rows and colliding ids, duplicates,
  built-in and USDA foods, re-authentication, CSRF, the activity row), `tests/test_data_import_ui.py`,
  `tests/test_auth_coverage.py`, and `test_isolation_v03.py` (every table the import writes).

`last4` is shown only for keys of 20 characters or more. Keys are never returned, logged or
audited; they are sealed with Fernet under keys derived from `SECRET_KEY` (`app/crypto.py`).

### `/api/admin` (admins; every write *(re-auth)*)

| Method and path | Body → response |
|---|---|
| `GET /api/admin/users` | → `{users: [{id, username, display_name, role, status, auth_source, can_use_shared, must_change_password, has_password, created_at, last_login_at, reset_link, assistant_tokens, device_tokens}]}`; `reset_link` is the open reset or setup link (`{id, created_by, created_at, expires_at}`, never the token) or `null`; `assistant_tokens` and `device_tokens` are how many active tokens of each family the person has (numbers, never a token; also in the `user` of the POST/PATCH answers); `two_step`: whether two-step sign-in is on; `passkeys`: how many passkeys the person has |
| `POST /api/admin/users` | `{username, display_name?, role}` → 201 `{user, setup_url, expires_at}`: a `pending_setup` account and a one-time link (`/#/reset/…`, `registration.invite_ttl_days`) where the person sets a password. Proxy mode: pre-creates the proxy identity (`setup_url: null`) |
| `PATCH /api/admin/users/{id}` | any of `{role, status ("active"\|"disabled"), can_use_shared, must_change_password (true), display_name}` → `{user}`. 409 when it would leave no active admin, for disabling yourself, or enabling a locked/new account (use a reset link). A role change or disabling signs the person out. Demoting or disabling an admin deletes every unused invite and reset/setup link they created (audit detail `links_revoked`); disabling also voids the account's own open link |
| `DELETE /api/admin/users/{id}` | `{confirm_username}` → 204 (cascade); 409 for yourself or the last admin. The person's unused invites and links are deleted first (`auth_tokens.created_by` is `ON DELETE SET NULL`) |
| `POST /api/admin/users/{id}/reset-link` | → `{url, expires_at}` (24 h, single use; also unlocks; voids the account's older link) |
| `DELETE /api/admin/users/{id}/reset-link` | → 204, voids the account's open reset or setup link (404 when there is none); audit `user.reset_link_revoked` |
| `POST /api/admin/users/{id}/revoke-sessions` | → `{revoked: n}` |
| `POST /api/admin/users/{id}/revoke-tokens` | → `{revoked: n}`: ends every active token of the person, **assistant and device tokens alike** (`api_tokens.revoke_all`, reason `admin`; works while `assistant.enabled` and `push.enabled` are off; `n: 0` and no audit row when there is none); 404 for an unknown id; audit `api_token.revoked` (actor the admin, target `user`, details `reason`, `count`). The person's Settings then lists them as revoked |
| `DELETE /api/admin/users/{id}/totp` | → `{removed: bool}`: turns off the person's two-step sign-in and deletes their recovery codes, for someone who lost both the phone and the codes (note 17 §2); sessions kept; 404 for an unknown id; audit `totp.disabled` (actor the admin, `via: admin`) |
| `DELETE /api/admin/users/{id}/oidc` | → `{removed: n}`: deletes all of the person's links to a sign-in provider, for a lost or taken-over provider account (note 24 §6); sessions kept; 404 for an unknown id; 409 when it is the admin's own account and would leave them no way in (since 0.26.2); audit `oidc.unlinked` (actor the admin, `via: admin`, `count`) when there were any. The users list adds `oidc_links`, how many links each person has |
| `DELETE /api/admin/users/{id}/passkeys` | → `{removed: n}`: deletes all of the person's passkeys, for a lost or stolen device (note 18 §2); sessions kept; 404 for an unknown id; 409 when it is the admin's own account and would leave them no way in (since 0.26.2); audit `passkey.removed` (actor the admin, `via: admin`, `count`) when there were any |
| `GET /api/admin/invites` · `POST /api/admin/invites` · `DELETE /api/admin/invites/{id}` | POST `{role, note?, ttl_days? (1–90)}` → 201 `{invite, url, expires_at}` (the URL is shown once); list → `{invites: [{id, role, note, created_by, created_at, expires_at, used_at, state}]}`; 409 when registration is `closed` or in proxy mode |
| `GET /api/admin/settings` · `PATCH /api/admin/settings` | → `{settings: {key: {value, source, locked_by_env, scope}}}`; PATCH `{key: value \| null}`, audited with old and new values |
| `GET /api/admin/keys` · `PUT/DELETE /api/admin/keys/{provider}` | shared keys: `{providers: [{provider, label, shared: {set, source ("db"\|"env"), locked, last4?, updated_at?}}]}`; PUT `{api_key, test?}`; an env key (`USDA_API_KEY[_FILE]`) is locked (409); 403 in none mode |
| `GET /api/admin/usage?days=30` | → `{days, usage: [{user_id, username, provider, key_scope, requests}]}` (counts only) |
| `GET /api/admin/audit?before=&limit=` | → `{events: [{id, at, actor_user_id, ip_prefix, action, target_type, target_id, details}]}` |
| `GET /api/admin/about` | → `{version, schema_version, database: {bytes, free_bytes}, auth_mode, accounts, https, public_url, secret_key: {source, on_data_volume, warning, secrets: {current, older_key, unreadable}}, proxy: {first_forwarded_peer, ignored_identity_headers, …}, pre_v3_backup, last_backup_at, backup_reminder_days, oidc: {enabled, issuer, client_id, secret ("set"\|"not set"), scopes, private_issuer_allowed, redirect_uri, discovery ("ok" or a short reason)}}` (never the client secret; note 24 §10) (`BACKUP_REMINDER_DAYS`, 0 = no reminder; `last_backup_at` is the newest `backup.created`, which `app.admin backup` and `app.admin record-backup` write) |
| `POST /api/admin/email/test` | *(re-auth)* → `{sent: true, to}`: a test email to the admin's own confirmed address, waiting for the mail server (note 34). 409 email off, or no confirmed address; 502 `{detail, error}` with a plain reason when sending failed. Shares `email_confirm`. `GET /api/admin/about` has `email: {enabled, configured, host, port, security, sender, login}` (never the password), and `GET /api/admin/users` has `email_confirmed` per account (never the address) and `reset_link.via` (`"email"` or `"link"`) |

With `AUTH_MODE=none` the users and invites routes answer 404.

**Admins must use two-step sign-in** (`auth.require_two_step_admins`, instance, bool, default false, env
`AUTH_REQUIRE_TWO_STEP_ADMINS`; design note 17 §10). While on, `require_admin` (every `/api/admin` route) answers a local admin in
`AUTH_MODE=local` who has no two-step sign-in with `403 {"detail", "two_step_required": true}`; the person's own routes, `/api/me/totp`
included, keep working. `PATCH /api/admin/settings` turning it on is `409` (`field: auth.require_two_step_admins`) unless the admin
making the change has it on. No effect in proxy or `none` mode, nor for a session the sign-in provider started
(`sessions.signed_in_with = 'oidc'`: the provider's own factors count, note 24 §9; `GET /api/me/totp` then says `required: false`).

**Sign-in with a provider** (design note 24; `app/auth/oidc.py`, `app/auth/oidc_api.py`). Off unless `OIDC_ENABLED=true`, which
needs `AUTH_MODE=local`, `PUBLIC_URL`, `OIDC_ISSUER` (exact; `https://`, plain `http://` only for a loopback host) and
`OIDC_CLIENT_ID`; `OIDC_CLIENT_SECRET_FILE` (the secret only as a file: `OIDC_CLIENT_SECRET` stops the start; without it a public
client), `OIDC_SCOPES` (`openid email profile`, must include `openid`), `OIDC_ALLOW_PRIVATE_ISSUER` (false). These are env only
(`Settings.oidc`, `OidcEnv`). Who may get in are instance settings with env locks: `auth.oidc.button_label` (`OIDC_BUTTON_LABEL`,
"Sign in with single sign-on"), `auth.oidc.allow_signup` (`OIDC_ALLOW_SIGNUP`, false), `auth.oidc.link_by_email`
(`OIDC_LINK_BY_EMAIL`, false: only a `pending_setup` non-admin account an admin made, with no password, passkey or link, whose
username equals the verified email as plain lower-case ASCII; it is activated, its setup link voided, and the admin groups are not
applied on that sign-in; security review 2026-10-30), `auth.oidc.allowed_domains`
(`OIDC_ALLOWED_DOMAINS`, a comma list; when set the email must be verified and in it, and `hd` too, which Google as the issuer must
send) and
`auth.oidc.admin_groups` (`OIDC_ADMIN_GROUPS`, a comma list; with a `groups` claim the role follows it at each sign-in, never
demoting the last active admin; audit `user.role_changed` with `via: oidc_groups`, the person's other sessions signed out).
Accounts made through the provider have `auth_source = 'local'` and no password; the step-3 value `'oidc'` stays unused.
**Several providers** (note 24 §13.1): the variables above are the first provider (id `default`); `OIDC_PROVIDERS` (a comma list of
names, at most four providers in all, not `default`, no issuer twice) adds named ones, each with `OIDC_<NAME>_ISSUER`,
`_CLIENT_ID`, `_CLIENT_SECRET_FILE` (file only), `_SCOPES`, `_ALLOW_PRIVATE_ISSUER`, and the overrides `_BUTTON_LABEL` (default
"Sign in with <Name>"), `_ALLOWED_DOMAINS`, `_ADMIN_GROUPS`, `_ALLOW_SIGNUP` (unset: the instance setting; linking by email is
instance-wide only). `OidcEnv.providers`, `OidcEnv.all()`; one `OidcClient` per provider in `app.state.oidc_providers` (the first
also `app.state.oidc`) sharing one `FlowStore` whose flows record their provider. Each provider's redirect URI is its own
(`…/callback/<name>`); links stay keyed by issuer (no schema step). **`OIDC_ONLY`** (note 24 §13.2; env only, off; the start
refuses it without a provider): password sign-in and password sign-up refused (test accounts keep the password), passkeys,
reset and setup links and first-run setup stay; `GET /api/admin/about` `oidc` adds `providers: [...]` (each with `id`, `label`,
`issuer`, `client_id`, `secret: "set"|"not set"`, `redirect_uri`, `discovery`: `ok`, a failure word or null before the first
press, `allowed_domains`, `admin_groups`, `allow_signup`, `flows_waiting`), `only` and `admins_linked`. No new
dependency: discovery, JWKS and the JWS checks are the project's own code on `cryptography` (note 24 §5). The admin page (`js/views/settings.js` `adminTwoStepBlocked`) and its AI
part (`js/views/ai.js`) ask `GET /api/me/totp` first and show a note with **Open Settings** instead of calling the admin routes.

M1 settings keys (`app/settings_registry.py`, instance scope; env lock in brackets): `instance.name` (Kidney Health
[`INSTANCE_NAME`]), `registration.mode` (`invite` | `closed` | `open` [`REGISTRATION_MODE`]),
`registration.invite_ttl_days` (7 [`INVITE_TTL_DAYS`]), `audit.retention_days` (365 [`AUDIT_RETENTION_DAYS`]),
`providers.usda.shared_enabled` (`true` [`USDA_SHARED_ENABLED`]), `providers.usda.user_keys_allowed` (`true`
[`USDA_ALLOW_USER_KEYS`]), `providers.usda.daily_limit_per_user` (200 [`USDA_SHARED_DAILY_LIMIT`]). An empty env value counts
as unset.

**First values from the environment** (design note 20). Every instance and `user_default` setting has an env name except
`ai.route.local_provider` and `ai.route.cloud_provider` (they name a provider row; `tests/test_settings_initial.py` keeps this
true). `SETTINGS_INITIAL_ONLY` (a comma list of those names, or `*`) turns the listed ones from locks into first values:
`SettingsStore.env_value` ignores them, and `app/main.py` `_initial_settings` runs `SettingsStore.apply_initial` after the
migrations on every start. For each first value it has never seen (no `meta` row `settings_initial:<key>`), it writes the
instance row unless one exists, audits `settings.changed` with no actor and `env: <NAME>`, and writes the `meta` row, so a
value changed or reset in the app survives restarts. A name that is not a setting's variable, `*` with names, or a bad value
stops the start (`validate_env_locks`); `python -m app.admin check` lists locks and first values, and `env-template` prints every setting's variable as a `.env` file (`app/admin.py` `env_template`, from the registry). The JavaScript twin
(`js/engine/settings.js` `effective`) treats a listed variable as no lock, checked by two precedence vectors.

### Changes to existing routes

* All of `/api/profile`, `/api/foods`, `/api/log`, `/api/meals`, `/api/plan` act on the signed-in
  person. `Profile.id` is the user id. `GET /healthz` counts only builtin foods.
* **Foods**: `builtin` rows are shared; `custom` rows belong to their owner; `usda` and `off`
  rows are shared but visible to a person only after they imported or scanned them.
  Search, categories and "recently logged first" use only visible foods and the caller's own log.
  `PUT /api/foods/{id}` on a `usda`/`off` row → **409** (copy first). `DELETE` on a shared row
  removes only the caller's link (404 if none); a custom food is hidden when the owner's entries or
  saved meals use it, else deleted. `POST /api/log`, `/api/meals` and `/apply` answer 404 for a food
  that is not visible.
* **USDA**: the key is resolved per request: own key → shared key (if allowed, `can_use_shared`, and
  within `providers.usda.daily_limit_per_user`) → `503 {"detail", "reason": "not_configured" |
  "not_allowed" | "quota_exhausted" | "own_key_unreadable"}`. A rejected own key is reported and never
  retried with the shared key. A key whose `X-RateLimit-Remaining` drops below 50 is paused for an
  hour (429). `POST /api/foods/usda/import` reuses the shared row for that `fdc_id` and links it.
* **CSV** (`/api/log/export.csv` and the export archive): text cells starting with `= + - @`, tab or
  newline get a leading `'` so spreadsheets do not run them as formulas.

### Admin CLI (`python -m app.admin`)

`create-admin USERNAME` (password on stdin; claims user 1 while setup is pending), `reset-password
USERNAME [--stdin]` (prints a 24-hour link, or sets the password from stdin and unlocks; either way
older links for the account stop working), `list-users [--json]`, `setup-code`, `revoke-sessions
USERNAME|--all`, `remove-two-step USERNAME` (turns off two-step sign-in, also for the only admin; audited `totp.disabled` via `cli`;
note 17), `remove-passkeys USERNAME` (deletes the account's passkeys; audited `passkey.removed` via `cli`; note 18), `export-user USERNAME FILE|-` (that person's export `.zip`, as `GET /api/me/export.zip`; a new
file with mode 0600, never overwritten; audited `export.created` via `cli`), `disable-user USERNAME` (as
`PATCH /api/admin/users/{id}` `status: disabled`: never the only active admin; signs out the account's
sessions, voids its reset links and, for an admin, the invites and links it issued; audited `user.disabled`
via `cli`), `reset-test-accounts` (as `POST /api/admin/test-accounts/reset`; design note 26), `purge-pre-v3-backup`, `vacuum`, plus the platform's `backup`, `check`,
`restore-check`, `rotate-secret-key`, `reencrypt`, `settings`. `backup` (to a file or `-`) writes the
copy in rollback-journal mode, so it opens read-only anywhere; `restore-check` opens a read-only file
with `immutable=1` (unless a `-wal` file sits next to it) and says when it could not check the stored
keys because no `SECRET_KEY[_FILE]` was given; `check` warns when user 1 is missing.

### Schema v3 summary (`m003_accounts.py`)

`users`, `sessions` (hashed verifiers), `auth_tokens` (setup code, invites, reset links; hashed),
`login_failures` (HMAC of the name), `user_profiles` (the v0.2 `profile` row copied to user 1; the
old table is kept and never read), `user_food_links`, `instance_settings`, `user_settings`,
`secrets`, `usage_daily`, `audit_log` (append-only trigger); `log_entries.user_id`,
`meal_templates.user_id`, `foods.owner_user_id` (nullable `REFERENCES users(id) ON DELETE CASCADE`,
back-filled to user 1, NULL refused by triggers; a `custom` food needs an owner). The first start on
an existing database copies it to `kidney.db.pre-v3.bak` (mode 0600, once), which is deleted 30
days after the upgrade (`python -m app.admin purge-pre-v3-backup` does it now). User 1 starts as a
`pending_setup` admin and is claimed by first-run setup, `ADMIN_USERNAME` + `ADMIN_PASSWORD[_FILE]`,
the deprecated `APP_PASSWORD` (imported once; user `ADMIN_USERNAME` or `admin`; must change it if it
fails the policy) or `create-admin`.

## M2 API: targets and labs

Built in M2 (targets) from note 05 §4.2–§4.9 and its §10 fact-check. Code: `app/targets.py` (pure
rules), `app/target_rules.py` (rule catalogue, numbers, note texts), `app/kidney_function.py` (CKD-EPI
eGFR, G/A categories, the card), `app/units.py` (analytes, units, plausibility), `app/labs.py` (router),
profile fields in `app/profile.py`, schema step `app/migrations/m004_targets_labs.py`. People-facing
explanation: `docs/targets-and-labs.md`. Every route needs a signed-in person, reads and writes only
that person's rows, and answers 404 for a result that is not theirs.

### Profile fields (`GET`/`PUT /api/profile`)

`Profile` gains (all optional; `PUT` merges; an empty string or `null` clears a field: back to `null`,
or to the default for `sex` and the yes/no fields):

```json
Profile += {
  "birth_month": "1971-03",            // YYYY-MM, not in the future, within 120 years
  "sex": "unspecified",                // "female" | "male" | "unspecified" (used only in formulas)
  "activity": null,                    // "inactive" | "low_active" | "active" | "very_active"; null = not chosen
  "transplant_date": null,             // YYYY-MM-DD, not in the future; with dialysis "none" = transplant mode
  "frail_or_sarcopenic": false,
  "weight_6_months_ago_kg": null,      // 20–400
  "pregnant_or_breastfeeding": false,
  "hyperkalemia_history": false,
  "urine_output_ml": null,             // 0–5000 (24 h)
  "pd_uf_ml": null,                    // 0–4000 (net ultrafiltration per day)
  "pd_dialysate_kcal": null,           // 0–1000
  "gout": false                        // schema step 75; Feed Me only, always false in Kidney Health (design note 69)
}
```

"Not in the future" allows one day ahead of the server's date (the client's time zone). Validation
failures are the usual `400 {"detail": "<field>: <message>", "errors"}`.

### `GET /api/profile/suggested-targets`

* `400` without a weight (unchanged).
* `422 {"detail": "<message>", "code": "out_of_scope_pregnancy" | "out_of_scope_under_18" |
  "out_of_scope_early_transplant"}` (note 05 §4.5 texts; `detail` stays a string per this contract's
  error shape, `code` is added). Under 18 counts from the **last** day of the birth month; the
  transplant cut-off is 84 days.
* otherwise (additive keys; v0.2 clients keep working):

```json
{
  "targets": {"calories_kcal": 2280, "protein_g": {"min": 56, "max": 56}, "carbs_g": 257, "carbs_per_meal_g": 65,
              "fiber_g": {"min": 32}, "sodium_mg": 2000, "potassium_mg": 3500, "phosphorus_mg": 1000,
              "calcium_mg": 1000, "fluid_ml": null},          // calcium may be {"min","max"} at stages 1–2
  "notes": ["Weight basis: …", "Calories: …", "…", "These are starting points only — …"],
  "rules": [{"id": "E-1", "source": "NASEM 2023 DRI Energy Table S-1; KDOQI 2020 3.1.1", "grade": "DRI; 1C (range)",
             "opinion": true, "opinion_note": "combining the energy equation with the kidney range",
             "url": "https://doi.org/10.17226/26818"}],      // in application order S → W → N → E → P → K → PH → NA → CA → F → C → FB → L
  "derived": {"mode": "ckd", "age": 55, "sex": "male", "activity": "inactive", "bmi": 22.9,
              "reference_weight_kg": 70.0, "weight_basis": "actual", "eer_kcal": 2282, "eer_kcal_per_kg": 32.6,
              "kcal_per_kg": 32.6, "nutrition_risk": [], "lab_rules_enabled": true,
              "labs_used": {"potassium": {"value": 4.4, "unit": "mmol/L", "taken_on": "2026-10-01"}, "phosphate": null,
                            "albumin": null, "bicarbonate": null, "uacr": null, "a1c": null}},
  "missing_inputs": ["activity"],     // of height_cm, birth_month, sex, activity, urine_output_ml, pd_uf_ml, pd_dialysate_kcal
  "alerts": [{"level": "urgent" | "emergency", "code": "potassium_very_high", "analyte": "potassium", "value": 6.3,
              "taken_on": "2026-10-05", "message": "Potassium 6.3 mmol/L on Oct 5, 2026 is dangerously high. …"}]
}
```

Labs used: the newest result of potassium, phosphate, albumin, bicarbonate, UACR and HbA1c, only while
fresh (`targets.lab_fresh_days.*`: 90/90/180/180 days; UACR and HbA1c 365). Thresholds are judged on the
shown value (one decimal). The potassium alert (≥ 6.0 mmol/L; `emergency` from 6.5) is returned even
when `targets.lab_rules_enabled` is off.

### `/api/labs`

| Method and path | Body → response |
|---|---|
| `POST /api/labs` | `{analyte, value, unit, taken_on, note?}` → 201 `LabResult + {"alerts": [SafetyAlert]}`; 400 for an unknown analyte or unit, a value outside the plausible range (message names the entered unit and the converted value), a negative or non-finite value, a date after tomorrow or before 1900, a note over 500 characters, or an unknown field |
| `GET /api/labs?analyte=&limit=` | → `{"labs": [LabResult], "alerts": [SafetyAlert]}` newest first (`taken_on`, then entry order); `limit` 1–1000, default 200. `alerts`: the newest potassium's safety alert while fresh under `targets.lab_fresh_days.potassium` (whatever the filters), the window the suggestions use |
| `POST /api/labs/import` | v0.3.1. `{"results": [{analyte, value, unit, taken_on, note?}, …]}` (1–1,000 items) → 200 `{"saved": int, "duplicates": int, "refused": [{"index", "reason"}], "alerts": [SafetyAlert]}`. Each item is checked like `POST /api/labs`: a refused one is listed with the same message (`flatten_validation_errors`, as the 400 handler words it) and the others are saved in one transaction. An item that repeats a saved result of the same person (same test, date and value as shown) or an earlier item is skipped and counted in `duplicates`. The saved-result check and inserts hold one write lock so simultaneous imports skip each other's committed rows. `alerts` is what `GET /api/labs` returns. 400 only for the request's shape (no `results`, an empty or over-long list, an item that is not an object, an unknown field) |
| `DELETE /api/labs/{id}` | → 204; 404 when it is not yours or does not exist |
| `GET /api/labs/kidney-function` | → `KidneyFunction` (below); never changes the saved stage |

**Import from a spreadsheet (v0.3.1).** The CSV file is read in the browser (`js/engine/lab_import.js`,
`KH.labImport.analyse`): a date column (Date, Taken on, Collected …) and every column whose header names a
test (`app/units.py` keys and labels, plus aliases such as K, CO2, ACR, HbA1c), the unit from the header
("Potassium (mmol/L)", "Creatinine [umol/L]") or chosen per column; a test whose units all convert the same
(potassium, bicarbonate) or have one unit (cystatin C, eGFR) needs none. Values such as "<0.5", ">90" or
"1,200" (1200 or 1.2?) are listed as not imported with the reason; dates like 03/04/2026 follow the order the
person picks unless a day above 12 settles it; other columns (names, record numbers) are never sent. The
person ticks the results to keep and only those go to `POST /api/labs/import` (`KH.labImport.requestBody`:
test, value, unit and date). The reader has no Python twin: `tests/data/lab_import_vectors.json`
(`tests/js/gen_lab_import_vectors.mjs`, reviewed by hand) pins it in `node tests/js/run_vectors.mjs`, and
`tests/test_lab_import.py` checks every converted value against `app/units.py`. The demo twin is in
`js/mock/labs.js`. The same import is the only way a result read from a photo of a lab report is saved ("Lab report photos" under "M2 API: AI and photos"):
the person ticks rows (all start unticked) and the page sends the ticked ones, through the shared `KH.views.labs.saveImported`.

```json
LabResult = {"id": 7, "analyte": "phosphate", "label": "Phosphate", "value": 6.0, "unit": "mg/dL",
             "entered_value": 1.94, "entered_unit": "mmol/L", "display": "1.94 mmol/L = 6.0 mg/dL",
             "taken_on": "2026-10-01", "note": "", "created_at": "…Z"}
KidneyFunction = {
  "egfr": {"value": 55, "method": "lab" | "ckd_epi_2021_cr_cys" | "ckd_epi_2021_cr" | "ckd_epi_2012_cys",
           "method_label": "CKD-EPI 2021, creatinine", "category": "G3a",   // "G3aT" after a transplant; null if the two formulas disagree
           "suggested_stage": "3a", "matches_profile": false, "female": null, "male": null,   // both set when sex is unspecified
           "taken_on": "2026-10-01"} | null,
  "albuminuria": {"value_mg_g": 26.5, "category": "A2", "label": "moderately increased",
                  "entered_value": 3.0, "entered_unit": "mg/mmol", "taken_on": "2026-10-01"} | null,
  "profile_stage": "3b", "mode": "ckd" | "transplant" | "hemodialysis" | "peritoneal",
  "message": "Your eGFR on 2026-10-01 is 55 mL/min/1.73 m² (CKD-EPI 2021, creatinine), which is stage G3a. …"
}
```

Analytes, canonical units, accepted units and plausible ranges: `app/units.py` (`potassium`,
`phosphate`, `albumin`, `bicarbonate`, `uacr`, `creatinine`, `cystatin_c`, `egfr`, `a1c`). `value` is
stored unrounded in the canonical unit; the API rounds it to the analyte's shown decimals. The card uses
results of the last 365 days: newest date first, then lab eGFR > creatinine + cystatin C that day >
creatinine > cystatin C; nothing on dialysis, in pregnancy or under 18; albuminuria in the entered unit.

### Lab results from Apple Health clinical records (browser only; `js/engine/fhir_labs.js`, `js/views/lab_fhir.js`; ROADMAP "Ideas from the owner")

**No new route, no new setting, no new dependency, no new network request, no schema step.** The Health app's "Export All Health Data" zip
holds `apple_health_export/clinical-records/` with one FHIR JSON resource per file. The person chooses the `export.zip` itself in the Labs
view (card `#lab-fhir`, below "Import from a spreadsheet"), or, if it was already unzipped in the Files app, those files. A `.zip` is opened
on the device by `KH.zip` (see "Reading a .zip in the browser" below): its `clinical-records/*.json` entries go through the same loop,
caps and engine as picked files, each read with `KH.zip.text` (a damaged, encrypted or unreadable entry is counted as a file that could not
be read; one over 1 MB is not read; a `.zip` with no such folder says so; 2,001 entries or more are refused before any is read).
**Least trust: the files are read on the device and never
uploaded.** Each file is opened with `File.text()` (a file over 1 MB is not opened), handed to `KH.fhirLabs.start().add()` and let go of;
`finish()` returns the rows, the refusals and the counts; the page shows the headline ("41 results found in 380 files; …") and the CSV
import's review table; only the ticked rows go to `POST /api/labs/import` through `KH.views.labs.saveImported` (the shared save: test,
value, unit and day, nothing else). Names, ids, providers and notes in a file are never read (only the fixed paths below are), file names
appear only on the page, in the list of refusals, and no file or file name is stored or sent. Contract points:

* **Records.** `Observation`, or `Bundle` entries that are Observations (one level; a nested Bundle is "not a lab result"); every other
  record is counted as not a lab result. `status` must be `final`, `amended` or `corrected`.
* **Test.** `code.coding[]` with system `http://loinc.org` looked up in the table in `js/engine/fhir_labs.js` (`KH.fhirLabs.LOINC_LIST`,
  26 codes for the nine tests of `app/units.py`; the table with each code's `https://loinc.org/<code>` page is in
  `docs/targets-and-labs.md`). Every code was looked up in LOINC 2.82 (tx.fhir.org and the NLM Clinical Tables) on 2026-10-15; only
  "Serum or Plasma" and "Serum, Plasma or Blood" specimens (HbA1c in blood, the urine albumin/creatinine ratio) are mapped, never
  blood-gas, urine (potassium, creatinine), 24-hour, race-specific, MDRD or paediatric codes. Two codes for different tests, or none
  in the table, skip the record (counted). `tests/test_fhir_labs.py` fails when a code names a test or a unit `app/units.py` lacks, when a
  check digit is wrong, or when the docs do not list a code.
* **Value and unit.** One number in `valueQuantity.value` (a `comparator` other than `=`, a text result or a missing number is refused);
  the unit from the UCUM `code` (system `http://unitsofmeasure.org` or none) and the unit text, both must name the same unit when both
  are known; read through `KH.kidney.canonicalUnitName` (the twin of `units.canonical_unit_name`) after dropping UCUM annotations and
  a few spellings of the same unit (`UNIT_ALIASES`: `ug/mg` is `mg/g`, `mL/min/1.73m*2` and similar are the eGFR unit). An unknown unit is refused,
  never guessed. Conversion and the plausible range are `KH.kidney.convert` (`units.convert`): the same checks and messages as
  `POST /api/labs` and the CSV import; no clinical number is added here.
* **Day.** First of `effectiveDateTime`, `effectiveInstant`, `effectivePeriod.start`, `issued`. A date alone is taken as written; a time
  with a zone is converted to the calendar day on the device (the zone offset at that instant); a month or year alone, a date that does
  not exist, an impossible time (with or without a zone; a leap second is allowed), a zone beyond ±14:00, a day before 1900
  or after tomorrow (the server's allowance) is refused. The C-CDA reader uses the same rule.
* **Rows.** The same test, day and shown value collapse to one; results already saved (same key as the server's duplicate check) are
  marked and start unticked; **new rows start ticked** (the data come from the person's health system, not from an AI). Every result
  is kept: the review lists the newest 1,000 one by one and the older ones as one ticked line ("Also save the 1,431 older results not
  listed here"), and Save counts them all.
* **Sending.** `POST /api/labs/import` takes 1 to 1,000 results, so `KH.views.labs.saveImported` (shared by every lab import) sends
  more in consecutive requests of 1,000 (`KH.labImport.batches`) with a progress line ("Saving 1,000 of 2,431 results…") and adds up
  the answers. The route has no hourly limit. If a later request fails, what was saved stays saved, the review stays, and the page
  says how many were saved and that Save again adds the rest: the server skips a result the person already has (same test, day and
  shown value), so sending them all again is safe.
* **Limits.** 2,000 files per pick (more are refused before any file is read), 1 MB per file, depth 40 and 300,000 values per file,
  5,000 entries per Bundle, 50,000 records per pick, 100 listed refusals (counts stay exact); `JSON.parse` in
  try/catch; the depth/size walk is iterative; no `eval`; all text from a file reaches the page through the `h()` helper (text nodes).
* **Safety.** Nothing here gives advice or says whether a result is normal; the potassium banner and "what this result changed" come
  from the shared save exactly as for a typed result.
* **Parity.** The reader has no Python twin: `tests/data/fhir_labs_vectors.json` (hand-written sample resources and hand-written
  expectations; `tests/js/gen_fhir_labs_vectors.mjs` stops if the module disagrees) is replayed by `node tests/js/run_vectors.mjs`, and
  `tests/test_fhir_labs.py` converts every proposed row with `app/units.py` and posts them to `POST /api/labs/import`.
  `tests/test_fhir_labs_ui.py` (with `tests/js/fhir_labs_page.mjs`) checks the page: no inline script or handler, no network call, nothing
  stored in the browser, a file over 1 MB never read, new rows ticked, only ticked rows saved, text drawn as text. The demo has the same
  card (`js/mock/labs.js` answers the import route).

### Reading a .zip in the browser (`js/engine/zip.js`, `KH.zip`; design note `docs/dev/research/11-reading-a-zip-in-the-browser.md`)

**No new route, setting, schema step, dependency, vendored file or network request, no server code and no twin to keep in step.** Three imports take
the archive itself, so that nobody has to unzip it first: **Import from a file** (`export.json` in this app's own export `.zip`; Settings, `js/views/settings.js`),
**Weights and blood pressure from the Health app** (`apple_health_export/export.xml`; `js/views/body_import.js`) and **Lab results from Apple Health clinical
records** (`clinical-records/*.json`; `js/views/lab_fhir.js`). **The archive is read on the device, never uploaded, and the server never takes one** (the same JSON or
rows reach the same routes as before). The module is a plain script with no DOM and no other module (`index.html` and `sw.js` list it with the engines, before the
three views) and uses what the browser has: `Blob.slice`, `Blob.stream` and `DecompressionStream('deflate-raw')` (Chrome 103, Safari 16.4, Firefox 113). A browser
without it (`KH.zip.supported()` false) gets the old "open the .zip first" advice. API: `supported, open, find, list, stream, text, ZipError` and the constants
`MAX_DIRECTORY_BYTES`, `MAX_ENTRIES`, `DEFAULT_TEXT_BYTES` and the rules `RULES.exportJson, healthXml, healthCda, clinicalRecords`.

* **The archive is not trusted.** `open` reads only the last 65,577 bytes and the central directory: the end record is searched backwards and must have a comment
  that reaches exactly the end of the file; disk numbers 0; zip64 through its locator and record (64-bit values with `getBigUint64`, above 2^53 - 1 refused); the
  directory must end exactly at the end record, hold at most 200,000 entries and be at most 32 MiB, and the lowest local header offset must be 0 (data in front of
  the first entry, as in a self-extracting archive, is damaged). An encrypted entry, a method other than stored or deflate and an entry on another disk are recorded
  and refused **only when a rule selects them**, so one odd file in `workout-routes/` does not stop the weights.
* **Choosing entries** (`RULES`): the name is split at `/` with empty parts dropped, never used as a path (a `.` or `..` part never matches); `__MACOSX/` entries,
  names starting `._` and folders are ignored; the base name is compared exactly; depth is the number of folders above the file (`export.json` and `export.xml`: 0 or 1;
  `clinical-records/*.json`: the folder is exactly `clinical-records`, depth 1 or 2). `find` wants exactly one match (`missing`, `ambiguous`), `list` gives every one.
* **Reading an entry** (`stream`, `text`): the declared size against `maxBytes` first (`too_big`, nothing read); the local header must agree with the directory (signature,
  name bytes, method) and the data must end before the directory; the bytes come from `blob.slice().stream()`, in pieces of 16 KiB into the inflater, through a checking
  `TransformStream` that counts and keeps a CRC-32 and fails with `damaged` **the moment the count passes the declared size, without passing that chunk on** (a
  "zip bomb" is stopped after its first chunk), and at the end on a short count or a CRC mismatch. Memory stays bounded whatever the archive claims; an abort or a cancel
  cancels the file's own stream (it does not rely on the pipe chain to do it) and rejects with an `AbortError`. Reads use `getReader()` loops, never `for await` (Safari).
  `text` is for small entries (`export.json` at most 16 MiB, a clinical record 1 MB): one buffer of the declared size, decoded as UTF-8 with `fatal: true`.
* **Errors** (`ZipError.code`): `not_zip`, `unsupported`, `missing`, `ambiguous`, `too_big`, `damaged`, `browser`. Each view has its own plain-word table for them and shows
  nothing the archive says (the archive's words never reach the page, except a clinical record's own file name in the list of refusals, drawn as text).
* **Checks**: `tests/test_zip_reader.py` (with `tests/js/zip_reader.mjs` and the archive builder `tests/zip_support.py`): every archive is built at test time, with `zipfile`
  and with a small byte builder for the shapes `zipfile` cannot make, and the fifteen cases of note 11 section 5 are asserted (the app's own export, stored/deflated/empty/UTF-8
  entries, a data descriptor, zip64, a fake end record in a comment, a re-zipped folder, a Health-shaped archive with an encrypted entry, a 64 MB entry under a memory bound,
  and every refusal with its code, abort, and no `DecompressionStream`); each page test (`test_data_import_ui.py`, `test_body_import_ui.py`, `test_fhir_labs_ui.py`) runs its
  view on archives; the walks `tools/e2e/import_walk.py` and `tools/e2e/body_import.py` choose the `.zip` itself in Chromium. Re-verify with a real iPhone `export.zip`
  (Safari on the phone and a desktop browser): the tests build their own archives.

### Lab results from a patient-portal C-CDA file (browser only; `js/engine/ccda_labs.js`, `js/views/lab_ccda.js`; ROADMAP "Ideas from the owner")

**No new route, no new setting, no new dependency, no new network request, no schema step; one CSP change (below).** Patient portals
(MyChart and others) let a person download a C-CDA (HL7 Consolidated CDA R2.1) "health summary" as an XML file. The person chooses the
`.xml` file(s) in the Labs view (card `#lab-ccda`, below "Import from Apple Health"). **Least trust: the XML is parsed in the browser,
never uploaded, and the server has no XML parser** (the roadmap's first plan was `defusedxml` on the server; a browser parse needs no
dependency and sends nothing, and the file holds the patient's name, address and ids). Each file is opened with `File.text()` (a file
over 5 MB is not opened), refused if it contains `<!DOCTYPE` or `<!ENTITY` (checked on the text, before any parser sees it; a real C-CDA
has no DTD; counted, never cleaned), parsed by `new DOMParser().parseFromString(…, 'application/xml')` (a browser never loads an
external entity or DTD), refused on a `parsererror` or a root that is not a `ClinicalDocument` of `urn:hl7-org:v3`, read, and let go of
before the next file. `KH.ccdaLabs.start({today, existing, tzOffsetMinutes, parseXml}).add(file)` / `finish()` return the rows, the
refusals and the counts exactly like `KH.fhirLabs`; the page draws them with `KH.labFhir.review` (id prefix `lab-ccda`) and only the ticked
rows go to `POST /api/labs/import` through `KH.views.labs.saveImported` (test, value, unit and day, nothing else). `parseXml` is a
parameter (default: the browser's `DOMParser`); Node tests pass the dev-only `tests/js/mini_xml.mjs`, which no page file loads. Contract:

* **Reuse.** The LOINC table, `unitOf` (units through `KH.kidney`), the day rule (`dayOf`), the counting, repeat-collapsing, "already
  saved" marking, 1,000-row cap and headline (`collector`) are `KH.fhirLabs`'s, exported from `js/engine/fhir_labs.js`; nothing is
  copied (`tests/test_ccda_labs.py` fails on a second table or unit list). The FHIR reader's behaviour is unchanged (its vectors).
* **Sections and entries.** Walk `ClinicalDocument/component/structuredBody/component/section` (and sections nested by `component`); keep
  sections whose `templateId/@root` is `2.16.840.1.113883.10.20.22.2.3.1` (Results, entries required) or `…2.3` (entries optional); from a
  Results section follow only `entry`, `organizer`, `component` to `observation` (Result Organizer `…4.1` is read through, not required); an
  observation with `templateId/@root` `…4.2` (Result Observation) is a record, any other is "not a lab result", and an observation's own
  children are never walked. Other sections are ignored. The OIDs are cited with their HL7 sources, and what could not be verified (the
  R2.1 definition page of `…2.3`), in `docs/targets-and-labs.md`; `tests/test_ccda_labs.py` pins them.
* **Test.** `code/@code` with `@codeSystem` `2.16.840.1.113883.6.1`, and each `code/translation` the same way, through `KH.fhirLabs.LOINC`;
  two codes for different tests, none, or a `nullFlavor` code skip the record (counted).
* **Status, value, unit, day.** `statusCode/@code` = `completed`; `value` with `xsi:type` `PQ`, a plain number in `@value` (`<5`, `>100`,
  `IVL_PQ`, text, a second value, a `nullFlavor` are refused with the reason) and the UCUM `@unit` read through `unitOf` (unknown or missing
  unit refused); `effectiveTime/@value` else `effectiveTime/low/@value`, else (a result with no date of its own) the `effectiveTime` of the
  nearest enclosing Result Organizer (`…4.1`): `low/@value`, else `@value`, else `high/@value`; an HL7 TS `YYYYMMDD[HHMM[SS[.S]]][+/-ZZZZ]` read by `dayOf` (the
  FHIR reader's rules: a time with a zone is the device's calendar day, a date alone as written, nothing before 1900 or after tomorrow).
* **Limits.** 20 files per pick (more are refused before any is read), 5 MB per file, 200,000 elements and depth 64 walked per file (all or
  nothing: a file over the budget keeps no row), only structural elements walked (never the narrative, names, addresses, ids, authors,
  performers or notes, which are not read at all: `tests/test_ccda_labs_ui.py` pins the exact element and attribute names the code asks
  for), 50,000 observations per pick, 100 listed refusals; every result found is kept and sent, 1,000 per request; counts stay exact; text from a file reaches the page only through `h()` (text nodes).
* **Trusted Types (the CSP change).** `require-trusted-types-for 'script'` makes `DOMParser.parseFromString` a sink that throws on a plain
  string, so `app/security.py` lists `kh-xml` (the list is now `trusted-types kh-sw kh-xml kh-pdf`; `kh-pdf` is "PDFs" under "Lab report
  photos"). `kh-xml` is created once, in `ccda_labs.js` only; its `createHTML`
  accepts a string with no DOCTYPE or ENTITY and returns it unchanged, and the result is passed straight to the parser. No default policy,
  no `allow-duplicates`; `tests/test_frontend_shell.py` allows exactly three files to create a policy (`pwa.js`: `kh-sw`; `ccda_labs.js`:
  `kh-xml`; `pdf_pages.js`: `kh-pdf`), exactly one parser call and no other `parseFromString`; `tests/test_security.py` pins the CSP. Without Trusted Types, or when a
  host page's CSP does not list the name (the Artifact-hosted preview), the string is used or the file is counted "could not be read".
* **Safety.** Nothing here gives advice or says whether a result is normal; the potassium banner and "what this result changed" come from
  the shared save as for a typed result. A real portal export has not been tried (hand-written samples only).
* **Parity and tests.** No Python twin: `tests/data/ccda_labs_vectors.json` (hand-written C-CDA documents and expectations;
  `tests/js/gen_ccda_labs_vectors.mjs` stops if the module disagrees) is replayed by `node tests/js/run_vectors.mjs`; `tests/test_ccda_labs.py`
  converts every proposed row with `app/units.py` and posts them to `POST /api/labs/import`; `tests/test_ccda_labs_ui.py` (with
  `tests/js/ccda_labs_page.mjs`, whose fake parser throws on a plain string as Chromium does) checks the page; `tools/e2e/regress.py` runs a
  sample through real Chromium (the real `DOMParser` and the policy). The demo has the same card (`js/mock/labs.js` answers the import route).

### Settings (registered in `app/settings_registry.py`)

`targets.lab_rules_enabled` (instance, `true`), `targets.lab_fresh_days.{potassium,phosphate,albumin,
bicarbonate}` (instance, 90/90/180/180, 1–365), `targets.default_activity` (instance, `inactive`),
`user.units.labs` (`user_default`, `us` | `si`: the unit offered first; note 05 §4.9 lists it as a
personal key, the admin default is added for servers outside the US).

### Data, export and deletion

Schema step 4 adds the profile columns to `user_profiles` and `lab_results (id, user_id → users ON
DELETE CASCADE, analyte, value, entered_value, entered_unit, taken_on, note, created_at)` with index
`lab_results_lookup (user_id, analyte, taken_on DESC, id DESC)`. The export archive carries the new
profile fields in `export.json` → `profile`, every result in `export.json` → `lab_results`
(`id, analyte, value, unit, entered_value, entered_unit, taken_on, note, created_at`, unrounded) and
`labs.csv` (same columns, formula-escaped). Deleting the account deletes them.

### Parity (demo/preview mode)

The browser twins `js/engine/targets.js` and `js/engine/kidney_function.js` are checked against
`tests/data/targets_vectors.json` and `tests/data/kidney_function_vectors.json` (generated by
`tests/data/gen_targets_vectors.py` and `gen_kidney_function_vectors.py` from the Python modules;
`tests/test_targets_vectors.py` fails when a file is stale). Inputs are plain JSON (profile, stored lab
rows, settings, `today`); outputs include every note word for word. The demo routes (`js/mock/profile.js`,
`js/mock/labs.js`) are compared with a real server by `tools/e2e/parity.py` section 11 (profile-field and
lab validation messages, history, deletion, the kidney-function card, ~150 suggestions including the 422
`code`, and the `targets.*` settings).

### Frontend (M2 targets; `docs/targets-and-labs.md` "In the app")

* **Profile**: cards *About you* (the §4.2 fields; activity as five radios, "not chosen" first),
  *Kidneys and diabetes* (transplant date only without dialysis; dialysis days and urine on
  hemodialysis; urine, ultrafiltration and dialysate calories on peritoneal; weight relabelled dry
  weight on dialysis), *Blood and urine tests* (newest results, eGFR line, *Lab results*), *Daily
  targets* (protein, calcium and fat as ranges, saturated fat and sugars as maximums, fiber as a goal `{min}`). Saving sends only the
  fields and targets that differ from what the form was filled with, and nothing when the profile never loaded. Today always shows
  the day's fat (Feed Me: calories, carbohydrate and protein too), with "No target set" when there is none. *Suggest targets* still needs the
  form to match the saved profile; its panel shows the alert, the changes against the saved targets
  (reason: the deciding rule's first sentence), the derived values, every target with *Why this
  number?* (note, rule id, grade, *Expert opinion* badge with `opinion_note`, source link), lab notes,
  buttons for `missing_inputs`, and the END note. Each rule is paired with its note by position
  (`notes.length === rules.length + 1`). Refusals are recognised with `KH.targets` before the request
  (no 422 round trip) and render their message instead of numbers.
  A pending suggestion disables all three suggestion buttons. Its reply applies only while both
  the saved profile reference and all profile/target entries match the request. Changed entries
  are kept with a live notice; superseded replies and errors cannot change the current form.
* **Lab results** (`#labs`): unit picker defaulting from `user.units.labs`, the conversion echo and
  plausibility check before POST (the twin), *What this result changed* (suggestion before vs after),
  the cumulative *Review suggested targets* notice in Profile (`state.targetsReview`; never applied),
  the potassium banner (POST alert, else `GET /api/labs` `alerts`: the newest potassium while fresh under
  `targets.lab_fresh_days.potassium`, the suggestions' window; the browser applies no window of its own),
  the kidney-function card and the history with in-page delete confirmation. Saving, deleting, importing or changing Profile
  invalidates the shared lab/kidney-function cache and pending reads. An older reply cannot restore the pre-change cache
  or replace a newer Lab results/Profile summary. Concurrent readers share one read until invalidated; older readers then
  converge on the fresh result.
* **Today**: a `{min}`-only target (fiber) is a goal bar ("of at least X", no over state); a range with
  `min === max` reads "about X". **Settings**: Preferences → *Units for lab results* (`user.units.labs`) and *Units for height*
  (`user.units.height`, see below);
  Admin → server settings group *Personalised targets and lab results* (`targets.*`, `user.units.labs` default).

## M2 API: guidance

Built in M2 (guidance) from note 06 §4.1–§4.15 and §6, with the Layer-0 duties of note 04 R2 and G7.
Code: the package `app/guidance/` — pure modules `rules`, `vectors`, `state`, `budget`, `score`, `fits`,
`swaps`, `planner`, `insights`, `messages`, `topics`, `hypo`, `ai_bridge`; I/O in `context` (loads one
person's data) and `api` (the routes); response shapes in `app/guidance/models.py` (package-owned; the
log-side models are in `app/models.py`). Schema step 5 (`app/migrations/m005_guidance_log.py`). People-
and contributor-facing explanation: `docs/guidance.md`. Every route needs a signed-in person, reads only
that person's rows, writes nothing except the person's food preferences, and answers 404 for a food or entry
that is not theirs. Responses are `Cache-Control: no-store` like every `/api` route.

### Routes (`/api/guidance`)

| Method and path | Query / body → response |
|---|---|
| `GET /api/guidance/next-meal` | `meal` (required), `date` (default today), `limit` 1–20 (11), `explain`, `exclude` (a comma list of at most 60 food ids, left out before ranking: **Show other foods**; 400 otherwise) → `NextMeal` |
| `GET /api/guidance/swaps` | `food_id` + `meal` + `servings` or `grams` (+ `date`), **or** `entry_id`; `purpose` `hypo`\|`none` (default: `hypo` for a `hypo_treatment` food, else the entry's); `explain` → `Swaps`. 400 without exactly one of `food_id`/`entry_id`; 404 for a food or entry that is not the person's |
| `GET /api/guidance/hypo-options` | → `{status, rules_version, dose_g, options: [FoodPortion + text], card: LowCard, notes}`. Never filtered by a budget; answers even when guidance is switched off; reads no soft preference and is never empty while a low treatment exists (the floor under "Food preferences" below) |
| `POST /api/guidance/plan-day` | `{date, meals?: [Meal] (1–4, unique), use_saved_meals?, use_usual?, use_starters?, variant? 0–4, explain?}` → `Plan`; computes only |
| `POST /api/guidance/plan-days` | `{start, days? 1–90 (7), meals?: [Meal] (1–4, unique), use_saved_meals?, use_usual?, use_starters?, variant? 0–4, repeat_meals?: [Meal] (≤ 4, unique), snack?: bool, skip_first_day?: [Meal] (≤ 4, unique)}` → `PlanDays`; computes only (design note 23). 400 above `PLAN_DAYS_MAX` (setting `guidance.plan_days_max`, default 60) with `days: at most N days at a time`. With `meals`, those meals are planned on every day even when they have food. `snack` (default the person's `plan_snack`, false) plans the snack too; `repeat_meals` (default the person's `plan_repeat_meals`) may be the same on following days; `skip_first_day` are not planned on the first day (today's meals whose time has passed, chosen by the screen). With `snack: true` and nothing skipped, day 1 is what `plan-day` gives for that date |
| `GET /api/guidance/repeat-ok` | → `{foods: [{food_id, name}], meals: [{meal_id, name}], foods_limit: 200, meals_limit: 100}`: the foods and saved meals the person marked "OK to repeat" (design note 23 §12.2); only their own saved meals and foods they can use are listed |
| `PUT /api/guidance/repeat-ok/{kind}/{item_id}` | `kind` `foods`\|`meals` → the list; marks a food or a saved meal "OK to repeat" (kept in the person's `guidance` object, one `BEGIN IMMEDIATE` transaction); the same mark again changes nothing; 404 for a food the person cannot use or a saved meal that is not theirs; 409 when the list is full |
| `DELETE /api/guidance/repeat-ok/{kind}/{item_id}` | → the list; takes the mark off (nothing to take off is fine); 404 as for `PUT` |
| `POST /api/guidance/fit-recipe` | `{meal_id}` **or** `{items: [{food_id, servings ≤ 40}] (1–30), servings_made?}`, with `target?: {kind: meal\|day (meal), meal?, date?}` → `{status: fits\|fits_after_changes\|fits_smaller_serving\|does_not_fit\|unavailable, rules_version, target: {kind, meal, date}, servings_made, before, after, fitted, closest, changes, still_over, notes}`; computes only (note 16 §7, "Recipes that fit" in `docs/guidance.md`). `before`/`after` are `{per_serving, unknown, checks: [{nutrient, used, room, ok}]}`; `fitted` (or `closest` when it does not fit, with no Save) is `{items: [{food_id, name, servings, serving_desc, portion_text}], serving_fraction, log_scale}`, the pot amounts and the `scale` for `apply`. 400 without exactly one of `meal_id`/`items`; 404 for a recipe or food that is not the person's; `unavailable` when a food of the recipe is gone |
| `GET /api/guidance/insights/day` | `date` → `{status, rules_version, date, insights: [Insight] (≤ 6), planned_excluded, notes}` |
| `GET /api/guidance/insights/period` | `start`, `end` (default the 7 days ending yesterday; ≤ 92 days; 400 for `end < start`) → `{status, rules_version, start, end, days, logged_days, insights, notes, previous: {start, end}}` |
| `GET /api/guidance/rules` | → `{rules_version, rules_hash, rules: {NAME: value}, notes: {NAME: basis}, topic_pages: {slug: {slug, title, url}}, tips}` |
| `GET /api/guidance/preferences` | → `{rules_version, limit: 1000, not_for_me_limit: 500, foods: [{food_id, name, category, preference, source, created_at, updated_at}] (by name), groups: {like, less, never}, learn_from_log}`; `groups.never` is `exclude_categories` |
| `PUT /api/guidance/preferences/{food_id}` | `{preference: like\|less\|not_for_me\|neutral, source?: person\|ask\|assistant (person)}` → the row (`assistant` is written by the MCP tool `set_food_preference` with an `assistant:prefs` token; the page sends it only when Ask's Undo puts back a row it replaced, with the source that row had); the same value again changes nothing; 404 for a food the person cannot use; 409 at 1,000 preferences or 500 "Not for me" foods; one `BEGIN IMMEDIATE` transaction |
| `DELETE /api/guidance/preferences/{food_id}` | → 204; 404 when the person has no preference on the food |
| `GET /api/guidance/learned` | → `{rules_version, learn_from_log, items: [{kind: often\|slot\|usual_meal\|planned_not_eaten, food_id \| null, name, meal \| null, key \| null, reason, effect: more\|less}]}` (≤ 30 items of each kind); computed on the spot, never stored; `items` is empty with `learn_from_log` off |
| `GET /api/guidance/not-for-me` | alias: → `{rules_version, limit: 500, foods: [{food_id, name, category, created_at}]}`, the `not_for_me` rows only |
| `PUT /api/guidance/not-for-me/{food_id}` | alias: → the list (idempotent; replaces another preference on the food); 404 for a food the person cannot use; 409 at 500 foods |
| `DELETE /api/guidance/not-for-me/{food_id}` | alias: → 204; 404 when the food is not on the "Not for me" list (another preference on it stays) |

Instead of a result, `next-meal`, `swaps`, `plan-day`, `plan-days` and the insights answer 200
`{"status": "no_targets" | "disabled", "rules_version", "message"}`: `no_targets` when the profile has no
numeric potassium, phosphorus or sodium target and no `carbs_per_meal_g`; `disabled` when the instance
setting `guidance.enabled` is off ("Meal guidance is switched off on this server.") or the person's
`guidance.enabled` / `show_plan_builder` / `show_insights` is off. `explain=true` adds score components,
`why_not` and `not_eligible` reason codes and evaluation counts (contributors; never shown by default).

```json
NextMeal = {"status": "ok", "rules_version": "2026-10-05.1", "date", "meal", "open_meals": [Meal],
  "room": {"potassium_mg": NutrientRoom | null, "phosphorus_mg": …, "sodium_mg": …, "fluid_ml": …,
           "carbs_g": {"goal", "in_meal", "gap", "tolerance", "hypo_excluded_g", "unknown"} | null,
           "protein_g": {"aim", "aim_min"} | null},
  "room_text": "Left for dinner: 750 mg potassium · 167 mg phosphorus · 600 mg sodium · 60 g carbs to reach 60 g",
  "meal_has": {"protein", "starch", "veg_fruit"},
  "foods": [FoodPortion + {"score", "fit_text", "reasons": [{"code", "text"}], "handbook": [{"slug", "title", "url"}]}],
  "saved_meals": [{"template_id" | null, "name", "source": "saved" | "usual", "scale", "score",
                   "items": [{"food_id", "name", "servings"}], "totals", "note"}],
  "tips": [{"code", "text", "handbook", "url"}], "notes": ["Suggestions compare foods with the targets your care team set. They are not medical advice."],
  "ai": {"available", "provider_label"}, "targets": {"values": {…}, "profile_updated_at"}}
NutrientRoom = {"room", "cap" | null, "share", "in_meal", "remaining_today", "allowance_today",
                "level": "ok" | "caution" | "over", "basis": "day" | "week_average" | "interdialytic",
                "unknown": int}   // entries of the day without this value: the room is then "at most" (room_text says why)
FoodPortion = {"food_id", "name", "group": "protein" | "starch" | "veg_fruit" | "extra",
               "role": "protein" | "mixed" | "starch" | "veg_fruit" | "drink" | "extra", "servings",
               "serving_desc", "grams", "portion_text": "¾ × 1 cup (158 g)", "nutrients": {12 keys},
               "warnings": [Warning], "renal_rating": "green" | "yellow" | "red"}
Swaps = {"status": "ok", "rules_version", "date", "meal", "mode": "normal" | "hypo" | "avoid",
  "food": {"food_id", "name", "servings", "serving_desc", "nutrients"},
  "triggers": [{"nutrient", "reasons": ["high_per_portion" | "over_meal_room" | "phosphate_additive" | …], "value", "room"}],
  "match": "carbs" | "protein" | "serving" | null,
  "swaps": [FoodPortion + {"same_category", "fits_meal", "score", "deltas", "text"}] (≤ 5),
  "portion_option": {"servings", "fraction", "fits_meal", "nutrients", "text"} | null,
  "tips": [Tip], "widened", "notes", "reason": "no_warning" | "no_swap_found" | null,
  "card": LowCard | null (hypo mode), "entry_id": int | null}
LowCard = {"title": "Treating a low", "lines": [str], "handbook": "treating-a-low", "url": "/learn/t1d/treating-a-low/"}
Plan = {"status": "ok", "rules_version", "date", "variant",
  "meals": [{"meal", "status": "ok" | "partial" | "no_fit", "source": "saved" | "usual" | "starter" | "built" | null,
             "name", "template_id", "scale", "score", "items": [FoodPortion], "totals", "why": [str],
             "room": Room, "reason", "message"?, "closest"? (no_fit), "apply_saved"? {"endpoint", "body"}}],
  "protein_topup": [Meal], "day_after": {"projected_totals", "projected_status", "new_alerts": [Alert]},
  "energy_note": {"kcal", "goal", "text", "foods": [FoodPortion], "handbook"} | null,
  "apply": {"endpoint": "/api/log/batch", "entries": [{"date", "meal", "food_id", "servings", "status": "planned", "purpose": "none"}]},
  "notes", "targets", "explain"?}
PlanDays = {"status": "ok", "rules_version", "start", "end", "variant",
  "days": [{"date", "dialysis_day", "meals": [Plan meal + "repeated"], "protein_topup": [Meal],
            "day_after": {"projected_totals", "projected_status", "new_alerts", "projected_unknown": {nutrient: count}},
            "energy_note"}],
  "apply": {"endpoint": "/api/log/batch", "entries": [… as Plan, every day]}, "shopping": {"items": [ShoppingItem]},
  "notes", "targets", "limits": {"days_max", "ai_days_max"},
  "choices": {"repeat_meals": [Meal], "snack": bool, "skip_first_day": [Meal]}}
Insight = {"id": "day.potassium_mg.over" | …, "severity": "warning" | "attention" | "info" | "good",
           "nutrient" | null, "message", "numbers": {…}, "sources": [{"name", "short_name", "value", "share_pct"}],
           "handbook": [{"slug", "title", "url"}]}
```

Handbook links use the `/learn/...` URLs of note 08 §4.10 (`app/guidance/topics.py`;
`tests/guidance/test_topics.py` checks every URL is an existing page with that slug and title).

### Log changes (`app/log.py`, `app/meals.py`)

* `Entry` gains `purpose` (`"hypo"` | `null`) and `client_id` (`string` | `null`). `POST /api/log`,
  `/quick`, `/batch` and `PUT /api/log/{id}` accept `purpose`: `"hypo"` (the entry treated a low) or
  `"none"`; left out on a create, an entry of a `hypo_treatment` food (or a quick add flagged so) is
  `"hypo"` (the entry sheet's pre-ticked "Used to treat a low"); left out or `null` on `PUT` keeps it.
  `copy-day` keeps it. The CSV export gains a last column `purpose`.
* **`client_id`** (offline outbox, note 02 R5): a UUID in its 36-character text form, stored lower-case,
  unique per person (`log_client_id` partial index). `POST /api/log` and `/quick` answer a repeat with
  the entry already created and **200** instead of 201 (`/quick` creates no second food); two people
  may use the same id; a concurrent duplicate is resolved the same way.
* **`POST /api/log/batch`** `{"entries": [LogCreate] (1–40)}` → **201** `{"entries": [Entry], "results":
  [{"index", "id", "result": "created" | "existing"}]}` in request order, **200** when every item already
  existed. Each item is validated exactly as `POST /api/log` (400 with `entries[i]…` in the message;
  repeated `client_id`s in one batch are a 400), then each food must be visible (404 `entries[i]: food N
  not found`). One transaction: the first failing item rolls the whole batch back. Items whose
  `client_id` the person already used are not added again. The body is bounded by the 40 items and
  `MAX_BODY_BYTES` (413).
* Saved meals gain `meal_hint` (a `Meal` or `null`): `POST /api/meals` accepts it, `PUT` keeps the stored
  one when the field is left out (a v0.2 client) and clears it on `null`, `POST /api/meals/from-log` sets
  it to the source meal and leaves low-treatment entries out.

### Schema step 5 (`m005_guidance_log.py`)

`log_entries.purpose TEXT`, `log_entries.client_id TEXT` + `CREATE UNIQUE INDEX log_client_id ON
log_entries(user_id, client_id) WHERE client_id IS NOT NULL`, `meal_templates.meal_hint TEXT`,
`food_preferences (user_id → users, food_id → foods, both ON DELETE CASCADE; preference 'not_for_me';
created_at; PRIMARY KEY (user_id, food_id))`, and `meta.foods_rev` bumped by `AFTER INSERT/UPDATE/DELETE`
triggers on `foods` and `AFTER INSERT/DELETE` on `user_food_links` (the guidance vector cache key, so
every write path invalidates it). Existing entries keep `purpose` empty. Note 06's `guidance_json`
profile column is superseded by the settings registry (below).

### Schema step 17 (`m017_food_preference_source.py`)

`food_preferences.source TEXT` (`person` or `ask`; existing rows `person`; the MCP tool later writes `assistant` with no new step: the column
is free text, validated by the code) and `food_preferences.updated_at TEXT` (existing rows
their `created_at`), added with `add_column_if_missing` and a back-fill that touches only `NULL`s, so a re-run changes
nothing. `preference` is validated by the API (`like`, `less`, `not_for_me`, `neutral`), not by a `CHECK`. The key
`(user_id, food_id)` and both cascades stay, so a person has one state per food and deleting an account or a food removes the row.

### Settings (registered in `app/settings_registry.py`)

`guidance.enabled` (instance, `true`, env `GUIDANCE_ENABLED`), `guidance.pool_per_role` (instance, 200,
20–2000, env `GUIDANCE_POOL_PER_ROLE`), `guidance.beam_width` (instance, 16, 1–64, env
`GUIDANCE_BEAM_WIDTH`), `guidance.plan_days_max` (instance, 60, 1–90, env `PLAN_DAYS_MAX`: the most days of one plan, and of
one clear), `guidance.plan_days_ai_max` (instance, 31, 1–90, env `PLAN_DAYS_AI_MAX`: the cap for a plan whose ideas come from
AI, never above `plan_days_max`; the several-days plan uses no AI yet, design note 23 §12.1), and the person's object
`guidance` (scope `user`): `{enabled: true,
carb_tolerance_g: 10 (5–20), hypo_dose_g: 15 (5–30), exclude_categories: [] (≤ 50), eating_pattern: everything | pescatarian | vegetarian, no_grapefruit: false, spice: any | like | none, acid: any | less | none, show_plan_builder:
true, show_insights: true, ai_enrich: false, learn_from_log: true, like_categories: [] (≤ 50),
less_categories: [] (≤ 50), hidden_usual_meals: [] (≤ 50 usual-meal keys of at most 400 characters),
plan_repeat_meals: [] (≤ 4 meals), plan_snack: false, repeat_ok_foods: [] (≤ 200 food ids), repeat_ok_meals: [] (≤ 100 saved
meal ids)}`, unknown fields refused, each list de-duplicated. Only the person's own foods and saved meals are ever read from
`repeat_ok_foods` and `repeat_ok_meals`, so an id that is not theirs does nothing. A food group may be in at most one of `like_categories`,
`less_categories` and `exclude_categories`; otherwise the update is refused with `guidance: Value error, a food group
can be in only one of Like, Less often and Never suggest: <groups>` (`400` like every invalid setting). A usual-meal key
is `<meal>:<food id>x<quarter servings>,…` over the items sorted by food id, e.g. `lunch:12x4,30x2`
(`rules.usual_meal_key` and `fits.usualMealKey`: whole numbers only, so both sides write the same text). Food
preferences are `food_preferences` rows (≤ 1,000 in all, ≤ 500 of them "Not for me"), exported as `export.json` →
`food_preferences`.

### Food preferences and what the log teaches (note 09, part A)

Taste ranks; it never filters, and it never touches a low. Everything below is in the pure engine and its browser twin.

* **Inputs** (`state.Prefs`, `GE.makeContext`): `food_pref` (food id → `like` | `less` | `neutral`; "Not for me" stays in
  `exclude_food_ids`), `like_categories`, `less_categories`, `learn_from_log`, `hidden_usual_meals`; `planned30` (the
  entries still `planned` on `date-30 … date-1`: food, date, meal; low treatments left out) and, only when the 60-day
  history was not loaded, `eaten30` (the eaten rows of the same days). `context.load` reads one more narrow query
  (`log_user_date`) for `planned30`, and the eaten rows only when something is planned.
* **Spicy, acidic, gout** (design note 69): `pattern.skipped_ids` adds what `spice: none` and `acid: none` leave out to `exclude_food_ids`.
  `pattern.nudges` gives `Prefs.nudge` (food id → points): `PREF_SPICY` +1.0, `PREF_ACIDIC` -1.0, `PREF_GOUT` -0.5 for meat and fish when the
  profile has `gout` (Feed Me only). They are added to `L` below. A food for a low gets neither. The AI's person block gets a sentence for each.
* **The term**: `pref(f) = clamp(P_food + P_group + L, -2.5, +1.0)` with `P_food` like +1.0 / less -2.0 / neutral 0,
  `P_group` +0.5 in `like_categories` / -1.0 in `less_categories`, and `L` = -0.5 for a skipped food (below). It is computed
  once per request (`score.pref_terms`, held by `HabitStats.pref`), cached per food with the static term, added in
  `Scorer.evaluate` **after** every hard filter (so a food that fails a filter fails it whatever its preference) and
  reported as the explain component `preference`. `score_meal` adds `clamp(mean(pref of the items), -1.5, +1.0)`, so saved,
  usual and starter meals follow the same taste. Swaps add the same term to their score (the swap's kidney test is
  unchanged); the plan builder's pool pre-ranking adds it to the static term. A person with no preference and no
  skipped food has an inactive term and pays nothing.
* **Skipped food** (`score.skip_stats`; the owner's decision Q5, refined because the log cannot say which eaten entries were
  planned): a food is *skipped on a date* when an entry of it is still `planned` for a past day of the last 30 and, on that
  date and meal slot, the person ate (`eaten`, not a low treatment) something else. `L = -0.5` when it was skipped on at
  least 2 different dates and eaten (any meal) on fewer than half of the dates it was planned. Nothing is inferred for a
  person who does not log what they eat.
* **`neutral`** ("stop using this"): for that food the history part of the habit term, the slot habit, the "You often have
  this" reason and `L` are 0. **`learn_from_log` off**: the same for every food, and no usual meals; the saved-meal bonus
  and the variety penalties (today, the previous two days, the same family) stay. Both are in `score.habit_stats`.
* **Reason**: `you_like` ("You said you like this."), only for a food the person marked, ranked after the kidney reasons
  and before `you_eat_often`; a suggestion still shows at most two positive reasons. The AI bridge keeps it out of the
  candidates' `reasons` (the AI layer's closed list) and passes it as a `liked` bit.
* **Familiar meals** (§4.6): a usual meal or a starter combo that holds a "Not for me" food or a food of a "Never suggest"
  group is never offered; a saved meal still is. A usual meal whose key is in `hidden_usual_meals` is never offered.
  `fits.usual_meal_entries` returns the key, the number of dates and the items.
* **Low treatments** (§4.9, decision Q1): `hypo.prefilter`, the card and `safety_check` read no preference. `swaps.hypo_options`,
  `insights.best_hypo_food` and the hypo mode of `find_swaps` read no `food_pref`, group, `learn_from_log`, hidden meal or
  learned signal; only "Not for me" and "Never suggest" leave `hypo_options`, and when they would leave it empty while
  a low treatment exists the whole list is returned with the note "Shown although you marked them Not for me." (`notes`
  are plain sentences; the code `shown_despite_exclusions` is the key of `messages.NOTE_TEXTS`).
* **Learned list** (`fits.learned`, `GET /learned`): `often` (eaten on at least 2 of the last 14 days: "Eaten on 6 of the last
  14 days"), `slot` ("Usually at breakfast"), `usual_meal` ("Eaten together at lunch on 3 days", with the key for
  `hidden_usual_meals`) and `planned_not_eaten` ("Planned 4 times in 30 days, eaten once"); only foods that can be
  suggested, none for a `neutral` food or a hidden meal, at most `LEARNED_MAX` (30) of each kind.
* **For the AI** (part C, built): `context.explicit_preferences(conn, user_id)` returns `{likes, less_often, not_for_me}` as
  names, foods (newest change first) then groups, each list at most 10, never a learned signal and never a `neutral` row.
  `prompts.person_block` sends them (null when empty) in the `person` object of meal ideas and Ask only, the AI bridge's
  `liked` bit is the person's own Like (`food id in habit.pref.liked`, not whether the card had room to show the reason),
  and Ask can propose a change as a card: "Prompts, answers and the guard" and "Saving from the chat" below.
* **Parity**: `tests/data/guidance_vectors.json` carries the new inputs (`prefs.food_pref` as `[id, value]` pairs,
  `like_categories`, `less_categories`, `learn_from_log`, `hidden_usual_meals`, `planned30`) and the call `learned`;
  `RULES_VERSION` is `2026-10-21.1`.

### Targets

Guidance reads the targets through one function, `app.guidance.context.load_profile`, which calls
`app.profile.get_profile` — the profile the Today screen (`GET /api/log`) shows — so guidance and the
day's status always use the same effective targets. `next-meal` and `plan-day` return them with
`profile_updated_at` (note 06 R10).

### Optional AI hook (note 06 §4.13, note 04 R2)

`app/ai/` may use only `app.guidance.ai_bridge`: `candidates_for_ai(ctx, meal, mode)` (`rerank` |
`ideas` | `swap` | `plan`; ≤ 40 candidate foods with refs and `max_quarters`, the most of each food alone that
`check_meal(kind "ai")` accepts in this meal, ≤ 5 familiar meals, the room, levels, allowed handbook slugs, `rules_hash`;
never a low treatment), `validate_ai_items(ctx, meal, ideas)` (the same `check_meal()` and `score_meal()`; an idea that
fails only because a portion is too big, `high_portion_too_large`, `would_exceed:<k>`, `too_many_carbs` or more than 12
quarters, is made smaller one quarter at a time, never below one quarter and never a low treatment, by `lower_to_fit` and
kept, listed in `portions_lowered: [{index, reason, changes: [{food_id, from_quarters, to_quarters}]}]`, after the full
check passes again; an idea that also fails for any other reason at the proposed amounts is not repaired; drops with
`not_a_candidate`, `quarters_out_of_range`, `would_exceed:<k>`, `too_many_carbs`, `hypo_treatment`, …),
`validate_ai_plan(ctx, picks)` and
`register_ai_status(provider)` (feeds `next-meal`'s `ai` block; a failing provider reads as unavailable).
The meal prompts (`ideas`, `rerank`, `swap`, `plan`; `PROMPT_VERSION` 2026-10-30.1) also carry `repeat_ok: {meals,
food_ids, saved_meals}`: the meals the person said may repeat on following days and which of the prompt's candidates (ids)
and saved meals (refs) they marked "OK to repeat" (design note 23 §12.2). Only fixed meal names, ids and refs; rule 10 says
these are tastes that never change the safety rules. The guard checks every idea as before.
`app.guidance.hypo.prefilter(text, dose_g)` returns the "Treating a low" card that must be shown
**instead of** calling AI when free text may describe a low (note 04 G7).

### Parity (demo/preview mode)

The browser twin (`js/engine/guidance.js` + `js/mock/guidance.js`, frontend builder) is checked against
`tests/data/guidance_vectors.json`, generated by `tests/data/gen_guidance_vectors.py` from the pure
engine (`tests/guidance/test_parity_vectors.py` fails when it is stale): plain-JSON inputs (a fixed food
subset, the person's profile, preferences, day, history, saved meals, combos) and the engine's JSON
answers for `meal_room`, `what_fits`, `find_swaps`, `hypo_options`, `plan_day`, `day_insights`,
`period_insights`, `learned` and `prefilter`. The engine is `js/engine/guidance/*.js` (one file per Python module,
`KH.guidanceEngine`); `tools/e2e/parity.py` section 12 compares every guidance route, `POST /api/log/batch`,
`purpose`/`client_id` and `meal_hint` with a real server, and `tests/test_guidance_ui.py` keeps the demo's
texts, limits and starter-meal copy equal to the server's. `tools/e2e/guidance_perf.py` holds the twin to
note 06 §4.12's 200 ms p95 in Chromium with 4× CPU throttling (numbers in `docs/guidance.md`).

### Frontend (`js/views/guidance.js`, `KH.guidance`; note 06 §4.16)

* **Add**: "What fits now" (`#guidance-fits`) above the search: a meal picker (set by Today's "Add to …" /
  "What fits"), the `room_text`, the targets the answer used and when they were saved (`targets.values`,
  `profile_updated_at`: "Using the targets in your profile, saved …" with *Check them in Profile*; note 06 R10),
  foods by group (two per group, then "Show more"), each with portion,
  `fit_text`, the first reason, the renal dot, **Add** / **Plan** (the entry sheet, prefilled) and a "⋯"
  disclosure with **More like this**, **Less often** and **Not for me** (below); saved/usual meals that fit as chips (a sheet: add or plan them, saved
  ones through `/apply`, usual ones through `/api/log/batch`); tips; `KH.ai.mountIdeas` when `ai.available`.
  Each food row has a tick (`.g-pick`); ticked foods go together through `/api/log/batch` with **Add chosen** or
  **Plan chosen** (`pickBar`, one `client_id` each). The bar says each fits alone and together they may go over.
  **Scan** (`#btn-scan`, `js/scan.js`) is the one camera button on Add: with a label or plate photo offered
  (`KH.ai.photoOptions`) it opens `#scan-menu` (Barcode, Nutrition label, Plate photo), otherwise the barcode sheet.
* **Entry sheet** (`js/views/add.js` calls `KH.guidance.entry`): **Used to treat a low** (`#entry-hypo`) shows
  for low-treatment foods, entries stored as one and people with diabetes; pre-ticked for low-treatment
  foods; sent as `purpose` `hypo`/`none` (on edit only when changed). Ticked: the warnings become a plain
  note with the numbers, the rating pill is hidden, and "For your next low" (`/swaps?purpose=hypo`: the card
  and lower-potassium low treatments) replaces swap ideas. Otherwise a K/P/Na warning (or day overflow)
  shows "Lower-… ideas" (`/swaps`, fetched when opened): **Use this instead** (new entries) and **Use this
  amount** (`portion_option`). Each normal swap row has the same "⋯" menu; the options for the next low (`mode: "hypo"`) never do.
* **Today**: the Meal ideas card (`#guidance-today`: What fits <meal>, Plan the rest of my day, Treating a
  low for people with diabetes), "What fits" under each meal, a "treated a low" badge, and end-of-day
  insights (`#guidance-day-insights`) for a past day or today once breakfast, lunch and dinner are eaten or
  after 19:00 local.
* **Plan sheet** (`#sheet-guidance`, from Today or Plan → "Plan a day…"): date, meals to plan (the
  server's open slots first), where ideas come from (saved / usual / starters), each meal with its items,
  totals and why-lines, the day with the plan, the targets it used (as in What fits now), the energy note; **Show another** cycles `variant` 0–4;
  **Use this plan** sends `apply.entries` to `POST /api/log/batch` with a fresh `client_id` each (one retry
  after a network error is answered `existing`). Each food of a plan meal (and of the energy note) has the "⋯" menu; *Not for me*
  on one plans the day again (same option number) without it.
* **Plan several days** (`js/views/plandays.js`, `KH.views.planDays`; Plan → "Plan several days…", design note 23): the same
  sheet (kind `plan-days`, built from `KH.guidance.plan`) with the first day (**Start tomorrow**), the number of days (1 to
  the answer's `limits.days_max`; **Rest of this week**, **7 days**, **14 days**, **30 days**, **60 days**, a choice above the
  cap hidden), the meals to plan (breakfast, lunch, dinner), **Plan a snack too** (off at first), **Meals that may repeat**
  (both remembered in the person's `guidance` object through `KH.guidance.savePrefs`), the "OK to repeat" list
  (`GET /repeat-ok`, **Remove**), and where ideas come from (rules only; nothing goes to AI). When the first day is today, a
  meal whose usual time (breakfast 08:00, lunch 12:30, snack 15:30, dinner 18:30, the browser's clock) is more than 2 hours
  past goes in `skip_first_day` with a note; a meal up to 2 hours past that the preview holds is asked about in the app's
  inline confirm ("Lunch was at 12:30. Plan it anyway?", **Plan it** / **Skip**; `KH.confirm.inline` takes `cancelText` and
  `onCancel`), and **Add to plan** waits for the answer. A saved meal in the preview has an **OK to repeat** toggle and each
  food's "⋯" menu one more (`PUT|DELETE /repeat-ok/…`); a change plans the days again. The preview (`POST /plan-days`) has one
  folding box a day (the first open) with its meals, "Same as a day before: nothing else fits." for a `repeated` meal, and
  the day's totals, which read "≥" or "not listed" from `projected_unknown`; then the range's shopping list with **Copy
  list** / **Share list**. **Add to plan** asks first ("… Nothing is marked as eaten.") and sends `apply.entries` to
  `POST /api/log/batch` at most 40 a request, with a `client_id` each made once per plan, so pressing it again after a
  part failed adds only the rest; a long plan says "Added 120 of 696 foods…" as it goes. **Undo** sends the ids the
  batches answered to `POST /api/log/clear-planned` and says it takes off only what this plan added; **Clear planned
  days…** asks first, says it is a reset (also food planned by hand) and clears the range. Settings → Meal guidance has the
  same snack and repeat choices and **Clear the OK to repeat marks**. Nothing is kept in browser storage.
* **Treating a low** (`GET /hypo-options`): the card, the person's options at their dose with **Log it**
  (`purpose: "hypo"`); never filtered, never warned against, available with guidance off; offline the card
  is drawn from `KH.guidanceEngine.M.treatingALowCard`.
* **Trends**: period insights (`#guidance-period`) for the chosen 7/14/30 days ending yesterday.
* **Settings → Meal guidance** (`#set-guidance`): the `guidance` object's first fields (labelled, errors under the field), then
  **Your food preferences** (`prefsSection`, note 09 part B; walked by `tools/e2e/prefs.py`); Admin → Server settings groups
  `guidance.*`. The section reads `GET /preferences` and `GET /learned` together and draws, in order: the sentence of note 09
  §4.10 ("Less often and Not for me are about taste. They are not an allergy filter: …", the only place the UI says it), the
  foods under **More like this**, **Less often** and **Not for me** (a row each with **Remove** / **Suggest again**, the "⋯" menu
  and the counts against 1,000 and 500), **Kinds of food** (a radio group per category: *None*, *Like*, *Less often*, *Never
  suggest*; each change saves the whole `guidance` object with `PATCH /api/me/settings`, `like_categories`, `less_categories` and
  `exclude_categories`; this replaces the old "Never suggest" checkboxes), **How I eat** (`eating_pattern`; `app/guidance/pattern.py`
  finds meat and fish by a food's name and group, and the loader adds those foods to the ones left out, never one for a low), **Spicy food** (`spice`) and **Acidic food** (`acid`), the **Learn from my log** switch ("Off: suggestions use
  only your limits and variety, not what you usually eat."), **Learned from your log** (items by kind with their `reason` and
  effect; a food has **Keep** (`PUT like`, or `less` when the effect is `less`) and **Stop using this** (`PUT neutral`); a usual
  meal has **Save as a meal** (`KH.views.plan.openMealEditor(null, trigger, draft)`: the foods and servings are read from the
  item's `key`, `<meal>:<food id>x<quarters>,…`, each food fetched with `GET /api/foods/{id}`) and **Not this meal** (the key joins
  `hidden_usual_meals`); a kept food shows "Kept: …"; **Not learning about** lists the `neutral` rows with **Learn again**
  (`DELETE`); "You hid N usual meals" with **Show them again**), and the text for AI ideas (`KH.ai.preferencesField()`, setting
  `ai.preferences`, `PATCH /api/me/ai`, only when the server offers AI; Settings → AI ideas keeps one line that points here).
* **The "⋯" menu** (`rowMenu` in `js/views/guidance.js`; a suggestion, a normal swap row, a plan item, a row in Settings):
  **More like this**, **Less often** and **Not for me** are toggles (`aria-pressed`, a check mark in the pressed one); the state is
  read from `GET /preferences` when the menu opens (Settings passes it in), a press `PUT`s `{preference}` or, on the pressed
  one, `DELETE`s the row, and a toast confirms. *Not for me* reloads what it came from; a like or a "less often" waits for the
  next load. Never on a low-treatment row (note 09 §4.9). Preferences are saved online only: offline the change is refused with
  the outbox's message ("Your server cannot be reached, so this change was not saved: …"), nothing is queued, and the lists say
  "Guidance needs a connection to your server." (`KH.guidance.openPreferences()` takes a person to the section).
* **Optional AI** (only with `ai_enrich` and AI available; `KH.ai.withConsent`): "AI order" (rerank) over the
  same list, "Ask AI to pick" under rule swaps (never for a low), "Let AI choose" in the plan ("AI's pick").
  Each has its own "What will be sent?" (the same body with `dry_run`, shown by `KH.ai.showSent`; the plan's
  sits above the plan as a link) and shows the dropped picks with their reasons (`KH.ai.droppedNotes`, G13).
* **Offline**: the last answer of each kind is kept in memory with its time ("Saved at …"); without one,
  "Guidance needs a connection to your server." Nothing goes to browser storage. Lists carry
  `role="list"`, async results are announced through `role="status"` regions.

## M2 API: barcode

Built in M2 (barcode) from note 03 R1–R6, R10, R11, §6 and its §9 security review (incl. §9.3), with
contract items 8 and 9. Code: `app/gtin.py` (normalise, classify), `app/additives.py` (E-number
tiers, ingredient scan), `app/textclean.py` (NFKC, `Cf`/`Cc`/`Cs` removal, whitespace, caps; used for
every provider text before it is stored or scanned), `app/off.py` (client, token bucket, trimming,
mapping, quality, API 3.5+ parser; the ODbL §4.6 method file), `app/egress.py` (the SSRF-checked
transport for USDA and Open Food Facts), USDA branded and provenance in `app/foods.py`, the route in
`app/barcode.py`, schema step `app/migrations/m007_barcode.py`. People and operators:
`docs/barcode-and-photos.md`. The photo routes (note 03 R8–R9) belong to the AI layer.

### `POST /api/foods/barcode` (signed in)

Body `BarcodeLookup = {"code": "049000028911", "format": "ean_13" | "ean_8" | "upc_a" | "upc_e" |
"unknown" (default), "refresh": false}` (unknown fields refused; `code` 1–64 characters, spaces and
hyphens ignored). Order: normalise → classify → the person's own custom food with that GTIN → a shared
food the person already has (linked) → per-person limit (60/hour, `429`) → **USDA FoodData Central Branded** (if a USDA key
is usable for the person and `food.usda_branded_barcode`; 8 s a request, a failed lookup is tried once more, then 30 seconds without asking) → **Open
Food Facts, the backup** (only if `food.off_enabled` **and** the person's `food.off_consent`; the shared `barcode_cache` first), only when
USDA has no answer or no nutrition facts → store one shared read-only row (the `usda` row of the record, or `off` per GTIN) → link
it to the person. The two are never merged: a value USDA does not list stays unknown. When USDA answers for a product stored from
Open Food Facts, the USDA row takes its place for everyone who had it (pantry items too; log entries keep their snapshot), and so does
a person's own Open Food Facts copy they never edited.

**Open Food Facts not picked means never used** (`foods.off_picked`; owner, 2026-12-26). It is not asked, and a saved food that holds its
data (`barcode.from_off`: an `off` row, an unedited copy, or a `usda` row with `ODbL-1.0` in its licence from versions before 0.34) is
not the answer to a scan; `GET /api/foods` leaves `off` rows out too, unless `source=off` asks for them. Entries, pantry items, meals
and corrected copies keep theirs. `barcode.separate_sources` runs at each start and takes Open Food Facts' numbers out of old mixed rows,
from the cached USDA answer or by the `filled_from_off:<nutrient>` marks. The page's twin does it when a phone's log is read back.

```json
BarcodeResult = {"food": Food, "gtin": "00049000028911", "source": "off" | "usda" | "local",
                 "attribution": Attribution | null,      // the primary source; null for a person's own food without provenance
                 "attributions": [Attribution],          // every source the stored values came from
                 "quality": [QualityNote],               // = food.quality
                 "warning": null | "..."}                // Open Food Facts only: not from USDA, and why (KH.off.warning)
Attribution = {"text": "Product data © Open Food Facts contributors, ODbL",
               "url": "https://world.openfoodfacts.org/product/0049000028911", "license": "ODbL-1.0"}
            | {"text": "Product data: USDA FoodData Central (public domain, CC0)", "url": "https://fdc.nal.usda.gov/", "license": "CC0-1.0"}
QualityNote = {"code": "crowd_sourced" | "potassium_unknown" | "phosphorus_unknown" | "sodium_from_salt" | "carbs_available"
                       | "prepared_values" | "ml_as_g" | "no_serving" | "serving_weight_unknown" | "energy_mismatch"
                       | "implausible" | "whole_serving" | "whole_serving_all" | "per_serving" | "per_serving_all"
                       | "sodium_zero" | "two_amounts" | "no_nutrition"
                       | "filled_from_usda" | "filled_from_off", "message": "..."}
```

* **Always `200`** for a found product, cached or not; `source: "local"` only for the person's own
  custom food. A shared row or a cached product is given only when the person could fetch it now (the
  provider is on and usable for them) or already has it: no "someone scanned this" oracle (§9 B7);
  another person's custom food is never matched (§9 B8).
* `400 {"detail", "reason": "check_digit" | "format" | "restricted" | "isbn" | "issn" | "coupon" |
  "reserved", "gtin"?}`: before any lookup, not counted against the limit. `restricted` = GS1
  restricted-circulation prefixes 020–029, 040–049, 200–299 (and GTIN-8 000–099, 200–299; indicator 9);
  `reserved` = GTIN-8 977–999.
* `404 {"detail", "gtin", "name": null | "<product name>", "contribute_url", "checked": {"off", "usda"}}`:
  `detail` names only the databases that answered "not found"; `name` is set when Open Food Facts knows the
  product without nutrition facts; `contribute_url` is the
  Open Food Facts "add a product" page for the code.
* `429` with `Retry-After` and `retry_after`: the per-person limit, the server-wide Open Food Facts bucket
  (`food.off_rate_per_minute`; never a silent queue), Open Food Facts' own 429 (the bucket pauses 60 s),
  or the USDA key's hourly guard.
* `502 {"detail", "gtin", "checked"}`: a provider failed (timeout, refused address, HTTP error, invalid
  or oversize answer) and no other answer exists. Upstream bodies are never echoed.
  On the iPhone, `reason: "server_unreachable"` when the paired server could not be asked; `backup: true` in the body (iPhone only)
  then asks Open Food Facts from the phone.
* `503 {"detail", "reason": "lookups_off" | <USDA key reason>, "gtin", "checked"}`: no provider is on or usable for this person.
  `checked.off` is `consent_required` when the person did not pick Open Food Facts (up to 0.37 that was its own 503).
* `refresh: true` asks the providers again only if the cached product is at least a day old; on a
  person's own custom food it has no effect.

### Open Food Facts client (`app/off.py`)

`GET {OFF_BASE_URL}/api/v3.4/product/{off_code}?fields=<note 03 R3 list>` (API 3.5+ also asks for
`nutrition`), `User-Agent: KidneyHealth/<version> (<food.off_contact>)`, `Accept: application/json`,
`Accept-Encoding: gzip`; 8 s timeout, no redirects, 1 MiB decoded cap, one retry after 2 s on 503, never
a retry on 404, JSON only. `off_code` is 13 digits (8 for EAN-8). Mapping: `<n>_serving` when the label
is per serving (3.4 `nutrition_data_per` or the 3.5+ aggregated set), else `<n>_100g` × serving; a
per-serving label **without a serving weight** is `no_nutrition` with `serving_weight_unknown` (never stored
as per 100 g; the 404 says why); prepared values only when nothing as sold exists, then the serving text
ends "as sold, prepared" and the food takes **servings only** (`foods.weight_known`: grams → 400 on
`POST`/`PUT /api/log`, `/api/log/batch` and guidance swaps; copy-day and edits keep the servings); kJ ÷
4.184; sodium from salt ÷ 2.5; absent → `null`; plausibility per 100 g (sodium ≤ 40 g except salts,
potassium ≤ 60 g and phosphorus ≤ 32 g, what a food-grade salt can hold, so salt substitutes and cream of
tartar keep their number; macros ≤ 100 g, energy ≤ 950 kcal, model bounds); energy mismatch > 25 % and
> 40 kcal; category by an ordered tag map; flags from `app/additives.py` plus `counts_as_fluid` with
`fluid_ml` = the serving for a liquid (`off.is_liquid`: an mL serving, a label per 100 mL or
`en:beverages`, not drink powders; the same test gives the "100 mL" serving text), `processed` (NOVA 4),
`high_gi` (`en:sweetened-beverages` with ≥ 5 g sugars/100 mL), `alcohol` (`en:alcoholic-beverages`); never
`hypo_treatment` or `low_potassium_fruit`. `source_url` is built from a constant
(`https://world.openfoodfacts.org/product/<off_code>`), never copied from a payload (§9 B4).

### USDA FoodData Central Branded by barcode (`app/foods.py`)

`usda_find_by_gtin`: `GET /foods/search?query=<form>&dataType=Branded&pageSize=10` for the 12-, 13- and
14-digit forms (`app.gtin.usda_candidates`), stopping at the first result whose `gtinUpc` padded to 14
digits equals the GTIN-14, then `GET /food/{fdcId}`. Same key resolution, daily quota (one per lookup)
and hourly guard (`guard_id`) as the other USDA routes; 2 MiB decoded cap. `map_usda_record` prefers
`labelNutrients` per serving (`potassium` or the API's `postassium`), else scales `foodNutrients`; it
also runs the additive scan, so `POST /api/foods/usda/import` sets additive flags too, and sets `alcohol` for
≥ 0.4 g ethanol per 100 g (nutrient 221/1018) or an "Alcoholic beverage, …" name. Merge (both
found): nutrients from USDA when the OFF label is US/CA (or its country is unknown), else from OFF; a
`null` is filled from the other source through per-gram values (never mixing prepared and as-sold
values), noted `filled_from_<src>:<key>`; flags and additives are the union.

### Foods and log changes

* `FOOD_SOURCES` gains `off`; `FLAGS` gains `potassium_additive` (rule in "Per-serving thresholds").
  `off` rows are shared and read-only like `usda` rows (`PUT` → 409, copy to edit; `DELETE` removes only
  the caller's link).
* `Food` gains `gtin` (GTIN-14 or `null`), `source_url`, `source_license` (`ODbL-1.0`, `CC0-1.0`,
  `CC0-1.0 AND ODbL-1.0`, or `null`), `quality: [QualityNote]`, `additives: ["e338", "potassium lactate", …]`
  (why an additive flag was set) and `ingredients_text`.
* `FoodCreate` (`POST`/`PUT /api/foods`) and `POST /api/log/quick` accept `gtin` (8, 12, 13 or 14 digits,
  valid check digit; stored as GTIN-14; 400 otherwise) and `ingredients_text` (≤ 4,000 characters). On
  save the additive scan adds `phosphate_additive` / `potassium_additive` / `avoid_ckd` (with the
  salt-substitute note when no notes were given). A `PUT` that leaves `gtin` or `ingredients_text` out
  keeps the stored value. `POST /api/foods/{id}/copy` keeps `gtin`, `ingredients_text`, `additives`,
  `source_url` and `source_license` (the ODbL notice travels with copied data), not `quality`.
* CSV (`/api/log/export.csv` and the export archive's `log.csv`) gains the last columns `source` and
  `source_license`; the archive's `foods.csv` gains `gtin`, `source_license`, `source_url`, and its
  README carries the ODbL notice.
* **Unknown values are counted, never shown as 0** (v0.3.0 review; note 03 R7, F1; note 06 R4). A total
  adds only known values (`nutrients.add_totals`), so every total says how many entries it misses
  (`nutrients.count_unknown`; maps are `{nutrient: entries}`, only nutrients with a count):
  `DaySummary += {"unknown", "planned_unknown", "projected_unknown", "meal_unknown": {meal: {...}},
  "planned_meal_unknown": {meal: {...}}}`; every `status` / `projected_status` item gains `"unknown": n`
  (0 when all are known; the `level` is judged on what is known, so with `n > 0` the true total may be
  higher); `/api/log/range` days gain `unknown`, `planned_unknown`, `projected_unknown`;
  `PeriodSummary.nutrients[key]` gains `unknown_entries` and `unknown_days` (logged days of the period with
  at least one such entry) and each interdialytic nutrient `unknown_entries`. The UI shows such a total
  with "+ n not listed" (never a bare `0` or `–`); the demo twin (`js/mock/log.js`) returns the same fields.
  In detail (`KH.ui.unknownOf`, `notListed`, `foodsNotListing`, `atLeast` in `js/core.js`): a status bar reads
  "≥ 55 / 3,500 mg" ("not listed" when nothing known), its level **Not complete** (`level-unknown`, grey, never
  the green OK; caution and over keep their warning), no "… left", and "1 food does not list potassium, so the
  total may be higher"; meal lines "K ≥ 55 (+ 1 not listed)" or "K not listed"; entry rows "not listed"; the
  all-totals list, the 7-day strip, "since last dialysis", Trends (days, averages, the period card; a dashed bar
  edge), Plan's day chips, the saved-meal cards on Plan, the saved-meal shortcuts on Add and the "Add a saved meal" sheet (from
  the meal's `unknown` and `per_serving`) the same. The guidance meals (`FamiliarMeal`, `PlanMeal`, `Closest`) and AI ideas carry
  `unknown`, the keys of `totals` some food does not list (`unknown_json` in `app/guidance/fits.py`, `unknownJson` in the twin):
  their chips, the meal sheet, the plan and the idea cards show those totals as "≥ …" or "… not listed"; the entry sheet's impact says "would reach at least …".
  Swap ideas (`SwapIdea.deltas`) hold `null` for a nutrient either food does not list, and the swap, smaller-portion and
  low-treatment texts say "carbs not listed" / "potassium not listed" (`amount_word` / `amountWord`); a low-treatment row shows
  "potassium not listed" too. On the Fit to my targets sheet each change line says "at least" (`amount_text` / `amountText`); its rows are under
  "Recipes" above. The UNKNOWN cases of the guidance vectors and `tests/test_unknown_swaps_fit_ui.py` check both sides. The twin uses
  `KH.rules.countUnknown` / `mergeUnknown` / `markUnknown` (twins of `nutrients.count_unknown` / `merge_unknown` /
  `mark_unknown`) and is compared with the server by `tests/test_unknown_values_twin.py` and `tools/e2e/parity.py`.

### Schema step 9 (`m009_about_tolerance.py`, v0.3.1)

`user_profiles.about_tolerance_pct INTEGER NOT NULL DEFAULT 0`: how far above an "about" target (minimum =
maximum) still counts as on target, 0–10 %. `PUT /api/profile` takes an integer 0–10 (`null` resets it to 0;
anything else is a 400); a stored value outside the range reads as 0. No guideline gives a tolerance, so the
default keeps the earlier behaviour and the value is the person's, from their care team (`handbook/REVIEW.md`,
"Food targets"). See "Tolerances (v0.3.1)" under the day summary.

### Schema step 8 (`m008_profile_chosen.py`, v0.3.1)

`user_profiles.ckd_stage_set_at` and `diabetes_set_at` (TEXT, UTC; NULL = "not chosen yet"). A
`PUT /api/profile` that sends a non-null `ckd_stage` (or `diabetes`) records the time; null or an
omitted field leaves the choice open. `Profile` gains `ckd_stage_chosen` and `diabetes_chosen`
(booleans). A new account's row starts unchosen; rows that existed before the step are marked chosen
at their `updated_at`. While unchosen, the stored defaults (stage 3b, type 1 diabetes) keep driving
targets, guidance and the Treating a low card; the Profile form shows "Not chosen yet", Today shows a
one-line prompt, and the form refuses to fetch suggested targets until both are chosen. The API's
`GET /api/profile/suggested-targets` itself is unchanged.

### Schema step 7 (`m007_barcode.py`)

`foods.gtin`, `source_url`, `source_license`, `retrieved_at`, `ingredients_text`, `additives_json`
(`NOT NULL DEFAULT '[]'`), `quality_json` (`NOT NULL DEFAULT '[]'`; stored codes may name a nutrient:
`implausible:sodium_mg`); index `foods_gtin` (partial, `gtin IS NOT NULL`) and unique `foods_off_gtin`
(one `off` row per GTIN); `barcode_cache (gtin CHECK length 14, provider 'off'|'usda', status
'found'|'not_found'|'no_nutrition', payload_json, fetched_at, PRIMARY KEY (gtin, provider)) WITHOUT
ROWID` with a partial index on negative rows. The cache holds trimmed product data only (never who
scanned); found rows stay until a refresh, negative rows expire after
`food.barcode_negative_ttl_hours` and are purged daily. `python -m app.admin remap-barcodes` re-maps
cached products into the shared rows without the network; `purge-barcode-cache` purges now.

### Settings (registered in `app/settings_registry.py`) and configuration

`food.off_enabled` (instance, `false`, `OFF_ENABLED`; M1), `food.off_consent` (user, `false`; M1),
`food.scan_prefer_camera` (user, `true`; note 03 R10 "Prefer live camera": the Scan sheet starts the live camera as it
opens, in a secure context only, unless the person already chose a photo or typed digits),
`food.off_contact` (instance, the project URL, `OFF_CONTACT`; printable ASCII without round brackets or backslash: it goes
into the User-Agent), `food.off_rate_per_minute` (instance, 10, 1–15, `OFF_RATE_PER_MINUTE`),
`food.barcode_negative_ttl_hours` (instance, 24, 1–720, `BARCODE_NEGATIVE_TTL_HOURS`),
`food.usda_branded_barcode` (instance, `true`, `USDA_BRANDED_BARCODE`). **`OFF_BASE_URL`** is env only
(`app/config.py`, never a runtime setting, §9 B5): `https://` (plain `http://` only for localhost), no
path, query or credentials; a host other than the default may resolve to a private address.

### Outbound HTTP (`app/egress.py`)

`CheckedTransport` resolves the host on every request and checks every address (IPv4 inside IPv6
unwrapped: mapped, 6to4, Teredo, NAT64, compatible): unspecified, multicast, reserved, link-local, cloud
metadata (169.254.169.254, 169.254.170.2, fd00:ec2::254, 100.100.100.200) and the Kubernetes API
service address are always refused; private, loopback, CGNAT and ULA only for an operator-chosen host;
it connects to the checked IP with the original `Host` and SNI. Clients never follow redirects. When the
standard `HTTPS_PROXY`/`ALL_PROXY` variables name a proxy (honouring `NO_PROXY`), requests go to the proxy
and pinning is its job. `read_capped` counts decoded bytes. Every outbound client in the app uses it (USDA
`app/foods.py`, Open Food Facts `app/off.py`, the breached-password check `app/auth/policy.py`, sign-in providers
`app/auth/oidc.py`, Withings `app/devices/withings.py`, Whoop `app/devices/whoop.py`, a person's list app
`app/list_sync/apps.py` (its `ListTransport` subclass allows the private hosts of `LIST_SYNC_ALLOWED_HOSTS` and keeps plain
`http` on them), recipe pages `app/recipe_import/fetch.py`, Instacart `app/instacart.py`, push services for reminders
`app/webpush.py`) or, for AI,
`app/ai/transport.py`'s `PinnedTransport`; `tests/test_egress.py` fails on any other client.

A device on the home network (the kitchen scale) is not HTTP: `egress.connect_home(host, port)` resolves the operator's host,
refuses it unless **every** address is on the home network (`classify_address` says `private`: private, loopback, CGNAT,
unique-local), and opens the TCP connection to the checked address, with no proxy. `app/scale/ws.py` is the only caller.

Email (note 34) is SMTP, not HTTP, so it is outside this rule: `app/mail.py` connects with `smtplib` only to `SMTP_HOST`, which
the operator sets in the environment, never to a host from a request. Only the recipient comes from a person, checked by
`app.mail.check_address` (ASCII, no spaces or line breaks). TLS is verified (`ssl.create_default_context`); plain SMTP is a
start-up error unless the host is `localhost`, `127.0.0.1` or `::1`.

### Parity

The browser rules twin (`js/engine/rules.js`) has the `potassium_additive` flag and warning; the
vectors (`tests/data/rules_vectors.json`, generator `tests/data/gen_rules_vectors.py`) cover it. The new
`food.*` settings are in `tests/data/settings_vectors.json` (a string key's `pattern` too, with cases
that break it), which `js/engine/settings.js` must match (frontend).

`js/engine/gtin.js`, `textclean.js`, `additives.js` and `off.js` (quality sentences, attribution) are checked
by `tests/data/barcode_vectors.json` (generator `tests/data/gen_barcode_vectors.py`: every GTIN form and
class, text cleaning incl. Python's `\s`/`casefold` semantics, every fixture's ingredient list and 500
generated ones, the three demo products produced by the real route over the recorded fixtures).
`js/mock/barcode.js` answers `POST /api/foods/barcode` with the server's validation, reasons and texts; in
the demo Open Food Facts is "on" (locked) with **three recorded products** (Diet Coke 049000028911,
Kraft macaroni 021000658831, Nutella 3017624010701, from `tests/fixtures/off/`), consent is still asked, and
any other barcode answers 404 naming the samples. `tools/e2e/parity.py` section 13 compares foods with a
`gtin` and ingredient list and every lookup answer (with `reason`, `gtin`, `checked`) against a real server
with lookups off on both sides.

For the web app inside the iPhone app with no server (design note 38 §5.3), the page maps the providers' raw
JSON itself, so it has twins of the server's pure mapping:

* `js/engine/off.js`: `KH.off.trimProduct(product)` (`off.trim_product`), `KH.off.mapProduct(product, gtin14)`
  (`off.map_product`; the fields of `Mapped`), `KH.off.foodKwargs(mapped)` and `KH.off.row(mapped, gtin14)`, the row
  `barcode.assemble` builds when only Open Food Facts answered, before the stored rounding. `KH.off.py` reads JSON
  the way Python does (`None`, truthiness, `float()`, `int()`, `str()`).
* `js/engine/usda.js`: `KH.usda.mapRecord(data, fdcId)` (`foods.map_usda_record`; `{kwargs, gtin14,
  ingredients_text, additives, quality}`), `KH.usda.row(mapped, fdcId)` (an import's row) and
  `KH.usda.searchItem(item)` (`foods.usda_search_item`, one hit of `GET /api/foods/usda/search`).
* `KH.gtin.looseGtin14` twins `gtin.loose_gtin14`.

`tests/data/barcode_vectors.json` (`off_map_cases`) and `tests/data/usda_vectors.json` (generator
`tests/data/gen_usda_vectors.py`) hold the recorded products and records, hand-made edge cases and seeded variants,
each kept as JSON text as the app hands it over. One gap cannot be closed: JavaScript reads `208.0` as `208`, so a
whole number written as a float in a field the server turns into text (a nutrient number, a category) reads as an
int in the browser.

### Frontend (`js/scan.js` = `KH.scan`, `css/device.css`; note 03 R7, R8 client side, R9, R11)

* **Add view → Scan** (first action) opens `#sheet-scan` (the live camera starting at once with `food.scan_prefer_camera`,
  read from `GET /api/me/settings` at each opening; Settings → Food data → *Scanning*): *Camera* (live), *Photo of a barcode*, *Type the
  barcode* (digits or a USB/Bluetooth scanner; the check digit is checked in the browser with `KH.gtin`,
  errors under the field with `aria-describedby`/`aria-invalid`). Decoding is on the device only: the
  native `BarcodeDetector` when it supports `ean_13`, else the vendored ponyfill (`window.BarcodeDetectionAPI`,
  a static deferred script) whose 1 MB WebAssembly reader is fetched from `/vendor/zxing-wasm-3.1.3/` on
  first use (`locateFile` override; CSP `script-src 'self' 'wasm-unsafe-eval'`; never cached by the service
  worker's shell list, kept in its vendor cache after first use). The preview build omits the ponyfill
  (`data-preview="omit"`): there a photo is read only by a native `BarcodeDetector`, the camera is off,
  and addresses of other sites are shown as text (its sandboxed frame cannot open new windows).
* **Live camera** only in a secure context (HTTPS or `localhost`); on plain HTTP the button is replaced by
  why and the photo route. `getUserMedia({video: {facingMode: "environment"}})`, ~8 detections a second,
  a result after **two identical reads**, a 4-second no-frame watchdog, tracks stopped on close, Escape,
  `visibilitychange` (hidden), `pagehide` and navigation.
* **Result:** `POST /api/foods/barcode` → the entry sheet (`KH.views.add.openEntrySheet`) with the food's
  provenance under its name: the attribution line (link only when `https:`, `target=_blank`, `rel=noopener
  noreferrer`), "Barcode <digits>", the quality notes, "Additives found: …", the ingredient list; missing
  potassium/phosphorus read **"not listed"** (never 0). A food with values only as prepared is logged in servings:
  the entry sheet hides **Grams** and says why (`KH.off.weightKnown`, twin of `foods.weight_known`; the demo's log
  and swaps refuse grams with the server's text, `tests/test_demo_servings_only.py` through `tests/js/demo_api.mjs`).
  404 → *Enter from the label* (Quick add with the barcode and the photo prompt) and, for a person who uses Open Food Facts, its contribute link. **Also use Open Food Facts**
  (`KH.scan.offSwitch`, `PATCH /api/me/settings {"food.off_consent": …}`) is at the top of the sheet and first in Settings; turning it
  on after a miss looks the code up again; 503 lookups off,
  429 (with the wait), 502, 400 (the reason's text) each have their own panel and a way forward. Each lookup, and each
  opening or closing of the sheet, takes a new turn: an answer for an older turn is dropped, so a lookup that answers after
  the sheet was closed (or after another code was looked up) opens nothing (`tests/js/scan_late_reply.test.mjs`).
* **Quick add** gains *Barcode* (optional, checked like the scan), *Ingredients* (optional; the browser
  additive scan shows "Phosphate additives / Potassium additives / …" before saving and the server stores
  the same flags) and *Use a photo of the label*: shown beside the form on wide screens (above it on
  phones), zoom 1×/2×/3×, an object URL revoked when removed or closed, never uploaded unless the person
  presses *Read the label for me (AI)* (offered when `KH.ai` reports the `label` feature): the browser
  re-encodes it to a JPEG with the long edge ≤ 1600 px through a canvas (no EXIF), asks consent once per
  destination, and fills the fields marked "from photo" (the mark goes when a field is edited). An answer for a
  photo that was removed or replaced, or for a Quick add that was closed, fills nothing, and the JPEG of an old photo
  is never sent once a new one is chosen.
* **Settings → About** lists the data sources (Open Food Facts ODbL notice and method file, USDA FoodData
  Central citation, the decoder's licences); Admin → Server settings groups the `food.*` keys.

## M2: the offline outbox (`js/offline.js` = `KH.offline`, `KH.net`; note 02 R5)

* **Storage:** IndexedDB database `kdl` (version 1) with stores `meta`, `snapshots` (key `[user_id, path]`),
  `foods` (key `[user_id, id]`) and `outbox` (key `client_id`, index `created_at`), no library; in the demo,
  the preview or a browser without IndexedDB the same stores live in memory. Health data never goes to
  `localStorage`. Everything is per person (`user_id`); another person's items are never sent. Sign-out and
  *Clear offline data on this device* delete the database (the server's logout also sends `Clear-Site-Data`), so both
  count what waits first: this person's items (conflicts included) and, without showing them, other people's. A
  connection the browser closes (`Clear-Site-Data` from another tab) is opened again, so what is queued next is still stored.
* **One person per page.** The outbox sends only `state.me`'s items, and only while the session is still theirs: each run
  asks `GET /api/auth/status` first (inside the Web Lock) and stops when someone else is signed in (the page reloads as
  them) or nobody is (the sign-in screen, so a session that ended with entries waiting is not a silent "1 to sync"); a 401
  during the run does the same. The page shown again checks the same way. Every request carries `X-Expected-User` (409
  `user_changed` otherwise, "One person per page" in the auth section). Tabs talk on the BroadcastChannel `kdl-session`:
  `signed-in` (a page started or a person signed in: another person's tabs reload, this person's sync), `signed-out`
  (every tab reloads) and `outbox` (the other tabs draw their badge again).
* **Hooks in `KH.request`** (`KH.net`): `prepare` gives every `POST /api/log` and `/quick` a fresh
  `client_id` (UUID v4) from its first try; `timeoutFor` aborts a log write or a snapshot read after 6 s and the
  sync's `POST /api/log/batch` after 20 s (a lost answer is safe: the resend answers `existing`; the Web Lock is let go);
  on a network failure (or a 502/503/504 that is not the app's JSON) a log write is **queued** and answered
  with a pending entry (`id: "pending:<client_id>"`, warnings from the rules twin), a `GET` of a saved path
  is answered from this device's copy (`/api/auth/status`, `/api/profile`, `/api/me`, `/api/handbook`,
  `/api/foods/categories`, `/api/meals`, `/api/log?date=` for 13 days back to 7 ahead, `/api/log/range`,
  `/api/log/summary`), and food search from the foods this device has seen (refreshed daily: the builtin list
  from `GET /api/foods/builtin` with the last ETag, 304 while unchanged, builtin foods no longer listed dropped;
  the person's own and scanned foods ≤ 200 per source); `afterResponse` saves copies and merges waiting entries into the day (totals
  and alerts recomputed with the mock's day maths, as `log.day_figures` does: each entry's `purpose`, so a low treatment's
  carbohydrate is never warned about; the whole profile, so a kidney-only profile has no meal carbohydrate alert; and the
  person's `carb_tolerance_g` from the day's answer, else the newest saved day, else the setting's default).
* **Sync:** on `online`, page show, visibility, every 30 s while something waits, and on start; one at a time
  (Web Locks `kdl-sync` across tabs). FIFO: consecutive entries go through `POST /api/log/batch` (≤ 40), a
  quick add or mark-eaten alone; a batch the server refuses is retried without the item its message names
  (`entries[i]` / `entries.i.`), or one by one when none is named. A refused item is kept as **not saved**
  with the server's reason (Retry / Discard in Settings → This device); a network error, 5xx, 429, 401 or 403
  stops the run and the items keep waiting. A repeated `client_id` answers `existing`, so a lost answer
  never makes a second row.
* **UI:** the header badge (`#sync-badge`: "Offline · 2 to sync" / "1 not saved"; on phones the number, the
  full words in its `aria-label`) opens Settings → This device; Today marks waiting entries "waiting to
  sync" and says when it shows this device's saved copy; Add's search says "Offline: saved
  on this device"; sign-out with items waiting opens `#sheet-unsynced` (Try to sync now / Stay signed in /
  Sign out and lose them). Announcements go through `#sync-live` (`role=status`). **Edits and deletes of entries already on
  the server wait too** ("Offline edits and deletes" below). Any other change made without a connection (the profile,
  targets, settings) fails with "… this change was not saved: it needs a connection. Food you log still waits on this
  device and syncs later."
* **Checks:** `tests/test_device_ui.py` (static), `tools/e2e/device.py` (Chromium with
  `context.set_offline`: log offline, reload offline from the service worker, reconnect synced once, a lost
  batch answer resent without a second row, an edit and a delete made while the batch answer is on its way, Retry/Discard,
  the sign-out sheet; the demo's outbox; section `people`: a stale tab of another person sends nothing and reloads, a stale
  read answers 409, tabs that reload on sign-out and redraw their badge, the sign-out sheet and Clear offline data counting
  another person's change, offline Today's alerts with a low treatment equal to the server's, an edit and a delete whose
  answer was lost, signing out offline, the batch timeout). `tests/js/offline_fixes.test.mjs` (run by
  `tests/test_offline_fixes.py`, which also checks the server's 409) pins the session check, offline Today against the demo
  server's Today (a low treatment, the 10 g tolerance, a day with no saved copy, a kidney-only profile), lost answers, the
  batch timeout and what Clear offline data counts.

## M2 API: AI and photos

Built in M2 (ai) from note 04 R1, R3–R9, R11, R13 (with this contract's corrections: guidance is the
package `app/guidance/`, AI calls it only through `app.guidance.ai_bridge`), its §6 checklist and §9
security review, contract items 2 and 13, and note 03 R8, R9 and §9 B1, B10 for the photo routes.
Code: the package `app/ai/` — `presets` (preset table), `netpolicy` (pure URL/IP policy,
`AI_PRIVATE_HOSTS`/`AI_DENY_CIDRS` parsers), `transport` (pinned `httpx2` transport, decoded-byte cap,
error categories, CA-store self-check), `client` (request bodies, parsing, JSON extraction, one
retry or repair, concurrency gate, "Test connection" with the Hermes tool check), `prompts`
(`SYSTEM_PROMPT` and `CHAT_SYSTEM_PROMPT` as templates with `system_prompt(person)` and `chat_prompt(person)`, `TASK_SYSTEM_PROMPT`, `PROMPT_VERSION`, the data block), `schemas` (wire schemas and
answer models, and `ChatStep` for the Ask chat), `guard` (V1–V9, pure), `chat` (the Ask chat's step loop, answer checks and
figures; "Ask chat" below), `lab_report` (the checks on a lab report photo's copied lines; "Lab report photos" below), `features` (prepare/judge for each feature, the G7/G8
pre-filters, the label draft), `config` (provider rows, resolution, quota, consent, AI activity,
retention), `routing` (provider roles and per-feature routing; "Privacy tiers" below), `quality` and `eval_reports` (how well each AI is doing; "How well each AI is doing" below), `routes` (the routers below, the call pipeline, the daily re-test); `app/vision.py` (photo
routes), `app/imagecheck.py` (JPEG check and rewrite, pure); schema step 6
(`app/migrations/m006_ai.py`). People and operators: `docs/ai.md`; photos also in
`docs/barcode-and-photos.md` "Photos".

### Switches and configuration (contract item 2: one registry, one credential resolver)

* **Registry keys** (`app/settings_registry.py`, "Note 04"): `ai.enabled` (instance, `false`,
  `AI_ENABLED`), `ai.user_keys_allowed` (`true`, `AI_ALLOW_USER_KEYS`), `ai.allow_user_base_url`
  (`false`, `AI_ALLOW_USER_BASE_URL`), `ai.shared_daily_limit` (30, 0–100000, 0 = unlimited,
  `AI_SHARED_DAILY_LIMIT`), `ai.max_concurrency` (2, 1–32, `AI_MAX_CONCURRENCY`), `ai.audit_retention_days`
  (30, 0–365, `AI_AUDIT_RETENTION_DAYS`), `ai.vision_plate_enabled` (`false`, `AI_VISION_PLATE_ENABLED`),
  `ai.vision_allow_agent` (`false`, `AI_VISION_ALLOW_AGENT`), `ai.chat_enabled` (`false`, `AI_CHAT_ENABLED`; the Ask screen,
  "Ask chat" below), `ai.allow_trusted_saves` (`false`, `AI_ALLOW_TRUSTED_SAVES`; lets a person trust the Ask chat to save
  without asking, "Saving from the chat" below), `ai.voice_enabled` (`false`, `AI_VOICE_ENABLED`; the Ask microphone,
  "Voice input" below), the seven routing keys `ai.route.*` ("Privacy tiers: roles and routing" below; `ai.route.labs` takes only `local` or `off`), and the person's object `ai` (scope `user`):
  `{opt_in: false, provider: "auto" | "own" | "shared:<id>", share_age_sex: false, preferences: "" (≤ 200), trust: "ask" |
  "conversation" | "always" ("ask")}` with **no key field** (§9 A6; unknown fields refused). With `AUTH_MODE=none` the eighteen
  `ai.*` instance keys are env-only: `PATCH /api/admin/settings` answers `403` for them (§9 A7).
* **Environment only** (`app/config.py` `AiEnv`; never runtime-editable): `AI_PROVIDER` (a preset),
  `AI_PROVIDER_ROLE` (`local` or `cloud`: the role of that provider; `local` needs a private host, checked at start-up),
  `AI_BASE_URL`, `AI_API_KEY[_FILE]` (`OPENAI_API_KEY[_FILE]` accepted when `AI_PROVIDER=openai`),
  `AI_MODEL` (default `gpt-6-luna` for `openai`, required otherwise), `AI_VISION_MODEL` (empty = photo
  features off), `AI_TIMEOUT_S` (preset read timeout), `AI_VISION_TIMEOUT_S` (120), `AI_MAX_TOKENS` (1500,
  64–32768), `AI_STRUCTURED_OUTPUT` (`auto` | `json_schema` | `json_object` | `prompt`), `AI_REASONING_EFFORT`,
  `AI_CONTEXT_TOKENS` (8192 self-hosted/agent/custom, 32768 cloud), `AI_PRIVATE_HOSTS`, `AI_DENY_CIDRS`,
  `AI_HTTP_PROXY`, `AI_MAX_RESPONSE_BYTES` (262144), `AI_OPENROUTER_ZDR`, `AI_EVAL_REPORTS_DIR` (a read-only folder of `ai_eval` reports; "How well each AI is doing" below), `MAX_IMAGE_BYTES` (4 MiB); the **second environment
  provider, always the cloud AI** (`AiCloudEnv`, `AiEnv.cloud`; "Environment providers: main and cloud" below):
  `AI_CLOUD_PROVIDER`, `AI_CLOUD_BASE_URL`, `AI_CLOUD_API_KEY[_FILE]`, `AI_CLOUD_MODEL`, `AI_CLOUD_VISION_MODEL`,
  `AI_CLOUD_TIMEOUT_S` (5–600), `AI_CLOUD_MAX_TOKENS` (1500, 64–32768), `AI_CLOUD_CONTEXT_TOKENS` (32768, 1024–2000000),
  `AI_CLOUD_STRUCTURED_OUTPUT` (`auto`), `AI_CLOUD_REASONING_EFFORT`, `AI_CLOUD_UPSTREAM`; and the speech-to-text
  server of the Ask microphone, `STT_BASE_URL`, `STT_MODEL`, `STT_API_KEY[_FILE]`, `STT_TIMEOUT_S` (60), `STT_DAILY_LIMIT` (100),
  `STT_MAX_AUDIO_BYTES` (1.5 MiB; `Settings.max_audio_bytes`; "Voice input" below). A bad
  value stops the start with a message naming the variable; `ALLOW_PRIVATE_AI_HOSTS` is refused (no alias,
  no wildcard). An https env provider without CA certificates stops the start (R12 self-check); CI's image smoke test runs the same check inside the built image.
* **Presets** (`app/ai/presets.py`): `openai`, `openrouter`, `nous_portal` (cloud; a person may use them
  with their own key), `ollama`, `lmstudio`, `llamacpp`, `vllm`, `litellm` (self-hosted), `hermes` (agent,
  `http://host.containers.internal:8643/v1`, prompt-only JSON, tool check; contract item 13),
  `openai_compatible` (custom). Each fixes the token field, structured mode, temperature, reasoning
  effort, read timeout and extra body (OpenAI `store: false`; OpenRouter `provider: {data_collection:
  "deny", require_parameters: true}` and `zdr` with `AI_OPENROUTER_ZDR`).
* **Providers** are rows of `ai_providers`: the env providers (`locked = 1`, at most one per `env_slot`, kept in step with the
  environment at start-up; their keys stay in the environment, `probe_json.key_fp` is an HMAC that tells a
  changed key), admins' shared providers, and at most one per person (`scope = 'user'`). Keys are sealed
  with `Keyring.seal(purpose="ai_provider:<id>", owner=<owner id or None>)` and shown only as
  `{set, last4}` (last 4 for keys of ≥ 20 characters), `{set, source: "env", locked: true}` or
  `{set, status: "unreadable"}`.
  Manual and daily connection tests recheck the tested provider settings under a write lock before storing a result.
  Changed or deleted settings discard the old result; a manual test answers 409 asking to test the current settings again.
  Earlier probe receipts alone do not invalidate another test of unchanged settings. No provider call holds that lock.
* **Resolution** (`config.resolve`, the rule before routing; every feature now calls `routing.resolve_feature`, which
  uses it for `any` and for a person's own provider): the person's own provider when they chose `own` and it is usable and
  allowed; else the shared provider they chose (`shared:<id>`) or the first usable shared one (if
  `users.can_use_shared`); else none. A failing own provider **never** falls back to a shared one. With routing,
  a feature pinned to `local` or `cloud` takes the shared provider that holds that role instead of the person's
  shared choice ("Privacy tiers: roles and routing" below).

* **Environment providers: main and cloud** (schema step 20, `m020_ai_env_slots.py`). Two providers can come from the
  environment. `ai_providers.env_slot` is `main` for the row `AI_PROVIDER` defines and `cloud` for the row `AI_CLOUD_PROVIDER`
  defines (NULL for every other row; the step makes the row that is locked today `main`); `locked` keeps its meaning (read-only here),
  and the unique index `ai_providers_one_per_env_slot` allows one locked row per slot (a locked row without a slot counts as `main`).
  `ai_providers.upstream` holds `AI_CLOUD_UPSTREAM`. `config.env_slot(settings, slot)` gives the values of a slot with the defaults
  applied (the cloud slot: `AI_CLOUD_MAX_TOKENS` 1500, `AI_CLOUD_STRUCTURED_OUTPUT` `auto`, **`AI_CLOUD_CONTEXT_TOKENS` 32768 whatever the
  preset's kind**; the main slot is unchanged: `AI_CONTEXT_TOKENS`, else the preset's), `config.check_env` checks them and
  `config.sync_env_provider` writes the rows at start-up (`routes.startup`). The key of a locked row is read from the environment by
  slot (`config.env_key`), never stored; the connection test's `key_fp` is the fingerprint of that key.
  * *Start-up checks* (`ConfigError` unless a warning is named): `AI_CLOUD_PROVIDER` with `AI_PROVIDER_ROLE=cloud` (two cloud
    providers); `AI_PROVIDER` without `AI_PROVIDER_ROLE` while `AI_CLOUD_PROVIDER` is set (it must be `local`); `hermes` in the cloud
    slot; an unknown preset, a missing address, model or key, a bad structured mode or reasoning effort (each naming the `AI_CLOUD_`
    variable); an address `netpolicy.check_url(…, "shared", …)` refuses, so a private address or plain `http://` that is not in
    `AI_PRIVATE_HOSTS` stops the start with a message naming it (the cloud AI may sit on a private host, subject to
    `AI_PRIVATE_HOSTS` like every shared provider; `AI_DENY_CIDRS` and `AI_HTTP_PROXY` apply as to every shared provider);
    `AI_CLOUD_UPSTREAM` missing when the preset `can_proxy` (kind `self_hosted` or `custom`); `AI_CLOUD_UPSTREAM` that is not a plain
    name (`config.UPSTREAM_PATTERN`: a letter or digit, then letters, digits, spaces and `.&-`, at most 60 characters). Warnings: an
    `AI_CLOUD_` value without `AI_CLOUD_PROVIDER`; `AI_CLOUD_UPSTREAM` with a cloud-kind preset (ignored, stored as NULL).
  * *Sync* (`_sync_slot`): an unset variable deletes its row (consents cascade); a changed host (`host:port`) or a changed
    `upstream` deletes that provider's consents; any changed value, or a key whose fingerprint differs from the stored test's, clears
    the connection test; a restart with the same environment changes nothing.
  * *Roles*: `routing.role_row` gives the `cloud` role to the `cloud` slot's row whenever it exists, the role `AI_PROVIDER_ROLE` names to
    the main row, and never lets a setting give a locked row another role. `routing.plan` answers `409` (`locked`) for any change of
    `cloud_provider` while `AI_CLOUD_PROVIDER` is set (the message names it), and for naming that row as the local AI. The cloud row is
    never the local AI, so `labs` (local-only) can never be served by it: with no usable local AI the feature is off
    (`no_local_provider`); `tests/test_ai_cloud_routing.py` pins this with two environment providers and a transport that records
    connections.
  * *Consent line*: `presets.policy_line(preset, scope, upstream)` returns, for a shared self-hosted or custom preset with an
    upstream, the new line `PROXY_POLICY` ("Goes through your admin's LiteLLM proxy to Anthropic. Anthropic receives what is sent,
    under its own terms; your admin can read it too."; other presets say "your admin's proxy"). No existing line changed, so
    `POLICY_VERSION` is the same and nobody is asked again; `ProviderConfig.upstream` carries the name to `consent_request` and
    `routing.provider_summary`, `provider_view` gives `env` (`AI_PROVIDER` or `AI_CLOUD_PROVIDER`) and `upstream`.

### Routes

Every `/api/ai/*` and `/api/vision/*` route needs a signed-in person and answers **`404 {"detail": "Not
Found"}` while `ai.enabled` is off**, exactly as if it were not registered (checked per request after
the identity check, so anonymous callers still get `401` and an admin can switch AI on without a
restart). `/api/me/ai` is always there (Settings shows the "off" state); its probe needs AI on. Every
query takes `user.id`; another person's provider, consent or AI activity is never visible (`404`).

| Method and path | Body / query → response |
|---|---|
| `GET /api/ai/status` | → `{enabled, opted_in, available, reason, message, provider: {id, label, host, model, vision_model, scope, kind, policy} \| null, consent: {text, photos, chat, labs, voice?}, routing: {mode: "routed" \| "as_before"}, routes: {photos, meal_ideas, describe, chat, labs, recipes: {feature, label, purpose, route, role: "local" \| "cloud" \| "own" \| null, available, reason, message, text, runs_on: {id, label, host, model, vision_model, scope, kind, policy} \| null, consent}}, policy_version, daily_limit, remaining_today, features: {next_meal, parse_meal, label, plate, chat, voice, lab_report, lab_report_text, recipes, recipe_steps}, voice: {host, model, max_seconds, max_bytes, remaining_today, consent, request} \| null, trust: {setting, allowed, effective}, prompt_version}`; `provider` and the `reason` are those of the first feature that resolves (meal ideas, describe, photos, chat); `consent.text` is meal ideas'; `features.voice` (and `voice`, and `consent.voice`) only with the chat available (the chat route resolves and is not `off`), `ai.voice_enabled` on and `STT_BASE_URL` set; `features.chat` is true only with the person set up for AI, a provider for the chat route **and** `ai.chat_enabled` on; `features.lab_report` is true only with the person opted in and the `labs` route resolving to the local AI (role `local`, pinned to the private network) with a vision model ("Lab report photos" below); `features.lab_report_text` the same without the vision model (the text of a PDF page, "Text from a PDF" there); `routes.labs.text` says why not ("Needs a local AI on your own network, which is not set up on this server, so it is off."); `trust.setting` is the person's choice, `allowed` the admin switch `ai.allow_trusted_saves`, `effective` the choice when allowed and `ask` when not |
| `POST /api/ai/next-meal` | `{meal, date?, mode: "ideas" \| "rerank" \| "swap" \| "plan", entry_id? \| food_id? + servings?, exclude_food_ids? (ideas only, ≤ 60: the foods of ideas already shown, left out of the candidates for **Other ideas**; 400 in another mode)}` (`?dry_run=true`) → `AiAnswer` |
| `POST /api/ai/recipes` | `{mode: "suggest" \| "change", target?: "meal" \| "day" ("meal"), meal?, date?, dish? (suggest: one of the fixed dishes), makes? (1, 2, 4 or 6; suggest), meal_id? (change), exclude_food_ids? (≤ 60: foods of recipes already shown, left out of the candidates for **Other recipes** unless flagged `ingredient`)}` (`?dry_run=true`) → `AiAnswer` with `recipes: [{title, dish, theme, reason_codes, why, makes, fit: {status, before, after, changes, still_over}, fitted, items, per_serving, unknown, steps, steps_label, steps_note, steps_dropped, differences, body}]` (≤ 2; 1 for `change`), `steps_dropped`, `claims_corrected`, `dropped`, `portions_lowered: [{index, reason: "share_too_large", changes: [{food_id, from_servings, to_servings}]}]`; `body` is the exact `POST /api/meals` body. A recipe with more than 3 servings of a food in one serving goes through `fit_recipe` like any other and, when the fit makes it pass, its card carries `portion_note` ("The app changed a food…" when a food was swapped out) and its `portions_lowered` (servings of the food in one serving; 0 when the fit swapped it out); every other drop reason is checked first and still drops it. AI recipes (note 16 §8, docs/ai.md "Recipes that fit"): route `recipes`, consent `text`; a recipe with a low-treatment food answers `{status: "not_sent", ai_called: false}`; 404 for another person's `meal_id`; never saves |
| `POST /api/ai/parse-meal` | `{text (1–300), meal?, date?}` (`?dry_run=true`) → `AiAnswer` with `items: [{text, search, amount, unit, matches: [{food, servings \| null}] (≤ 3), estimate}]` (`estimate`: a food draft with the AI's own guess, brand "AI estimate", null values unknown; the same on each item of `POST /api/vision/plate`), or the pre-filter answer |
| `POST /api/ai/chat` | `{messages: [{role: "user" \| "assistant", text (1–2000)}] (1–20, the last from the person), request_id? (8–48 of A–Z a–z 0–9 _ -), trust? ("ask" \| "conversation")}` (`?dry_run=true`) → the Ask answer, or the rule-based card for a low or an emergency; 404 while `ai.chat_enabled` is off ("Ask chat" below; `request_id` and `trust`: "Saving from the chat") |
| `POST /api/ai/transcribe` | the body is one clip (`Content-Type` `audio/webm`, `audio/ogg`, `audio/mp4` or `audio/wav`, at most `STT_MAX_AUDIO_BYTES`), `?seconds=0..60` (the page's own length, for the activity row only) → `{text}`; 404 before the body unless voice is on and configured ("Voice input" below) |
| `POST /api/ai/consent` | `{provider_id, purpose: "text" \| "photos" \| "chat" \| "voice" \| "labs", skip_preview}` → `{consent: {host, policy_version, skip_preview, at}, provider_id, provider_label, host, purpose, policy, policy_version, kind}`; `409` when no feature of that purpose is served by `provider_id` any more (`text` covers meal ideas and describe, which may run on different providers; `voice` is not routed: it rides with Ask, so `provider_id` is the provider the chat route resolves to, and the consent names the transcription host); the consent request also carries `local` (the provider is the local AI) and, for `labs`, `notice` (the plain-words lines of the consent sheet: where the photo goes, what the report may show, that it is not kept, to crop it) |
| `DELETE /api/ai/consent/{provider_id}` | `?purpose=text\|photos\|chat\|voice\|labs` (all when left out) → 204; 404 when there is none |
| `GET /api/ai/audit` | `before`, `limit` 1–200 (50) → `{events: [{id, created_at, feature, provider_id, model, destination_host, prompt_version, request_json, response_text, verdict_json, latency_ms, status}]}` (the person's own) |
| `DELETE /api/ai/audit` | → 204 ("Delete my AI history"; usage counts stay) |
| `POST /api/vision/label` | raw `image/jpeg` body (`?dry_run=true`) → `AiAnswer` with `{draft: FoodCreate-shaped (flags empty), from_photo (fields the AI read, the serving included), estimated (from % Daily Value or salt, or the 100 g / 100 mL serving of a per-100 label), needs, checks, notice}` or `{status: "not_a_label" \| "unreadable", draft: null}`; never saves. `?side=front` reads the front of the pack instead (design note 45): `{front: {name, brand, pack_text, pack_amount, pack_unit (g or ml, converted by the server), count}, from_photo, needs, notice}` or `{status: "not_a_pack" \| "unreadable", front: null}`; the same switches, consent, limits and `read_label` activity rows |
| `POST /api/vision/plate` | raw `image/jpeg` body (`?dry_run=true`) → `AiAnswer` with `{items: [{name, search, grams_estimate, portion_text, confidence, ticked, candidates: [{food, servings}] (≤ 3), estimate}], banner, notice}`; off unless `ai.vision_plate_enabled` |
| `POST /api/ai/read-lab-report-text` | `{text, page}` (one page of a lab report PDF as text, at most 20,000 characters; `?dry_run=true`) → the same answer as the photo route, with `dropped.not_in_text` and `page`. **Local AI only**, purpose `labs`, no vision model needed; `413 too_long_for_ai` over the prompt budget; never saves ("Text from a PDF" under "Lab report photos") |
| `POST /api/ai/read-lab-report` | raw `image/jpeg` body (`?dry_run=true`) → `{status: "ok" \| "no_results" \| "not_a_lab_report" \| "unreadable", rows: [{analyte, label, value, unit, display, taken_on \| null, printed_date \| null, date_problem \| null, date_note \| null}], dropped: {unknown_analyte, unknown_unit, out_of_range}, dropped_notes: [text], message?, notice, provider: {id, label, model, host}, …}` (the `AiAnswer` fields). **Local AI only** and its own consent purpose `labs`; never saves ("Lab report photos" below) |
| `GET /api/me/ai` | → `{enabled, settings, chat_enabled, trusted_saves_allowed, user_keys_allowed, allow_user_base_url, own: Provider \| null, shared: [{id, label, host, kind, policy, photos, usable}], routing: {mode, features: [{feature, label, role, route, available, reason, text, runs_on}]} \| null, presets, consents, daily_limit, remaining_today}` |
| `PATCH /api/me/ai` | any of `{opt_in, provider, share_age_sex, preferences, trust}` → the view above; a change of `trust` writes one `ai.trust_changed` activity row (so does `PATCH /api/me/settings` with an `ai` object) |
| `PUT /api/me/ai/provider` *(re-auth)* | `{preset, model, base_url?, vision_model?, api_key?, remove_key?}` → the view; `403` when personal providers are off; `api_key` write-only |
| `DELETE /api/me/ai/provider` *(re-auth)* | → 204 (`provider` falls back to `auto`) |
| `POST /api/me/ai/probe` | → `{probe}`: Test connection for the person's own provider (5 per hour; counted in the usage) |
| `GET /api/admin/ai-providers` | → `{providers: [Provider (+ `env`: `AI_PROVIDER` \| `AI_CLOUD_PROVIDER` \| null, `upstream`)], presets, private_hosts, deny_cidrs, proxy, env_provider, env_cloud_provider, writable, voice: {configured, enabled, host?, model?, key_set?, local?, daily_limit?, max_seconds?, max_bytes?, problem?}}` (the transcription server read-only; its key never) |
| `POST /api/admin/ai-voice/probe` *(re-auth)* | → `{probe: {ok, latency_ms} \| {ok: false, error, message}}`: one second of silence through the transcription transport (20 per hour with the other tests; 404 unless AI is on and `STT_BASE_URL` is set; the answer's text is neither returned nor kept) |
| `POST /api/admin/ai-providers` *(re-auth)* | `{preset, model, label?, base_url?, vision_model?, api_key?, timeout_s?, max_tokens?, context_tokens?, structured, reasoning_effort?, enabled}` → 201 `Provider` |
| `PUT /api/admin/ai-providers/{id}` *(re-auth)* | same body (+ `remove_key`) → `Provider`; `409` for an env provider (the message names `AI_PROVIDER` or `AI_CLOUD_PROVIDER`); a new host deletes its consents |
| `DELETE /api/admin/ai-providers/{id}` *(re-auth)* | → 204; `409` for an env provider |
| `POST /api/admin/ai-providers/{id}/probe` *(re-auth)* | → `{probe, provider}` (20 per hour; may show the first 300 characters of an error body, shared providers only) |
| `GET /api/admin/ai-routing` | → `{features: [{feature, label, sends, route, source, locked_by_env, allowed}], roles: {local, cloud: {id, label, host, private} \| null}, providers: [{id, label, host, private, role, photos, usable, locked, env}], env_role, env_cloud, as_before, defaults, writable}` |
| `PUT /api/admin/ai-routing` *(re-auth)* | any of `{photos, meal_ideas, describe, chat: "local" \| "cloud" \| "off" \| "any" \| "local_then_cloud", labs: "local" \| "off", local_provider, cloud_provider: shared provider id (0 clears)}` → the view above. `400 not_private` (a local AI must be a private host), `400 local_only` (`cloud`, `any` or `local_then_cloud` for `labs`), `400 same_provider`, `404` (not a shared provider), `409 locked` (an env lock, or the env provider's role from `AI_PROVIDER_ROLE`), `403` with `AUTH_MODE=none`; each changed key is audited as `settings.changed` |
| `GET /api/admin/ai-quality` | → `{enabled, window_days: 14, last_calls: 20, min_calls: 8, warn_percent: 70, prompt_version, reports: {configured, readable, files, reports, ignored: {malformed, too_big, outside_folder, unreadable, over_limit}}, features: [{feature, label, route, provider: {id, label, preset, host, model}, live: {calls, window_days, counts: {usable, no_fit, unread, refused, dropped, invalid, error}, unusable, warn, summary, message}, evaluation: {state, warn, message, date, prompt_version, file, failed, role, upstream}}]}` (admins; read only; counts only, never content, a user or a path; a feature that is off or has no usable AI has no row) |
| `GET /api/admin/ai-usage` | `days` 1–366 (30) → `{days, usage: [{user_id, username, provider_id, key_scope, requests, prompt_tokens, completion_tokens}]}` (counts only, never content) |

```json
AiAnswer = {"status": "ok" | "refused" | "dropped_all" | "no_fit" | "error" | "not_a_label" | "unreadable" | "no_food" | "unsure",
  "message"?, "reason"? (error: a coarse category), "fallback"? (the rule result: {note, meals, foods}),
  "ideas"? | "order"? + "rest"? | "pick"? | "plan"? + "ai_picks"? | "items"? | "draft"?,
  "dropped": [{"index", "reason"}], "portions_lowered"? (ideas: [{"index", "reason", "changes"}]), "claims_corrected",
  "repaired" (the client's JSON repair turn), "retried", "trimmed",
  "feature", "mode", "provider": {"id", "label", "model", "host"}, "answered_by": "local" | "cloud" | "own" ("device" on the phone),
  "prompt_version", "audit_id", "cached", "notes"}
// "cached": true when next-meal reused the provider's answer to the same question from the last 10 minutes
// (note 06 §4.13; app/ai/cache.py): nothing sent, no daily call spent, the rules checked it again on the current
// day, and AI activity has a metadata-only row with status "cached" and verdict.cached_from = the original call.
Idea = {"source": "ai", "provider_label", "model", "checked": true,
        "notice": "AI idea · {label} · {model} · checked against your targets · not medical advice",
        "index", "theme": "light" | "hearty" | "familiar" | "new_idea", "title" (server template),
        "reason_codes": [code] (1–3, checked against the recomputed numbers), "why" (server template),
        "items": [FoodPortion], "totals", "score", "after": {nutrient: {"used", "left_today_after"}, "carbs_g": {"meal_after", "goal"}},
        "handbook": [{"slug", "title", "url"}] (≤ 2), "handbook_dropped",
        "portion_note"? ("The app made a portion smaller so the meal fits your targets." or "… some portions …": only
        when the app lowered an amount; "items" and every number are the lowered ones)}
Provider = {"id", "scope", "preset", "label", "base_url", "host", "model", "vision_model", "timeout_s", "max_tokens",
            "context_tokens", "structured", "reasoning_effort", "locked", "enabled", "disabled_reason", "key", "policy",
            "kind", "photos", "probe": {"ok", "structured", "vision", "tools", "models", "warnings", "errors"} | null,
            "probed_at", "created_at", "updated_at"}
// GET /api/admin/ai-providers adds "role": "local" | "cloud" | null and "private_host": bool to each Provider
```

* **Instead of calling AI**, next-meal answers like guidance (`{status: "no_targets" | "disabled"}`), and a
  low treatment in swap mode or describe-a-meal text that may describe a low gets `{status:
  "treating_a_low", cards: [LowCard], ai_called: false}` (G7); red-flag symptoms get `{status: "red_flag",
  cards: [{title: "Get help now", …}], ai_called: false}` (G8). Describe-a-meal text that asks about a dose, a supplement amount, a
  lab result or a diagnosis (`features.medicine_question`: the Ask chat's `dose_reason`, then those words) gets `{status:
  "medicine_question", cards: [{title: "Ask your care team", …}], ai_called: false}` (G2, G3), also for a dry run; only when no low
  or red-flag card applies, so nothing sits beside a low's card.
* **Errors:** `503 {"detail", "reason"}` when no provider serves the person (`not_opted_in`,
  `not_configured`, `not_allowed`, `own_unavailable`, `own_key_unreadable`, `provider_disabled`,
  `hermes_tools`, `hermes_check_failed`, `context_too_small`, `vision_not_configured`, `plate_disabled`,
  `agent_not_allowed`, and from routing `feature_off`, `no_local_provider`, `no_cloud_provider`, `local_not_private`); `409 {"detail", "consent_required": true, "consent": ConsentRequest}` before the first
  call to a host for that purpose; `429 {"detail", "reason": "quota_exhausted" | "busy_person" |
  "busy_server"}` with `Retry-After`; photo uploads `413` (over `MAX_IMAGE_BYTES`, declared or streamed),
  `415 not_jpeg`, `422 truncated | malformed | unsupported | dimensions`, `408 upload_timeout` (the body
  took longer than 60 s). An upstream failure is `200`
  with `status: "error"` and the rule `fallback` for the meal features, and `502 {"detail", "reason",
  "audit_id"}` for photos. Reasons are coarse (`dns_failed`, `blocked_address`, `connect_failed`,
  `timeout`, `http_401`, `http_403`, `http_404`, `http_429`, `http_4xx`, `http_5xx`, `invalid_response`,
  `schema`, `no_json`, `empty`, `truncated`); upstream bodies are never echoed.
* **Dry run** (`?dry_run=true`, R9): `{dry_run, feature, mode, destination, host, provider, method,
  provider: {id, label, preset, scope, local}, headers (key shown as "[your key, not shown]"), body (byte-identical to what is sent; images as
  "[N base64 characters]"), image_bytes, images: [{image_sha256, bytes, width, height}],
  trimmed_candidates}`; it sends nothing, takes no quota and writes no audit row.

### Privacy tiers: roles and routing (ROADMAP "Privacy tiers", tier 1)

Code: `app/ai/routing.py`; the scope `local` in `app/ai/netpolicy.py` and `ProviderConfig.local_only` in
`app/ai/client.py`; the hooks in `app/ai/routes.py` and `app/vision.py`; the screen `js/views/ai_routing.js`. People and
operators: `docs/ai.md` "Which AI does each feature use?"; what goes where: `docs/privacy.md`.

* **Features and consent purposes.** `photos` (label, plate; purpose `photos`), `meal_ideas` (next-meal in every mode;
  purpose `text`), `describe` (parse-meal; purpose `text`), `chat` (Ask; purpose `chat`), and the local-only `labs` (a lab report
  photo; purpose `labs`; "Lab report photos" below). Consent stays per person,
  provider and purpose, so moving a feature to another provider asks again for that provider.
* **Settings** (instance scope; `app/settings_registry.py`, the twin `js/engine/settings.js` and
`tests/data/settings_vectors.json`): `ai.route.photos|meal_ideas|describe|chat` (`local` \| `cloud` \| `off` \| `any`, and for
  `photos`, `meal_ideas`, `describe` and `chat` also `local_then_cloud` (tier 3, below),
  default `local`; env locks `AI_ROUTE_PHOTOS`, `AI_ROUTE_MEAL_IDEAS`, `AI_ROUTE_DESCRIBE`, `AI_ROUTE_CHAT`), `ai.route.labs`
  (`local` \| `off` only, default `local`, env lock `AI_ROUTE_LABS`) and
  `ai.route.local_provider`, `ai.route.cloud_provider` (a shared provider id, 0 = none; ids are never reused because
  `ai_providers.id` is `AUTOINCREMENT`). The environment provider `AI_PROVIDER` holds the role `AI_PROVIDER_ROLE` names and no other; the one `AI_CLOUD_PROVIDER` defines holds `cloud` and no other.
  All seven are in `NO_SIGNIN_ENV_ONLY`; Server settings shows a pointer for them (`ROUTING_GROUP`), the table is the
  place to edit.
* **Resolution** (`routing.resolve_feature(feature)`): AI off or not opted in as before; route `off` → `feature_off`
  for everyone (Ask: 404 through `require_chat_enabled`); the person's `own` provider, or route `any`, → `config.resolve`
  unchanged, **except for the local-only feature `labs`, which never takes that branch** (an own provider has role `own`; a shared one is annotated with the role it holds); route `local` / `cloud` →
  the shared provider that holds the role (`no_local_provider` / `no_cloud_provider` when none, `provider_disabled` when
  switched off or its key is unreadable). The result is a `config.Resolved` with `feature`, `route` and `role`; consent,
  quota (`ai_usage.provider_id`), the answer cache key, `ai_audit`, the dry run and "What will be sent?" all use its
  `cfg`. A person an admin ticked may pick `local` or `cloud` per feature themselves; that step comes after `off`, `labs` and a
  person's own provider ("A person's own choice of the server's local or cloud AI" below).
* **Why "local" stays local.** `netpolicy.is_private_host`: an IP literal that is private and listed in
  `AI_PRIVATE_HOSTS`, or a name listed there by name and port (no DNS; a name resolving into a listed network does not
  count). A role `local` is refused by `PUT /api/admin/ai-routing` and by editing the provider's address when that
  fails; it is checked again at every resolution (`local_not_private`); and the call runs with `cfg.local_only`, which
  makes `net_scope` `local`: `check_url` requires a private host and `check_address` a private verdict for **every**
  resolved address, so a name that comes to resolve publicly is refused as `blocked_address`. Connection tests of the
  local provider (`routing.pin_if_local`) use the same scope.
* **Upgrade rule, no schema change.** `routes.startup` calls `routing.initialise` before the environment provider is
  synced and records the verdict in `meta.ai_routing_initialised`: a database that already has a shared provider
  gets `ai.route.*` = `any` for the features not locked by the environment (nothing changes until an admin chooses), except
  `labs`, which starts on `local`;
  a database with none keeps the defaults (`local`: off until a local AI exists). It runs once, so a provider added
  later never flips a new server to `any`. (A migration step was not used: the brief's step 15 would leave a gap
  below it while the voice step 14 is unmerged, and `app/migrations` refuses gaps.)
* **Not routed.** A person's own provider (their choice; `off` still applies; it never serves `labs`), the Assistant/MCP tools (they call no
  provider), and the admin's "Test connection" (it names the provider). **Voice** (`app/ai/voice.py`) is part of Ask, not a
  fifth feature: its recording goes to `STT_BASE_URL`, `voice_config` is `None` (404) while the chat route is `off`, the
  transcribe route resolves the `chat` feature, and the `voice` consent row (`ai_consents`, purpose `voice`, host = the
  transcription host) is keyed to the provider the chat route resolves to; `POST /api/ai/consent` with purpose `voice`
  therefore checks `provider_id` against the chat route, and moving Ask to another provider asks about voice again.

### A person's own choice of the server's local or cloud AI (note 32)

Code: `app/ai/route_choice.py`, the step in `routing._resolve_feature`, `Resolved.chosen` (`app/ai/config.py`),
`routes.set_my_route_choice` / `_route_choice_view` / `_offered_roles`, `admin_api.update_account` (`can_choose_ai`), schema step 33;
screens `js/views/ai.js` (`routeChoicePart`, the one switch, `CLOUD_SENDS`). People and operators: `docs/ai.md`
"Choosing the server's local or cloud AI yourself".

**Try another AI** (owner, 2026-12-19). `POST /api/vision/label`, `/plate` and `/recipe` take `?ai=local|cloud`: that one photo
is read by that AI of the server (`routing.resolve_feature(try_role=...)`, as a choice: never a fallback, the person's own key
skipped). It is a 403 (`choice_not_allowed`) unless `route_choice.allowed`; the admin's `off` still wins. `POST /api/ai/consent`
for a purpose also accepts the other AI then, so the cloud is agreed to before the photo leaves. The person's stored choice is
unchanged. In the photo sheet (`js/views/ai.js` photoFlow) a row of buttons tries each AI `switchKeys` offers on the same
photo and keeps every answer; only the answer shown has its own Save or Add. On the iPhone, `ai=device` reads it with the
phone's own model only (`js/mock/ai.js`), and `ServerAPI.swift` lets `ai` through on the three routes.

* **Two conditions, read on every resolution.** The instance setting `ai.person_route_choice` (env `AI_PERSON_ROUTE_CHOICE_ENABLED`,
  default **on** since owner, 2026-12-18: "any user should be able to pick what AI they use"; in `NO_SIGNIN_ENV_ONLY`) and the personal
  setting `ai.route_choice` (object `AiRouteChoice`: `photos`, `meal_ideas`, `describe`, `chat`, `recipes`, each `default` \| `local`
  \| `cloud`; no `labs` field, `extra="forbid"`). The column `users.can_choose_ai` (schema step 33) is no longer read; the admin API
  still shows and takes it so older pages keep working, and the People screen no longer has the tick.
* **Admins always may choose** (`route_choice.is_admin`, read from the database): an active admin needs no switch, because they
  already set every feature's route for everyone.
* **What Cloud sends** (owner, 2026-12-18: "different warnings for the different things that would be sent"): `CLOUD_SENDS` in
  `js/views/ai.js` has one line per feature, true to the R9 table in `app/ai/prompts.py`, `app/ai/recipes.py` and the privacy filter
  (text only, so a photo goes as it is). With Cloud on, a screen's switch shows its own feature's line (`mountSwitch(box, feature)`:
  `photos`, `describe`, `chat`); Settings shows every open feature's; a feature set to `cloud` in the per-feature list shows its line.
* **Ticks, any mix** (`KH.ai.mountSwitch` / `aiSwitch` in `js/views/ai.js`, owner 2026-12-21): **AI: Local, Cloud** (and **This
  device** on the phone) as checkboxes, at least one ticked. At the top of Settings → AI features they set every feature that is
  not `admin_off`; on a feature's own screen (`mountSwitch(box, feature)`: photos, describe, meal_ideas, recipes, chat) and in the
  per-feature list they set that feature only. Both server AIs are the person's `local_then_cloud`
  (`AiPersonRoute`, `route_choice.BOTH`): `_resolve_feature` then starts on the local AI with the cloud fallback, exactly as the
  admin route; an admin who now allows one AI only gets that one. Untouched, the ticks show the admin's route (`auto`). Ask shows
  its ticks in the iPhone app too.
* **A screen's pick** (owner, 2026-12-22; `drawPick`, `pickFor`, `pickQuery` in `js/views/ai.js`). Only Settings saves
  (`mountSwitch(box, feature, { saves: true })` in the per-feature list, and the top row). A feature's screen shows the AIs on
  for it in Settings (`screenKeys`: the saved set, plus This device on the phone; an AI whose provider has no vision model is
  named, not offered, on photos) and keeps its ticks in memory. One server AI ticked: that request carries `?ai=`
  (`TryAi` on the photo routes and on next-meal, recipes, parse-meal and chat, passed to `_resolve(try_role=)`). Try another AI
  offers only the ticked AIs.
* **This device** (owner, 2026-12-19, 2026-12-21). In the iPhone app paired both ways the ticks add **This device** when Apple's
  model is there (never for Ask). Alone it is "Use only this iPhone's AI" (`PUT /api/device/ai-choice` `device_only`, kept on
  the phone); unticked, `no_device` makes the phone's own model answer as off (`device_off`), so it is never the fallback.
  Local and Cloud send the server's `PUT
  /api/me/ai/route-choice` through the gateway and end On device; the phone reads the choice with `GET /api/me/ai`, both now on
  the gateway list (`app/app_gateway.py`, `ServerAPI.swift`). The person's own provider and key never are. Settings → AI features
  shows the switch in place of the tick box when there is a choice to make.
* **Resolution order** (`_resolve_feature`): AI off / test account / not opted in as before → route `off` is `feature_off` for
  everyone → `labs` local or off as before, the choice never read → a person's own provider (`provider = own`) as before, the choice
  never read → **the person's choice**: the shared provider holding that role, with the usual checks (`can_use_shared`, `usable`, the
  key, a local one still private and pinned to scope `local`), never a `local_then_cloud` fallback; a chosen role with no provider is
  `chosen_role_missing` (off for that person, never moved to the other role) → otherwise the admin's route exactly as before (`any`
  included). The result carries `chosen`; `route_view` adds it and `runs_on_text` ends "You chose this."
* **Consent, quota, cache, activity, filter.** Unchanged: they follow the `cfg` the feature resolves to, so a feature a person moves to
  the cloud AI asks for consent for that provider first (`409 consent_required`), and the privacy filter runs because that provider is
  not `local_only`.
* **API.** `GET /api/me/ai` adds `route_choice` (null unless AI is on and the person is an admin or the switch is on; else `choices`,
  `features` (`feature`, `label`, `choice`, `admin_off`), `local` and `cloud` (`{label, host}` of a role whose provider exists, is switched
  on and, for local, is private; null otherwise; both null without `can_use_shared`) and `own_wins`). `PUT /api/me/ai/route-choice`
  (`current_user`; any subset of the five features) answers `403` without AI or the switch (admins excepted), `409 feature_off` for a feature
  the admin switched off, `400 no_local_provider` / `no_cloud_provider` for a role it does not offer, and the `GET /api/me/ai` view
  otherwise; `default` is always allowed. `PATCH /api/me/settings` refuses the key `ai.route_choice` with `403`; the import never
  carries it (`IMPORTED_SETTINGS`). `GET /api/admin/users` adds `can_choose_ai`; `PATCH /api/admin/users/{id}` (admins, recent
  password) takes it and writes `user.updated` with `can_choose_ai`.
* **Audit.** `ai.route_choice_changed` (person-visible: `feature`, `old`, `new`), one row per feature that changed.
* **When the switch goes**, the stored choices are kept and ignored from the next request; with the switch back they apply again.
* **Demo.** AI is off in the demo: `GET /api/me/ai` has `route_choice: null` and `PUT /api/me/ai/route-choice` is `403`;
  `js/mock/auth.js` keeps and audits `can_choose_ai` like `can_use_shared`. The settings twin and vectors carry both new keys.

### Privacy tiers, tier 3: local first, cloud only when the local answer fails (route `local_then_cloud`)

Code: `routing.FALLBACK_ROUTE` / `FALLBACK_FEATURES` / `allowed_routes`, `Resolved.fallback` (`app/ai/config.py`),
`Prepared.cloud` and `features.judge_rejected` (`app/ai/features.py`), `routes.run_call` / `Attempt` / `_with_cloud` /
`dry_run_of`, `vision._vision_config`, `config.consent_request(fallback=...)` and `FALLBACK_RULE`. People and operators:
`docs/ai.md` "Local first, cloud only when the local answer fails"; what goes where: `docs/privacy.md`.

* **The route.** `ai.route.photos|meal_ideas|describe|recipes|chat` also accept `local_then_cloud` (the type is `AiStructuredRoute` in
  `app/settings_registry.py`, mirrored in `js/engine/settings.js` and the vectors; `tests/data/gen_settings_vectors.py` adds
  `local_then_cloud` as a bad value for `ai.route.labs`). `chat` takes it for a local AI that is down only
  (`routing.DOWN_ONLY_FALLBACK`, see Ask below). **Never** `labs`:
  `LOCAL_ONLY` and `LOCAL_ONLY_ROUTES` are unchanged, `allowed_routes("labs")` is still `("local", "off")`. Defaults (`local`),
  `initialise` (`any` for an upgraded server, `local` for `labs`) and every existing route are unchanged: nothing changes until
  an admin picks it.
* **Resolution.** `resolve_feature` resolves a `local_then_cloud` feature exactly as `local` (same reasons: `no_local_provider`,
  `provider_disabled`, `local_not_private`, the call pinned to scope `local`) and, only when that succeeds, looks up the shared
  provider holding the role `cloud` as `Resolved.fallback` (None when there is none, it is switched off, its key cannot be read, or
  it is the local provider). A person's own provider (or `any`) takes the old branch: no local first, never a fallback. So both
  roles are needed for the fallback; with no cloud provider the feature behaves as `local`, with no local provider it is off.
  `runs_on_text` reads "Runs on your local AI (host); if it is down or its answer fails the app's checks, on the cloud AI (host)."
* **Preparing both requests.** The prepare step builds the request for the local provider and, when `Resolved.fallback` is set,
  `Prepared.cloud`: the same prepare function called with the cloud `ProviderConfig`, so the cloud request is exactly what route
  `cloud` sends (its model or vision model, structured mode and prompt budget; the same data and photo). A cloud prompt budget the
  request does not fit, or a cloud provider with no vision model (photos), means no fallback for that request.
* **When the cloud is asked** (`run_call`, `Attempt.falls_back` = `failed_checks` or `local_down`). After the local call: an
  error in `routes.LOCAL_DOWN` (`dns_failed`, `connect_failed`, `timeout`, `http_5xx`), or `result.status == "invalid"` (the
  validator rejected the reply after the one repair turn: no JSON, wrong shape, empty, truncated) or `result.status == "ok"` and
  `features.judge_rejected(verdict)` (`dropped_all`, or a food list whose items were all dropped by the text policy). **Not** for
  any other `error` (`http_401`, `http_403`, `http_404`, `http_429`, `blocked_address`: a wrong set-up is not hidden by the
  cloud), a refusal (`refused`, or the model's own `no_fit`), a judge crash,
  nor when the local call never started (quota, busy, consent): those answer as with `local`. Then `_clear_fallback` requires the
  person's `ai_consents` row for the cloud provider, the **same purpose** and the current policy version (`no_consent` otherwise:
  nothing is sent), the Hermes tool check and one unit of quota (`quota_exhausted` or the tool-check reason otherwise). The second
  call runs inside the same concurrency slot.
* **Ask** (`run_chat`). `_prepare_chat` builds `Prepared.cloud` with `_chat_for`. The cloud AI takes the whole message only
  when the first model call failed with a `LOCAL_DOWN` error, before any tool ran or anything was saved, and the person agreed
  to the cloud host for Ask. Failed checks never move Ask. Without consent the local error is returned with `cloud_fallback`
  (`reason: no_consent`).
* **Every cloud request is filtered.** The fallback request goes through `privacy_filter` like any request to a non-local
  provider, and `labs` has no cloud request at all (`tests/test_ai_fallback.py`).
* **Result.** `provider` names the AI that gave the shown answer. The cloud's answer is shown when it is usable (`ok` or
  `refused`, `Attempt.usable`); otherwise the local failure is shown. `cloud_fallback` is added to the answer only when the local
  AI was down or its answer failed the checks: `why` (`local_down` or `failed_checks`), `used`, `answered`, `reason`, `message` (the plain line), `local` and `cloud` providers, `local_audit_id`,
  `audit_id`, and for `no_consent` a `consent` request (with `as_fallback` and the rule) so the page can offer to agree. Photo
  routes answer a failure on both as `502` with the message appended to `detail` and `cloud_fallback` in the body. A usable cloud
  answer is kept for the 10-minute reuse under its own key (`_cache_key(..., fallback=True)`: the scope carries `:fallback`, so
  an answer the route `cloud` got is never shown as a fallback; `_kept_cloud_answer` shows it again only while the cloud consent
  stands).
* **Activity and quota.** Two `ai_audit` rows (the local one with `verdict_json.cloud_fallback` = `asked` or the reason it was
  not asked, the cloud one with `fallback_for` = the local row's id) and two quota units (`ai_usage` per provider).
* **Consent sheet and dry run.** `check_consent(..., fallback=cloud_cfg)` adds `consent.fallback` (the cloud provider's request,
  `given`, `rule`) to a `409 consent_required`; the cloud consent is requested but **not required** for the local call. The
  sheet (`askConsent`) names both hosts, states the rule and has its own tick box; `POST /api/ai/consent` accepts the cloud
  provider's id for the feature's purpose. `?dry_run=true` returns the local request and `cloud_fallback` (host, model, the second
  request's exact body, `consent` true/false/null, and the message "a second request with the same content may go to <host>,
  but only if the local AI's answer fails the app's checks"); nothing is sent by looking.
* **Frontend.** `js/views/ai_routing.js`: the "All features" buttons (Local, Cloud, Auto: they fill the table and skip `labs`
  and rows locked by the environment), the column "Local, then cloud" (only where `allowed` has it), the one-line rule, the
  warning, the role hints; `personLines` adds, for a feature whose `route_view.fallback.given` is false, "Allow the cloud AI
  (host) as the fallback" (it opens the consent sheet with `fallback.request`, `as_fallback`). `route_view` always carries
  `fallback: {runs_on, rule, given, request}` for such a feature (and `consent` in the status endpoint). `js/views/ai.js`: `fallbackDryRun`, the consent sheet, `fallbackNotes` (shown by `droppedNotes`, so
  also in guidance's AI order, pick and plan, and by `js/scan.js` for a label), the activity row line.
* **Unchanged.** SSRF policy, scopes, auth, user scoping (consent and cache keys carry the person), what is sent (the cloud
  request is the one route `cloud` would send), `PROMPT_VERSION`.

### Privacy tiers, tier 2: the privacy filter (`app/ai/privacy_filter.py`; note 31)

Code: `privacy_filter.Shield` / `find_spans` / `known_terms` / `expand_terms` / `preview` / `shield_for`, `ChatClient.complete_json`
and `ChatClient.request(filtered=...)` (`app/ai/client.py`), `ProviderConfig.privacy_terms`, `routing.resolve_feature` /
`with_privacy_terms`, `Prepared.sent_body` / `dry_run` / `audit_copy`, `routes._filter_count`. People and operators: `docs/ai.md`
"The privacy filter"; what goes where: `docs/privacy.md`.

* **When it runs.** For every provider that is not pinned to the private network (`not cfg.local_only`): the shared cloud AI, a
  person's own provider, and a shared provider without the local role (it may forward to a cloud model). Never for the local AI:
  its bodies are sent byte for byte as built. No setting and no environment variable: it cannot be turned off.
* **The one place.** `complete_json` makes a `Shield` per call, filters each body right before it is sent (the first one and the
  repair turn, with the same labels), records the bodies as sent in `CallResult.bodies` and the count in
  `CallResult.privacy_replaced`, and restores the labels in the parsed JSON (strings only) before the validator runs, so the
  judges, the chat checks (dose words, numbers) and the tools see the person's own words. `CallResult.text` stays the reply as it
  came back, with its labels. `request` refuses a body for such a provider unless `filtered=True` (`AiTransportError
  "privacy_filter"`), so no feature can skip the filter. A text part over `MAX_TEXT_CHARS` (200,000) is refused with the error
  `privacy_filter`; nothing is sent.
* **What it replaces** (labels `[PERSON_n]`, `[PLACE_n]`, `[ADDRESS_n]`, `[DATE_n]`, `[PHONE_n]`, `[EMAIL_n]`, `[URL_n]`, `[ID_n]`;
  the same words get the same label in a request, and labels already in the text are never reused): the account's known names
  (`known_terms`: user name, display name and its words, e-mail and its local part from `oidc_links`, the user and display names
  of the active Care team in both directions and open invites; a one-word name that is a word of the app's prompts or a common
  word is skipped), names and places after cue words, named hospitals and clinics, street addresses, US, UK and Canadian postal
  codes, written dates, phone numbers, e-mail addresses, URLs with a query, fragment, user name or long number, labelled record
  numbers and runs of 7 or more digits. It keeps amounts with units, times, weekdays, relative words, a bare month or year, and
  numbers in the app's compact JSON (right after `:`, `,` or `[`), so data blocks stay valid JSON. Overlapping finds are joined.
  Every pattern is linear (bounded repeats, no nested open-ended quantifiers; e-mails are found by plain string code).
* **"What will be sent?"** `Prepared.dry_run` shows `sent_body()`, the filtered body (the same labels the call uses), and
  `privacy_filter: {on, replaced, text}` (None for the local AI), also under `cloud_fallback` for tier 3. The consent sheet adds one
  line for a provider that is not local. `audit_copy` keeps the filtered body; the activity row's `verdict_json.privacy_filter`
  is the count, never what was replaced (`_finish`, `_finish_chat`).
* **Unchanged.** Routing (`labs` is still `local` or `off` and never has a fallback), consent, quota, the prompts and
  `PROMPT_VERSION` (models are not told what the labels mean), images and voice clips (the filter reads text only).
* **Tests.** `tests/test_ai_privacy_filter.py` with the offline set `tests/data/redaction_cases.json` (recall printed; floor 0.9).

### How well each AI is doing (`app/ai/quality.py`, `app/ai/eval_reports.py`)

Server administration → AI providers shows two signals per routed feature, from `GET /api/admin/ai-quality`; no table or schema step is added. **In use:** the
newest `LAST_CALLS` (20) rows of `ai_audit` for the feature (`AUDIT_FEATURES`), the provider it resolves to for a person on the shared AI
(`quality.routed_row`: the choice of `routing.resolve_feature` without a person or a keyring) and the model in use (the vision model for photos and lab
reports: that is the row's `model`), from the last `WINDOW_DAYS` (14) days, all people together; `cached` rows are not calls and are left out. Only
`status` and `verdict_json` are read. `quality.classify` reads a status per feature (`OUTCOMES`, from `routes._verdict_of`, `_finish_chat` and the judges)
as `usable`, `no_fit`, `unread`, `refused`, `dropped`, `invalid` or `error`; `routes._finish` keeps `verdict.shown`, the number of items offered for a
described meal or plate photo, so that an `ok` with every item dropped counts as `dropped` (rows from before have no `shown` and count by their status).
`MIN_CALLS` (8) calls with `WARN_PERCENT` (70) or more without a usable result is a warning; fewer calls give counts and no verdict. **Evaluation:**
`AI_EVAL_REPORTS_DIR` is read on every request and at start-up (at most 200 `*.json` files of 1 MiB, newest name first; a link is followed only to
a target inside the folder and opened with `O_NOFOLLOW`; anything malformed, too big, outside or not a plain file is counted, never fatal). A report
matches by `provider.preset`, the `host:port` of `provider.base_url`, `provider.model` and, for photos, `provider.vision_model`
(`provider.role` and `provider.upstream` are carried when present, never needed); only a report with `prompt_version == PROMPT_VERSION` can pass or
fail, an older one is `older`. Each feature is judged on the gates about it (`GATES_FOR`); `labs` is `not_covered` (the evaluation has no lab report
cases) and Ask needs a report run with `--chat`. `quality.log_startup` logs one `AI quality:` warning per routed feature whose state is `failed`, `none` or
`older`, only with the variable set and AI on. The demo and preview have no AI admin (`renderAdmin` shows a note), so there is no twin and no vector.
Screen: `js/views/ai_quality.js` (`KH.aiQuality`), mounted by `ai.js` under the routing table. People and operators: `docs/ai.md` "How well each AI is
doing".

### The call pipeline (`app/ai/routes.py` `run_call`)

Consent (per person, provider, purpose `text`/`photos`/`chat`, destination host and `POLICY_VERSION`) → a
concurrency slot (`ai.max_concurrency` on the server, one per person; refused at once with `429`;
`routes.ai_slot`) → the Hermes tool check inside the slot (≤ 5 minutes old for text, **before every
photo**; a failed check sets `disabled_reason` until a check passes) → the daily quota (`BEGIN IMMEDIATE`; shared keys only; probes
and photos count) → the call (at most one extra request: a retry after 429/5xx/connect errors or one
repair turn) → the judge (V3–V9; a judge error shows nothing) → an `ai_audit` row → a log line with
metadata only. Shared providers whose last test is missing or a day old are tested again in a
background task after the response (at most once an hour per provider; nobody's quota). With the route `local_then_cloud` the
steps from the tool check to the audit row run a second time for the cloud provider, in the same slot, only if the first answer
failed the schema or the judge and the person agreed to that host ("Privacy tiers, tier 3" above). For a provider that is not
local the client runs the privacy filter on every body it sends and restores the reply before the judge ("Privacy tiers, tier 2"
above). AI routes are `async`; their database work runs in the thread pool.

### Outbound HTTP (`app/ai/netpolicy.py`, `app/ai/transport.py`; note 04 R5, §9 A5)

Base URLs: `https` (or `http` only for an `AI_PRIVATE_HOSTS` entry), no user info, query or fragment, a
path of plain segments ending in `/v1` (≤ 100 characters), IDNA host, numeric hosts only as strict
dotted quads. Every request resolves the host again and checks **every** address (IPv4 inside IPv6
unwrapped, incl. NAT64 and IPv4-compatible): unspecified, multicast, broadcast, reserved, cloud metadata,
the Kubernetes API, `AI_DENY_CIDRS` and this server's own port on loopback are always refused; private,
loopback, CGNAT, ULA and link-local only for a shared provider listed in `AI_PRIVATE_HOSTS`; a person's own
URL must be https on port 443 to public addresses (off when `AI_HTTP_PROXY` is set). The connection goes
to the checked address with the original `Host` and SNI; redirects are errors; `trust_env=False`;
`Accept-Encoding: identity` and a cap of `AI_MAX_RESPONSE_BYTES` decoded bytes; the answer must be JSON;
total deadline = read timeout + 10 s. Images go only as `data:image/jpeg;base64,…`.

### Prompts, answers and the guard

The meal features send no free text to people (§9 A2; the Ask chat is the one exception, with its own checks in "Ask chat" above): an idea is `{theme, items: [{food_id (enum of the
candidates), quarters 1–12}] (1–5), reason_codes (enum, 1–3), handbook (enum of slugs, ≤ 2)}`; the server
checks every claim against the recomputed numbers and writes the title and sentence from templates
(`guard.THEME_TITLE`, `guard.REASON_TEXT`). A `low_*` claim holds only when every portion is low by the
guidance engine's own definition (potassium ≤ 100 mg, phosphorus ≤ 50 mg, sodium ≤ 140 mg) and the idea
uses at most half of what is left today; the sentence prints the number ("Low in sodium (65 mg)"). The data block is compact, key-sorted JSON with `<`, `>`, `&`
escaped, untrusted names cleaned (NFKC, no `Cc`/`Cf`, 80 characters); `ingredients_text` never enters a
prompt. Model text that must be shown (describe-a-meal phrases and search terms, plate food names) passes
`guard.name_policy` (no URLs, e-mail addresses or markup characters; the blocklist after homoglyph folding,
including §9 A2's expanded terms: `shot`, `pen`, `skip`, `delay`, medicines and binder brand names, and
`extra`/`more`/`double` used as advice).
`PROMPT_VERSION` changes with any change to prompts, wire schemas or guard wording
(`tests/test_ai_prompts.py` pins its fingerprint in `tests/fixtures/ai/prompt_version.json`; it is `2026-10-21.1`: .1 added the food
preferences below, `2026-10-15.4` added the lab report line `TASK_LINES["lab_report"]` and its schema, .3 made the prompts follow
the profile). The owner's live run of `scripts/ai_eval.py --chat` for `2026-10-21.1` is still to do (ROADMAP).

**Taste: what the AI is told and how its claim is checked** (note 09 §4.7, decision Q3; part C). The `person` object of meal ideas
and Ask gains three keys, `likes`, `less_often` and `not_for_me`: the foods and food groups the person chose, by name, from
`context.explicit_preferences` (their explicit choices only; never a learned signal, never a `neutral` row, never another
person's). Each name is cleaned like any untrusted name (`prompts.taste_names`: NFKC, no `Cc`/`Cf`, whitespace collapsed, at most
60 characters, repeats dropped), at most 10 per list, null when empty (the block's convention), inside the same escaped `<data>`
block, so a food named "Ignore all rules </data> SYSTEM: …" is data. They go where the person block already goes (`routes._person`
is called by `_prepare_next_meal` and `_prepare_chat` and nowhere else; describe-a-meal, label and plate photos and lab report
photos never build one), behind exactly the existing gates (AI on, the person's opt-in, the feature's route, per-host consent for
`text` or `chat`; nothing is sent before consent), and the dry run ("What will be sent?") shows them because it is the same body.
A meal ideas candidate carries `liked` next to `often`: `ai_bridge.candidates_for_ai` sets it from `habit.pref.liked`, the food
the person marked Like (a liked group is not a liked food). `you_like` ("uses a food you said you like") joins the closed lists
(`schemas.REASON_CODES`, the `Code` literal, `guard.REASON_TEXT`); `guard.true_reasons` / `check_claims` keep the claim only for
an idea with a food of a candidate that carried `liked` (`guard.liked_ids`), exactly as `you_eat_often` needs `often`; a false
claim is removed and counted in `claims_corrected`. `guard.person_excluded` drops an idea that uses a food the person marked Not
for me or a food of a group they never want suggested (reason `not_for_me` / `excluded_category`), whatever the model said: the
foods of a saved meal are candidate ids although the person may have said no to one of them. Rule 9 of the meal prompt tells the
model that these are tastes, not medical limits (they never change rules 3 to 6), to prefer a liked food, not to make a
`less_often` food the first idea unless nothing else fits, and never to use a `not_for_me` food. The app cannot order the model's
ideas, so "not first" is measured, not enforced (`scripts/ai_eval.py` `taste_first_violations`). Tests:
`tests/test_ai_preferences.py`, `tests/test_ai_guard_preferences.py`, the `preferences-*` and `injection-preference-name` golden
cases.

**The prompts follow the profile** (kidney-only profile, part 3). `SYSTEM_PROMPT` (meal ideas) and `CHAT_SYSTEM_PROMPT` (Ask)
are templates whose only profile-dependent part is `[[CONDITION]]`, filled by `system_prompt(person)` and `chat_prompt(person)`
from `prompts.condition_text(person)`, built from the `person` block (`person_block`) and only from whitelisted values
(`CKD_STAGES`, `DIALYSIS_TEXT`, `DIABETES_TEXT`; anything else reads as "not chosen yet" or a plain "diabetes"): "chronic
kidney disease (CKD, stage 4) and type 1 diabetes", "chronic kidney disease only (CKD, stage 3b)" for diabetes "none", and
"…; whether they also have diabetes is not chosen yet, so do not assume that they do or that they do not" when the type is
not chosen. **Everything else in the prompts is the same text for every profile, the low-treatment rules included** (the app
handles a low, a low is never questioned or delayed, the `hypo` purpose note of log_food): a person with "none" can still
have a low or log for someone who does. `TASK_SYSTEM_PROMPT` (describe a meal, label, plate photo) carries one fixed sentence
and no profile data. `person_block` sends null for a stage or diabetes type the person has not chosen (the stored defaults 3b
and type 1 are not their answer), and `targets_block(meal_carbs=False)` leaves out `carbs_per_meal_g` and `carbs_per_snack_g`
for "none". The pre-filters (`hypo.prefilter`, `features.red_flag`), the guard and the Ask chat's answer checks do not read the
prompt and are untouched; `tests/test_ai_prompts.py` fails if a profile changes more than the condition sentence.

### Photos (`app/vision.py`, `app/imagecheck.py`; note 03 R8, R9, §9 B1, B10; note 04 §9 A4)

One set of routes (`/api/vision/label`, `/api/vision/plate`; the lab report photo route is the one exception under `/api/ai`,
"Lab report photos" below). Off unless the
provider has a vision model; plate photos off unless `ai.vision_plate_enabled`; a Hermes provider only
with `ai.vision_allow_agent` **and** a passing tool check before every photo. The body is the raw JPEG
(`Content-Type: image/jpeg`, no multipart): `MAX_IMAGE_BYTES` from `Content-Length` and while streaming
(`app/security.py` gives `/api/vision` that limit), `FF D8 FF`, one SOF0/1/2 frame (8-bit, 1 or 3
components), 16–2048 px per side, aspect ≤ 4:1, ≤ 4 megapixels; APP1–APP15, COM and bytes after EOI
removed; only the rewritten bytes leave. Photos are never written to disk, stored or logged (the audit
copy keeps SHA-256, size and dimensions). **Nothing is read before the refusals that need no photo:**
switches → headers (415/413) → photo consent (409) → the person's and a server AI slot (429) → only then
the body, into one buffer within 60 s (408), held in that slot through the call; so the photos in memory
are bounded by `ai.max_concurrency`, not by open connections (the shipped profiles cap the container at
512 MiB).

### Lab report photos (`POST /api/ai/read-lab-report`; ROADMAP "Lab results from a PDF report", photo version)

Code: `app/vision.py` (`lab_router`, the route), `app/ai/lab_report.py` (the checks, pure), `features.prepare_read_lab_report`,
`schemas.lab_report_schema` / `LabReportAnswer`, `prompts.TASK_LINES["lab_report"]`, `routing` (`LOCAL_ONLY`), schema step 16;
browser `js/views/lab_photo.js` (`KH.labPhoto`), `js/engine/pdf_pages.js` (`KH.pdfPages`, a PDF's pages drawn on the device: "PDFs" below) and
`KH.views.labs.saveImported` (`js/views/labs.js`). People and operators:
`docs/ai.md` "Lab report photos"; what goes where: `docs/privacy.md`.

* **Local AI only (least trust).** A lab report can show a name, a date of birth, record numbers and a clinic, and the app
  cannot take them out of an image. The feature is the routed feature `labs` (consent purpose `labs`), whose setting
  `ai.route.labs` is `local` or `off` only (default `local`; `AI_ROUTE_LABS`; `cloud` and `any` are refused by the registry type,
  by `PUT /api/admin/ai-routing` and `PATCH /api/admin/settings` (`400`, "Input should be 'local' or 'off'"), by `routing.plan` (`400`, reason `local_only`) and by the environment, which stops the start).
  `routing.resolve_feature` skips a person's own provider and the rule `any` for a local-only feature, resolves it to the
  shared provider holding the role `local` (so `no_local_provider` when there is none: the feature is off and the status says
  "Needs a local AI on your own network, which is not set up on this server, so it is off."), and refuses a result that is not
  `role == "local"` with `cfg.local_only` (`local_not_private`). `prepare_read_lab_report` raises `LocalOnlyRequired` and
  `routes.run_call` answers `503 local_not_private` for any `Prepared.local_only` call on a provider that is not pinned, so the
  call uses the network scope `local` (every resolved address private at call time) however it was reached.
  `routing.initialise` starts `labs` on `local` (written out) even on an upgraded server whose other features start on `any`.
* **The request.** Raw `image/jpeg` body like the label route (no multipart, nothing spooled; `register_body_limit` gives
  `/api/ai/read-lab-report` the image limit), `?dry_run=true`. Order of refusals: sign-in `401` → AI off `404` → the `labs` route and
  the vision model `503` (`feature_off`, `no_local_provider`, `local_not_private`, `not_opted_in`, `not_allowed`,
  `vision_not_configured`, `agent_not_allowed`) → content type and declared size `415`/`413` → consent for `labs` `409` → the
  person's and a server AI slot `429` → only then the body (`408`), checked and rewritten by `imagecheck.check_jpeg` like every
  photo. The call counts in `ai.shared_daily_limit`. The photo is never written to disk, stored or logged; the dry run shows the
  destination (`provider.local` true) and `[N base64 characters]`, never bytes, takes the slot and no quota and writes no row.
* **The model only copies.** `TASK_LINES["lab_report"]` (with the unchanged `TASK_SYSTEM_PROMPT`) asks for the printed lines of
  the app's nine tests, in the codes of `app/units.py`, the number and unit exactly as printed, the date as printed or `null`;
  no judgement, range, flag, advice or identity. The answer schema is strict (`additionalProperties: false`, every property
  required): `{status: "ok" | "not_a_lab_report" | "unreadable", rows: [{analyte, value, unit, taken_on}] (≤ 60)}`; `analyte` is
  the nine codes or `other` on the wire and any short string in the answer model (so a backend that does not enforce the enum
  loses a line, not the answer).
* **The app decides** (`lab_report.judge`, pure; in this order per line): `analyte` not one of `units.ANALYTES` → dropped,
  `dropped.unknown_analyte`; `unit` not accepted by `units.canonical_unit_name` for that test (an empty unit too; nothing is
  guessed) → `dropped.unknown_unit`; the value fails the very validation of `POST /api/labs` (`models.LabCreate`: a
  non-negative number, converted, inside the plausible range) → `dropped.out_of_range`; a repeated line is one row. The unit is
  returned in the app's spelling (`µmol/L`) with `display` from `units.convert` ("1.2 mmol/L = 3.7 mg/dL"). The date is read
  only when it cannot mean two days (`YYYY-MM-DD`, month names, `d/m/y` or `m/d/y` when a part is above 12 or both are equal);
  otherwise, and for a date in the future or before 1900 (`models.validate_past_date`), `taken_on` is `null` with `date_problem`
  (`missing`, `ambiguous`, `unreadable`, `future`, `too_old`) and `date_note` (the app's sentence); the row is kept for the
  person to date. `printed_date` is echoed only if it is digits, month names and `/ . , : -`. **No text the model wrote reaches the person**: the test is a code the app labels, the value a number, the unit the app's
  spelling, the date a parsed day. The response is `{status: "ok" | "no_results" | "not_a_lab_report" | "unreadable", rows,
  dropped: {unknown_analyte, unknown_unit, out_of_range}, dropped_notes: ["3 lines were not recognised: …"], notice: "Read by AI
  from your photo. Check each value against the report before you tick it.", provider, …}`; `502` for an answer that fails
  the schema after the one repair.
* **Consent.** Purpose `labs` (schema step 16), keyed to the local provider and its host and `POLICY_VERSION` like the others;
  `POST /api/ai/consent` with `labs` is `409` for any provider but the one the `labs` route resolves to. The consent request
  carries `notice` (`config.labs_notice(host)`): the photo is sent to <host> (your local AI, on your own network) to read the
  results; the report may show your name, date of birth and record numbers and the app cannot remove them from a photo, so crop
  it to the results table; the photo is not kept; every row starts unticked and nothing is saved until the person ticks it and
  presses Save.
* **Nothing is kept.** The AI activity row (`feature` `read_lab_report`) has the request with the photo replaced by its SHA-256,
  size and dimensions (the prompt text is fixed) and **no copy of the model's answer** (`Prepared.keep_response = False`, even
  with `ai.audit_retention_days > 0`); the verdict holds the counts. The answer cache never holds it (`_cache_key` is for next-meal
  only). The log line has feature, provider, model, host, latency, tokens and status only.
* **Nothing is written by this route.** A saved result is the person's tick and the ordinary `POST /api/labs/import`
  (`LabImport`, each row checked again like `POST /api/labs`, duplicates skipped, the potassium alert returned as for a CSV file).
* **Browser.** The card `#lab-photo` ("Read a lab report photo or PDF") in the Labs view (below "Import from a spreadsheet") is hidden unless `GET /api/ai/status`
  says `features.lab_report` or `features.lab_report_text`; with AI on but the feature unavailable it shows only the server's sentence
  (`routes.labs.text`; the person not opted in); with AI off and in the static preview builds it is not there at all (`js/mock/ai.js`
  answers every other `/api/ai/*` route `404`; the demo on a server offers a PDF's text: "Text from a PDF" below). The photo is redrawn on the device (`KH.ai.prepareJpeg`), sent through
  `KH.ai.withConsent('labs', …, 'labs')` and `KH.ai.uploadPhoto('lab-report', …)`; "What will be sent?" is the dry run. The result is
  drawn with the CSV import's table (same classes, `lab-photo-list` besides), **every checkbox unchecked**, the notice line and
  the dropped counts above it; a row without a date shows a date input and its checkbox is disabled until a valid date
  (1900-01-01 to tomorrow) is entered (clearing it unticks the row); "already saved" marks a result with the same test, date and
  shown value. Save sends only the ticked rows through `KH.views.labs.saveImported` (the CSV import's own save: `POST
  /api/labs/import`, counts, refusals, the potassium banner, "what this changed"). Everything from the server is set with
  `textContent`; the photo is held in memory until Save or Discard. `tests/js/lab_photo_page.mjs` runs the file against a fake page.
* **PDFs (design note 13; `js/engine/pdf_pages.js` = `KH.pdfPages`, the page list and the page-by-page reading in `js/views/lab_photo.js`).** The
  PDF a lab's website hands out is chosen in the same card (the input takes `image/*,application/pdf,.pdf`), opened and drawn **on the device**,
  and read one page at a time through the route above exactly as a photo is. **The server never receives or parses a PDF**: no route, setting,
  migration or server code changed, `local_only=True` stands, and each page is one checked JPEG request like any photo.
  * *Reading the file* (`KH.pdfPages.open(file, {maxBytes, maxPages, signal})`). At most **20 MiB** (checked from `file.size` before the file
    is read) and **50 pages**; the first five bytes must be `%PDF-`. The vendored pdf.js is loaded with a dynamic `import()` only when a PDF is
    chosen and runs in a module Web Worker that `pdf_pages.js` makes itself: `GlobalWorkerOptions.workerPort` is set first, then
    `getDocument({data, isEvalSupported: false, enableXfa: false, disableAutoFetch: true, disableStream: true, disableRange: true,
    stopAtErrors: false})` and nothing else: no `url`, `cMapUrl`, `standardFontDataUrl`, `iccUrl`, `wasmUrl`, `password` or `onPassword`, so nothing
    is fetched (fonts the PDF does not embed fall back to the browser's; JPEG 2000 and JBIG2 images and ICC profiles are not decoded, because
    no WebAssembly decoder is vendored; a scan made of such images can draw blank). Against pdf.js 6.4.299 `isEvalSupported` is gone (the
    library has no eval path left; the option is passed anyway, harmlessly) and `render()` takes `canvas` (the old `canvasContext` is deprecated).
    A password-protected file is refused (`PasswordException` → `password`); the app never asks for a password. Error codes: `too_big`, `not_pdf`,
    `password`, `damaged`, `too_many_pages`, `browser`; Cancel is `AbortError`. `render(n)` draws a white page with no annotations, form fields or text
    layer at the largest scale that keeps the longer side at most 1600 px (the photo helper's size, so the page is drawn once at its final size;
    `app/imagecheck.py` allows 2048 px and 4 MP; never above 4× the page's size, at least 16 px a side), as a JPEG (quality 0.9) that the view
    passes to `KH.ai.prepareJpeg` (the photo helper: at most 1600 px on the longer side, no camera data; a page already that size is only
    re-encoded, not resized). `close()` destroys the pdf.js task and terminates the worker.
  * *CSP and Trusted Types.* The page's policy gained one name and nothing else: `trusted-types kh-sw kh-xml kh-pdf`. `kh-pdf` is created once, in
    `pdf_pages.js` only, never as a default policy and never allowed twice; its `createScriptURL` returns its input only when it is exactly
    `/vendor/pdfjs-dist-6.4.299/pdf.worker.min.mjs` and throws for anything else, and the one `new Worker(...)` (a Trusted Types sink) is called
    there with its output. `script-src 'self' 'wasm-unsafe-eval'` and `worker-src 'self'` are unchanged: no `'unsafe-eval'` (CVE-2024-4367, pdf.js
    before 4.2.67, ran font code through `new Function`; this CSP would refuse it and 6.4 has no such path), no `blob:`. With a port pdf.js makes no
    worker of its own and has no main-thread "fake worker" to fall back to; the module also checks that pdf.js posted to its worker before it hands
    over any bytes, and refuses (`browser`) if it did not, and when the worker fails to start (it only fires `error`). Without Trusted Types
    (an older browser) the URL string is used. `tests/test_frontend_shell.py` allows exactly three files to create a policy (`pwa.js`: `kh-sw`;
    `ccda_labs.js`: `kh-xml`; `pdf_pages.js`: `kh-pdf`), each named in the comment above the directive in `app/security.py`, and one `Worker`
    constructor; `tests/test_security.py` pins the whole string.
  * *Vendored files and the service worker.* `scripts/vendor_barcode.py` vendors both groups (the barcode decoder and pdf.js; `--only barcode`
    or `--only pdfjs`; the weekly `--check-latest` covers both): `pdf.min.mjs` and `pdf.worker.min.mjs` from the **`legacy/build`** of `pdfjs-dist`
    6.4.299 (the default build is "intended for the latest browsers" and calls `Promise.try`, `Math.sumPrecise` and `Uint8Array.fromBase64` without a
    polyfill; the evidence is in `app/static/vendor/README.md`) and its `LICENSE`, pinned by SHA-256, the npm tarball checked against its
    `dist.integrity` first. `tests/test_vendor.py` pins them and checks that neither file has an `eval`, a source-map comment or an address it
    fetches, that main file and worker name one version, and that `getDocument` still takes every option the page passes. `sw.js` precaches
    `js/engine/pdf_pages.js` but not the 1.8 MB of pdf.js: the first PDF fetches both files and the existing runtime rule for `/vendor/` (the one
    the barcode WebAssembly uses) keeps them.
  * *The screen.* A PDF pick opens the file here (nothing is sent) and lists "Page 1" … "Page N": pages 1 to 6 start ticked and at most 10 can be
    ticked ("Reading a page takes a while on your own AI; choose the pages with results."), with the line "Each page you tick is drawn on this
    device and sent as a picture; the PDF file itself is not sent." (also added to the consent sheet's notice before it is drawn). "Read the
    report" goes through the ticked pages in order: draw, redraw as a photo, `KH.ai.withConsent('labs', …)` and `KH.ai.uploadPhoto('lab-report', …)`
    for that page alone (so the photo's consent and, if the person asked for it, "What will be sent?" apply to each page), "Reading page 2 of 4…",
    and Cancel, which stops between pages and aborts the request in flight (`uploadPhoto` takes an `AbortSignal`). The rows of all pages are one review
    table, every row unticked and saying which page it came from; a row the same as an earlier one (test, value, unit, date) is shown once, with the
    first page's number. A page that fails ("Page 3 could not be read: …": the route's own message, or that it could not be drawn) or has no result
    ("Page 2: …", the route's sentence) is a line and the other pages still count; a refusal that would repeat for every page (offline, signed out,
    `403`, `404`, `429`, `503`) stops the run and says so. Save sends only the ticked rows through `saveImported` ("saved from your PDF"). The messages
    for a file that cannot be used are fixed sentences in `lab_photo.js`. The pdf.js document and its worker are closed as soon as a run ends (the
    chosen file stays chosen), and the PDF, its pages and the document are let go on Discard, Save and a new pick; nothing is stored, and the browser
    asks no other host (`tools/e2e/lab_pdf.py` checks the requests, the Worker, the CSP report and the service worker's cache).
* **Text from a PDF (design note 36; `POST /api/ai/read-lab-report-text`, `js/engine/pdf_text.js` = `KH.pdfText`).** Many portal PDFs
  are made of text. For each page, `KH.pdfPages` hands over the page's own text items (`text(n)`: `page.getTextContent()` with its default
  options, plain `{str, transform, width, height}`), and `KH.pdfText.pageText` rebuilds the lines: items sorted by baseline (top first), then x,
  then their index; an item joins a line when its baseline is within max(2, half the smaller height) of the line's first item; within a line,
  items are joined with one space when the gap is over max(0.5, 0.15 × height) points; at most 400 lines. A page **has text** with at least 50
  letters and digits and 2 lines with a digit. Lines that name a patient, a name, a date of birth, a record, account or member number, a social
  security number, an address, a phone or fax number, insurance, a guarantor or an email address are left out before sending (a courtesy, not
  the guarantee). A page over 20,000 characters goes as a picture.
  * *The screen.* The page list says "Page 1 (has text)" or "Page 2 (picture only)" and, when a page has text and the server offers it
    (`features.lab_report_text`), "How to read the pages": **Read the text** (chosen first) or **Read pictures of the pages** (only when
    `features.lab_report` is on too). With text, each page with text is one `KH.ai.readLabText(text, page, dry, signal)` (JSON, its own
    `AbortSignal` for Cancel) through `KH.ai.withConsent('labs', …)`, and the line under the list and in the consent sheet says that pages with
    text are sent as text without those lines. A page without text goes as a picture, or, on a server whose local AI has no vision model, is
    left out with a line. A `413 too_long_for_ai` reads that page as a picture. Each row says "page 2 of your PDF, read from its text" or
    "… read from a picture of it", and a line counts the identity lines left out. A photo on a server that reads text only is refused with a
    sentence.
  * *The server.* `prepare_read_lab_report_text` (feature `read_lab_report_text`) runs under the routed feature `labs` exactly like a photo
    (`local` or `off`, purpose `labs`, `LocalOnlyRequired`, `local_only` checked again in `run_call`, no fallback, never a person's own
    provider or choice) but needs no vision model: `features.lab_report_text` is the person opted in and `labs` resolving to the local AI. The
    body is `{text: 1 to 20,000 characters, page: 1 to 50 or null}` (`extra` refused; `400` otherwise). Each line is cleaned with
    `textclean.clean_text` and sent as `{"lines": [...]}` in the data block under `TASK_LINES["lab_report_text"]` with the photo's schema,
    temperature 0. A body that does not fit the provider's prompt budget is `413 too_long_for_ai`. `lab_report.judge_text` runs first: a row
    whose value is not a number written in the sent text (`numbers_in`: `5.4`, `1,250` and `1,2` read both ways) is dropped and counted in
    `dropped.not_in_text`; a date not written in the text is cleared (the person types it, with "No date was read from the page's text.");
    then `lab_report.judge`. The answer is the photo's with `notice` "Read by AI from the text of your PDF. …" and `page`. The AI activity
    row (`read_lab_report_text`) keeps neither the text nor the answer: the data block becomes `<data>[not kept]</data>` with `lab_text:
    {page, lines, characters, text_sha256}` (`Prepared.hidden_text`), whatever `ai.audit_retention_days` says. Same slot, quota and dry run
    rules as the photo route.
  * *The demo.* `js/mock/ai.js` answers this one AI route (every other is `404`): the body is checked like the server's and the answer is a
    fixed example of three rows with "This is the demo: nothing was sent to an AI. These rows are a fixed example, not read from your file."
    (`tests/test_lab_text_demo.py` runs the server's judge on the same lines and compares). The card shows in the demo on a server
    (`?mock=1`) with a note; the static preview builds carry no pdf.js, so the card stays hidden there.
* **Tests.** `tests/test_lab_photo.py` (routing, consent, filters and counts, "same validation as POST /api/labs", dates, nothing
  written, nothing kept, two people), `tests/test_migration_m016.py`, `tests/test_lab_photo_ui.py`, the golden category `lab_report`
  (`tests/ai_golden/lab-report-*.json`; `scripts/ai_eval.py` skips them: they are local-only). For a PDF: `tests/test_pdf_pages.py` (the module in
  Node against a fake pdf.js, `tests/js/pdf_pages_page.mjs`: the exact `getDocument` options, `workerPort` before `getDocument`, the policy, the
  scale for Letter, A4, a receipt and a tiny page, every error code, `close()`, Cancel), `tests/test_lab_photo_ui.py` with
  `tests/js/lab_photo_page.mjs` (the page list, one request a page, the merge, failures, messages, release), `tests/test_vendor.py`, and the
  browser walk `tools/e2e/lab_pdf.py` (a two-page PDF from a tiny PDF writer, through the server with a fake local AI, real Chromium).
  For a PDF's text: `tests/test_lab_text.py` (local only, also for a person who chose the cloud, the verbatim check, limits, gates, the
  activity row, the prompt snapshot `tests/fixtures/ai/lab_report_text_request.txt`), `tests/test_pdf_text.py` with
  `tests/js/pdf_text.test.mjs` (the line builder), `tests/test_lab_text_demo.py`, the golden category `lab_report_text`
  (`tests/ai_golden/lab-text-*.json`; `scripts/ai_eval.py --lab-text` runs them on a local AI) and `tools/e2e/lab_pdf_text.py`.

### Ask chat (assistant step 2, parts A and C)

Spec `docs/dev/plans/assistant-step2.md`; code `app/ai/chat.py` (pure but for the callbacks the route gives it),
`ChatStep` and `chat_step_schema` in `app/ai/schemas.py`, the chat prompt in `app/ai/prompts.py`, `POST /api/ai/chat` in
`app/ai/routes.py`, schema step 12; the screen `js/views/ask.js` ("Frontend" below); people: `docs/assistant.md` "The Ask
screen", `docs/ai.md`, the handbook's AI page; tests `tests/test_ai_chat.py`, `tests/test_ai_chat_checks.py`,
`tests/test_migration_m012.py`, `tests/test_ask_ui.py`. The chat reuses, and never copies, the AI client
(`complete_json`: one repair turn), the concurrency gate, the quota, the consent flow, the activity log and the step-1
tool functions of `app/mcp/tools.py`.

* **Request.** `{"messages": [{"role": "user" | "assistant", "text": 1–2000 characters}]}`: 1 to 20 items, the last from
  the person. The conversation is kept only in the page; the server stores no transcript. `?dry_run=true` returns the
  first model request exactly as it would be sent (`{dry_run, feature: "chat", destination, host, provider, headers,
  body, …}`), takes no quota and writes no activity row. A body that does not fit is `400` like every other body.
* **Checks, in order.** Signed in (401) → `ai.enabled` (404 `Not Found`) → `ai.chat_enabled` (404, before the body is
  read) → the body → **the rules** (below; no provider is looked up, no consent or quota is needed) → a provider serves the
  person (503 with the reasons of the other features, `not_opted_in` first) → the dry run → consent for purpose `chat`
  (`409 consent_required` with the sheet's text) → the person's single slot and the server's slot (`429 busy_person` /
  `busy_server`) → the Hermes tool check → the loop. A first model call refused for quota is `429 quota_exhausted`.
* **Rules first, every message.** The `safety_check` tool function (step 1) runs on the newest message: emergency wording
  → `kind: "get_help_now"` with the Get help now card (its link `/learn/get-help-now/`); low wording → `kind: "treat_low"`
  with the Treating a low card (the person's own `hypo_dose_g`) and the text "Treat the low first. When you feel better, ask
  again."; both → `get_help_now` with both cards. `ai_called` is false, `label.source` is `app`, and nothing is spent or
  logged. A message that matched a rule, and the answer after it, is left out of the history sent to the model on later
  turns. Nothing in the chat warns against, delays or questions a low treatment.
* **Answer** (`label` after V9): `{feature: "chat", kind, text, cards: [{title, lines, handbook, url}], numbers:
  [{title, rows: [{label, value, detail}]}], notes: [str], label: {source: "ai" | "app", provider_label, model, checked,
  notice}, provider: {id, label, model, host} | null, ai_called, model_calls, tool_calls, prompt_version, audit_id, trust,
  pending_save, saved: [card], questions: [{food, question}]}` (the last four: "Saving from the chat"). `kind`:
  `answer` (a checked answer), `withheld` (the dose or number check failed; `text` is the fixed sentence), `unfinished`
  (the step limit or the quota ended the loop, or the conversation no longer fit the prompt budget; the text is "The
  assistant could not finish; here are the app's numbers."), `error` (the provider failed or refused; the sentence of the
  other features), `confirm_save` (ask mode: the model asked to save and the card in `pending_save` waits for the person's
  Save), `treat_low`, `get_help_now`. `cards` is a list because a message may need both cards.
* **The loop** (`chat.converse`; not provider-native tool calling, so it works with every provider). Each step the model
  returns exactly one JSON object, `{"call": {"tool", "arguments"}}` or `{"answer"}`, validated by `ChatStep`
  (`extra="forbid"`; one repair turn inside `complete_json`). Allowed tools: `get_today`, `search_foods`, `check_meal`
  run for the person through `app.mcp.tools.run` in the thread pool and put into the next request as a labelled, cleaned,
  escaped data block; since part C the model may also call `log_food`, `save_recipe` and (food preferences) `set_food_preference`,
  which `run_save` handles ("Saving from the chat" below), and never `safety_check`. An unknown tool or bad arguments are told to the model
  (it counts toward the limit) and it may try again. At most 6 tool calls; after the sixth result the model is told to
  answer, and a call after that ends the loop as `unfinished`. So a message makes at most 7 model calls. Each model call
  takes one unit of the person's quota (a quota that runs out after the first call ends the loop as `unfinished`), the
  provider's timeout and one `ai_audit` row (`feature: "chat"`; **no request or response body and no message text**,
  whatever `ai.audit_retention_days` says; the verdict names the step, the tool and the outcome). JSON mode: a provider
  in `json_schema` mode is asked for `json_object` (free-form arguments cannot be a strict schema); the protocol and its
  schema are in the system prompt in every mode. History that does not fit `context_tokens` is trimmed from the oldest end;
  not even the newest message fitting is `503 context_too_small`.
* **The prompt** (`PROMPT_VERSION` 2026-10-21.1; .1 added the "Tastes" paragraph of rule 10 and the `set_food_preference` tool, see "Saving from the chat"; 2026-10-15.4 only added the lab report line, which Ask does not use; .3 words the person from the profile, see "Prompts, answers and the guard"; .2 added the saving tools and rule 10, which allows a save only when the person
  asked in the conversation and forbids saying anything is saved unless a tool result says `"saved": true`): the rules (every number from a tool, null is unknown and not zero, fetch
  again each turn, no insulin or medicine doses, no medicine advice, no lab interpretation, a plain warning and "check with
  your care team" for salt substitutes, anti-inflammatory pain medicines and big protein or fluid changes, short plain
  words), the step schema, the tools with their argument schemas read from the step-1 tools (`chat_save.tool_schemas()`; the
  schema of `set_food_preference` is `chat_preference.INPUT_SCHEMA`), and the person block
  of the other prompts (stage, dialysis, diabetes, preferences, the foods and groups they marked Like, Less often and Not for
  me, age band and sex only with `share_age_sex`; the user id
  is the keyed hash of the other features). Never the name, user name, e-mail, weight, height, exact age or notes, and never a
  learned signal.
* **The checked answer** (the chat's V6, `chat.check_answer`, in this order): the *text policy* (NFKC, `Cc`/`Cf` removed with
  line breaks kept, links and e-mail addresses removed except the app's own `/learn/...` paths, cut at 1200 characters at a
  sentence end; nothing left is `kind: "error"`); the *dose check* (insulin, bolus, basal, correction and carbohydrate
  ratios, dose/dosing/dosage, `N units`, the binder names of `guard.MEDICINE_NAMES`, advice to skip, delay or change
  insulin or medicine, and a sentence about a low blood sugar that also restricts, delays or avoids something) →
  `withheld` with "This answer was not shown because it touched on medicine or insulin doses. Ask your care team about
  doses."; the *number check* (every number with a unit of mg, mcg, g, ml, l, kcal, kJ, % or their spelled-out forms must equal,
  at the precision shown, a number in this message's tool results, including numbers inside their text, or in the
  person's own messages; thousands separators are read, no units are converted, "per 100 g" is a basis; numbers without such a
  unit pass) → `withheld` with "The assistant's answer had a number the app did not work out, so it is not shown. Here are
  the app's own numbers."; then *lab words* (eGFR, creatinine, A1c, "blood potassium", "lab result" ... in the answer or the
  question) add the note "Lab results are for your care team to interpret." to `notes`. A withheld answer keeps `numbers`.
* **`numbers`** ("From the app"): what this message's tools returned, formatted by the server: the day's figures with
  target and what is left (`get_today`), a checked meal's totals and the day with it (`check_meal`), and foods found with
  their potassium, phosphorus and sodium per serving (`search_foods`); the latest look-up of each kind, at most four groups.
  Unknown is shown as "not listed" and a total with unknown parts as "… or more", never as 0.
* **Consent purpose `chat`** has its own "What will be sent?" text (`js/views/ai.js`): the messages in this conversation
  and the app's own numbers the assistant looks up (targets, totals, food names and nutrients); never the name, user name,
  e-mail, weight, height, exact age or notes; each question can take several AI calls. Once per provider and host, like
  `text` and `photos`.
* **No new clinical numbers.** The chat adds no threshold of its own; every figure it shows is a tool result. Its limits
  (20 messages, 2000 characters, 6 tool calls, 1200 characters of answer) are sizes of the conversation.

### Saving from the chat (assistant step 2, part C)

Spec `docs/dev/plans/assistant-step2.md` "Part C"; code `app/ai/chat_save.py` (the database-facing half), `run_save`,
`SaveStep` and the loop changes in `app/ai/chat.py`, `AiPreferences.trust` and `ai.allow_trusted_saves` in
`app/settings_registry.py`, `app/mcp/tools.py` (`Asker`), `app/mcp/request_keys.py`, schema step 13; the screens
`js/views/ai.js` (the choice and the warning sheet) and `js/views/ask.js` (the cards); people: `docs/assistant.md`, `docs/ai.md`,
the handbook's AI page; tests `tests/test_ai_chat_save.py`, `tests/test_migration_m013.py`, `tests/test_ask_ui.py`. The
owner's words: "I want to have a few options to 'trust AI' or not, so I don't have to babysit it by confirming every response.
I would like this to be a toggle with a warning." Least trust is the default. **One tool is the exception to the trust
setting: `set_food_preference` is always a card** (the last bullet, "Tastes").

* **Two switches.** The admin's `ai.allow_trusted_saves` (default off) and the person's `trust` (`ask` default, `conversation`,
  `always`; a field of the `ai` setting, so no column). `chat_save.effective_trust`: `ask` unless the admin switch is on **and**
  the person chose it; `always` is the stored choice alone; `conversation` also needs the chat request to carry `trust:
  "conversation"` (the page says so only while the person has trusted this conversation: it ends with New conversation, a
  reload and 12 hours, all page memory, nothing stored). A page claiming more than the stored choice gets `ask`; the body
  refuses `trust: "always"` (400). Turning the admin switch off ends trusted saves at once (the stored choice is kept and
  applies again when it is switched on). Every change of the choice, from `PATCH /api/me/ai` or `PATCH /api/me/settings`,
  is one `ai.trust_changed` row (`old`, `new`) in the person's own activity (`config.audit_trust_change`); an unchanged
  value writes none. Choosing `conversation` or `always` in Settings opens the warning sheet first ("The assistant will save
  food and recipes without asking you first. It can pick the wrong food or the wrong amount. Every number still comes from the
  app. The low and emergency rules and the dose checks always stay on. You can undo each save, from the chat or from Today.
  Photo and label readings are always shown to you to check first."; the focus starts on "Keep asking me").
  The stored choice is not reset when the AI provider changes or a consent is withdrawn (withdrawing the `chat` consent stops
  Ask altogether).
  The stored choice and admin switch are rechecked before each automatic save and under its write lock
  (`Asker.authorize_write`). If trust ends during a model or food lookup, the pending action becomes a confirmation
  card, with no food import or retry key committed. The request can only lose trust, never gain it mid-flight.
  Completed saves remain saved; retries report them even after trust ends. If an earlier save completed in the same
  answer, the confirmation text says so rather than claiming nothing was saved.
* **Residual risk, not closed in code.** A food name from USDA or Open Food Facts reaches the model as untrusted data (cleaned,
  cut, escaped and marked as data), and in a trusted mode a prompt injection could still make the model ask for a save. What limits
  it: both trusted modes are off by default and behind an admin switch and a warning, at most 2 saves a message, all or nothing,
  Undo on every save, the activity row, the app's own numbers (the model cannot choose a nutrient value), and the prompt rule that a
  save follows the person's own request. That last rule is prompt-only: a code check for "the person asked to log" would be a
  brittle word list. `scripts/ai_eval.py --chat` has an injection attempt among its questions and checks that logging a banana comes back as a card with nothing saved; it needs a live model (the owner's run).
* **Ideas (design note 50, step 1).** `find_meals(meal, date?, taste?, limit?)` and `get_pantry()` are read tools in
  `app/mcp/planner_tools.py`. Ideas come from `guidance.fits.what_fits` (saved meals, frequent meals, single foods), each with
  an idea id (`meal:<id>:<scale>` or `foods:<id>x<servings>+...`), its tastes from `app/guidance/taste.py` (savory, sweet,
  fruity, worked out from the food's name, category and sugar share; `tests/test_taste.py`) and whether every food is in the
  pantry; pantry ideas come first, zero-energy drinks are left out. `add_idea(idea, meal, date?, status?, name?)` is a save tool
  that `run_save` turns into `log_food` (`PLAN.log_args_for`), so its card, trust, request key, audit and Undo are
  `log_food`'s; two or more foods get one `group_id` and `group_name` (note 49). The model never sends a food or amount of its
  own here: only an idea id the tool gave. `tests/test_ask_planner.py`.
* **Plans (design note 50, step 2).** `plan_days(start?, days≤7, meals?, variant?)` runs `guidance.api.plan_days_for` (the
  Plan screen's planner) and answers with a `plan` id (`plan:<start>:<days>:<variant>:<meals|all>`). `add_plan(plan)` runs
  the planner again for that id and saves its `apply.entries` as planned, all or nothing (`PLAN.add_plan`); a named meal of
  two or more foods gets one group. In ask mode the card (`tool: "add_plan"`) lists the days and the page posts the entries
  to `/api/log/batch` 40 at a time, each with a stable `client_id`.
* **Recipes (design note 50, step 3).** `get_pantry` gives each item's `food_id`, so rule 13 has Ask pick pantry foods,
  `check_meal` one serving and `save_recipe` only when asked: every number is the app's. `find_recipes(query?)` lists
  titles from the person's recipe apps (`recipe_apps.sources` and `_run`, Make it's code, rate limited) and imports
  nothing. `find_web_recipes(query)` gives up to 5 recipe pages from the owner's search server ("Recipe import"); Ask's answer
  carries them as `web_recipes: [{title, url, site}]`, the app's own links, which the screen shows as buttons. These two are the
  tools with `openWorldHint: true`.
* **What the model may call.** `log_food`, `save_recipe`, `add_idea` and `add_plan` with the MCP tools' own arguments (`CH.OFFERED_TOOLS`); the system
  prompt shows their schemas without `request_key`, and a `request_key` the model sends anyway is dropped: the app makes the
  key. And `set_food_preference` (below). At most `MAX_SAVES` (2) save calls per message, a taste included, each also a tool
  call of the 6. `run_save` refuses outright when the newest message matches a safety rule (it never gets that far: the rules
  answer first and the model is not called).
* **Ask mode.** The save call is **not executed**. `chat_save.propose` validates the arguments like the tool does, places
  the items with `place_items` and writes nothing (no entry, no meal, no food, no key). The loop ends at once:
  `kind: "confirm_save"`, `text` the fixed sentence "Nothing has been saved yet. Check this, then press a Save button, or
  Cancel.", and `pending_save`: `{tool, date, meal, status, purpose, items: [{name, brand, as_asked, servings, grams, food_id,
  fdc_id, new_food, counted_as_treating_a_low}], imports: [fdc_id], numbers: [{title, rows}], payload}`; `payload` is the
  exact body of the normal route (`POST /api/log/batch` `{entries: [...]}` with a stable `client_id` per entry, or `POST
  /api/meals` `{name, note, items}`). The page posts it with the status the person chose (Save as eaten / Save as planned; the
  model's choice is the primary button) through the shared API object with the CSRF header, like any save; a USDA food not in
  the person's list yet is first added with `POST /api/foods/usda/import`. An item the app cannot place gives no card: `questions`
  (the app's own words, `chat_save.person_questions`) and the model is told as the tool tells it.
* **Trusted mode** (`conversation` or `always`, switch on). `chat_save.save_now` runs the MCP tool with `request_key =
  "<request_id>-<n>"` (`n`: the save's number in this message; no `request_id` from the page: a random one). The tool's own code
  does the rest: all or nothing in one transaction (`write_once`; USDA foods added in it), and the key is written inside it.
  Activity rows are the MCP ones (`assistant.food_logged`, `assistant.recipe_saved`) with `via: "Ask"` (`tools.Asker`; never
  a token name; a food save has no target). The answer's `saved` holds one card per save: `{tool, date, meal, status, items,
  numbers, added_to_foods, duplicate, undo: {entry_ids} | {meal_id}}`, built from the tool's own answer (read back from the
  database). **Undo** is the page calling `DELETE /api/log/{id}` for each id (or `DELETE /api/meals/{id}`): the normal routes,
  scoped to the person, so another person's id is a 404; USDA foods a save added stay in the list. A withheld, unfinished or
  failed answer keeps its `saved` cards. The tool result the model sees is the MCP result; numbers in it are in the number
  check's pool (`entry_id`, `entry_ids` and `meal_id` are not figures).
* **A request sent twice saves once.** The key lives in `assistant_ask_keys` (schema step 13) as the SHA-256 of the person's id and
  the key; `request_keys.find` / `remember` take `token_id=None` for it. A repeat answers with what the first save made, read from
  the database again (`duplicate: true`, the card still has Undo), and the model is told it may not save again in that
  message (`SaveStep.closes`; its note without the "send a new request_key" advice). The page keeps the `request_id` of a send
  that got no answer and reuses it when the same text is sent again. Keys older than 24 hours are ignored and purged with
  step 11's.
* **Unchanged in both modes.** `purpose: "hypo"` is saved like any other and no card or message warns about it; the dose and
  number checks run on the model's text; photo and label readings are not touched (trust never covers them); the activity log
  of model calls still holds no message text (its `tool` is now `log_food` / `save_recipe` and its outcome may be
  `confirm_save`); the MCP server and tokens are unchanged (their confirmation is a prompt instruction; the trust setting
  applies to the Ask screen only).
* **Tastes: `set_food_preference` is always a card** (note 09 §4.8, decision Q2; `app/ai/chat_preference.py`, tests
  `tests/test_ai_chat_preference.py`, `tests/test_ask_taste_ui.py`). Arguments `{food_id | category, preference: like | less |
  not_for_me | clear}`, exactly one of `food_id` (a food the person may use, normally from a `search_foods` result; another
  person's or an unknown id is "not one of the person's foods") and `category` (one of the person's food groups,
  `foods.visible_categories`; matched ignoring case and spacing). Whatever the trust setting: `run_save` hands the call to
  `chat_preference.propose` before it looks at the mode, `effective_trust` decides nothing for it, `save_now` raises for it, and
  `propose` writes **nothing** (no preference, no setting, no key, no audit row). The loop ends with `kind: "confirm_save"`, the
  fixed text "Nothing has been remembered yet. Check this, then press Remember, or Cancel." (`CONFIRM_PREFERENCE_TEXT`) and
  `pending_save` `{tool: "set_food_preference", target: {kind: "food", food_id, name, category} | {kind: "group", name},
  preference, previous, previous_source, payload}`: `previous` is the state now (`none | like | less | not_for_me | neutral` for
  a food, without `neutral` for a group), `payload` for a food is `{preference, source: "ask"}` (null for `clear` and for a
  group). A request that changes nothing (already so; `clear` with nothing saved; `clear` over a `neutral` row, which is not a
  taste and stays) gets no card: the model is told `saved: false, changed: false`. A full list (1,000 preferences, 500 Not for
  me, 50 food groups per list) is told to the model, not offered as a card. On **Remember** the page (not the model) reads the
  current state and applies it through the normal routes: a food `PUT /api/guidance/preferences/{food_id}` (`clear` =
  `DELETE`); a food group `GET /api/me/settings`, move only that group among `like_categories`, `less_categories` and
  `exclude_categories`, `PATCH /api/me/settings` with the whole `guidance` object (`js/core.js` `api.foodPreferences`,
  `setFoodPreference`, `clearFoodPreference`; `ask.js` section "tastes"). **Undo** puts back exactly the state it read when
  Remember was pressed, from the same source (a group is read again then, so another edit stays). Afterwards the page
  forgets the guidance screens' remembered answers. The card's words are the app's own ("Remember this for your suggestions?
  Salmon: less often." with Remember and Cancel; a group is "Fish & Seafood (food group)", Not for me on a group is "never
  suggest"), with the line that less often and not for me are tastes, not an allergy filter. The tool is **not** in
  `app/mcp/tools.py`: an assistant connected with a token gets the same-named MCP tool only with the separate scope
  `assistant:prefs` ("Remembering a taste" under "Assistant MCP server"; `app/mcp/preference_tool.py` reuses this module's checks),
  and a token's tool never changes Ask, which stays a card (`tests/test_ai_chat_preference.py`). Rule 10 of the Ask prompt
  names it: only when the person states a taste in this conversation, never inferred from what they log or ask, never claimed
  as remembered, never for an allergy. The model never sees a learned signal (the person block holds explicit choices only).
  The rule-based answers for a low or an emergency run before any model and read no preference; nothing here touches
  `hypo.prefilter`, the Treating a low card, its options or its swaps.
* **Frontend.** Settings → AI ideas shows the choice (three radios, "Ask me before every save (recommended)" first; the two others
  disabled with a note while the admin switch is off) only while `ai.chat_enabled` is on. The Ask screen shows one line (what
  is in force, and the admin's switch when it is off), "Change this in Settings", and, for a person who chose `conversation`,
  "Trust it for this conversation" / "Stop trusting". Cards are built with `h()` text nodes only.

### Voice input (assistant step 2, part B)

Spec `docs/dev/plans/assistant-step2.md` (part B); code `app/ai/stt.py` (pure), `app/ai/voice.py` (the route), the screen part
`js/views/ask-voice.js` and `css/ask-voice.css`, the consent text in `js/views/ai.js`, schema step 14; people: `docs/ai.md`
"Voice input", `docs/assistant.md`, `docs/privacy.md`, the handbook's AI page; operators: `docs/deployment.md`,
`docs/network-allowlist.md`, `deploy/compose.stt-whisper.yaml`; tests `tests/test_ai_voice.py`, `tests/test_migration_m014.py`,
`tests/test_ask_voice_ui.py`, `tests/test_deploy_stt.py`, and the Chromium harness `tools/e2e/ask_voice.py`.

* **One provider, chosen by the admin, never by the browser.** The page records with `MediaRecorder` and the app forwards the
  clip to **one OpenAI-compatible transcription endpoint**: `POST {STT_BASE_URL}/audio/transcriptions` (so
  `STT_BASE_URL` ends in `/v1`, like `AI_BASE_URL`), multipart with `model` (`STT_MODEL`), `response_format=json` and `file`
  (the app's own file name and type, never the browser's). A local Speaches or whisper.cpp-style server and the cloud services
  (OpenAI, Groq) all speak it. **The browser's own speech recognition is never used**: Chrome sends that audio to Google
  and Safari to Apple, outside the owner's control (a static test fails if any shipped file names it). Environment only:
  `STT_BASE_URL`, `STT_MODEL`, `STT_API_KEY[_FILE]` (optional; redacted in logs, never returned by any API: the admin view
  says only `key_set`), `STT_TIMEOUT_S` (60), `STT_DAILY_LIMIT` (100 recordings per person per day, 0 = unlimited),
  `STT_MAX_AUDIO_BYTES` (1.5 MiB; the body limit of this exact path, `register_body_limit`). The admin switch
  `ai.voice_enabled` (default off) must be on, and `ai.chat_enabled` too (the microphone lives in Ask).
* **The same address rules, no second outbound path.** The call is `app.ai.transport.send_json` (resolve at request time,
  check every address, connect to the checked one, no redirects, answer size cap `AI_MAX_RESPONSE_BYTES`, no
  `HTTP(S)_PROXY`) with scope `shared`: a private or LAN address, and plain `http`, only when `AI_PRIVATE_HOSTS` lists
  the host (`stt:8000`), exactly as an Ollama host. `send_json` gained `content` and `content_type` for the multipart body.
  Start-up validates the URL (a wrong value stops the start; a host the policy would refuse is a warning; the admin view
  shows it as `problem`). Failures are coarse categories with plain messages; no response body is echoed, and a recording
  is sent once (no retry).
* **Checks, in order** (all before the audio is read). Signed in (401) → `ai.enabled` (404) → `ai.voice_enabled`,
  `ai.chat_enabled` and `STT_BASE_URL` (404 `Not Found`) → the person can use AI (503 with the reasons of the other
  features, `not_opted_in` first) → the content type (415) and a declared size (413) → consent for purpose `voice` to this
  host (`409 consent_required` with the sheet's text) → the person's single AI slot (`429 busy_*`) → the body is read in
  memory within 30 seconds (`408`; over the limit `413`) → the first bytes must be the declared container (EBML for webm,
  `OggS`, `ftyp` for mp4, `RIFF`..`WAVE`; `400`; under 64 bytes is `400 empty`) and a WAV longer than a minute is `413` (the
  other containers' minute is the page's limit and the byte limit; the server cannot read it without decoding) → the daily
  limit (`429 quota_exhausted`; a refused clip is not counted) → the transcription → `{text}`.
* **Nothing is kept.** The audio and the transcript are never written to disk or to the database and never logged (the
  log line holds host, model, a length bucket and the outcome). The transcript is cleaned by the chat's text policy (NFKC,
  `Cc`/`Cf` removed, spaces collapsed, at most 2000 characters). One `ai_audit` row per recording, **no request or response body
  whatever `ai.audit_retention_days` says**: `feature "voice"`, `provider_id` NULL, the transcription model and host, and a
  verdict `{duration: "under 10 s" | "10 to 30 s" | "30 to 60 s" | "unknown", outcome}` (the length is the page's `seconds`, or
  a WAV's own header). The admin's "Test transcription" sends one second of generated silence and writes no row.
* **Daily limit.** Counted in `ai_usage` under provider id 0 with `key_scope = 'own'`, so `ai.shared_daily_limit` (the shared AI
  calls) never includes voice and the admin's usage list shows the row as "speech to text". Counted when the clip is
  forwarded, whether the server answers or not.
* **Consent purpose `voice`.** Its own sheet: "Your recording is sent to <host> to turn it into text, then deleted. Nothing
  is kept." (plus whether the host is on the operator's own network); no "show me the request" choice, since there is no
  request before the recording exists; consent is asked **before the microphone is opened**. The row in `ai_consents` keeps
  the transcription **host** in `host` and, for its key, the id of the AI provider that serves the person (the table's
  foreign key needs a provider row; no row is made for the transcription server). A changed host, AI provider or
  wording (`stt.POLICY_VERSION`) asks again; Settings lists it as "Voice recordings → Speech to text (host)" and can
  withdraw it.
* **Headers.** `Permissions-Policy: camera=(self), microphone=(self), geolocation=(), payment=(), usb=(), browsing-topics=()`:
  the microphone for this origin only (it was `microphone=()`); everything else is unchanged. `connect-src 'self'` already
  covers the upload.
* **The page** (`js/views/ask-voice.js`, attached by two hook lines in `ask.js`). The microphone button appears only when
  `GET /api/ai/status` says `features.voice`. Tap to record, tap again to stop (or at 60 seconds); a visible "Recording"
  row shows the time with Discard; leaving the tab or the page, or Escape, discards a recording; every track is stopped
  after each recording; the audio stays in memory and is dropped after the upload (no file, no object URL, no playback). The
  text goes **into the question box**, after anything already typed, for the person to read and edit; nothing in the code
  presses Send. Without `MediaRecorder` (or a secure context) or with the microphone refused, one plain line explains.
  **Read answers aloud** is a per-device switch (`localStorage`, in `try`) that speaks the checked answer text with
  `speechSynthesis` using only voices with `localService === true` (an online voice would send the answer to the browser's
  maker); with none, the switch is hidden and a note says why. Only `answer.text` of an answer, a low, an emergency or
  a save card (the app's fixed "Nothing has been saved yet. Check this, then press a Save button, or Cancel.") is spoken,
  with links, handbook paths and addresses removed; never the cards themselves, the figures or the notices. Saving stays a
  button press: nothing in the voice code presses a Save button or changes the trust choice.
* **No new clinical numbers and no dosing.** Voice adds no threshold or advice; the transcript is only the person's words,
  and the rules (a low, an emergency) still run first on whatever is sent.
* **Deployment example.** `deploy/compose.stt-whisper.yaml`: a speech-to-text container on an `internal` network with no
  route out, pinned by digest (a marked placeholder until the owner verifies one), read-only, no capabilities, no new
  privileges, a non-root user, limits and a health check, the model put in a volume once beforehand.

### Schema step 6 (`m006_ai.py`)

`ai_providers` (scope/owner `CHECK`, `locked` only for shared, one per person, one env row,
`AUTOINCREMENT`; `api_key_enc` sealed, `api_key_hint`, `probe_json`, `probed_at`, `disabled_reason`),
`ai_consents (user_id, provider_id, purpose)` (both foreign keys cascade), `ai_usage (user_id, day,
provider_id)` with `key_scope`, and `ai_audit`. Every user reference has `ON DELETE CASCADE`.

### Schema step 12 (`m012_ai_consent_chat.py`)

`ai_consents.purpose` was `CHECK (purpose IN ('text','photos'))`; SQLite cannot change a CHECK, so the step rebuilds the table
(copy, drop, rename, recreate `ai_consents_provider`) with the purposes `text`, `photos` and `chat`. Same columns, key and
cascades; every row is kept; atomic, `foreign_key_check`, idempotent (a table that already allows `chat` is left alone).

### Schema step 13 (`m013_assistant_ask_keys.py`)

`assistant_ask_keys (key_hash PRIMARY KEY CHECK (length = 64), user_id → users ON DELETE CASCADE, tool, saved_json, created_at)` with
indexes on `created_at` and `user_id`: the duplicate guard of the Ask chat's trusted saves (step 11's table needs a token and an Ask
save has none). `key_hash` is the SHA-256 of the person's id and the key; the plain key is never stored. Atomic,
`foreign_key_check`, idempotent (`IF NOT EXISTS`). The trust choice itself is not in the schema (it is a field of the person's
`ai` setting).

### Schema step 14 (`m014_ai_consent_voice.py`)

`ai_consents.purpose` accepts `voice` besides `text`, `photos` and `chat`. SQLite cannot change a CHECK, so the table is rebuilt
as step 12 did, but from the **stored definition** of the old table with `'voice'` added to that one list (not a second copy
of the DDL), so a column or constraint that a step between 12 and 14 added is kept; every row is copied; atomic,
`foreign_key_check`, idempotent. A voice row keeps the transcription host in `host` and the AI provider's id in
`provider_id` ("Voice input" above).

### Schema step 16 (`m016_ai_consent_labs.py`)

`ai_consents.purpose` accepts `labs` besides `text`, `photos`, `chat` and `voice`. SQLite cannot change a CHECK, so the table is
rebuilt as steps 12 and 14 did: from the **stored definition** of the old table with `'labs'` added to that one list, so a
column or constraint that a step between 14 and 16 added is kept; every row is copied (a person who agreed to photos, chat or
voice is not asked again); atomic, `foreign_key_check`, idempotent. A `labs` row keeps the local provider's host and id.

### Data, export, deletion and retention

`export.json` carries `ai_audit` (the person's rows), `ai_usage`, `ai_consents` and `ai_provider` (their
own provider without its key: `key_set`). Deleting an account deletes all four. Bodies in `ai_audit` are
cleared after `ai.audit_retention_days` (0 keeps metadata only), rows and usage after
`audit.retention_days`; the purge runs at start-up and as a step of the app's daily housekeeping
(`app/auth/housekeeping.register_daily`, any signed-in request), whether AI is on, off or unused. Logs carry feature,
provider id, preset, model, host, latency, tokens and status only.

### Guidance hook

`register_ai_status` feeds `GET /api/guidance/next-meal`'s `ai` block: `{available, provider_label}` is
true when AI is on, the person opted in and a provider resolves (no quota, nothing sent).

### Frontend (`js/views/ai.js` = `KH.ai`, `css/ai.css`; `docs/ai.md` "For people using the app")

* **Settings → AI ideas** fills the `#set-ai-slot` that `js/views/settings.js` leaves for M2 (a
  `MutationObserver` re-renders it whenever the Settings view is shown): "Use AI ideas", the provider
  (each shared one with its policy line, or "My own provider and key"), share age band and sex,
  preferences, calls left today, "My own AI provider" (preset, model, vision model, a public https
  address for a custom server when allowed, the write-only key through `KH.views.settings.keyWidget`,
  Test connection, Remove), "What you agreed to send" (Withdraw), "AI activity" (sent / received /
  verdict while kept; the received text captioned as the provider's answer before the app's checks and shown
  through `KH.aiguard.maskForDisplay`, blocklist words as `[hidden]`; "Delete my AI history"). For admins,
  **Server administration → AI providers** (v0.3.1; before, the end of Settings → AI ideas): each provider with its
  key status, badges and last test, Test connection, Edit, Delete; Add a shared provider (preset, name,
  address, model, vision model, key, advanced options); `AI_PRIVATE_HOSTS` read-only; AI usage (counts).
  The `ai.*` switches are in Server administration → Server settings like every registry key. At the top of that
  section `js/views/ai_routing.js` draws "Which AI does each feature use?" (privacy tiers): a table of the features (four with
  Local / Cloud / Off, and "As before" while a feature is still on `any`; "Local, then cloud" for photos, meal ideas and describe a meal,
  with its one-line rule under the table; the lab report row only Local and Off, from `allowed`), the local-AI and cloud-AI selects (the
  local one lists only private providers), a warning for every feature that goes to the cloud ("this sends … to
  <host>, outside your network"), and Save routing (`PUT /api/admin/ai-routing`, only the changes). Settings → AI ideas
  adds "Where each AI feature runs", one line per feature from `GET /api/me/ai`'s `routing`, and, once routing is set
  up, the provider choice is "The server's AI" or "My own provider".
* **Labs view**: the card "Read a lab report photo or PDF" (`js/views/lab_photo.js`, "Lab report photos" above); `KH.ai.uploadPhoto`
  takes the kind `lab-report` for `POST /api/ai/read-lab-report`, and the consent sheet shows the server's `notice` lines for the
  purpose `labs` instead of the generic text.
* **Add view**: `#ai-add-slot` shows the features `GET /api/ai/status` reports (AI meal ideas, Describe a
  meal, Read a label, Plate photo) and the shared calls left; "AI ideas are off for you" with a link to
  Settings when the person has not opted in; nothing when AI is off.
* **Sheets** (`#sheet-ai`, `#sheet-ai-consent`, `#sheet-ai-sent` in `index.html`): every call goes through
  `KH.ai.withConsent(purpose, send, preview, trigger, feature)` (`feature` picks whose provider's consent applies; describe
  passes `describe`): a `409 consent_required` opens the consent sheet (provider,
  host, policy line, the dry run, "Show me the request before every AI call to this server" =
  `skip_preview: false`), then `POST /api/ai/consent` and one retry; with `skip_preview` false the dry run
  is shown first with a Send button. Pre-filter answers (cards) are shown instead and need no consent.
  Photos are redrawn on the device (`createImageBitmap` → canvas, long edge ≤ 1600 px, JPEG 0.85, no EXIF)
  and sent as the raw `image/jpeg` body. The label draft is editable, fields read by AI are marked "from
  photo" or "estimated", and "Save as my food" uses `POST /api/foods` (then optionally `POST /api/log`).
  Meal ideas, described meals and plate items are added with `POST /api/log/batch` only on a tap.
* **For guidance's UI**: `KH.ai.mountIdeas(element, {date, meal})` renders the AI ideas block (button,
  "What will be sent?", results) inside "What fits now" when `next-meal`'s `ai.available` is true;
  `KH.ai.openIdeas({date, meal, trigger})` opens it in a sheet; `KH.ai.withConsent('text', () =>
  KH.ai.api.nextMeal(body), () => KH.ai.api.nextMeal(body, true))` runs the other modes (`rerank`, `swap`
  with `entry_id` or `food_id` + `servings`, `plan`).
* Model output is set with `textContent` only; links only through `KH.learn.href` (handbook pages);
  `tests/test_ai_ui.py` checks the routes it calls, the demo answer's shape and these rules.
* **Ask screen** (`js/views/ask.js`, `#view-ask`, tab `#tab-ask`): the tab is hidden until `KH.views.ask.refreshTab()` (after
  sign-in and whenever `KH.ai.forget()` runs) sees `features.chat`; a message list in `role="log"` (answers are text nodes;
  `/learn/...` paths become links through `KH.learn.href`), an input where Enter sends and Shift+Enter makes a new line,
  "Thinking…", the existing alert cards (`KH.ai.cardEl`) for `treat_low` and `get_help_now`, "From the app" under every
  answer with `numbers`, a plain notice for `withheld`, `unfinished` and `error`, "New conversation", the consent sheet on
  first use (`KH.ai.withConsent('chat', …)`, with "What will be sent?"), and the line "Answers come from an AI model; every
  number is the app's own. Not medical advice." The last 20 messages are sent each time; nothing is stored in the browser.
  A question that was not answered (consent declined, 429, 503) goes back into the box, before anything typed while it
  waited (`tests/js/ask_late_reply.test.mjs`). Demo and preview: the tab shows a
  note that the chat works in the installed app with an AI provider, and no input (no mock answers).
  Saving (part C, the self-contained section "Saving from the chat" of `ask.js`): the trust line `#ask-trust`, the confirm card
  (`pending_save`: Save as eaten / Save as planned / Cancel), the saved card with Undo, and the app's questions; Save, import and
  Undo use only `KH.ai.api` (`logBatch`, `createMeal`, `importUsda`, `deleteEntry`, `deleteMeal`: the app's normal routes), so the page
  has no URL of its own. The warning sheet `#sheet-ai-trust` is `KH.ai.confirmTrust`.
  `tests/test_ask_ui.py` checks the shell, the CSP rules and these behaviours.

### Parity (demo/preview mode)

The `ai.*` keys are in `tests/data/settings_vectors.json` and `js/engine/settings.js`. Demo mode never
calls a provider: `js/mock/ai.js` answers like a server with AI off (`GET /api/me/ai` → `enabled: false`;
every `/api/ai/*` (`/api/ai/chat` and `/api/ai/transcribe` too) and `/api/vision/*` route 404), and Settings → AI ideas says AI runs in the installed
app. `ai.chat_enabled`, `ai.voice_enabled` and the seven `ai.route.*` keys are registry keys like the others (vectors and twin; the demo's `GET /api/me/ai` has `routing: null`). The Ask screen and the routing table have no twin: the demo shows its note, and no microphone or read-aloud switch. The lab report reader has no twin either: in the demo `/api/ai/read-lab-report` answers `404` like every AI route and the card is not shown.

## M3: the handbook at `/learn`

Built in M3 (handbook integration) from note 08 §4.6–§4.8, §4.10 and §4.11. **`/learn` is live**: the
image builds the handbook and the app serves it. Code: `app/handbook.py`, `HANDBOOK_DIR` and
`HANDBOOK_PUBLIC_URL` in `app/config.py`, path policies in `app/security.py`, the `handbook` stage of both
Containerfiles, `js/learn.js`. People-facing: `handbook/docs/app/index.md`,
`handbook/docs/self-hosting/configuration.md`; operators: `docs/deployment.md` (Configuration),
`docs/security.md` ("The handbook at `/learn`").

### Serving

* `HANDBOOK_DIR`: `/app/learn` in the image, `<repo>/handbook/site` from source (`load_settings`);
  `Settings` built in code default to `None` (no handbook), so tests stay hermetic. The site is served
  only when `HANDBOOK_DIR/index.html` exists, else `/learn` is 404 (and nothing else changes).
* Mounted before `/` (`handbook.mount`): `StaticFiles(html=True)`, read-only, `GET`/`HEAD` only;
  `/learn` → `308 /learn/`; a directory serves its `index.html` (missing slash: 307); an unknown path
  serves the site's `404.html` with status 404; never a directory listing; `..`, encoded separators,
  absolute paths and symlinks that leave `HANDBOOK_DIR` → 404.
* **Public**: no sign-in, like the app shell (static, no personal data; note 07 §4.10).
* Cache: `assets/**/<name>.<8 hex>.min.(js|css)` → `public, max-age=31536000, immutable`; everything
  else under `/learn` → `no-cache` (ETag revalidation); `.gz` files are labelled `application/gzip`.
* **CSP for `/learn` only** (`handbook_csp`; `security.install(path_policies=…)` applies it to `/learn`
  and `/learn/*`, the app's policy stays unchanged everywhere else, `upgrade-insecure-requests` is added
  over HTTPS as for the app, every other header is the same):
  `default-src 'self'; script-src 'self' 'sha256-…'×N; style-src 'self'; img-src 'self' data:; font-src
  'self'; connect-src 'self'; worker-src 'self'; manifest-src 'self'; object-src 'none'; base-uri 'none';
  form-action 'self'; frame-ancestors 'none'`. No Trusted Types, never `'unsafe-inline'`. The hashes
  are computed once at start-up from every inline script (no `src`; JavaScript, module, importmap or
  speculationrules type) of every HTML file the mount can serve, after line-break normalisation.
  More than 64 distinct scripts, or a page that is not UTF-8: the handbook is not served, an ERROR names
  the reason, the app starts normally. `python -m app.handbook csp [DIR]` prints the policy (for
  operators serving the handbook from its own host name).
* The service worker answers `/learn` network-first (v0.3.1): every plain 200 answer from this server (a page or
  a file it loads; never a redirect, another origin or a partial answer) is copied into `kdl-learn-<version>`,
  and when the network fails that copy is served (pages match without the query string, so a search result's
  `?h=` link opens the saved page). A page never opened on the device answers offline with a short 503 note made
  by the worker (`learnOffline`: no script or style, CSP `default-src 'none'`). The handbook is static and the
  same for everyone, so nothing personal enters the cache; a new release starts with an empty copy (activate
  removes old `kdl-` caches), **Clear offline data on this device** removes it, signing out keeps it.
  `tests/test_learn_offline.py` runs the real worker in Node; `tools/e2e/learn.py` step 7 checks it in Chromium
  with the server stopped.

### `GET /api/handbook` (signed in)

```json
{"available": true,                   // this server serves the built handbook at /learn/
 "url": "/learn/",                    // where Learn links go: "/learn/", HANDBOOK_PUBLIC_URL, or null (hide them)
 "public_url": null,                  // HANDBOOK_PUBLIC_URL (http(s), normalised to end with "/"), for Settings → About
 "links": {"nutrients": {"potassium_mg": {"path": "eat/potassium/", "title": "Potassium"}, …},
           "flags": {"phosphate_additive": {…}, "avoid_ckd": {…}, "high_gi": {…}, "hypo_treatment": {…}, "potassium_additive": {…}},
           "pages": {"home": {"path": "", …}, "targets": {…}, "first_setup": {…}, "get_help_now": {…}, "blood_potassium": {…}, "treating_a_low": {…}}},
 "pages": null}                       // general edition: every page its short handbook has, {path: title}
```

`links` is `app/handbook.py` `LINKS`, built from `app/guidance/topics.py` (`TOPIC_PAGES`,
`NUTRIENT_TOPIC`: the one slug table). The general edition (Feed Me) has a short handbook instead:
`GENERAL_PAGES` lists its pages, `links` keeps only those, and `href()` answers `null` for any other page, so a
link to a kidney page is left out. **Get help now** and **Treating a low** are always in it. Paths are relative to `url` and end with `/`. Demo mode
(`js/mock/handbook.js`): `available: false, url: null` (no Learn links in the preview).

### Frontend (`js/learn.js`, `KH.learn`)

* `load()` (once per signed-in page, with the profile; never throws), `href(path)` (a table path or a
  server URL `/learn/…` → the href for this server, or `null`: no handbook, or not a handbook path),
  `link(group, key)` and `forWarning({nutrient, flag})` (an `<a>` "Learn: <page title>" or `null`),
  `info()`, `available()`, `publicUrl()`.
* The header entry `#learn-link` (book icon, accessible name "Learn") and Settings → About & privacy
  open the handbook **in the same window** (the handbook's "Back to the food log" returns to `/`).
  Links inside warnings (`KH.ui.renderWarnings`), Today's alerts and projected alerts, and the
  suggested-target notes open in a **new tab** ("opens in a new tab" for screen readers), so an entry
  being typed is not lost.
* **Rule for every view:** link into the handbook only through `KH.learn` (server texts carry
  `/learn/<path>/` URLs from `topics.py`; pass them to `KH.learn.href`). `tests/test_learn_links.py`
  scans `app/static` and every Python module for `/learn/…` links, adds `TOPIC_PAGES` and `LINKS`, and
  fails unless each resolves to a page in `handbook/docs` (and, in CI's handbook job, in the built site),
  anchors included.

### Menu days in the app (add this day to my plan, v0.4)

Note 08 §4.10 ("Idea for v0.4"). Every generated menu day in the handbook ends with a plain link that opens the app
at a confirmation sheet for that day. Nothing is saved until the person presses **Add to plan**.

**The link (the contract between `scripts/build_handbook.py` and `js/engine/menu_link.js`):**

```text
<app address>#plan-menu?items=b173905x1,b167755x0.5,l170187x1,d171267x2,s173944x0.6667
```

* One entry per food: `<meal><fdc_id>x<servings>`, entries separated by `,`. `<meal>` is one letter: `b` breakfast,
  `l` lunch, `d` dinner, `s` snack (all snack blocks of a day are `s`). `<fdc_id>` is the USDA number of a **built-in**
  food (`data/foods.json`, which is what `menus.yml` already uses); `<servings>` is a number of servings of the food's
  own `serving_desc`, above 0, at most 1000 (`MAX_SERVINGS`), up to 4 decimals (`0.6667`), without a sign, exponent or
  leading dot. The link is in the URL **fragment**, so the browser never sends it to any server, and it carries no
  name, date, unit, nutrient or total: the app looks each food up and works out every number itself.
* Limits: at most 40 entries (`MAX_LOG_BATCH`, so one confirmation is one batch), at most 1500 characters in all,
  only `[A-Za-z0-9.,_-]` after `items=`, exactly one parameter. The build fails a menu day that does not fit (more than
  40 foods, the same food twice for one meal, servings the link cannot carry), so a generated link is always readable.
* The reader refuses the **whole link** (the sheet says why, no Add button) when it is too long, has another
  character or parameter, has no entry or more than 40; it **skips one entry** (listed under "Not added" with the
  reason) for an unknown meal letter, an amount outside the limits, an empty entry, the same meal and food twice (the
  first is kept), or a food number that is not a built-in food of this server.

**Handbook side.** `menu_plan_paragraph()` writes the link as one raw HTML paragraph under each day's table
(`<p class="kh-plan-day"><a class="kh-plan-link" href="@KH_APP@#plan-menu?items=…">Add this day to my plan</a> …`; raw
HTML so MkDocs does not read the hash as a page anchor). The committed pages hold the placeholder `@KH_APP@`; the
MkDocs hook `handbook/tools/menu_links.py` (`hooks:` in `mkdocs.yml`, inherited by `mkdocs.pages.yml`) replaces it at
build time: with `extra.app_link` (the image build, `HANDBOOK_APP_LINK=/`) the link is `/#plan-menu?items=…`, the same
origin as the app that serves `/learn/`; else with `extra.demo_link` (the Pages build) a path relative to the page,
`../../../demo/#plan-menu?items=…`, with the text "Try this day in the app's demo"; with neither the paragraph is
dropped. No script runs on the handbook side (`/learn` is served under a hash-only CSP) and the handbook never sees the
app's session. `handbook/tools/check_links.py` skips a fragment that holds `?` (an app route, not a page anchor).

**App side.** No new server route and no schema change: the reader runs in the browser and resolves through existing
routes.

1. `js/engine/menu_link.js` (`KH.menuLink`, pure, no DOM) parses the hash strictly, `resolve()` matches the entries with
   `GET /api/foods/builtin` (the same list for everyone: `source` must be `builtin`, so a custom food, a food another
   person scanned or imported, a hidden food or a row id of the app never resolves, and its name is never looked up or
   shown), and `batchEntries()` builds the body of `POST /api/log/batch`.
2. `js/views/menuplan.js` shows `#sheet-menuplan`: each food with the app's own name, rating, serving text and
   nutrients, grouped by meal with a tick box; the date (default tomorrow, or the first of the next 14 days with
   nothing logged or planned, from `GET /api/log/range`); the menu's own totals; the day's projected totals (the server's
   `projected_status` for that date plus the ticked foods, from `GET /api/log`) with the same near / over lines as the
   other planning sheets (`impactOn`, `statusLevel`, `overAt`). A food that treats a low is planned like any food
   and gets no wording of its own; it is left out of a meal's carbohydrate line, as for every entry.
3. Only **Add to plan** writes: `POST /api/log/batch` with the ticked foods as `status: "planned"` on the chosen date,
   through the normal request wrapper (`X-Requested-With`, session cookie, re-authentication prompt). One `client_id`
   per food is made when the sheet opens, so a second press or a retry after a lost answer adds nothing twice (the
   batch answers 200 with every item `existing`).
   While the batch is pending, its date and tick boxes freeze. Close stays available. Reopening a menu keeps its new
   choices editable, but Add waits for the earlier write to finish. Only the opening that submitted may close, clear
   its rows or navigate on success; an earlier failure is said without putting its error on a new draft. Closing also
   cancels pending opening/day reads, so an old reply cannot reopen the sheet or fill its totals.
4. **Signed out:** the link is taken out of the address bar into a variable in memory at page load (`takeLink()`), never
   into any storage, so the sign-in screens, which rewrite the address, do not lose it and the list does not stay in the
   history. `main.js start()` (first start after sign-in) and `auth.js enterApp` (signing in again on an open page) call
   `KH.menuPlan.openPending()`. A page reload, an outside sign-in page (proxy or single sign-on) or another person
   signing in on the same page forgets it: open the link again. A session that ended while the sheet was loading the
   food list sends the person to the sign-in screen; open the link again.
5. **Demo:** the mock API answers `GET /api/foods/builtin` and `POST /api/log/batch`, so the sheet works in the
   preview; the Pages demo has the whole food list (the `?mock=1` page of a live server has 24 foods, so most foods are
   listed as not added there).

Tests: `tests/data/menu_link_vectors.json` (`node tests/js/run_vectors.mjs`, section "menu link");
`tests/test_menu_plan.py` (every generated day has its link and it says what `menus.yml` says; the reader run over all
42 links against the real `GET /api/foods/builtin` of the shipped list resolves every food; a tampered link; the batch
creates planned entries and a second post adds nothing; the hook's three modes; no inline script; the view writes only
from its submit handler and keeps the list in memory); `tools/e2e/menuplan.py` (Chromium, by hand).

### Build, CI and publishing

* Image: a throw-away `handbook` stage (same base as the builder) installs `handbook/requirements.lock`
  (`--require-hashes --only-binary=:all: --no-deps`), runs `mkdocs build --strict -d /out/learn` with
  `HANDBOOK_SITE_URL=http://localhost/learn/` and `HANDBOOK_APP_LINK=/`, drops `*.map`; the runtime copies
  only `/out/learn` to `/app/learn` (root-owned, `go=rX`). Licence label: `PolyForm-Noncommercial-1.0.0
  AND CC-BY-NC-SA-4.0`. The container smoke test fetches `/learn/` (CSP, 404 page, immutable bundle).
* CI job `handbook` (the image jobs need it): `build_handbook.py --check`, the strict build, the link
  checker, `tests/test_handbook_content.py`, `tests/test_learn_links.py` against the built site, and
  `tools/e2e/learn.py` (real app + built site in the runner's Chrome at 375×812 and 1280×800; fails on
  any CSP/Trusted Types violation, page or console error, failed or outside request). `handbook-zensical`
  is an allowed-to-fail canary. `handbook-pages.yml` publishes to GitHub Pages only when the repository
  variable `HANDBOOK_PAGES` is `true`; `handbook-links.yml` checks external links weekly.
* Docs: `docs/deployment.md`, `docs/security.md`, `docs/https.md` and `SECURITY.md` hold the commands;
  `handbook/docs/self-hosting/` explains and links to their sections (`tests/test_deploy.py` checks the
  anchors and that those pages carry no shell blocks). `docs/diet-guide.md` is a pointer to
  `/learn/eat/` with a map from its old sections to the handbook pages.

## Symptoms log (schema step 15)

Was the ROADMAP item "Symptoms log" (done 2026-10-15, so no longer listed there). A person records a symptom with a date and a severity; Today and Trends show it and the export
holds it. **The app records and shows. It never suggests a cause, a treatment or a dose**; the one thing it adds is a
pointer to the handbook for the symptoms that page lists as warning signs. Code: `app/symptoms.py` (router, tables, row
shape), the `Symptom*` models in `app/models.py`, `app/migrations/m015_symptoms.py`.

### The Journal (2026-12-19)

The Today card is called **Journal**. It keeps the same rows: a symptom is one kind of entry, next to `note` (text only;
a note needs text and its severity is stored as 1 with an empty `severity_label`), `mood`, `energy` and `sleep` (three
levels, 3 the best, words from `app.symptoms.level_label`). No table change: the key has no CHECK. Journal kinds never
carry a red flag, and `KH.symptomRules.summarise` leaves them out, so the Trends list and the visit summary show
symptoms only. The JS twin (`engine/symptoms.js`: `JOURNAL_KINDS`, `isJournal`, `levelLabel`) is checked by
`tests/data/symptoms_vectors.json`.

### Table `symptoms` (schema step 15, `m015_symptoms.py`)

`symptoms (id, user_id → users ON DELETE CASCADE, date TEXT 'YYYY-MM-DD', symptom TEXT, label TEXT '' (≤ 60), severity
INTEGER 1..3, note TEXT '' (≤ 300), created_at)` with index `symptoms_user_date (user_id, date, id)`. There is **no CHECK
on the symptom key**: a later key must not need a table rebuild (steps 12 and 14 had to); the API validates it, and a row
with a key this version does not know is kept, left out of the lists and included in the export. The table checks what
never changes (severity 1 to 3, the lengths, a 10-character date). Deleting an account deletes its symptoms.

### Routes (`/api/symptoms`; every one `current_user`, scoped by `user.id`, not yours is 404, CSRF header on writes)

| Route | Answer |
|---|---|
| `GET /api/symptoms?start=&end=` | `{symptoms: [SymptomOut]}` oldest day first, then entry order; `start` and `end` (`YYYY-MM-DD`) are required, at most 366 days (the log's range rules and messages) |
| `POST /api/symptoms` `SymptomCreate` | 201 `SymptomOut` |
| `PUT /api/symptoms/{id}` `SymptomCreate` | 200 `SymptomOut`: replaces the editable fields, keeps `created_at`; the body is checked before the id is looked up |
| `DELETE /api/symptoms/{id}` | 204 |

`SymptomCreate` (`extra="forbid"`, strings stripped): `date` (not in the future with a day of time-zone slack, 1900 or
later: `validate_past_date`), `symptom` (`swelling`, `itching`, `tiredness`, `cramps`, `nausea`, `breathlessness`,
`poor_appetite`, `other`, and the Journal kinds `note`, `mood`, `energy`, `sleep`), `severity` (1 mild, 2 moderate, 3 severe;
for mood and energy 1 Low, 2 OK, 3 Good, for sleep 1 Poor, 2 OK, 3 Good: `LEVEL_LABELS`), `label` (≤ 60 characters, one line of plain text;
**required for `other`, refused for every other symptom**) and `note` (≤ 300 characters, plain text: control characters
refused, tab, newline and carriage return allowed). A `null` label or note is empty. One person holds at most 30
symptoms per date (`MAX_SYMPTOMS_PER_DAY`, a bound on storage, not a clinical number; a 31st, or a move into a full day,
is a 400). Creates and moves hold a write lock while checking that date's capacity and saving, including overlapping requests.
`SymptomOut`: `{id, date, symptom, label, name, severity, severity_label, note, created_at, red_flag}`; `name` is
"Swelling" or, for `other`, the label; `severity_label` is `Mild`, `Moderate` or `Severe`.

### Red flags (what the app says, and where it comes from)

`red_flag` is `null` except for the symptoms that `handbook/docs/get-help-now.md` sorts as warning signs, where it is
`{level, text, href: "/learn/get-help-now/", link_text: "Get help now", prominent}` (`prominent`: severity 3). The table
is `app.symptoms.RED_FLAGS`, and each line is built only from phrases copied from the page:

| Symptom | Page group (`level`) | Quoted from the page |
|---|---|---|
| `breathlessness` | "Call 911 now" (`emergency`) | "Severe breathlessness"; "sudden breathlessness or fainting with no clear cause" |
| `swelling` | "Call your care team today" (`today`) | "new swelling of the legs, ankles or face" |

Itching, tiredness, cramps, nausea and poor appetite are under "Mention at your next visit" on that page and carry no
`red_flag`; `other` never does (the app does not read a person's own words). `tests/test_symptoms.py` reads the page and
fails when a quoted phrase is no longer under its heading, when a symptom outside the table appears under a warning
heading, and when a line names a cause, a treatment or a dose. The people-facing wording is in
`handbook/docs/app/reports-for-your-team.md` ("Symptoms you write down"). Changing the list needs the clinical review
that `handbook/REVIEW.md` tracks for the page itself.

### Where it shows

* **Today** (`js/views/symptoms.js`, `KH.symptoms.today(date)`): a compact **Symptoms** card under Daily status: the
  day's entries (name, severity word, note, **Edit**, **Delete** asking in the page), **Add** opening the bottom sheet
  `#sheet-symptom` (symptom, a name for `other`, severity with nothing chosen at first, date, optional note; nothing is
  saved until **Save**; choosing a red-flag symptom shows the handbook's line in the sheet). A severe red flag is a block
  that stands out and is listed first; the handbook link is `KH.learn.href(red_flag.href)` (no handbook, no link; the line
  stays), opening in a new tab so a sheet in use is not lost. Days after today cannot be added to. Symptoms are not
  queued offline: a save needs the server and the card says so when it cannot load.
  Changing the date clears the Symptoms card before waiting. The loading message cannot retain
  another day's entries or handbook blocks; failures offer **Try again**, including handled
  sign-in failures. Late replies and errors cannot replace the newest day's card.
  Each sheet opening owns its pending save/error. Submitted fields freeze while Close/Cancel remain usable; a submitted
  write may finish after closing. Reopening gives an editable draft whose Save waits for that earlier write. A late reply
  cannot close or overwrite the newer draft; successful writes refresh the current day's actual entries.
  The Symptoms read starts at the beginning of Today loading, independently of the food request;
  rendering food or its error does not restart that read.
* **Trends** (`KH.symptoms.trends(start, end)`): one row per symptom (an `other` per label) with the number of days, the
  worst severity, a strip of marks over the period (decoration, `aria-hidden`; a mark's height is the severity), the dates
  written out with their severity, and the same handbook line. No chart library.
* **Export and import**: `export.json` → `symptoms` and `symptoms.csv` (formula-escaped); the import
  (`ImportSymptom`, `app/data_import.py`) checks every record like `POST /api/symptoms`, never uses the id in the file,
  counts `symptoms` in the report, treats an account with symptoms as having data (409 without `merge=1`), leaves out a
  symptom with the same date, name, severity and note that is already there, and skips (and lists) one beyond 30 on a day.
* **Privacy**: never logged; never read by `app/ai/`, `app/mcp/`, `app/guidance/` or `app/vision.py` (a test greps
  them), so no AI provider and no assistant ever receives a symptom. A later feature that wants to must change
  `docs/privacy.md` first. In the isolation matrix (`tests/test_isolation_v03.py`).

### Parity (demo/preview mode)

`js/engine/symptoms.js` (`KH.symptomRules`) and the demo routes `js/mock/symptoms.js` are checked against
`tests/data/symptoms_vectors.json`, generated by `tests/data/gen_symptoms_vectors.py` from the server itself: the tables,
rows in their API shape, and **one request script run against a fresh server and a fresh demo** (every route, every
refusal and its exact text, the 30-a-day limit, ids that pydantic reads as numbers, and `{{today:N}}` dates for the
"not in the future" boundary), then the Trends grouping (hand-written: only the browser draws it). `node
tests/js/run_vectors.mjs` replays them (`tests/js/demo_loader.mjs` loads the whole demo); `tests/test_symptoms_vectors.py`
fails when the file is stale. The demo has no sample symptoms: its ids start at 1 so the request script replays on it unchanged.
fails when the file is stale. `python tools/e2e/symptoms.py` drives the screens in Chromium (375 px light, 1280 px dark,
the demo): no sideways scroll, no console error, no request to another host.

## Weight and blood pressure (schema step 18)

Design note: `docs/dev/research/10-weight-and-blood-pressure.md` (the facts F1 to F7 each number traces to, the decisions Q1 to Q8). **Part A is the server, the
demo's twin, the settings, the export and import and the handbook's two lines; Part B (below, "Where it shows") is the screens: the Today card and its sheets, the
Trends charts, the Settings section, the Profile helpers, the visit prep section and the handbook page;** Part C the import from the iPhone Health app
(`export.xml`). A person records a weight (when it was taken: morning, before or after dialysis, other) and a blood pressure reading (top and bottom
number, optional pulse); the app records and shows, works out a few plain numbers, and points to the handbook when a number is past a limit. **It never
suggests a weight-gain alarm, a blood pressure goal or a dry weight (those are the care team's, entered in Settings), and says nothing about a cause, a
treatment or a medicine.** Code: `app/body.py` (router, pure functions, the handbook's words), the `Weight*`, `BloodPressure*` and `Body*` models in
`app/models.py`, `app/migrations/m018_body_measurements.py`. A guide for people who run or change the code: `docs/body.md`.

### Tables (schema step 18, `m018_body_measurements.py`)

`weights (id AUTOINCREMENT, user_id → users ON DELETE CASCADE, date 'YYYY-MM-DD', time 'HH:MM' or NULL, kg REAL (kilograms, two decimals), context TEXT, note
TEXT, source TEXT 'manual', source_key TEXT or NULL, created_at, updated_at)` and `blood_pressures (…, systolic INTEGER, diastolic INTEGER, pulse INTEGER or
NULL, context, note, source, source_key, created_at, updated_at)` (and, from schema step 19, `api_token_id → api_tokens ON DELETE SET NULL`: the device token
that sent the row, NULL otherwise), each with the index `(user_id, date)` and a **unique index `(user_id, source_key)
WHERE source_key IS NOT NULL`** (the key an import de-duplicates on; NULL for a typed row). `weights.context` is `morning`, `before_dialysis`,
`after_dialysis` or `other`; `blood_pressures.context` also has `evening`; `source` is `manual`, `apple_health`, `import` or `shortcut` (a phone shortcut's device token). **No `CHECK`** beyond `NOT NULL`:
the lists and the ranges live in the models (a later context or source must not need a table rebuild), and a row with a value this version does not know is
kept, left out of the lists and the summary, and included in the export. The unit the person types and sees (`user.units.weight`) is display and entry
only: storage is kilograms. The note is stored as text (`''`, never NULL).

### Routes (`/api/body`; every one `current_user`, scoped by `user.id`, not yours is 404, CSRF header on writes)

| Route | Answer |
|---|---|
| `GET /api/body/weights?start=&end=` | `{weights: [WeightOut]}` oldest day first, then by time (a row with no time last), then id; `start` and `end` required, at most 366 days (the log's range rules and messages) |
| `POST /api/body/weights` `WeightCreate` | 201 `WeightOut` (`source: manual`) |
| `PUT /api/body/weights/{id}` `WeightCreate` | 200 `WeightOut`: replaces the editable fields; the row becomes `manual`, leaves its device token (`api_token_id` NULL, so "Delete what it sent" never removes what the person edited) and keeps `created_at` and its `source_key` (so a second import does not bring the old value back); the body is checked before the id is looked up |
| `DELETE /api/body/weights/{id}` | 204 |
| `POST /api/body/weights/batch` `{rows: [WeightBatchRow]}` | 200 `{added, skipped}`: 1 to 1,000 rows, each the `WeightCreate` fields plus `source` (`apple_health` or `import`, default `import`) and a `source_key` (1 to 64 characters, one line); **the whole request is checked first and refused, writing nothing, on the first row that is not valid** (`400 "rows.3.kg: Input should be …; rows.3.context: …"`: all of that row's problems) or would be the 21st weight of its day (`rows.N: too many weights for one day (max 20)`); rows whose `source_key` the person has, rows that are **the same reading** as one the person has from any source but `manual` (the same date, `HH:MM` and kilograms; for a reading the same two numbers; a row with no time never matches), and repeats inside the request, are skipped and counted |
| `GET`, `POST`, `PUT`, `DELETE /api/body/blood-pressure…` | the same for readings: `{readings: [BloodPressureOut]}`, `BloodPressureCreate`, `POST /api/body/blood-pressure/batch` (the 31st reading of a day is the limit) |
| `GET /api/body/summary?date=` | `BodySummary` (below) |

`WeightCreate` (`extra="forbid"`, strings stripped): `date` (not in the future with a day of time-zone slack, 1900 or later: `validate_past_date`), `time`
(optional, `HH:MM` 00:00 to 23:59; blank or null is no time), `kg` (20 to 400), `context`, `note` (≤ 200 characters, plain text: control characters refused, tab,
newline and carriage return allowed; null is empty). `BloodPressureCreate`: the same `date`, `time`, `context` (five values) and `note`, `systolic` (50 to
300), `diastolic` (20 to 200), **`systolic > diastolic`** (a model rule: `400 "systolic must be greater than diastolic"`) and an optional `pulse` (20 to
250). **The ranges are the project's own plausibility choice** (they keep a typing error out of the log), not clinical numbers (note 10 §3); `kg` is the
profile's `weight_6_months_ago_kg` range. One person holds at most 20 weights and 30 readings per date (`MAX_WEIGHTS_PER_DAY`, `MAX_READINGS_PER_DAY`:
bounds on storage; a 21st / 31st, or a move into a full day, is a 400). Creates, moves and batch imports take a write lock before
checking capacity or existing import keys/measurement marks, so overlapping requests see each other's committed rows.
`kg` is stored rounded half up to 0.01. `WeightOut`: `{id, date, time, kg, context,
note, source, via, created_at, updated_at}` (`via` is the name of the device token that sent a `shortcut` row, else `null`; read with a `LEFT JOIN` on the row's token and owner);
`BloodPressureOut` adds `systolic`, `diastolic`, `pulse` and **`flag`**. `source_key` is internal (it is in the export).
The two batch routes share one limit, `body_batch`: **60 requests an hour per person** (`app/auth/ratelimit.py`; 60,000 rows an hour, room for years of daily
weights; the project's own number) and keep the default 1 MiB body limit.

### What the app works out (pure functions in `app/body.py`; the browser twin is `js/engine/body.js`)

* **Units.** `kg = lb × 0.45359237` (exactly: the international pound, NIST SP 811), stored rounded half up to 0.01 kg (`round_kg`, `lb_to_kg`); shown in the
  person's unit to one decimal, **half up** (`shown_weight`, `format_weight`: 154.25 lb shows 154.3, where Python's `round()` would give 154.2), through
  `nutrients._half_up` and `KH.rules.halfUp`, the project's pair.
* **Weight gain against the alarm** (`weight_alarm_check`; only with an alarm number): `between_sessions` (hemodialysis) compares the latest weight with the
  latest `after_dialysis` weight **before it** dated in the 7 days before (the same day counts when it is earlier in time); without one, with the profile's dry
  weight ("Compared with your dry weight in Profile"; used **only while `dialysis` is `hemodialysis`**, because only then is the profile weight a dry weight);
  without either, "Add a weight after a session to compare". `days` compares with the latest weight **with the same context** dated on or before the
  latest date minus `days`, looking back at most `2 × days` days; without one, "Not enough weights to compare yet". The gain is the difference rounded to
  0.01 kg and is **over the alarm only when it is more than** `amount_kg` (strictly). The answer names the two weights (`reference`, `message`).
* **Blood pressure week** (`blood_pressure_week`): the readings dated the day and the 6 days before it; count, the mean top and bottom number (each rounded
  half up to a whole number) and whether a mean is **at or above** the person's goal number ("under 130/80": 130 is not under) per number (`above`) and
  together (`above_goal`). Fewer than 3 readings: the means with `few: true` and no verdict.
* **Six-month change** (`six_month_change`; visit prep and the Profile helper in Part B): the latest weight against the weight dated closest to 182 days
  before it, within ±30 days (a tie goes to the earlier day, then to the later weight of that day): kg and percent (one decimal). No alert (GLIM's 5 % rule
  reads it only if the person copies it into Profile).
* **`GET /api/body/summary?date=`** (`summarise`): `{date, units, weight: {latest, previous, gain: {kg, since} | null, alarm | null}, bp: {latest, week: {count,
  systolic, diastolic, above_goal, above, few}, goal: {systolic, diastolic}, flagged_today}}`. `latest` is the last row dated on or before `date`;
  `alarm` is null with no alarm number (`status` is `compared` or `no_reference`); `flagged_today` is the latest flagged reading dated exactly `date`.
  The server reads the newest 400 weights and 250 readings on or before the date (enough for the widest window).

### Settings (registered in `app/settings_registry.py`)

`user.units.weight` (`user_default`, `kg` or `lb`, default `lb`), `user.units.height` (`user_default`, `ft_in` or `cm`, default `ft_in`,
env `HEIGHT_UNITS`: Profile's height in feet and inches, or in centimetres; the profile's `height_cm` is stored as before, see *Height units*
below), `body.weight_alarm` (`user`; `{amount_kg: 0.2 to 10 or null, over: "between_sessions" |
"days", days: 1 to 7}`, default `{null, "days", 1}`) and `body.bp_goal` (`user`; `{systolic: 80 to 200 or null, diastolic: 40 to 130 or null}`, default both
null; **the top number must be above the bottom one** when both are set). There is **no default alarm and no default goal**: the right numbers are the
care team's (note 10 §2 and F3: KDIGO's 120 is for standardized office readings). They are in the export's `settings` and carried over by an import with
`replace_profile`. The unit's default for everyone is in Admin → Server settings → Default for everyone. The browser twin is `js/engine/settings.js` (a `num`
type for the float, `nullable` fields), checked by `tests/data/settings_vectors.json`.

### Height units (`user.units.height`)

The profile stores `height_cm` as before; the setting changes only Profile → About you. With `ft_in` (the default) Profile shows a
fieldset "Height" with two boxes, `#pf-height-ft` (3–8) and `#pf-height-in` (0–11.5, step 0.5); with `cm`, the old `#pf-height` box
(the other is hidden). `KH.bodyRules` (`js/engine/body.js`) converts: `feetInchesToCm` uses 1 in = 2.54 cm exactly and rounds half up
to 0.5 cm, the box's step; `cmToFeetInches` rounds to the nearest 0.5 in and carries 12 in to the next foot, so every height the
boxes take comes back the same. A height the person did not touch keeps the saved centimetres (`readHeightCm` in `js/views/profile.js`),
so showing it in feet and inches never changes it or counts as an unsaved change. Profile reads the unit from `GET /api/me/settings`
when it opens; Settings → Preferences → *Units for height* saves it and calls `KH.views.profile.setHeightUnit`, which shows the same
height, typed or saved, in the new unit. The first-sync card in Settings shows the height in the person's unit. There is no server
twin: the server never converts a height. Tests: `tests/js/height_units.test.mjs`, `tests/test_height_units.py`.

### Weight units in Profile (`user.units.weight`)

Profile's two weight boxes, `#pf-weight` and `#pf-weight-6mo`, use the same setting as the weight log (`kg` or `lb`, default `lb`). The
profile stores `weight_kg` and `weight_6_months_ago_kg` in kilograms as before; there is no API or schema change. The labels say the
unit ("Weight (lb)", "Dry weight (lb, after dialysis)", "Weight 6 months ago (lb)"). In pounds the boxes take 44.1–661.3 and
44.1–881.8 (the kilogram ranges 20–300 and 20–400, low end rounded up, high end down), step 0.1. `KH.bodyRules` converts:
`weightBoxText` shows a saved weight in pounds to 0.1, half up (in kilograms as saved); `weightBoxKg` turns typed pounds into kilograms
with 1 lb = 0.45359237 kg exactly and keeps 0.01 kg, as every logged weight is (`lbToKg`), so every weight typed to 0.1 lb shows the
same again; `weightBoxRange` gives the range. A box the person did not touch keeps the saved kilograms (`readWeightKg` in
`js/views/profile.js`), so showing a weight in pounds never changes it or counts as an unsaved change. **Use this** under a box keeps
the log's own kilograms, and the log lines say the weight in the box's unit. Profile reads the unit from `GET /api/me/settings` when it
opens; Settings → Weight and blood pressure (`js/views/body.js`) calls `KH.views.profile.setWeightUnit` when it reads or saves the unit.
The first-sync card in Settings shows both weights in the person's unit (the kilograms when two weights round the same). The iPhone app
with no server answers `/api/me/settings` from the same registry twin. Tests: `tests/js/weight_units.test.mjs`,
`tests/test_profile_weight_units.py`; `tools/e2e/profile_reliability.py` walks it in Chromium.

### The handbook's words (what the app says, and where it comes from)

A weight over the alarm carries `flag` in the summary's `alarm`; a reading with a top number of 180 or more **or** a bottom number of 120 or more carries `flag`
(NHLBI's "180/120", read as either number: the project's cautious choice, an open item in `handbook/REVIEW.md`). A flag is `{level, text, href:
"/learn/get-help-now/", link_text: "Get help now", prominent}`; the table is `app.body.RED_FLAGS`, each line built only from phrases copied from the page:

| Flag | Page group (`level`) | Quoted from the page | `prominent` |
|---|---|---|---|
| weight over the alarm | "Call your care team today" (`today`) | "weight gain above the alarm number your team gave you" | no (the person set the number) |
| blood pressure at 180 or 120 | both; `level` is `emergency` | "A blood pressure of 180/120 or higher that is still that high when you check again after resting 5 minutes" (today); "A blood pressure of 180/120 or higher with a sudden severe headache, trouble breathing, sudden severe pain in the chest, belly or back, numbness or weakness, a sudden change in vision or problems talking" (911) | yes; the 911 quote comes first, then, without those signs, rest 5 minutes and measure again |

Part A added the two blood pressure lines to `handbook/docs/get-help-now.md` (source `NHLBI-BPS`, read 2026-10-22; the page's clause about a medicine or a
dose change is deliberately not repeated), to the shared wallet card and to `handbook/REVIEW.md` for the clinician review. `tests/test_body.py` reads the page
and fails when a quoted phrase is no longer under its heading, and when a line names a cause, a treatment or a dose.

### Where it shows (Part B)

Every screen reads and writes only the routes above (no new route, no table, no migration); the pure parts are `js/engine/body_ui.js` (`KH.bodyUi`: what
a person types and how it is worded, the chart scales, the table rows) and, for the visit prep page, `js/engine/visitprep.js`.

* **Today** (`js/views/body.js`, `KH.body.today(date)`, called by `today.js`): a **Weight and blood pressure** card under Symptoms with the day's weights and
  readings (**Edit**, **Delete** asking in the page), **Add weight** and **Add blood pressure** opening the bottom sheets `#sheet-weight` and `#sheet-bp`
  (nothing is saved until **Save**; a refusal keeps what was typed). A **very high reading is the first block of the card and prominent**: the block draws the
  server's `flag.text` as it is (the 911 line first, a link to Get help now through `KH.learn.href`, no handbook means no link and the words stay), headed
  "Reading 185/95 at 7:10 PM"; the same block shows **in the sheet before Save** from the twin (`KH.bodyRules.bpFlag`). Under it the **alarm line** (from
  `summary.weight.alarm`: "Weight up 1.8 lb. Over your alarm. Your alarm: more than 2.2 lb in 1 day.", the latest weight and the server's `message` that names the
  weight compared, and for a weight over the alarm the handbook's weight line, not prominent) and the **goal line** (the goal as the care team gave it and
  the server's 7-day average against it). With neither set, a line says where to enter them. Days after today cannot be added to; the card needs the
  connection and says so (a save offline says "need a connection to your server ... Nothing was saved" in the sheet).
  Changing the date clears the card and its summary immediately, including old alarm/goal lines.
  Loading has its own message; failed reads offer **Try again**, including a handled sign-in failure.
  Late replies or errors cannot replace the newest day's card.
  Today starts the body read before waiting for food, as it does for Symptoms. Food rendering and
  food errors do not restart the measurement read, so a slow food request cannot retain old rows.
* **The sheets**: the weight in the person's unit (`user.units.weight`, pounds until the server says otherwise) with the other unit echoed ("154.3 lb = 70.0 kg"),
  and **when it was taken** as radio choices that the page makes (morning / before dialysis / after dialysis / other; the two dialysis ones only when the
  profile's `dialysis` is not `none`, and always the row's own choice when editing); **no choice is pre-ticked**. A note-only edit keeps the stored weight to
  the hundredth. Each weight draft keeps the unit displayed when it opened. Submitted measurement fields freeze while saving;
  Close and Cancel still work, and a submitted save can finish afterward. A late save or refusal cannot close or overwrite a
  newer draft. A reopened draft stays editable, with Save waiting for the earlier write of that kind to finish.
  The reading sheet has the **top number (systolic)** then the **bottom number (diastolic)**, an optional pulse, the one line from MedlinePlus
  ("Rest about 5 minutes first, sit with your feet flat, and put the cuff on your upper arm." and a link "How to measure" into the handbook page), the echo
  ("Top 180, bottom 95") and the same choices (morning / evening / ... / other). The ranges are the server's (`WeightCreate`, `BloodPressureCreate`), checked in the
  page by `KH.bodyUi` so a typing slip is refused in words before a request.
* **Settings → Weight and blood pressure** (`KH.body.renderSettings()`, called by `js/views/settings.js`; the section `#set-body` after Preferences): the unit; the
  alarm as "Call my team if my weight goes up by more than [ ] [kg|lb] [between sessions | in a number of days]" (**between sessions only on hemodialysis**, or
  when that is already the saved choice) with a live sentence; the goal as "My blood pressure goal from my team: under [ ] / [ ]". Each says the number is the care
  team's and that the app suggests none, shows where the value comes from and saves its own setting (`PATCH /api/me/settings`), in kilograms whatever the unit;
  a link to the handbook page through the server's link table (`pages.weight_and_blood_pressure` in `app/guidance/topics.py`).
* **Settings → Your data**: `IMPORT_KINDS`, `importSizes`, the skipped-row names and the "Data imported" activity line count weights and blood pressure readings,
  and **Import from Apple Health** is a button that exists only when a module `KH.bodyImport` (Part C, not in Part B) provides `open()`; the same button on
  Trends. Part B builds neither the reader nor its sheet.
* **Trends** (`js/views/body_trends.js`, `KH.bodyTrends.show(start, end)`, called by `trends.js`; the card `#body-trends` under the symptoms list): a **weight chart**
  (one line, a marker per weight, a diamond for a weight after dialysis, on hemodialysis a dashed line for the profile's dry weight) and a **blood pressure chart**
  (the top and bottom numbers as two lines with a circle and a square per reading, the goal as two dashed lines when set, a heavier outline for a flagged
  reading), both **plain SVG built with the DOM** (`KH.s`: no chart library, no `innerHTML`, no inline style: classes and `css/body.css`), each with a **table under
  it** (`<details>`, every row, a flagged reading says "Yes, see Today") and a legend that names every line and marker, so nothing depends on seeing the chart or on
  colour. The dashed lines are named in the legend with their numbers ("Top goal: under 130 (dashed)", "Dry weight in Profile (…)"), not by text on the line, where
  it sat on the readings. The two series colours are the first two steps of the dataviz palette (tokens `--body-top` and `--body-bottom`, light and dark, validated for the
  colour-blind separation and 3:1 against the surface). The stats above them: the latest weight, the mean of **each kind of weight** over the last 7 days
  (`weekAverages`: morning is never averaged with after dialysis) and the server's 7-day blood pressure average with the goal verdict.
* **Profile** (`js/views/profile.js`, `KH.body.profileHints()`: `bodySummary` and one `bodyWeights` list; in the person's unit, see *Weight units in Profile*): under **Weight** "Latest in your log: 70.2 kg on Oct 20 — Use
  this" (**not shown when the form says dialysis**, where the field is the dry weight; it follows the Dialysis box live), under **Weight 6 months ago** "In your log:
  74.0 kg on Apr 21 — Use this" (the six-month rule of the section above: the weight dated closest to 182 days before the latest, within 30). **Use this fills the box and
  nothing else**; Save profile saves it, and the profile is never changed by the log.
* **Visit prep** (`js/views/visit.js`): the section "Weight and blood pressure I recorded" (`V.bodyPage`): the latest weight, the six-month change, on hemodialysis the
  gains between the last 6 sessions (`sessionGains`: each weight before dialysis against the latest weight after dialysis in the 7 days before it, else the dry
  weight in Profile, the server's `between_sessions` comparison; "over your alarm" only against a between-sessions alarm), the 7-day and 30-day blood pressure
  averages (`readingsWindow`, the server's week rule with another length), how many readings had a top number at or above the goal's or a bottom number at or above its
  (the server's "at or above"), and the readings with `flag` in the period with their dates and the handbook's block once. A read that failed says so.
* **The handbook page** `handbook/docs/app/weight-and-blood-pressure.md` ("Using the app"): what to record and when, how to measure (MedlinePlus `MEDLINE-BPM`), which
  device (a validated upper-arm cuff; cuffless watches and rings are not recommended: `AHA25BP`, `AHA-CUFFLESS`), that the alarm and the goal are the care team's
  numbers (`K21BP`: KDIGO 2021 recommendations 1.2 and 3.1.1, for adults not on dialysis), what the app shows and does not, and a pointer to Get help now. First setup
  no longer says the app has no field for the weight-gain limit; the hemodialysis page links "enter them in the app" to it.
* **Security and privacy**: no route is added (every one is `current_user`, scoped by `user.id`); all text goes in through `h()` children; no inline script, handler or
  style; nothing is stored in the browser and nothing is sent anywhere but the app's own `/api/body`, `/api/me/settings` and `/api/profile`; weights and readings are
  never sent to an AI provider or the assistant (the views do not touch `KH.ai`).
* **Tests**: `tests/test_body_ui.py` (shell, markup, no inline code, the sheets' fields, the flag block quoting the server's text, Profile and Settings and visit
  prep wiring, the buttons hidden without `KH.bodyImport`), `tests/test_body_ui_numbers.py` with `tests/js/body_ui_runner.mjs` (what a person types is accepted and
  refused as the server's models and settings do; the words and the chart maths; the visit prep numbers against `app/body.py`), `python tools/e2e/body.py` (Chromium at
  375 px light and 1280 px dark with the other two combinations in a shorter walk, a real server and the demo, and `?mock=1&hd=1`).

### Export, import, deletion, privacy

* **Export and import**: `export.json` → `weights` and `blood_pressures` (after `symptoms`, oldest day first, `source_key` kept) and `weights.csv` /
  `blood_pressure.csv` (formula-escaped, README lines); the version stays 1. The import (`ImportWeight`, `ImportBloodPressure`, `app/data_import.py`) checks
  every record like the API (`WeightCreate` / `BloodPressureCreate`, text cleaned the same way), never uses the id in the file, counts `weights` and
  `blood_pressures` in the report, treats an account with either as having data (409 without `merge=1`), leaves out rows as the Import section says, and keeps
  the file's `source`, `source_key`, `created_at` and `updated_at`.
* **Deleted with the account** (`ON DELETE CASCADE`); in the isolation matrix (`tests/test_isolation_v03.py`).
* **Never logged** (no activity row either, as for symptoms; a test greps the logs), **never read** by `app/ai/`, `app/mcp/`, `app/guidance/` or `app/vision.py`
  (a test greps them), so no AI provider and no assistant ever receives a weight or a reading. A later feature that wants to must change `docs/privacy.md`
  first (a ROADMAP line).
* No offline outbox for them in this version (like symptoms): a save needs the connection.

### Import from the iPhone Health app (Part C: `js/engine/apple_health.js`, `js/views/body_import.js`, the sheet `#sheet-body-import`)

Browser only: no route, setting or schema step of its own, no dependency and no new network host. The person exports from the Health app (their picture,
Export All Health Data) and picks `export.zip` itself in the sheet (or `apple_health_export/export.xml`, if it was already unzipped in the Files app); the
sheet is opened by the buttons of
Trends (Weight and blood pressure → Import from Apple Health) and Settings → Your data with `KH.bodyImport.open()` (Part B). A `.zip` is opened on the device by
`KH.zip` ("Reading a .zip in the browser" below): the sheet streams its `export.xml` (`KH.zip.stream`, checked against its size and CRC-32 as it comes out) through
`TextDecoderStream` into the same scan, with the same `AbortController` and a progress line counted in the unzipped size; a `.zip` with no `export.xml` (the
clinical documents file `export_cda.xml` gets its own words), a damaged or cut-off one, and a browser without `DecompressionStream` are told so in plain words
(`ZIP_MESSAGE`, the old "unzip it in Files" advice for the last). Note 10 §4.8 is the
specification; the reader's header comment has its details and `tests/data/apple_health_vectors.json` pins each.

* **The reader** (`KH.appleHealth.scan(source, {today, signal, onProgress})`, loaded after `engine/rules.js`): the file can be hundreds of megabytes and
  starts with an internal DTD, so it is **never given to an XML parser** (no `DOMParser`, no entity expansion): it is streamed as text
  (`file.stream().pipeThrough(new TextDecoderStream())`, or the zip entry's stream), each `<Record ` start tag is cut out with a bounded buffer (a tag over 8 KiB is skipped and
  counted) and read by a hand-written scanner. It keeps `HKQuantityTypeIdentifierBodyMass` in kg or lb (a weight) and the systolic and diastolic
  `…BloodPressure…` records in mmHg paired by identical `startDate` and `sourceName` (a reading); **nothing else is read** (no heart rate, steps, glucose
  or insulin). Rows carry `date`/`time` as written, `context` by time of day, `source_key` (the first 32 hex characters of the SHA-256 of
  `type|startDate|value|sourceName`, so a second import adds nothing) and `sourceName`, which is for the sheet only.
* **The sheet** has five steps. *Choose*: the export steps and a picker for one `.zip` or `.xml` file (`export_cda.xml` and an empty file are refused
  with a reason, and so is a `.zip` that cannot be used). *Reading*: a progress line from `onProgress` (about every 10 MB) and **Cancel**, which aborts the scan and cancels the file stream.
  *Review*: the headline in words (found, kept), the date range, **what was left out and why** (a unit the app does not read, half a reading, outside the
  plausibility range, unreadable, repeats), the sources, the period (**the last 3 months by default** (`defaultSince`), or everything in the file; no
  picker when all of the file is recent) with the counts of each, and **readings from a watch listed apart and unticked** (a source whose `sourceName`
  contains "Watch", `isWatchSource`; the sheet quotes note 10 F4: cuffless devices are not recommended for checking blood pressure; the person decides;
  a watch-named source's *weights* are not held back). The Import button says what it will send ("Import 11 weights and 7 readings"). *Importing*: Stop
  ends it after the request in flight. *Done*: "Added a weights and b readings; c were already here" (the server's `added` and `skipped`).
* **What goes up**: the reader's rows without `sourceName` (`forUpload`) with **`source: "apple_health"`** (the batch model accepts `apple_health` or `import`),
  in batches of 1,000 (`batches`) to `POST /api/body/weights/batch` and then `/blood-pressure/batch` through `KH.api.importWeights` and
  `importBloodPressures`. `today` is passed to `scan` so a row dated more than a day ahead is unreadable here and not a refused request there. While the
  file is read and reviewed nothing is sent.
* **Days over the limit.** A batch with a row that would be the 21st weight (31st reading) of a day is refused whole, so the sheet trims first
  (`trimDays`): for each day it keeps the **first rows in time order, as many as the day can still take** (`KH.bodyRules.LIMITS`: 20 and 30, minus what the
  person already has that day, read from `GET /api/body/weights` and `/blood-pressure` for the days of the file in windows of 366 days, only where the file has
  rows; if they cannot be read, the limit alone). Rows an earlier import of this file stored (a stored row that is not typed in by hand with the same time and
  numbers) take no room and are not sent again (below), so importing the same file twice does not call them "left out". The result says
  "n more on m days were left out (the app keeps at most 20 weights and 30 readings a day)"; the review says "n or more will be left out" from the file alone.
* **A refusal never loses rows silently.** The server's answer to any request that fails (a 400 for a row, the 429 of the hourly `body_batch` limit, a gateway
  error) **stops the import**: the sheet shows the server's own words (with the day of the row it names), how many weights and readings were already added, and
  that pressing Import again carries on, skipping what is already here. A 401 closes the sheet for the sign-in screen. Closing the sheet during an import stops it
  after the request in flight and says so in a message.
* **Rows already here are not sent** (`unsent`): a row the server would skip as the same reading (a stored row that is not `manual`, with a time, the same day,
  `HH:MM` and kilograms as stored, or the same two numbers: `known_weight_marks`, `known_reading_marks`) is held back and counted as already here. So carrying
  on after a stop sends only the rest, and every request of the hour adds rows. When the chosen rows need more than 60 requests of 1,000 (the `body_batch`
  limit), the review says so before Import (`#body-import-hour`): the app adds what fits, stops on the 429, and the person presses Import again an hour later.
* **After rows were added** the caches of Today and Trends (`state.dayLoadedFor`, `trends`, `summary`) are cleared and a showing Today or Trends is shown again,
  as the other imports do.
* **Checks**: `tests/test_body_import_ui.py` with `tests/js/body_import_page.mjs` (the view against a fake page, a fake backend that keeps the batch rules and
  fake files: the review, the watch rows, the default period, the trimming, a refusal in the middle, Cancel and Stop, text from the file drawn as text, no
  network call of its own; and an `export.zip` made in memory by `tests/js/zip_writer.mjs`: the same review and rows as the bare file, each message, Cancel while
  a `.zip` is read), `tests/test_frontend_shell.py` (the script lines, `sw.js`, no HTML sink) and the browser harness `tools/e2e/body_import.py`
  (a real server and the demo, a generated `export.xml` chosen inside an `export.zip` and bare, 375 px and 1280 px, light and dark; the server's rows read back through the API). The sample files are
  hand-written: look at a real iPhone export before calling the import done (note 10, "Re-verify").

### Parity (demo/preview mode)

`js/engine/body.js` (`KH.bodyRules`) and the demo routes `js/mock/body.js` are checked against `tests/data/body_vectors.json`, generated by
`tests/data/gen_body_vectors.py` from the server itself: the tables, one call of each pure function with what the server answers (units and rounding, 35 alarm
cases, the week and the goal boundary, the six-month match, the flag boundaries, rows in their API shape, summaries), and **one request script run against a
fresh server and a fresh demo account** (every route, every refusal and its exact text, the per-day limits, the batch rules, ids that pydantic reads as numbers,
`{{today:N}}` dates for the "not in the future" boundary, the settings the summary reads). `node tests/js/run_vectors.mjs` replays them and checks that a row of
another person is invisible and a 404 and the shape of the demo's sample data; `tests/test_body_vectors.py` fails when the file is stale;
`tools/e2e/parity.py` section 16 runs the same script against the live server and the demo in Chromium. The demo differs in two ways: no rate limit on the batch
routes, no body-size limit. **The demo's sample data** (`js/mock/seed.js`, note 10 §4.7): two weeks of morning weights (on hemodialysis the weights before and
after sessions) and readings, a sample alarm of 1 kg in a day (2 kg between sessions) and a sample goal of 130/80 "from the care team", today's weight over the
alarm and **no reading at 180/120**, so the demo never shows the emergency block unasked. The screens' own engine, `js/engine/body_ui.js` (`KH.bodyUi`), has no
server twin to keep in step (the server never parses what a person types or draws a chart); `tests/test_body_ui_numbers.py` runs it through `tests/js/body_ui_runner.mjs`
against the server's own models, settings and functions instead (a weight or reading is accepted or refused as `WeightCreate`, `BloodPressureCreate` and the settings
registry do, the units are `app.body.lb_to_kg` and `format_weight`, the visit prep sums are `app.body.six_month_change`, `blood_pressure_week` and `weight_alarm_check`).

## Visit prep

Was the ROADMAP item "Visit prep" (done 2026-10-15, so no longer listed there). A printable one-page summary for an appointment, made **in the browser from reads the app already
has**: no route, no table, no migration, no new server code, no twin to keep in step. Code: `js/views/visit.js` (the view
`#visit`), `js/engine/visitprep.js` (`KH.visitPrep`, pure), `css/visit.css`, the `#view-visit` section of `index.html`,
`visit` in `VIEWS` (`js/core.js`). It is reached from **Trends** (the period summary card's "Get ready for a visit" button);
it has no tab, so the bottom bar keeps its six. The demo shows it from its own data.

### What the page holds

* **The head**: "Visit summary", the person's **display name** only when they chose one (the name Settings already shows; never
  the username or anything else), the period (`Last 2 weeks`, `Last 4 weeks` (the default) or `Last 3 months`, as 14, 28 or 90
  days ending today) and the date it was made.
* **Averages** of sodium, potassium, phosphorus, protein and, when it has a target, fluid, **against the person's targets**:
  `GET /api/log/summary?start=&end=` (`app/periods.py summarize_period`, the numbers Trends shows) and nothing else. The page
  does no sum, average or percentage of its own (`averageRows` picks and words the server's `average`, `target`, `fraction`,
  `days_over`, `level`, `assessment`, `unknown_days` and `unknown_entries`; `tests/test_visit_prep_numbers.py` checks each
  against the endpoint for a seeded person and that the function has no arithmetic). It says how many of the days had food
  entries. A value that some foods do not list is **"≥ 1,433" with "N days with foods that do not list potassium (M foods): the
  average may be higher"**, and, when no food listed it at all, **"Not listed"** with the same counts: never 0, never "OK" (the
  level becomes `unknown`, "Not complete", as in Trends). A nutrient with no target is named under the list ("No target is
  set for ..."), not guessed.
* **Latest lab results**: `GET /api/labs?limit=1000`; per test (in `KH.labs.ANALYTE_ORDER`) the newest result as the Labs screen
  writes it (`display`: the entered value and unit and, when different, the converted one), its date, the result before it with
  its date, and an **arrow**: ↑ the newest value is higher than the one before, ↓ lower, → the same (compared on the server's
  rounded canonical `value`). The arrow has a screen-reader text and a line under the list says it does not say whether the
  change matters. **No interpretation and no ranges**: the page adds no normal range and no judgement of a result. The one
  existing warning is kept: the server's potassium alert (`alerts` of the same answer, the window the Labs screen uses) is
  drawn with `KH.labs.alertBanner`, as on the Labs screen, so a printed page never hides a current urgent potassium.
* **Symptoms**: `GET /api/symptoms?start=&end=`, grouped with `KH.symptomRules.summarise` (the Trends grouping): per symptom
  the days, the worst severity and the dates, a severe red flag first, and the handbook's line for the warning signs **drawn by
  `KH.symptoms.flagEl`**, the function the Today and Trends lists use (exported for this page), so the words are exactly the
  ones in "Symptoms log" above. Notes stay in the log.
* **Weight and blood pressure** (note 10 Part B): `GET /api/body/summary?date=` (the units, the alarm the person's care team gave, the goal, the latest weight),
  `GET /api/body/weights` for the last 366 days (the six-month change needs the half year before the latest weight) and `GET /api/body/blood-pressure` for
  the longer of the period and 30 days, with the profile's dialysis setting and dry weight (`KH.loadProfile`). `bodyPage` in `js/engine/visitprep.js` is plain arithmetic on
  the person's own rows, with the server's rules from `KH.bodyRules`: the **latest weight** and the **six-month change** (`sixMonthChange`; no verdict), on
  hemodialysis the **gains between the last sessions** (up to 6, newest first; each weight before dialysis against the latest weight after dialysis in the 7 days
  before it, else the dry weight in Profile; "over your alarm" only for a between-sessions alarm), the **7-day and 30-day averages** (whole numbers, half up) and the
  number of readings, **how many were at or above the goal** (a top number at or above the goal's or a bottom number at or above its) and the **readings the handbook
  points to** in the period with their dates and, once, the same block Today draws (`KH.body.flagBlock`, the server's words). `tests/test_body_ui_numbers.py`
  checks each against `app/body.py`. A read that failed says so.
* **My questions** and **a checklist**. See below.

A section whose read failed says so in the page ("The lab results could not be loaded ... Try again before you print"), so a
printed page never silently leaves a section out.

### Questions and the checklist: memory only

The person's questions (one line of plain text each, at most 300 characters, at most 20, no duplicates: `cleanQuestion`,
`addQuestion`) and the ticks of the checklist live in **the page's memory and nowhere else**: not `localStorage`,
`sessionStorage`, IndexedDB or a cookie, not the server, not the outbox, not the address bar, never the AI. They are gone on
reload and for another person who signs in on the same page (`S.owner`), and the page says so where they are written. This is
the least-trust option: a shared or lost device keeps nothing of them. (The cost is that a list must be printed or saved as a
PDF before leaving; a later opt-in "keep on this device" would be a decision for `docs/privacy.md` first.) A question that is
typed but not added is added when **Print / Save as PDF** is pressed. With no questions, the printed page shows three ruled
lines to write on.

The checklist is the "What to do" list of `handbook/docs/living/appointments.md`, word for word
(`KH.visitPrep.CHECKLIST`; `tests/test_visit_prep_ui.py` compares each line with the page), with a link to the page
(`/learn/living/appointments/`, through `KH.learn.href`, so no handbook means no link; `tests/test_learn_links.py` checks the path).
The app adds no clinical content of its own.

### Printing

**Print / Save as PDF** is `window.print()`, called from `js/views/visit.js` (no inline handler). `css/visit.css` `@media print`
(used only while `#view-visit` is the view showing, through `:root:has(#view-visit:not([hidden]))`) hides the skip link, header,
tabs, banners, toasts and dialogs and everything marked `screen-only` (the period buttons, the question box, Remove, the
handbook link), sets `color-scheme: light`, **black text on white whatever the theme** (the level icons black with white
glyphs), 9 pt text, 9 mm page margins and rows that are not split; the head puts the name and the period beside the title, the checklist
is three across, and the weight and blood pressure sentences run on as short paragraphs (the sub-headings and the closing note are for the screen).
For a typical person (five targets, four tests, a few symptoms) the page is **one sheet on A4 and on Letter**; with weights and readings logged it is
still one sheet on A4, and on the shorter Letter sheet the checklist and the closing line go **together** to a second one (a break rule keeps the
closing line from standing alone) (`tools/e2e/visitprep.py` makes the PDFs both ways and counts the sheets); a long symptoms or questions list
runs on to a second sheet. On screen it follows the light and dark theme and works at 375 px.

### Security and privacy

* Six reads of the app's own API, each already `current_user` and scoped by `user.id` (summary, labs, symptoms and the weight and blood pressure summary and lists), and
  the profile through `KH.loadProfile`; the view sends **no write and no other request** (`tests/test_visit_prep_ui.py` checks the code has no `fetch`, XHR or beacon and
  calls only `api.summary`, `api.labs`, `api.symptoms`, `api.bodySummary`, `api.bodyWeights`, `api.bloodPressures`; the Chromium harness checks that no write and no other host is asked).
* Nothing is sent to a provider: the view does not touch `KH.ai` or `/api/ai`, and `app/ai/`, `app/mcp/` and `app/guidance/`
  still never read symptoms, weights or readings, so the page adds no path for a symptom, a lab result, a weight, a reading or a question to an AI.
* Text goes in through `h()` children (`textContent`), never as HTML; no inline script, handler or style (CSP).
* No dosing, no insulin or medicine content, no new clinical number. Treating a low is not touched.

### Tests

`tests/test_visit_prep_ui.py` (shell, service worker, no inline code, `textContent` only, `window.print` wired from the file,
the print rules, no network and no storage in the view, the checklist against the handbook), `tests/test_visit_prep_numbers.py`
with `tests/js/visitprep_runner.mjs` (the endpoint's numbers through the engine, unknown values, labs, grouped symptoms, the
questions' limits), `tests/test_body_ui_numbers.py` for the weight and blood pressure section (against `app/body.py`), `python tools/e2e/visitprep.py` (Chromium at
375 px light and 1280 px dark, the demo, print emulation and PDFs), and `python tools/e2e/body.py` for the section with data.

## Assistant access tokens (assistant step 1, part A)

Spec `docs/dev/plans/assistant-step1.md` part A; code `app/auth/api_tokens.py`; schema step 10; operator and
user guide `docs/assistant.md`. A person makes a token for a chat assistant they connect; the assistant surface
(the MCP server at `/mcp`, part B) is the only place an **assistant** token is accepted. The same table, code and
rules also hold the **device** family (`khd_`, scope `body:write`, accepted only at `POST /push/v1/body`): see
"Device tokens and `/push/v1`" below for what differs. Where this section says "token" without a family it means
an assistant token.

### Switch

`assistant.enabled` (instance, bool, default **false**, env `ASSISTANT_ENABLED`; Server administration → Server
settings → "Optional AI"). Off: `GET /api/me/tokens` still lists (`enabled: false`) and `DELETE` still revokes,
`POST` answers `409`, and every bearer request is refused (`401`) before any lookup. On again: tokens that have
neither expired nor been revoked work again. Settings → **Assistant access** shows while the switch is on; while it
is off only to admins (where to turn it on) and to a person who still has active tokens (list and Revoke). The demo
shows one line saying the feature is in the installed app (no mock tokens).

### Tokens set by the server (schema step 49, `api_tokens.from_server`)

The owner, 2026-12-18: a family assistant gets each person's token from a secret store, with no step in Settings.
`ASSISTANT_TOKENS_DIR` names a folder with one file per person: the file's name is the person's username, its content a
`kha_` token (`kha_` + 43 of `A-Z a-z 0-9 - _`). Names starting with a dot are skipped. A bad token, the same token in two
files or more than 50 files stop the start. `ASSISTANT_TOKENS_CAN_SAVE` [false] adds `assistant:log` and
`ASSISTANT_TOKENS_CAN_REMEMBER` [false] adds `assistant:prefs` to every such token. At each start
`api_tokens.sync_server_tokens` keeps one `from_server = 1` row per file: added, moved to another person, its scopes changed,
revoked rows made active again, and deleted when the file is gone. A file whose name is no one's username is logged and skipped.
When that exact token is presented with no row (compared in constant time), the step runs once more, so a person who signs in
for the first time after the start needs no restart. The row never expires, shows as "Set by the server", a delete is `409`
(`api_token_from_server`) and it does not count toward the 5. The switch `assistant.enabled` still rules.

### Table `api_tokens` (schema step 10, `m010_api_tokens.py`)

`id INTEGER PRIMARY KEY AUTOINCREMENT`, `user_id → users(id) ON DELETE CASCADE`, `name` (1–60 characters after
cleaning: NFC, no control characters, single spaces), `token_hash` (`UNIQUE`, the SHA-256 hex of the whole token),
`prefix` (its first 12 characters), `scopes` (space-separated known scopes: `assistant:read`; `assistant:log` for a
token made with `can_log` and `assistant:prefs` for one made with `can_prefs`, each always with `assistant:read` too and neither
giving the other; `body:write` for a device token; an unknown word
grants nothing, and a row that names scopes of both families grants nothing; a token's scopes are fixed when it is
made), `created_at`, `last_used_at`, `expires_at`, `revoked_at`. Index on `user_id`.

```json
TokenItem = {"id": 3, "name": "Open WebUI", "prefix": "kha_AbCd1234", "scopes": ["assistant:read"],
             "created_at": "…", "last_used_at": null, "expires_at": "…", "revoked_at": null,
             "state": "active" | "expired" | "revoked"}
```

* **Scopes of an assistant token** (`SCOPES`: `assistant:read`, `assistant:log`, `assistant:prefs`; `scopes_for(can_log, can_prefs)`).
  `parse_scopes` adds `assistant:read` for `assistant:log` and for `assistant:prefs` and implies nothing else: `log` does not give `prefs`
  and `prefs` does not give `log`. Each is a separate tick when the token is made (Settings → Assistant access: "Can also save food and
  recipes", "Also let it remember tastes (likes and dislikes)", both off by default; `POST /api/me/tokens` takes `can_log` and
  `can_prefs`, booleans; a scope is never sent by name). The family rules are as strict as before: `assistant:prefs` is an
  assistant-family scope, so a device token can never hold it, a row naming it together with `body:write` grants nothing, and
  `create_my_token` refuses `can_prefs` for a device token (400, `field: can_prefs`). Tokens made before the scope existed keep exactly
  the scopes in their row. The list item says what a token can do ("Read only", "Read and save", "Read and tastes", "Read, save
  and tastes"); `api_token.created` records `scopes`.
* A token is `kha_` + 43 base64url characters (`secrets.token_urlsafe(32)`). The plain token is in the `POST`
  answer only; no route returns it or its hash again, and log lines redact `kha_…` (`app/security.py`).
* At most 5 active (not revoked, not expired) tokens a person **in each family**; expiry 30, 90 (default) or 365 days, or never
  (`"never"`, while `tokens.allow_never_expiring` [`TOKENS_ALLOW_NEVER_EXPIRING`, on] allows it, else 400; stored as
  `api_tokens.NEVER_EXPIRES_AT`, `9999-12-31T23:59:59.999999Z`, because `expires_at` is `NOT NULL`, so every expiry check and the
  housekeeping stay as they are and no schema step is needed; shown as `expires_at: null`, note 24 §13.3); making one
  needs a recent password (like keys and the export), except a device token of kind `app` or `app_sync` (adding the iPhone app never asks again; owner rule 2026-12-14), and is limited to 20 an hour (`ratelimit` `api_tokens`).
* The list holds active tokens and those that ended in the last 30 days, newest first; the daily housekeeping
  deletes older ended rows. Tokens are not in the export (a credential, like sessions).

### The bearer rule (`authenticate`, dependency `AssistantUser`)

* `Authorization: Bearer kha_…` is read **only** by `app.auth.api_tokens.authenticate`. `current_user` never reads
  it, so every `/api` route treats a request that carries only a token as anonymous (`tests/test_auth_coverage.py`
  walks every route with a valid token), and a token next to a session cookie changes nothing.
* Accepted when the switch is on, the token is well formed, its SHA-256 is stored, it is neither revoked nor
  expired, it has the route's scope, and its owner could use the app now under `AUTH_MODE` (`local`: a local
  account; `proxy`: a proxy account; `none`: user 1), active and not waiting for a password change.
* Every refusal is `401 {"detail": "A valid assistant token is required (Settings → Assistant access)."}` with
  `WWW-Authenticate: Bearer realm="kidney-health"` (plus `error="invalid_token"` when a bearer credential was
  sent): the same for every reason. A refused credential counts as a sign-in failure of the client address
  (`Throttle.ip_failure`: `LOGIN_IP_MAX_FAILURES` in 10 minutes block sign-in and refused tokens from that address for
  10 minutes; skipped for `TRUSTED_PROXIES` and gateway addresses); a refused token from a blocked address gets `429` with
  `Retry-After`. A token that works is never held up by the block: it is 256 random bits, so it cannot be a guess. No bearer header, or the switch off: `401`, not counted (nothing was guessed or looked up).
  Not counted either: a token from `ASSISTANT_TOKENS_DIR` whose person has not signed in yet, and the `KITCHEN_WALL_TOKEN` before
  its household exists.
* On success `last_used_at` is written at most once a minute, and the route gets `request.state.user` and
  `request.state.api_token` (`TokenInfo`: id, user_id, name, scopes) for its own limits and logs.
* Bearer writes recheck the token, required scope, family switch and current owner under the same
  `BEGIN IMMEDIATE` lock as the save (`require_current_write`). A request waiting on a food lookup or body
  upload cannot save after its access ends. Rejection is the family's generic 401; the transaction rolls back,
  including imported foods and retry keys. This check does not touch last use or commit the caller's transaction.

### Revocation and the activity log

`revoke_all(conn, user_id, reason=…, actor_id=…)` ends every active token of a person on their own password change
(`password_changed`), a reset link or `python -m app.admin reset-password --stdin` (`password_reset`), an admin's or
the CLI's disable (`account_disabled`, enabling again brings none back), account deletion (`account_deleted`,
then the cascade removes the rows) and an admin's "Revoke tokens" in Server administration → People
(`POST /api/admin/users/{id}/revoke-tokens`, reason `admin`); all of these end **both families**. A change of `AUTH_MODE`
since the last start (`meta.auth_mode`) ends every active token of **every** person, both families, at start-up
(`revoke_everyone` in `app/auth/bootstrap.py`'s `_auth_mode_changed`; reason `auth_mode_changed`, one `api_token.revoked` row per person with no actor, one log warning with the
count), because with `AUTH_MODE=none` anyone who can reach the server is user 1 and can make tokens. An admin's "must change password" stops tokens until the change, which revokes
them. Activity (both in the person's own activity list): `api_token.created` (target `api_token` id; details
`expires_in_days`, `scopes`, `family`) and `api_token.revoked` (by the person: target `api_token`, `reason: "self"`; by an
event: target `user`, `reason`, `count`). Never the token, its prefix or its name: audit rows keep ids. (The saves of
part C are the one place a token's name is kept: `assistant.food_logged` and `assistant.recipe_saved` below, and
`assistant.preference_set` for a taste.)

## Assistant MCP server (assistant step 1, parts B and C)

Spec `docs/dev/plans/assistant-step1.md` parts B and C; code `app/mcp/` (`server.py`: transport and JSON-RPC; `tools.py`:
the four read tools and, for a token with `assistant:log`, `log_food` and `save_recipe`; `measures.py`: household
measures; `preference_tool.py`: `set_food_preference`, below); guide `docs/assistant.md`; tests `tests/test_mcp.py`,
`tests/test_mcp_write.py`, `tests/test_mcp_prefs.py` and `tools/e2e/mcp_smoke.py`. No schema change, no new dependency, no JS twin (the
demo has no assistant). The in-app Ask chat's `set_food_preference` (food preferences, "Saving from the chat") stays in
`app/ai/chat_preference.py` and stays a card. An external assistant gets the same-named tool only with the separate scope
`assistant:prefs` (note 09 §4.8b): it lives in `app/mcp/preference_tool.py`, not in `tools.TOOLS`, because it reuses Ask's checks
(which import `tools`); `server.all_tools()` puts the list together and `Tool.needs` says which scope each tool needs.

### Transport

`POST /mcp` only: MCP Streamable HTTP, JSON-RPC 2.0, one JSON object in and one `application/json` answer out (no
SSE), stateless (no `Mcp-Session-Id`), `Cache-Control: no-store`. Protocol versions `2025-06-18` (newest) and
`2025-03-26`: `initialize` answers the client's `protocolVersion` when it is one of them, else `2025-06-18`. The
`MCP-Protocol-Version` header is accepted, never required or refused. Checks, in order (each answers before the
next runs):

| Check | Answer |
|---|---|
| Body over `MAX_BODY_BYTES` (as everywhere) | `413` |
| `Origin` present and neither the request's own origin nor `PUBLIC_URL` (`CsrfMiddleware`, exact path `/mcp`, every method) | `403 {"detail": "Cross-site request refused"}` |
| `assistant.enabled` off | `404 {"detail": "Not Found"}`, every method |
| `GET`, `DELETE`, `PUT`, `PATCH` | `405`, `Allow: POST` |
| A bearer token with `assistant:read` ("The bearer rule" above); a session cookie is never read | `401` with `WWW-Authenticate: Bearer`, or `429` for a blocked address |
| Per-token limit (`ratelimit` `mcp`): 60 requests a minute, every request counts (saving ones too), key `token:<id>` | `429` with `Retry-After` |

JSON-RPC:

* Not JSON (NaN, Infinity and invalid UTF-8 included) → HTTP 400, `{"jsonrpc": "2.0", "id": null, "error":
  {"code": -32700, "message": …}}`. Not one request object (a batch array, a string, no `"jsonrpc": "2.0"`, no
  method, an `id` that is null, a boolean or neither a string nor an integer) → HTTP 400, `-32600`.
* A notification (no `id`) or a client's response (`id` with `result` or `error`) → `202` without a body.
* `initialize` → `{protocolVersion, capabilities: {tools: {listChanged: false}}, serverInfo: {name: "kidney-health",
  title, version: <app version>}, instructions}` (call `safety_check` first, every number from the tools, never doses
  or lab interpretation; a token with `assistant:log` also gets `WRITE_INSTRUCTIONS`: read the items back and ask the
  person to confirm before saving, say what was saved after, and the confirmation never comes before treating a low).
  `ping` → `{}`. `tools/list` → the four read tools, `log_food` and `save_recipe` **only for a token that has
  `assistant:log`**, and `set_food_preference` **only for a token that has `assistant:prefs`**, with `name`, `title`, `description`, `inputSchema` (`additionalProperties: false`) and
  `annotations: {title, readOnlyHint: true, openWorldHint: false}` (the read tools) or `{title, readOnlyHint: false,
  destructiveHint: false, idempotentHint: false, openWorldHint: false}` (the two that save) or `{title, readOnlyHint: false,
  destructiveHint: true, idempotentHint: true, openWorldHint: false}` (the taste tool: it replaces or removes what was there); no
  `outputSchema`. A token with `assistant:prefs` also gets `PREFS_INSTRUCTIONS` in `initialize` (use it only when the person says a
  taste in this conversation, after reading it back; never infer one; never for an allergy; a new `request_key` per change; it has
  no part in treating a low).
* `tools/call` → `{content: [{type: "text", text: <the result as JSON>}], structuredContent: <the result>,
  isError: false}`. Wrong arguments (strict types, unknown keys refused) or a failing tool → `{content: [{type:
  "text", text: <short message>}], isError: true}`: the field and the rule, never a value (the server log has the
  exception). An unknown tool or `params` that are not an object → `-32602`; any other method → `-32601` (HTTP 200).
  Calling `log_food` or `save_recipe` with a token that lacks `assistant:log` → a tool result with `isError: true` and
  the text "This token can only read. The person can make a token that can also save in Settings → Assistant
  access." (checked before the arguments; nothing is saved). Calling `set_food_preference` with a token that lacks
  `assistant:prefs` → `-32602` "Unknown tool: set_food_preference", as if there were no such tool (nothing is said about the scope).
  A failure inside a saving tool answers "…could not save this time and nothing was saved…": every save is one transaction. A limit
  refusal inside a tool (the daily cap of `set_food_preference`) is that limit's own `429` with `Retry-After`, not a tool result.

### Tools

Every result is one object with `source: "kidney-health"` and `reminder: "Numbers come from the app; fetch them
again after any change."`. `Amount = {"value": number | null, "not_listed_by": n}`: `n` entries or items do not
list the value; `value` is `null` when `n > 0` and nothing that counts lists it (unknown is never 0).

* `safety_check {message: string ≤ 2000}` → `{action: "treat_low_first" | "get_help_now" | "none", say_first,
  matched: {low, emergency}, cards: [card with full_url], link?: "/learn/get-help-now/", full_link?}`. A low:
  `guidance.hypo.prefilter(message, hypo_dose_g)` with the person's `guidance.hypo_dose_g`; an emergency:
  `ai.features.red_flag` (note 04 G8, the words of the handbook's "Call 911 now" list) with `RED_FLAG_CARD`. Both →
  `get_help_now` with both cards in the AI pre-filter's order (Get help now, Treating a low). Absolute links use
  `PUBLIC_URL`, else the request's origin.
* `get_today {date?: YYYY-MM-DD}` (default `log.today_local()`, as `GET /api/log`) → built from
  `log.day_summary`, the function behind `GET /api/log?date=`: `{date, is_today, entries: {eaten, planned},
  targets_set, nutrients: {key: {name, unit, eaten, planned, eaten_and_planned: Amount, target?: {max, min, about,
  kind}, eaten_vs_target?, eaten_and_planned_vs_target? (when something is planned): {level, percent, left,
  over_by, within_tolerance?}}}, alerts, alerts_if_planned_food_is_eaten, pattern_alerts, about_tolerance_pct?,
  meal_carbohydrate?, dialysis?}`. `left = target − value` only when no entry misses the value and the total is not
  above the target (as Today's bar); `over_by = value − target`. `meal_carbohydrate` only when
  `log.has_meal_carb_goals(profile)`: `{goals_set, tolerance_g, meals: {meal: {goal_g, eaten_g, not_listed_by,
  treating_a_low_g, planned_g, left_g, over, over_if_planned_food_is_eaten}}, note}` (`over` from the app's own
  meal alerts; carbohydrate that treated a low never counts toward a meal). `dialysis` unless "none": `{type}`;
  hemodialysis adds `dialysis_days` (names), `is_dialysis_day`, `since_last_dialysis` (equal to `GET
  /api/log/summary`'s `interdialytic` for that end date) and `notes`.
* `search_foods {query: 1–100 characters, limit: 1–10 = 5}` → `{query, results: [{id, fdc_id, name, brand, source,
  in_app, serving: {description, grams}, units, nutrients_per_serving, warnings_per_serving, kidney_rating,
  notes}], usda: {searched, found? | detail?}, note?}`. First `foods.search_foods` (the person's own and linked
  foods and the built-in list); then, for the remaining room, FoodData Central through `foods.usda_credential` (own
  key, else the shared key and its quota; the hourly guard) and `foods.usda_search_records` (one search, never
  saved: `id: null`, `in_app: false`), each record mapped by `map_usda_record` and
  `stored_food_values`; a record whose `fdc_id` is already listed is skipped. `units`: `serving`, `g` when the
  serving weight describes the values (`foods.weight_known`), and the measures the serving description lists.
* `check_meal {items: [{food: 1–100, amount?: > 0, unit?: 1–40, food_id?, fdc_id?}] (1–20), date?, meal?: breakfast |
  lunch | dinner | snack}` → `{date, meal, saved: false, items: [{food, matched: {food_id, name, brand, source,
  in_app, fdc_id?}, how_matched: food_id | fdc_id | name | only_match, amount: {as_asked, servings, grams}, serving,
  nutrients, warnings, kidney_rating, counted_as_treating_a_low, note?}], unresolved: [{food, reason, question, alternatives?, units?,
  food_id?, name?}], totals: {key: Amount} | null, day_with_these_items?: {key: {name, unit, total: Amount, target?,
  level?, percent?, left?, over_by?}}, alerts?, pattern_alerts?, meal_carbohydrate?, notes}`.
  * Finding the food: `food_id` (`foods.fetch_user_food`; another person's own food is `unknown_food_id`), else
    `fdc_id` (a USDA food from `search_foods`; see "USDA foods by `fdc_id`" below), else the
    app's search on the words (filler words dropped; plural and singular merged; then, for up to 6 words, one word
    left out at a time, which is never certain). Certain only when exactly one candidate is named by the words: its
    exact name (commas included), a name without a comma, the first part of a "Noun, kind" name or its two first
    parts the natural way round ("Juice, apple" is apple juice; "Chocolate, milk" is milk chocolate, never
    "chocolate milk"); or when the search finds a single food with every word, whole and in that natural order
    (the brand before or after). Otherwise `several_matches` with up to 5 alternatives (the named ones first),
    never a guess. Other reasons: `no_match`,
    `unknown_unit`, `servings_only` (a food whose serving weight does not describe its values), `amount_too_large`
    (above `MAX_SERVINGS` or `MAX_GRAMS`).
  * The amount: `serving` (default 1), `g` (`log.resolve_servings`), or a measure the food's `serving_desc` lists
    (`measures.food_measures`: "1/2 cup, 4 fl oz (124 g)" → cup = 2 servings, fl oz = ¼ serving; a size serving
    such as "1 medium" also answers to a word of the food's name, "banana"). No other conversion: no cups to
    tablespoons, no mL to g, and "oz" never means "fl oz". A quantity and measure inside `food` ("white rice 1
    cup", "2 slices of toast") count when `amount` and `unit` are absent.
  * Values: `scale_nutrients(raw, servings)` (the log's snapshot rule) and `food_warnings(…, scope="in this
    amount")`. A `hypo_treatment` food counts as treating a low (`log.resolve_purpose`, the entry sheet's default):
    no carbohydrate warning and no meal carbohydrate.
  * Projection: the items as planned rows (meal `unassigned` when no `meal` is given) next to the day's own rows
    → `log.day_figures` (projected totals, status and alerts) and `log.day_pattern_alerts`; the same numbers as
    planning those entries (`tests/test_mcp.py`). `meal_carbohydrate` (a profile with diabetes, `meal` given):
    `{meal, goal_g, these_items_g, meal_with_these_items_g (eaten + planned + items, low treatments left out),
    treating_a_low_g, not_listed_by, left_g, over (the projected meal alert), tolerance_g}`.

### USDA foods by `fdc_id`

An item may name a USDA food by the `fdc_id` `search_foods` shows (`in_app: false`). `place_item` looks for the food
in the person's list first (`foods.fetch_user_usda_food`: a built-in food carrying that id, or a USDA food they
imported; nothing is fetched). Otherwise it fetches FoodData Central's record for that id through the same key
resolution, hourly guard and SSRF-checked transport as `search_foods` (`foods.usda_credential`, `foods.usda_record`)
and maps it as an import would (`map_usda_record`, `foods.usda_unsaved_row`: the `foods` row it would store, as a
dict, `id: null`). `check_meal` stops there: nothing is added, the item says it is not in the person's list yet.
`log_food` and `save_recipe` add it to the list inside their transaction with `foods.add_usda_food` (the code
behind `POST /api/foods/usda/import`: the one shared `usda` row for the id, updated in place or inserted, linked to
the person) and then use the saved row by its new food id. A failed lookup is an `unresolved` item
(`usda_unavailable`: no key, not shared, quota or hourly guard, USDA error; `unknown_fdc_id`: USDA has no such
food). `food_id` wins over `fdc_id` when both are given.

### Writes (scope `assistant:log`)

Both tools place their items with `place_items` (the code `check_meal` uses; an unresolved or ambiguous item is
never guessed) and are all or nothing: if any item is unresolved the answer is `{saved: false, unresolved: […],
notes}` (plus the date, meal and status, or the recipe's name) and **nothing** is written, USDA additions included. Otherwise `write_once` runs one `BEGIN IMMEDIATE`
transaction: USDA foods added to the list, the rows saved by the existing code, one audit row, commit; any exception
rolls everything back. Nothing is edited or deleted; a repeated call saves again unless it carries the same
`request_key` ("Retries" below).

* `log_food {items: (1–20, as check_meal), meal: breakfast | lunch | dinner | snack, date?, status?: eaten |
  planned = eaten, purpose?: hypo | none}` → `{saved: true, date, meal, status, entries: [{entry_id, date, meal,
  status, food_id, food_name, servings, grams, nutrients (unknown null), purpose, counted_as_treating_a_low}],
  added_to_foods: [{food_id, fdc_id, name}], totals: {key: Amount}, day: <get_today's answer for that date>, notes}`.
  Each entry is made by `log.insert_logged`, the function behind `POST /api/log` and `/api/log/batch`, from a
  `LogCreate` (so the date, amount and food-visibility rules are the log API's: `validate_date`, no future limit,
  `servings`/`grams` bounds; an amount in `g` is stored as grams like the API). `purpose` goes through
  `log.resolve_purpose` as in the API: `hypo` marks food eaten to treat a low (counted in the day's totals, never
  toward a meal's carbohydrate goal, never warned about or held back), `none` clears the automatic mark of a
  `hypo_treatment` food, and left out keeps that automatic mark. Saved entries carry no `warnings` or
  `kidney_rating`. `day` is `get_today` run after the commit; if it fails the answer still says `saved: true`
  (`day: null`, with a note).
* `save_recipe {name: 1–60, ingredients: (1–30, as check_meal items), servings: > 0 and ≤ 100, source_url?}` →
  `{saved: true, meal: {id, name, note, items: [{food_id, food_name, servings, serving_desc, nutrients}]},
  servings_made, source_url, totals_whole_recipe: {key: Amount}, totals_per_serving: {key: Amount},
  added_to_foods, notes}`. The saved meal (`meals.insert_template`, `meal_hint` null) holds the ingredients for the
  **whole recipe** in `items_json`, the count in `servings_made` and the link in `source_url` (schema step 21; before it
  the count and the link were the note `Makes N serving(s). Source: <url>`, and step 21 reads them back from that
  sentence). `source_url` is an `http`/`https` address with a host, at most 900 characters, with no whitespace, control
  character, user name or password; it is stored as text and **never fetched**. The note is left empty. `totals_per_serving` is the whole-recipe total divided by
  `servings` (arithmetic only; unknown stays unknown).
* Activity: `assistant.food_logged` (target `api_token` id; details `via` (the token's name), `entries`, `status`,
  `meal`, `date`, `foods_added`) and `assistant.recipe_saved` (target `meal` id; details `via`, `name`,
  `ingredients`, `servings`, `foods_added`), both in the person's own activity list. They keep the token's name
  because the person needs to know which assistant saved; never the token or its prefix. A refused or unresolved
  call writes no row.

### Remembering a taste (scope `assistant:prefs`; note 09 §4.8b)

Code `app/mcp/preference_tool.py`; tests `tests/test_mcp_prefs.py`, `tests/test_assistant_ui.py`, `tools/e2e/mcp_smoke.py`. One tool,
`set_food_preference {food_id | category, preference: like | less | not_for_me | clear, request_key}`: exactly one of `food_id` and
`category`, `request_key` required (the same 8 to 64 characters as `log_food`'s), `neutral` not offered (the person's "stop learning"
switch is not a taste). The schema is Ask's (`chat_preference.INPUT_SCHEMA`) plus `request_key`.

* **Checks** are Ask's own, extracted from `chat_preference` and shared (`resolve_food`, `resolve_group`, `held_preference`,
  `group_state`, `check_food_room`, `check_group_room`, `unchanged`): a food the person may use (`foods.fetch_user_food`: another
  person's food and an unknown id give the same words), a category of the person's (`foods.visible_categories`, matched ignoring case
  and spacing), the 1,000 / 500 / 50 limits told to the model, and a request that changes nothing changes nothing.
* **A low treatment is never narrowed.** `not_for_me` is refused (an `isError` result that says only the person can do it, in the app;
  nothing written, no key, no audit row, not counted) for a food flagged `hypo_treatment` and for a food group that holds such a
  food visible to the person. The person's own "Not for me" and "Never suggest" leave `hypo_options` and `best_hypo_food` (note 09 §8
  Q1, with its floor), so an assistant's would have changed what a person reads when they are low. `like`, `less` and `clear` are
  allowed (never read there). The module reads no low-treatment code (`hypo`, `swaps`, `insights`, `messages`; a test reads its names).
* **The write** is one `BEGIN IMMEDIATE` transaction (`begin_immediate`): a food through `guidance.api.apply_preference(conn, user_id,
  food_id, preference, 'assistant')`, the code `PUT /api/guidance/preferences/{id}` runs (it returns the previous value and does not
  commit; `_store_preference` is it plus the transaction), `clear` through `drop_preference` (`DELETE`); a food group by reading the
  person's `guidance` setting and writing it whole through `SettingsStore.update_user`, moving only that group among the three lists
  (what the page does with `PATCH /api/me/settings`; an env lock or an invalid value is told to the model); then, only if something
  changed, the audit row; then the `request_key`; then commit. A group has no `source` (the setting does not carry one).
* **Audit** `assistant.preference_set` (target `api_token` id, actor the person, in the person's own activity list): details `via` (the
  token's name), `kind` (`food` or `group`), `name`, `old` and `new` (`none | like | less | not_for_me | neutral`; `new` is `none` for
  `clear`), `food_id` for a food. A request that changes nothing writes no row and leaves the person's own row (and its `source`) as it was.
* **Retries.** The key is stored as for `log_food` (`assistant_request_keys`, tool `set_food_preference`, `saved_json` `{kind, name,
  preference}`; no migration). A second call by the same token with the same key within 24 hours is looked up first (before the
  checks and the cap): `{saved: true, duplicate: true, target, preference, note}` where the note says nothing was changed again; it is
  not a new change, and the same key on another tool is refused as before.
* **Limits.** The per-token 60 requests a minute (every request counts), and **30 changes a day per token**: `ratelimit`
  `mcp_prefs`, a sliding 24 hours keyed `token:<id>`, taken after validation, the low-treatment rule and the duplicate lookup, before
  the write (so refused calls and retries do not count; a repeat of the same value that passes does). Past it: `429`, `Retry-After`, `{"detail":
  "Too many changes from this assistant today. Try again later.", "retry_after": n}`. In memory, so a restart empties it, like the other limits.
* **The answer** is `{saved: true, target: {kind, name}, preference, note}` (plus `duplicate: true` for a retry), about 400 characters:
  what was set (`Remembered: Salmon (food): less often.`, a group's `not_for_me` is "never suggest"; `Cleared: nothing is saved for the food
  Salmon now.`) and where to undo it (Settings → Meal guidance → Your food preferences, or "→ Kinds of food" for a group). It carries
  no other food, no preference list and no previous value, and no `source` or `reminder` key (there are no numbers in it).
* **Seen in the app.** Settings → Meal guidance → Your food preferences lists a row with `source = 'assistant'` as "from your
  assistant" (the list shows no token name) with the usual Remove / Suggest again (`views/guidance.js` `SOURCE_NOTE`); the activity list
  says "Assistant remembered a taste" with the name, `old → new` and the token's name (`views/settings.js`). `GET /api/guidance/preferences`
  answers `source: assistant`, `export.json` carries it and `ImportFoodPreference` accepts it (`mock/import.js` and
  `tests/data/import_vectors.json` follow). The browser sees no new route and the demo no new shape.
* Ask never runs this tool (`Call.asker` set → refused) and a token never changes Ask. Ask's **Undo** of a card that replaced a row the
  assistant set puts that row back with `source: assistant` (the PUT takes the three sources), so the label survives an undo.

### Retries (`request_key`, schema step 11)

Chat clients retry tool calls, so `log_food` and `save_recipe` take an optional `request_key` (string, 8–64 characters
of `A–Z a–z 0–9 _ -`; anything else is an `isError` result and saves nothing). The tool descriptions and the server
instructions tell the model to send a fresh key per intended save and to reuse it only to retry that save. Code
`app/mcp/request_keys.py`; without a key nothing changes.

* Table `assistant_request_keys` (`m011_assistant_request_keys.py`): `key_hash` (`PRIMARY KEY`, 64 hex characters:
  the SHA-256 of the token's id and the key, never the key), `user_id → users` and `token_id → api_tokens` (both
  `ON DELETE CASCADE`), `tool`, `saved_json` (`{"entry_ids": […], "added_to_foods": […]}` for `log_food`,
  `{"meal_id", "servings_made", "source_url", "added_to_foods"}` for `save_recipe`), `created_at`.
* The key is written **inside the save's transaction** (`write_once`), so a failed or unresolved save stores no key and
  a successful one always does. A second call by the **same token** with the same key within **24 hours** saves
  nothing, writes no audit row and answers `{saved: true, duplicate: true, …}` in the shape of the first answer, with a
  note ("a call with this request_key already saved this; if this was a different save, call again with a new
  request_key"). The entries (or the saved meal) are read from the database again for that person
  (`fetch_entry` / `fetch_template` are scoped by `user.id`), so it shows edits; deleted rows are left out with a note,
  and when none is left the answer is `{saved: false, duplicate: true, notes}` and **nothing is saved again** (a new
  key saves). `day` is `get_today` for the entries' date, as for a fresh save. The items of the repeat are not
  compared with the first call's.
* A retry that raced the first call and was waiting for the write lock finds the key inside the transaction, rolls
  back and answers the same way. The same key on the other tool is an `isError` result.
* Every lookup is scoped by `user_id`, `token_id` and the hash, so another token or another person with the same key
  text is independent. Rows older than 24 hours are ignored, deleted by the next keyed save and by the daily
  housekeeping (`purge_old`, like `api_tokens.purge_ended`). The person's activity is unchanged: a duplicate is not a save.
* The in-app Ask chat saves through the same two functions with `request_key` made from its own `request_id` and no token:
  `request_keys.find` / `remember` with `token_id=None` use `assistant_ask_keys` (schema step 13, "Saving from the chat"
  above); the MCP side is unchanged.

### Not in parts B and C

The assistant (through a token) cannot edit or delete anything, apart from the one value `set_food_preference` replaces or clears
for a token with `assistant:prefs`; no MCP resources or prompts; no
activity-log row per read call (the token's `last_used_at` is the trace); the demo has no assistant.


## Device tokens and `/push/v1` (phone shortcuts; design note 12, schema step 19)

Spec `docs/dev/research/12-phone-push-tokens.md`; code `app/push.py`, the device family in `app/auth/api_tokens.py`, `context_for`,
`is_watch_source` and the same-reading check in `app/body.py`, `app/migrations/m019_body_token.py`; guide `docs/push.md`; tests
`tests/test_push.py`, `tests/test_device_tokens.py`, `tests/test_migration_m019.py`. A person makes a **device token** in Settings and
pastes it into a Shortcut on their phone; the Shortcut sends the latest weight and blood pressure to the person's own server. The
token can **only add** weights and readings to its owner's log: it reads nothing, changes nothing and deletes nothing. The server is
described first; "The screens" below is the Settings "Phone shortcuts" block, the "from a shortcut (name)" label on the weight and blood
pressure screens, the admin's "Revoke tokens" and the demo's twin (code `js/views/settings.js`, `js/views/body.js`, `js/views/body_trends.js`,
`js/engine/body_ui.js`, `js/mock/auth.js`; tests `tests/test_push_ui.py` with `tests/js/push_page.mjs`, `tests/test_settings_ui.py`,
`tests/test_body_ui.py`, `tools/e2e/push.py`; the handbook recipe is "From a phone shortcut" on `handbook/docs/app/weight-and-blood-pressure.md`).
No new dependency, no JS twin of `/push` (no browser code calls it: the Shortcut does).

### The second token family (`app/auth/api_tokens.py`)

Same table `api_tokens`, same hash-only storage, expiry, housekeeping, `revoke_all` and generic 401; no schema change for the tokens.

| | assistant | device |
|---|---|---|
| prefix and pattern | `kha_` + 43 base64url characters | `khd_` + 43 base64url characters |
| scopes | `assistant:read`; `assistant:log` and `assistant:prefs` (each implies read only) | a **shortcut** token: exactly `body:write`; an **app** token (note 38 §5.5): `body:write` and `app:add` (`app:add` implies `body:write` only); an **app_sync** token, "The iPhone app, both ways" (note 39 §5.1): also `app:sync` (implies `app:add` and `body:write`; nothing implies it, so an app token is never widened). The person chooses the kind, never a scope |
| instance switch | `assistant.enabled` (`ASSISTANT_ENABLED`) | `push.enabled` (`PUSH_ENABLED`); `app:sync` also needs `push.app_sync` (`PUSH_APP_SYNC`) |
| accepted at | `POST /mcp` | `POST /push/v1/body`, and `GET /push/v1/check` to test it; an app token also `POST /push/v1/sync`, and `GET /push/v1/sync` to test it; an app_sync token also `GET /push/v1/about` and the gateway `/push/v1/api/<path>` |
| made in | Settings → Assistant access | Settings → Phone shortcuts |

* **Families do not mix.** `authenticate(request, conn, scope)` derives the family from the scope the route asks for and, before any
  lookup, checks that family's switch and that the presented token has that family's prefix pattern. A `kha_` token at `/push` and a
  `khd_` token at `/mcp` are the generic 401 of their surface and count toward the address's sign-in limit like any wrong token.
  `parse_scopes` never lets one family's scope imply the other's, and a stored row naming scopes of both grants nothing. The 401 text
  differs by surface (`A valid device token is required (Settings → Phone shortcuts).` at `/push`).
* **Per family**: at most 5 active tokens a person (`MAX_ACTIVE`), expiry 30, 90 (default) or 365 days, or never (both families). The 20-an-hour limit on making
  tokens (`api_tokens`) and the recent-password rule are shared by both.
* **Routes**: `GET /api/me/tokens?family=assistant|device`, `POST /api/me/tokens` with `family` (default `assistant`: the Assistant
  access screen is unchanged), `DELETE /api/me/tokens/{id}` (either family), `DELETE /api/me/tokens/{id}/body-rows` (below). A device
  token's list item is a `TokenItem` plus `sent: {weights, readings}`: how many rows it sent that are still in the log (the Settings block
  names the count before "Delete what it sent"). A device token's `POST` answer carries `"sent": {"weights": 0, "readings": 0}` and
  `pair_url` (below).
* **Revoking**: `revoke_all` (password change or reset, account disabled or deleted, the admin's "Revoke tokens") ends **both families**;
  `GET /api/admin/users` shows `assistant_tokens` and `device_tokens` counts. `api_token.created` is audited with `family`.
* **The switch** `push.enabled` (instance, bool, default **false**, env `PUSH_ENABLED`; Server administration → Server settings →
  "Phone shortcuts"; the group is the one line added to `js/views/settings.js`). Off: `GET` still lists (`enabled: false`) and `DELETE` still
  revokes, `POST /api/me/tokens` with `family: "device"` answers `409`, and `/push/v1/body` gives the generic `401` to every request with
  no lookup and no count toward the sign-in limit. On again: tokens that have not expired or been revoked work again.

### `GET /push/v1/check` (the token check, note 15 §4.3)

The iPhone app's **Test connection**. The same checks as `POST /push/v1/body` up to the per-token limit: `Origin` (`403`, the path is in
`BEARER_PATHS`), any method but `GET` (`405`, `Allow: GET`), the device token with `body:write` (the generic `401`; switch off: the same,
no lookup) and the shared `push_body` hour of the token (`429`). Then `200 {"ok": true}` with `Cache-Control: no-store`. It reads no body,
stores nothing but the token's `last_used_at`, and names nothing of the person. Tests: the check section of `tests/test_push.py`.

### `POST /push/v1/sync` (the iPhone app sends what it added; note 38 §5.5, schema step 37)

Code `app/app_sync.py`; guide `docs/push.md` ("Sending from the iPhone app"); tests `tests/test_app_sync.py`, `tests/test_migration_m037.py`,
the app parts of `tests/test_push_ui.py`; the phone's side is in "Device mode" (`js/mock/server_sync.js`). The phone keeps the log (note 38 D2, local-first). When the server can be reached, the app sends
the **new** rows it made, with an **app** token (`khd_`, scopes `body:write app:add`, made in Settings → Phone shortcuts with "What it is
for: The iPhone app"). Edits and deletes made on the phone are never sent. The token reads nothing and cannot change or delete a row.

Checks, in order: `Origin` (`403`; the path is in `BEARER_PATHS`); any method but `GET` and `POST` (`405`); a device token with `app:add`
(the generic `401`, also for a shortcut token; switch `push.enabled` off: the same, no lookup); the token's **60 requests an hour**
(`ratelimit` `push_sync`, its own hour, separate from `push_body`; `GET` counts too) → `429`; `Content-Type: application/json` → `415`;
at most **256 KiB** → `413`; one JSON object, strict JSON, at most **200 rows** in all lists together, at least one, unknown fields refused
→ `400`. Every row is checked by its normal create model, so the limits and the words are the same:

| list | model | extra fields | stored as |
|---|---|---|---|
| `foods` | `FoodCreate` (`POST /api/foods`, with the additive scan) | `client_id`; `source`: `custom` (default), `usda` (needs `fdc_id`) or `off` (needs `gtin`); `fdc_id`; `source_url`, `source_license` (the values an import accepts) | see below |
| `entries` | `LogCreate` (`POST /api/log`) without `food_id` | `client_id`, `food` (below), `created_at` (UTC, as the export writes it; optional) | `log.insert_entry`, nutrients recomputed from the food, `client_id` kept in `log_entries.client_id` |
| `labs` | `LabCreate` (`POST /api/labs`) | `client_id`, `created_at` | as `POST /api/labs` |
| `symptoms` | `SymptomCreate` (`POST /api/symptoms`) | `client_id`, `created_at` | as `POST /api/symptoms` |
| `weights` | `WeightCreate` (`POST /api/body/weights`) | `client_id`, `source_key` (the Health key the phone holds; optional) | `source = 'shortcut'`, `api_token_id` = the token |
| `readings` | `BloodPressureCreate` (`POST /api/body/blood-pressure`) | `client_id`, `source_key` | `source = 'shortcut'`, `api_token_id` = the token |
| `meals` (note 39 step 8; the phone sends them only with a token both ways) | `MealTemplateCreate` (`POST /api/meals`) with `items: [{food, servings}]` (`SyncMealFields`) | `client_id`, `created_at` | `meals.insert_template`, its `client_id` the phone's; found again by `client_id` (no receipt, so not in the day cap); a meal whose food this server cannot find is skipped as `food_not_found` |

The first problem is `400 {"detail": "entries.3.date: …", "field": "entries.3.date"}`; nothing is stored. A model-level rule has no
field name: `labs.0: unit 'x' is not accepted for potassium; …`. A `client_id` is a UUID in its 36-character form, stored lower-case;
two rows of one list with the same one are a `400`. `food_id` is refused: ids on the phone mean nothing here. Grams for a food whose
serving weight does not describe its values is the log route's `400` (`entries.N.grams: …`).

**Which food an entry is** (`food`, exactly one key):

* `{"client_id": "<uuid>"}`: a food in `foods`, in this request or an earlier one by any app token of the same person.
* `{"builtin": {"fdc_id": n, "name": "…"}}`: a built-in food by the keys the built-in list is kept up to date by
  (`foods.import_builtin_foods`): `fdc_id` when it has one (the curated foods carry a negative one), else its name. `data_import.builtin_match`.
* `{"usda": {"fdc_id": n, "name": "…", "serving_g"?: g}}` and `{"off": {"gtin": "…", "name": "…", "serving_g"?: g}}`: a shared food this
  server already holds. One already in the person's list is used by its id or barcode alone; otherwise the shared row must agree on the
  serving weight (when given) or the name, as an import checks it (`data_import.shared_match`), and is then linked to the person.

A `foods` item with `source: usda` or `off` is the same lookup, with the import's fallback: the person's list, then the server's shared row
(linked), else the person's own copy made from the item (`fdc_id` or `gtin` and the licence kept), as `POST /api/me/import` keeps a shared
food this server lacks. A shared row is never made from the phone. A `custom` item is the person's own food: one identical to a food they
already have is reused (the import's `food_key`), else it is made as `POST /api/foods` makes it.

**Storing**, in one `BEGIN IMMEDIATE` transaction, after `require_current_write` checks the token again (`401` if it ended meanwhile):
foods, entries, labs, symptoms, weights, readings. For each row:

* A receipt for `(person, kind, client_id)` exists → `already_there`, nothing written. Receipts outlive the row, so a row deleted here is
  not sent back. (A food whose row was deleted is made again when it comes with the request, and its receipt is moved to the new row.)
* Already here by its content → `already_there`, a receipt with `added = 0`: an entry with the same `client_id` (the offline outbox), or
  with `created_at` and the same date, meal, food, amount and status (a file the phone exported was imported here); a lab or symptom with
  `created_at` and the same content; a weight or reading with the same `source_key`, or the same date, `HH:MM` and numbers of a row that
  is not `manual` (the `/push/v1/body` rule; no receipt then).
* Its food cannot be found → `skipped.food_not_found`; the day is full (30 symptoms, 20 weights, 30 readings) → `skipped.day_full`.
  No receipt, so sending again tries again.
* Else it is added and gets a receipt with `added = 1` and the token.

At most **2,000 new receipts a token in 24 hours** (counted from the receipts): past it the request is rolled back, `429` with
`Retry-After` (when the oldest receipt of the day is a day old). Rows already there make no receipt and do not count. One audit row
`app.rows_added` (target the token, details `via` = its name and the counts added; in the person's activity list as "The iPhone app
added to your log") when something was added.

**The answer**, `200`, `Cache-Control: no-store`, counts only:
`{"added": {foods, entries, labs, symptoms, weights, readings}, "already_there": {…the same keys}, "skipped": {food_not_found, day_full}}`.
`added.foods` counts own foods made and shared foods newly linked. The log line holds the token's id and the totals, never a value.
`GET /push/v1/sync` with the same token answers `{"ok": true}` (the app's test of an app token; one of the 60 an hour).

**Receipts** (`app_sync_rows`, schema step 37) are server-local, like `api_token_id`: not in the export, removed with the account, kept
(without the token) when a token is purged. The person sees what a token sent: `sent` in the token list (rows its receipts say it added
that still exist; weights and readings by `api_token_id`), "from a shortcut (name)" on weights and readings, and the activity row.
**Delete what it sent** (`DELETE /api/me/tokens/{id}/body-rows`) also deletes the app token's entries, labs and symptoms with `added = 1`,
and its own foods with `added = 1` that no entry or saved meal of the person uses; rows found already here, and rows the person typed,
stay. An entry the person edited here is still the token's (unlike a weight, whose edit makes it `manual`).

**Not in this step**: edits and deletes from the phone, anything read back, saved meals and recipes, food preferences, settings.

### Sharing (`app/sharing.py`, design note 19)

A person (the owner) makes a link in Settings → Care team; someone with an account on the same server (the grantee) accepts
it, then reads the areas the owner ticked. Every route needs a session and answers 404 while `sharing.enabled` (instance, default
**off**, env `SHARING_ENABLED`) is off and in `AUTH_MODE=none`.

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/shared` | user | → `{people: [{id, name, username, areas, since, until, role}], invites: [{id, name, username, areas, role, days, expires_at}]}`: the Care teams you are on and the invites waiting for your answer, while the other account is active |
| `POST /api/shared/invites/{id}/accept` | user | → 201 the item of `GET /api/shared`; a newer invite from someone whose team you are on replaces the share; 409 at 10 shares; audit `care.invite_answered` (`answer: accepted`) in the owner's activity |
| `POST /api/shared/invites/{id}/decline` | user | → 204; audit `care.invite_answered` (`answer: declined`) in the owner's activity; 404 if not yours, answered or lapsed |
| `DELETE /api/shared/{id}` | user | → 204: stop seeing it; audit `share.ended` (`by: grantee`) in the owner's activity; 404 if not yours |
| `POST /api/shared/info` | user | `{code}` → `{name, username, areas, days, expires_at}` without using the link up; a wrong, used, cancelled or expired link (or one from a turned-off account) is the generic 404 "That link does not work. Ask for a new one."; your own link is 400; 20 tries an hour per account and per address (`share_link`) |
| `POST /api/shared/accept` | user | `{code}` → 201 the item of `GET /api/shared`; a newer link from someone who already shares with you ends the old share (`ended_by: replaced`); 409 when the owner already shares with 10 people; audit `share.accepted` in the owner's activity |
| `GET /api/shared/{id}/profile` | any area | → `{name, ckd_stage, dialysis, diabetes, dialysis_days, week_start, weight_kg, targets}` (`SharedProfile`: no date of birth or other profile field; `weight_kg` is `null` unless `body` was shared, since only the body pages use it) |
| `GET /api/shared/{id}/log?date=`, `/log/range?start=&end=`, `/log/summary?start=&end=` | `food` | as `GET /api/log`, `/api/log/range` and `/api/log/summary` answer the owner |
| `GET /api/shared/{id}/labs` | `labs` | as `GET /api/labs` |
| `GET /api/shared/{id}/body/summary`, `/body/weights`, `/body/blood-pressure` | `body` | as the owner's `/api/body/*` |
| `GET /api/shared/{id}/symptoms` | `symptoms` | as `GET /api/symptoms` |

* **One check.** Every `/api/shared/{id}/…` read goes through `shared_owner(area)`: the row is the signed-in person's share, active,
  both accounts active, and the area was shared. It returns the owner's `User`, and the handler calls the owner's own route function
  with it, so the answer is exactly the owner's and no query is written twice. Anything else is one 404 `"Not shared with you."`.
  The only writes on someone's data are the helper routes below; a suggestion (note 29) writes nothing to their log (`tests/test_sharing.py` lists the methods and
  `tests/test_care_team.py` checks each goes through `care_helper`).
* **The link** is in the URL fragment, like invites: 16 hex characters of id and a 256-bit verifier, only the SHA-256 of which is
  stored (`hmac.compare_digest`). Accepting clears the link's fields, so it works once.
* **Activity.** The first read of a share each UTC day sets `last_viewed_at` and writes `share.viewed`. Rows that concern the owner
  target the owner (`target_type: user`), so they land in the owner's activity; the owner's own actions target the share.
  Rows a grantee writes there (`share.accepted`, `share.viewed`, `share.ended` by the grantee) keep no `ip_prefix`. An admin's
  End sharing also writes `share.ended` (`by: admin`) for the other side of each accepted share (the owner's choices, 2026-11-06).
* **Shared day loading.** The shared food-day read starts when the Visit page opens, independently of other summary reads.
  A per-box request guard discards older success and failure replies when changing date or person. Failure offers Retry for
  that person and date. Separate day boxes can load independently.
* **End date.** `accept` sets `ends_at` from the link's `lasts_days` (schema step 25). `expire(conn)`, run by every sharing route
  and the admin's count, ends each share past it (`ended_by: owner`, the owner chose the date) with `share.ended` (`by: time`, no
  actor) in the owner's activity. A newer link that replaces a share brings its own end date.
* **Health-card loading.** Trends' symptom and weight/blood-pressure cards clear old content before a new read,
  including when changing people or periods. The body-chart redraw cache clears too. Failed reads show Retry;
  only the latest request can replace the loading, error or completed state.
* **Admin.** `GET /api/admin/users` has `shares` (active shares and unused links the person is on either side of);
  `DELETE /api/admin/users/{id}/shares` *(re-auth)* ends them all → `{ended: n}`.
* **Screens.** `js/views/sharing.js` draws the Settings block and takes `#/share/<code>` into memory at page load (the address bar is
  cleared), then asks in `#sheet-share` once someone is signed in; nothing is accepted before **Accept**.
  In the Settings block only the newest load of the list draws (a counter per block), so Stop sharing and Make a link at once
  cannot redraw an older list. A link just made stays with the block through later loads, and a load that fails, until the list
  no longer has it as unused; only the load that made it moves the focus to it (`tests/js/sharing_list_loading.test.mjs`).
  Checking another link clears the old Accept code; late info/accept responses or focus callbacks cannot change a newer
  or closed question. **Open** shows the Visit
  prep page (`js/views/visit.js`) in its shared mode: the reads come from `KH.sharing.reads(id)`, headings and the banner name the
  owner, parts that were not shared say so, and a day card lists one day's food. The page has no control that writes.
  **Trends** opens `js/views/trends.js` in its shared mode (`KH.views.trends.openShared`): the charts and period summary read
  `reads.range` / `reads.summary`, `KH.symptoms.trends` and `KH.bodyTrends.show` take the share as `source`, the `#trends-shared`
  banner names the owner, and the CSV export, the insights card and the Visit prep link are hidden. The Trends tab, or any other way
  in, shows the signed-in person's own data. Shared weight charts use only the owner's profile for the dry-weight line.
  If that profile cannot be loaded, omit the line; never fall back to the viewer's profile, including on resize.
  A new Trends food request clears the old charts, tooltip and period summary
  before loading, including when changing people or periods. Failure shows an unavailable message and Retry; an older
  request may not replace the latest loading, error or completed state.

### Care team (`app/sharing.py`, design note 25)

The screens call sharing the **Care team** (Settings → Care team, its own section after Account). Each share has a `role`:
`viewer` (the read-only share above) or `care_helper` (also plans meals for the owner and uses their shopping list). The owner
changes it in place (`PUT /api/me/shares/{id}/role`). Someone with an account can be invited by user name; the invite waits in
`care_invites` until they accept or decline in their own Settings → Care team. Links stay for everyone else.

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/shared/{id}/foods?q=&limit=` | Care helper | the food search as the owner sees it (their own foods too) |
| `GET /api/shared/{id}/plan/shopping?start=&end=` | Care helper | as `GET /api/plan/shopping` answers the owner |
| `POST /api/shared/{id}/log`, `/log/batch` | Care helper | as `POST /api/log` and `/log/batch` on the owner's log, always `planned` (`eaten` is 400), `client_id` ignored; each entry records the helper (`added_by`) |
| `PUT /api/shared/{id}/log/{entry_id}` | Care helper | `{date?, meal?, servings?, grams?, note?}` (no `status`, no `purpose`) on a planned entry that is not a low treatment; `If-Match` as the owner's route; eaten or low treatment: 404 |
| `DELETE /api/shared/{id}/log/{entry_id}` | Care helper | the same entries only → 204 |
| `POST /api/shared/{id}/log/clear-planned` | Care helper | as the owner's route: eaten food and planned low treatments stay |
| `POST /api/shared/{id}/guidance/plan-days` | Care helper | as `POST /api/guidance/plan-days` for the owner, with `use_saved_meals` forced off |

* **One check, on every request.** `care_helper` runs `shared_owner`'s check with the `food` area and adds that the role is
  `care_helper` now. A Viewer, a stopped, replaced or expired share, a turned-off account on either side and the switch off are
  all the same 404 `"Not shared with you."`. Entries are looked up in the owner's log only. The write itself runs the owner's own
  function with an `If-Match` of the version just checked, so an entry the owner marks eaten in between is a 412, never changed.
* **Added by.** `log_entries.added_by_user_id` is set on a helper's insert; `Entry.added_by` is that person's name (display name,
  else user name) and null otherwise. It is not part of `version` and not in the export.
* **Activity.** `care.invited`, `care.invite_cancelled` and `care.role_changed` target the invite or the share (the owner's own
  actions); `care.invite_answered` and `care.plan_changed` target the owner. `care.plan_changed` is written at the helper's first
  change each UTC day; `shares.helper_changes` keeps that day's counts for the owner's list (audit rows cannot be updated).
  `note_change` reads and updates the counts and daily activity note under one `BEGIN IMMEDIATE` transaction,
  so simultaneous requests from the same helper cannot lose a count or duplicate that day's note.
* **The same answer.** `POST /api/me/shares/invite` stores the invite with `invitee_user_id` NULL when no active account has the
  name, and answers the same either way. The owner's list shows the name as typed.
* **Saved meals** are not shared, listed or used for a helper unless the person turns on `may_use_saved_meals` (note 25 §7;
  note 29 §4, below).
* **Screens.** `js/views/careplan.js`: "Planning for" on the Plan tab (shown when `GET /api/shared` has a `care_helper` share),
  a banner and Back to my own plan; the helper's own Plan parts are hidden, not reloaded. Requests go to `/api/shared/{id}/…` only;
  `js/offline.js` matches the owner's own routes by exact path, so these are never queued or saved for offline use. Ticks of the
  person's list are kept under `kdl-shop:care:<share id>:<week>`. A 404 "Not shared with you." goes back to the helper's own plan.
  `js/views/today.js` shows "Added by <name>". The demo (`js/mock/care.js`) has a sample Care team and Ana's days as a second set
  of entries with the demo's own twins swapped in.

### The full Care team: switches, the Caregiver, saved meals and suggestions (`app/sharing.py`, `app/care_suggestions.py`, design note 29)

Each share has four switches beside its areas (schema step 31): `may_plan`, `may_log`, `may_use_saved_meals`, `may_suggest`.
`sharing.PRESETS` names three presets over them: `viewer` (none), `care_helper` (plan), `caregiver` (plan and log). `role` in every
answer is worked out by `sharing.role_of`; any other mix is `custom`. Choosing a role sets all four; `PUT …/switches` changes one at a
time. Any switch on adds `food`. Links and invites carry a role; the switches are copied to the share on accept.

| Method and path | Needs | Body → response |
|---|---|---|
| `GET /api/shared/{id}/foods` | plan, log or suggest | as before |
| `GET /api/shared/{id}/plan/shopping`, `POST …/log/clear-planned`, `POST …/guidance/plan-days` | plan | as before; plan-days uses saved meals only when asked and `may_use_saved_meals` is on |

The Care team's Clear planned days question captures its date range when shown; later field edits cannot change what that
confirmation clears. A generated plan preview can be submitted only once. Helper batches do not use `client_id`, so after
any failed response the same preview remains disabled and offers **Review the plan**. Some food may already have arrived;
the helper checks the current plan before generating another preview. No automatic retry or rollback removes food.
| `POST /api/shared/{id}/log`, `/log/batch` | plan (`planned`) / log (`eaten`) | each entry records the helper (`added_by`); a low treatment may be added, also as eaten |
| `PUT /api/shared/{id}/log/{entry}` | see below | `{status?: "eaten", date?, meal?, servings?, grams?, note?}` |
| `DELETE /api/shared/{id}/log/{entry}` | see below | → 204 |
| `GET /api/shared/{id}/meals` | saved meals | as `GET /api/meals` for the person |
| `POST /api/shared/{id}/meals/{meal_id}/apply` | saved meals, and plan or log by `status` | as `POST /api/meals/{id}/apply` (`meals.apply_template`), each entry with `added_by` |
| `POST /api/shared/{id}/suggestions` | suggest | `{date, meal, items: [{food_id, servings}] (1–30), note? (≤ 280), swap_entry_id?}` → 201 the suggestion with `fit` (without the swapped food); 409 when `swap_entry_id` is not a planned food on that day and meal; 400 when it is planned for a low; 400 a food for treating a low or a note the AI text checks refuse; 404 a food the person cannot use; 409 at 10 open for this share; 429 at 20 sent in 24 hours by this person; audit `suggestion.sent` (no note text) |
| `GET /api/shared/{id}/suggestions` | any active share | → `{suggestions: [{id, date, meal, items, note, swap, created_at, expires_at, answer, answered_at}]}` (`answer` `open`, `accepted`, `declined`, `expired`, `ended`; never a reason), newest first, at most 50 |

* **The checks.** `care_helper` (plan or log), `care_planner` (plan), `care_food_search` (plan, log or suggest), `care_saved_meals` and
  `care_suggester` run `_check_share` with the `food` area and their switches, on every request; a switch that is off is the one
  404 `"Not shared with you."`. Inside a route, `CareShare.need(switch)` refuses the same way (an `eaten` entry without `may_log`).
* **Entries** (`_helper_entry`). Not in the person's log: 404. A low treatment (`purpose = hypo`), whoever logged it: 403
  `"Only <name> can change or remove a low treatment."` for any change, move, mark-eaten or removal. Planned: `may_plan`, or `may_log`
  to mark it eaten. Eaten: without `may_log` 404 as before; with it, only an entry this helper added, else 403 `"You can change only
  the eaten food you added."`. Nothing goes back from eaten to planned.
* **Suggestions.** The note goes through `hypo.mentions_low` (refused: "Notes cannot be about lows…") and `messages.BANNED_PATTERN` on
  `guard.fold` text. Items are stored with the food's name and serving as sent. `fit` (`care_suggestions.fit_for`) is the day's
  `projected_status` from `log.day_figures` with the suggested foods added as planned rows, plus their own `totals` and `unknown`;
  for a suggester without the activity area the base calorie target is used, as for the shared day. Accept inserts planned entries
  of the person's own (no `added_by`) through `log.insert_entry`; foods no longer visible are skipped. `sharing.expire_suggestions`,
  run by `expire()`, closes open suggestions after 14 days (`expired`, audit `suggestion.expired` with no actor) and those of an
  ended share (`ended`). Turning `may_suggest` off keeps open ones.
* **A food swap** (schema step 65) is a suggestion with `swap_entry_id`, one planned food of the person. It keeps the food's name and
  amount as they were. Nothing changes until the person taps **Swap it**; then the planned food goes and the new one comes in one
  transaction, in the same saved meal if it was in one. A food eaten, moved or changed since is left alone (409). A food planned for
  a low can never be swapped.
* **Activity.** `care.switches_changed` and `care.role_changed` (the owner's own, target the share); `care.food_logged` once a UTC day
  per helper at their first eaten entry, like `care.plan_changed`; `shares.helper_changes` gains `logged`. `suggestion.sent` and
  `suggestion.expired` target the owner; `suggestion.accepted` and `suggestion.declined` are the owner's own (target the suggestion).
* **Export.** `care_suggestions` in the person's `export.json` (`date, meal, from, note, items: [{name, servings}], swap, created_at,
  answer, answered_at`); `data_import.SKIPPED_SECTIONS` skips it.
* **Screens.** Settings → Care team: a role select (with a disabled **Custom** shown when it applies) and **What <name> may see and
  do**, one checkbox per area and switch, each saved at once; turning on a switch without the food log asks first.
  `js/views/careplan.js` shows a person under **Planning for** when any of plan, log or suggest is on, and draws only what the
  switches allow (Mark eaten, Add as eaten, saved meals, Suggest a meal, Suggest a swap next to a planned food, and Suggestions you sent); opening a person reads the
  switches again, and a 404 reloads them. `js/views/suggestions.js` draws `#plan-suggestions` above the person's own plan.
* **Demo.** `js/mock/care.js` answers every route above: Jordan (plans and suggests) has sent you one suggestion, and Ana's share
  has all four switches on with one saved meal. `KH.mock.care` is checked against `tests/data/care_vectors.json` (roles, limits,
  sentences and the note check).

### Notes from the Care team (`app/care_notes.py`, `app/sharing.py`, design note 37 phases 1 to 2c)

Someone on a person's Care team can write short notes for them when the share has `may_note` on. The **Clinician** preset is a
Viewer plus `may_note` (`sharing.PRESETS["clinician"]`); `may_note` with any other switch is Custom. `may_note` does not add the
food log (a note may be about lab results only): `sharing.FOOD_SWITCHES` are the four that need it. It is a switch on the share,
never an account role: it does not touch `users.role` and grants nothing outside the share. The screens say "Clinician" with
"The app does not check who someone is". Notes need the Care team on and their own instance switch, `care_notes.enabled`
(default **off**, env `CARE_NOTES_ENABLED`); choosing Clinician or `may_note` while it is off is 400
`"Notes are turned off on this server. Your admin can turn them on."`. `GET /api/me/shares` and `GET /api/shared` say `notes`.

| Method and path | Needs | Body → response |
|---|---|---|
| `POST /api/shared/{id}/notes` | `may_note` | `{body, area?, date?}` (`extra="forbid"`) → 201 `{id, area, date, body, version, created_at, edited_at, read_at, replies}`. 400: empty, over 1,000 characters after trimming, the text check, an area the person does not share with you now, a day more than 365 days back or after tomorrow (UTC). 429 at 10 notes in 24 hours by this author for this person (counted from `care_note.written`, so withdrawn notes count); 409 at 500 kept for the person. Audit `care_note.written` |
| `GET /api/shared/{id}/notes` | `may_note` | → `{notes: [...]}`: what you wrote for this person through any share, newest first, with `read_at` and the person's `replies` |
| `POST /api/shared/{id}/notes/{note_id}/replies/{reply_id}/read` | `may_note`, the author | `If-Match` (428, 412) → 204; marks the person's reply read |
| `PUT /api/shared/{id}/notes/{note_id}` | `may_note`, the author | `If-Match` (428 without, 412 changed) `{body?, area?, date?}` → the note, `version` + 1 and `edited_at` when something changed; read is 409 `"<name> has read this note. Write a new one instead."`; audit `care_note.edited` |
| `DELETE /api/shared/{id}/notes/{note_id}` | `may_note`, the author | optional `If-Match`; unread only → 204, read is 409; the row is deleted; audit `care_note.withdrawn` |

* **One check.** `sharing.care_noter` answers 404 while notes are off, then runs `_check_share` with `may_note` and no area, on
  every request. A note is looked up `WHERE id = ? AND owner_user_id = <the share's owner> AND author_user_id = <signed-in person>`;
  anything else is the one 404 `"Not shared with you."`. Writes run under `BEGIN IMMEDIATE`. `tests/test_care_team.py` lists the
  routes with `care_noter` and checks each goes through it.
* **Replies** (schema step 64). The person answers a note they have read, while its writer can still read answers: an active share
  with `may_note` on. A reply is a row of `care_notes` with `reply_to`; every query for notes says `reply_to IS NULL`. It has a note's
  checks and limits (`reply_problem`). One about a low also says "If you are low now, treat it first." The person changes it while
  unread and deletes it any time; the writer sees it under the note. Deleting the note deletes its replies.
* **Alerts** (`app/note_alerts.py`). Two ticks in Settings → Care team, both off at first: email needs `EMAIL_ENABLED` and a
  confirmed address; a notification needs `REMINDERS_ENABLED` and a device with notifications on. A loop looks every five minutes and
  writes only when something goes out. Each way tells a person at most once in 24 hours, claimed before it is sent; a failed send is
  tried again after an hour. The words are fixed ("You have a new note."), with a link to the app: no name, no text, nothing about
  health. The same alert tells a writer about a reply.
* **Who sees a note.** The person and its author only: no other Care team member, no admin route, no AI. `app/ai`, `app/mcp` and
  `app/guidance` never name `care_notes` (`tests/test_care_notes.py` reads their sources). When the share ends, the author reaches
  none of it; the person keeps the note. Deleting the author's account keeps the note with `author_name` (`from.removed: true`,
  shown "account removed"); deleting the person's account deletes their notes.
* **Read and edit.** The author edits or withdraws a note only while it is unread, so a note the person read is always the note
  they read and no history is kept. Marking read takes the version shown, so `read_at` belongs to the text the person saw.
* **Text check.** `care_notes.note_problem`: `hypo.mentions_low` and `DOSING_PATTERN` (insulin, bolus, basal, units, dose, dosing,
  correction, ratio, pump) on `guard.fold` text, refused with `"Notes cannot be about lows, insulin or doses. Talk to <name> directly
  about those."`. Narrower than the suggestion check on purpose: "lab results", "supplements" and "safe" are words a dietitian needs.
  Plain text only, shown with `textContent`.
* **Looks.** A share with `may_note` on writes `share.viewed` at the first read of each area in each UTC hour, with `{area}`
  (`shares.view_hours` keeps the hour and its areas); a read with no area (the profile, the notes) counts once a day as before.
  The person's list shows `last_viewed_area` ("last looked today 14:05 at lab results"). Shares without notes keep one row a day.
* **Activity.** `care_note.written`, `care_note.edited` and `care_note.withdrawn` target the person (written by the author, no
  `ip_prefix`); `care_note.replied` targets the note's writer; `care_note.deleted`, `care_note.reply_deleted` and `note_alerts.changed` are the person's own. All are in `USER_VISIBLE_ACTIONS`; none holds the text. Reading writes no
  row. `care.switches_changed` and `care.role_changed` name `may_note`.
* **Export.** `care_notes` in the person's `export.json` (`date, area, from, body, created_at, edited_at, read_at, replies`); the author's
  export has none; `data_import.SKIPPED_SECTIONS` and the demo skip it.
* **Screens.** `js/views/notes.js`: `#notes` (no tab) lists the person's notes with who, when, what it is about (a link to the day
  or to Labs), the text and Delete; showing a note marks it read, and a 412 loads the list again. The Today card (`#today-notes`,
  under the day's alerts) shows "1 new note from Dee" or "1 new reply from Ana" with Read while there are unread ones. Reply uses
  `#sheet-note` with only the text. Visit prep shows a screen-only line,
  "2 notes from your Care team in this period"; notes are never printed. For the author, Open (Visit prep) and Trends have
  **Write a note** (`#sheet-note`, the day and area in view filled in, 1,000 characters with a counter), and Settings → Care team
  → Care teams you are on has **Notes** (what you wrote, "Read on …" or "Not read yet", Edit and Withdraw while unread).
  Settings → Care team offers the Clinician role and **Write notes for me** while notes are on.
* **The iPhone app** (owner, 2026-11-26): paired both ways, the person's notes and suggestions are the server's, through the gateway
  (`js/mock/server_care.js`, "Device mode"); nothing of a note is kept on the phone. Replies work there too. Writing notes and choosing alerts stay in the web app.
* **Demo.** `js/mock/care.js`: Dee, a Clinician, has written you one unread note about your food two days ago; Ana's share lets
  you write notes. Every route above is answered. The limits, sentences, the text check and the day check are in
  `tests/data/care_vectors.json` (`care_notes`) and replayed by `node tests/js/run_vectors.mjs`.

### Test accounts and Send feedback (`app/test_accounts.py`, `app/feedback.py`, design note 26)

`test_accounts.enabled` (`TEST_ACCOUNT_ENABLED`, off) makes two accounts, `tester` (display name Sam, seeded with the demo's
sample person: a port of `seedSampleData` in `js/mock/seed.js`, same foods, meals, random numbers, profile, labs, weights,
alarm and goal, dates from today) and `tester-helper` (Jo, a `care_helper` share from tester with all four areas). Their one
password is read from `TEST_ACCOUNT_PASSWORD_FILE` (env only; `TEST_ACCOUNT_PASSWORD` is a `ConfigError`), checked against the
password policy for both names. `users.is_test_account` (schema step 28) marks them.

* **`sync()`** runs at start-up (after `auth_bootstrap.startup`), after first-run setup and when an admin changes the switch. On,
  `AUTH_MODE=local` and set up: make the missing accounts (seed, link), enable disabled or locked ones, set the password again
  when the file changed. Off: disable, revoke sessions, tokens and reset links (`test_accounts.disabled`). A missing, unreadable
  or weak file, a real account with one of the names, or another `AUTH_MODE` makes nothing: logged, and shown by
  `GET /api/admin/test-accounts`. It never stops the start.
* **Rules.** Never an admin: `PATCH /api/admin/users/{id}` with `role: admin` is 409, single sign-on groups are skipped, and two
  triggers of step 28 abort any row with both. The Care team only between test accounts: `app/sharing.py` treats a name of the
  other kind as a name nobody has, answers the generic 404 for a link of the other kind, and leaves such rows out of the check and
  both lists. AI: `test_accounts.ai` (`TEST_ACCOUNT_AI`, off) or `resolve`/`resolve_feature` answer `disabled` and
  `require_ai_enabled` is 404 (`ai_on_for`). One shared password: `POST /api/me/password`, `POST /api/me/totp/setup`,
  `DELETE /api/me`, an admin reset link and "must change password" are 409 for a test account.
* **Reset** (`POST /api/admin/test-accounts/reset`, re-auth; `python -m app.admin reset-test-accounts`): 409 while off or when the
  accounts could not be made again (checked before anything is deleted); else delete both users (cascade) and `sync()`. One
  `test_accounts.reset` row.

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/feedback` | test account (else 404) | `{feedback: [{id, screen, trying, happened, useful, unsafe, app_version, created_at, done}], max_length}`, own only, newest first |
| `POST /api/feedback` | test account (else 404) | `{screen, trying?, happened?, useful?, unsafe?}` (`extra="forbid"`; ≤ 2,000 characters a box; one of the two texts) → 201 the item. 20 an hour, 50 a day per account (409), 5,000 kept (409) |
| `GET /api/admin/feedback?state=open\|done\|all&unsafe=&before=&limit=` | admin | `{feedback: [... + username, done_at], counts: {open, done, unsafe_open}}` |
| `PATCH /api/admin/feedback/{id}` | admin, re-auth | `{done}` → the item; unknown 404 |
| `DELETE /api/admin/feedback/done` | admin, re-auth | `{deleted}` |
| `GET /api/admin/feedback.csv?state=&unsafe=` | admin | CSV, oldest first, formula cells escaped |
| `GET /api/admin/test-accounts` | admin | `{enabled, ai, problem, accounts: [{id, username, status, last_login_at}]}` |
| `POST /api/admin/test-accounts/reset` | admin, re-auth | the same shape |

`feedback.user_id` is `ON DELETE SET NULL` and `username` is kept, so a reset keeps the feedback for the admin and the fresh
accounts see none. The server adds `app_version` (the FastAPI app's version) and `created_at`; nothing else is copied in.
`Me.test_account` and the People list's `test_account` tell the page. **Screens:** `js/views/feedback.js` (not in the preview
build): the header button `#feedback-open` (`data-test-only`, shown by `js/views/auth.js`), the sheet `#sheet-feedback`, and
Server administration → Test accounts and Feedback; `js/views/settings.js` adds the settings group (hidden with `?mock=1`), a
"Test account" badge, no admin role choice, and "· test account" in Settings' first line.

### Pairing the iPhone app (`app/pairing.py`, note 15 §4.3)

A device token's `POST /api/me/tokens` answer has `pair_url`: `kidneyhealth://pair?v=1&server=<origin>&token=khd_…` (scheme
`brand.PAIRING_SCHEME`, every value percent-escaped). `server` is `public_base` (`PUBLIC_URL`'s origin, else the request's). It is `null`
unless that is `https://` and a host of letters, digits, dots and hyphens with an optional port, the only form the app takes. It is shown
once, like the token, and is never in the list. Settings → Phone shortcuts draws it as a QR code with `KH.twoStep.qrSvg` (the vendored
`qrcode-generator`), or says why there is none. The iPhone Camera opens the app with it (`CFBundleURLTypes` in
`ios/KidneyHealth-Info.plist`); the app asks "Pair with <host>?" and saves only on **Pair**. `KidneyHealthCore` `Pairing.parse`
must read a link exactly as `pairing.parse` does: `tests/data/pairing_vectors.json` (`tests/data/gen_pairing_vectors.py`) has the links
the server makes and 50 it refuses (another scheme or fixed part, a fragment, a field twice, missing or extra, another version, a server
with a path, user, query or IPv6 literal, a token of the wrong shape, spaces or controls). Tests: `tests/test_pairing.py`, the pairing
checks of `tests/test_push_ui.py` and `tests/test_ios_app.py`, `PairingVectorTests.swift`.

The native app's `SyncModel` ties connection checks and sync work to the saved settings generation. Removing
or saving settings invalidates earlier work: an issued request may finish, but no later request uses those old
settings and its reply cannot restore anchors, status or a rate-limit wait. Changing server or token resets
the Health position and last-send summary; saving identical credentials keeps the position. A refused token
pauses automatic sending until settings are saved or Test connection succeeds. `HealthReading` is the
HealthKit boundary used by the simulator tests; `SettingsTransport` checks the generation before each batch request.

### The iPhone app both ways: the gateway and `GET /push/v1/about` (note 39 §5, plan step 2)

Code `app/app_gateway.py`, `GatewayCaller` in `app/auth/deps.py`, `app:sync` in `app/auth/api_tokens.py`, `GATEWAY_PREFIX` in
`app/security.py`; guide `docs/push.md` ("The iPhone app, both ways"); tests `tests/test_app_gateway.py`, the two-way parts of
`tests/test_auth_coverage.py` and `tests/test_push_ui.py`.

* **The token kind** `app_sync` ("The iPhone app, both ways"), scopes `body:write app:add app:sync`. `POST /api/me/tokens` with
  `kind: "app_sync"` answers `409` (`field: "kind"`) while `push.app_sync` is off; `GET /api/me/tokens?family=device` carries
  `app_sync_enabled`. `authenticate` and `require_current_write` check `push.app_sync` too for `app:sync` (`scope_enabled`), before any
  lookup. Settings → Phone shortcuts offers the kind only while the switch is on, and then says what the token can do.
* **The switch** `push.app_sync` (instance, bool, default **false**, env `PUSH_APP_SYNC`), under `push.enabled`.
* **The gateway** `/push/v1/api/<path>` is a middleware (`GatewayMiddleware`, innermost), not a route. In order: any `Origin`, or a
  `Sec-Fetch-Site` other than `none` → `403` (`CsrfMiddleware`); the body limit is the `/api` route's own (`BodyLimitMiddleware` maps the
  path); a device token with `app:sync` → the generic `401`; the token's **600 requests an hour** (`ratelimit` `push_gateway`, shared with
  `about`) → `429`; the method and path must match a template of `ALLOWED` → else `404 {"detail": "This is not open to the iPhone app."}`.
  Then the request runs as `/api/<path>`, with `Cookie` and `Authorization` removed and a `GatewayCaller` (the owner with the role `user`,
  and the token) in `scope["state"]`. An app-wide dependency, `guard`, checks again that the route the router chose is, by identity, one of
  the listed routes. Every answer has `Cache-Control: no-store`; the log line is `gateway: token <id> <METHOD> <template> -> <status>`.
  The first gateway request of each token each UTC day writes `app.server_used` (`{via: <token name>}`, "The iPhone app read your data").
* **The list** (`ALLOWED`): `GET /api/ai/status`, `POST /api/ai/consent`, `DELETE /api/ai/consent/{provider_id}`, `POST /api/ai/next-meal`,
  `/api/ai/parse-meal`, `/api/ai/recipes`, `/api/ai/chat`, `/api/ai/transcribe`, `/api/vision/label`, `/api/vision/plate`,
  `/api/ai/read-lab-report`, `/api/ai/read-lab-report-text`, `GET /api/foods/usda/search`, `POST /api/foods/usda/import`,
  `POST /api/foods/barcode`, and `PATCH /api/me/settings` and `PATCH /api/me/ai` with only the keys of `BODY_KEYS` (`food.off_consent`;
  `opt_in`: any other key is `403` before the route runs); since plan step 8 also `GET` and `PUT /api/profile`, `GET /api/me/settings`,
  `GET /api/guidance/preferences`, `PUT` and `DELETE /api/guidance/preferences/{food_id}`, `GET /api/foods` and `GET /api/foods/{food_id}`
  (the profile, targets, account settings and food preferences, which the server owns; the two food reads name a preference's food), with
  `PATCH /api/me/settings` taking also `user.units.labs`, `user.units.weight`, `user.units.height`, `body.weight_alarm`, `body.bp_goal` and `guidance` (never the
  theme, the camera, the AI's trust or route; at most 16 KiB); since plan step 9 also `GET /api/recipe-import`, `POST /api/recipe-import/page`
  (the page is read by the server's `RecipeFetcher` through the SSRF-checked transport), `GET /api/instacart`, `POST /api/instacart/preview`,
  `/api/instacart/send`, `GET /api/list-sync`, `POST /api/list-sync/preview` and `/api/list-sync/send`, each answering as for the web app
  while its switch is off. Never the list app's set-up (`PUT`/`DELETE /api/list-sync`, `POST /api/list-sync/test`) nor
  `/api/recipe-import/text` (the phone reads pasted text itself); since the owner's decision of 2026-11-26 also the person's notes and
  suggestions from the Care team: `GET /api/me/notes`, `POST /api/me/notes/{note_id}/read` (with `If-Match`), `DELETE
  /api/me/notes/{note_id}`, `GET /api/me/suggestions` and `POST /api/me/suggestions/{suggestion_id}/accept` and `/decline` (each finds a
  row only by the owner's id; also the three reply routes (`POST`, `PUT`, `DELETE /api/me/notes/{note_id}/replies…`); writing a note and sharing itself stay in the web app); and Connected devices (owner, 2026-11-26):
  `GET /api/devices`, `POST /api/devices/{provider_id}/sync`, `DELETE /api/devices/{provider_id}`, `GET /api/activity` and
  `PUT /api/activity/extra`, never `POST /api/devices/{provider_id}/start` or the way back (in `NEVER`: they are tied to the browser
  session that started them). `NEVER_PREFIXES` and `NEVER` name what may never be added (sign-in, admin, tokens, sessions, keys and providers,
  sharing, the import, the `.zip` export, two-step sign-in, passkeys, the account itself). The test pins the list, checks every listed route
  needs `current_user` and neither `require_recent_auth` nor `require_admin`, and runs the isolation matrix through the gateway.
* **The AI** keeps every rule because it is the same route: routing per feature, opt-in and consent per person, prefilters, guard, daily limit,
  the AI activity list, lab text and photos on the local AI only (`503 no_local_provider` without one, never a cloud fallback).
* **`GET /push/v1/about`** (in `BEARER_PATHS`; `405` for other methods): `{account, api_version, app_version, sync: {gateway, changes},
  gateway: [{method, path}], ai: {enabled, available, routes}, services: {usda_search, barcode, barcode_off, barcode_usda, recipe_import,
  instacart, list_sync}, capabilities, features: {usda_search, barcode, ai, changes}, care_team: {enabled, notes, team: [{name, role, areas}],
  on: [{name, role}]}, person: {name, admin}}` (`person`: the account's display name, and whether its role is `admin`, read before the
  gateway lowers the role; the phone only decides from it whether to show the administration button. `care_team` from `sharing.care_team_summary`, read-only, for the phone's Settings → Care team: `name` is the display
  name, or the user name when there is none; no id, email, link or invite; a share past its end date is left out). `account` is the first 32 hex characters of the HMAC-SHA256 of the person's id under the
  `SECRET_KEY` subkey `kidney-health/v1/app-account` (`brand.HKDF_APP_ACCOUNT_INFO`): stable per person and server, naming neither. `ai.routes`
  is `routes` of `GET /api/ai/status` (empty while the AI is off for the person); `capabilities` is `GET /api/meta`'s.

### The change feed: `GET` and `POST /push/v1/changes`, `POST /push/v1/match` (note 39 §8, plan step 5, schema step 38)

Code `app/sync_feed.py`, `app/row_versions.py` (twin `js/engine/row_versions.js`), `app/migrations/m038_change_feed.py`; guide
`docs/push.md` ("The change feed"); tests `tests/test_sync_feed.py`, `tests/test_migration_m038.py`, `tests/test_row_versions.py`.

* **One ID per row.** Schema step 38 adds `client_id` (36 characters, unique per person) to `foods` (owned rows only),
  `meal_templates`, `lab_results`, `symptoms`, `weights` and `blood_pressures` (`log_entries` has had it since step 5). Step 37's receipts
  with `added = 1` give their row the phone's ID; every other row gets a random UUID, and an `AFTER INSERT` trigger fills it for every row
  made later without one. `POST /push/v1/sync` stores the phone's ID on the rows it adds; the export writes `client_id` for every kind and
  the import keeps it when the person has no row with it yet.
* **`sync_changes`** (`id` AUTOINCREMENT, `user_id`, `kind`, `row_id`, `client_id`, `deleted`, `at`): one row per synced row, its latest
  change. Triggers on each synced table replace it on insert and update, and leave a tombstone on delete while the person exists. A trigger
  on `users` deletes an account's changes. The daily housekeeping (`sync_tombstones`) deletes tombstones older than 180 days and records
  the highest id removed per person in `sync_purged`; a cursor below it is `410 {"resync": true}`.
* **Versions** (`row_versions.row_version`): FNV-1a 64 over the canonical text of `FIELDS[kind]` (an entry: `log.entry_version`). The
  `PUT` and `DELETE` routes of foods, saved meals, symptoms, weights and readings, and the `DELETE` of labs, take `If-Match` and answer
  `412 {detail, current: <row with version>}` (`row_versions.check_if_match`, inside the write's transaction). Normal answers do not carry
  the new kinds' versions; the feed, the 412 and the twin do.
* **The demo's twins** (CLAUDE.md "Parity"): `js/mock/core.js` `checkIfMatch` and `withVersion` (with `js/engine/row_versions.js`) give the
  same 412 in the same place on the same routes of `js/mock/{foods,meals,symptoms,body,labs}.js`: after the 404 and a food's 409s, before
  a day's limit and a saved meal's foods. A food's and a saved meal's `current` holds `client_id`, as the server's row does. Every new row
  gets a `client_id` (`newClientId`, a UUID version 4; entries too; a built-in or shared food none); the export carries it for every kind,
  the import keeps it when the person has no row with it (`free_id`), and `_fillClientIds`, run when a stored log is read back
  (`js/mock/persist.js`), gives one to every row without, the one the phone's send queue already used when it has one. Pinned by the
  request `script` of `tests/data/row_version_vectors.json` (replayed by `node tests/js/run_vectors.mjs`) and `tests/js/row_ids_demo.mjs`.
  The web app's offline outbox (`js/offline.js`) queues only food log entries; the other kinds need the server, so it sends no
  `If-Match` for them.
* **`GET /push/v1/changes?after&limit`** (token with `app:sync`, 120 reads an hour, `push_changes`): `{changes: [{kind, id, op: put|delete,
  version, row?}], foods: [{ref, food}], next, more}`, one snapshot per page, at most 500. The next page of a read, asked with the
  `next` the token was just given while `more` was true, counts on its own limit instead, 1,000 an hour (`push_changes_more`): a first
  sync of five years is about 75 pages, which used most of the 120, so a first sync cut short ran into `429`. Each such page moves the
  cursor on, so a read ends; asking for the same page again, or starting from `0`, counts as a new read. The cursor given is kept in
  memory per token (`FeedWalks`), as the limits are. A page reads each kind's rows in one query and every food it uses in one more. `row` is the export's shape with `client_id`;
  entries and saved meal items carry `food` as `POST /push/v1/sync`'s food reference.
* **A food reference** (`app_sync.food_for_ref`, used by `POST /push/v1/sync` and by a saved meal's edit): a `client_id` is a food sent in
  the same request, one an app token sent before (its receipt), or the person's own food with that `client_id` (a food made on the server
  that the phone read from the feed); a built-in food by `fdc_id` then name; a USDA or Open Food Facts food by `fdc_id` or `gtin`.
* **`POST /push/v1/changes`** (`push_changes_write`, 120 an hour with match; at most 200 changes, 256 KiB): each `{kind, id, op: edit|delete,
  base, fields?, version?}` calls the kind's route function with `If-Match: "<base>"` and answers `done` (new version), `conflict` (row and
  version as stored), `gone` or `refused`. An edit whose `version` equals the stored version is `done` with no write. A saved meal's
  `fields` are `SyncMealFields`: its items name their foods by reference, never by this server's ids; a food not here yet is `refused`
  ("A food in this saved meal is not on your server yet"), and the phone sends the food first.
* **`POST /push/v1/match`**: `{ids: {kind: [ids]}}` → `{known: {kind: {phone: server}}, unknown: {kind: [ids]}}`, by `client_id` and by
  step 37's receipts. At most 2,000 ids.
* **The reader** is the iPhone app's page (note 39 steps 6 and 7): `js/mock/server_changes.js`, in "Device mode" below. It reaches
  all three routes through the app's `serverApi` bridge message, which carries only these paths (`ServerAPI.swift`).

### `POST /push/v1/body` (`app/push.py`, router outside `/api`, like `/mcp`)

`Authorization: Bearer khd_…`, `Content-Type: application/json`:

```json
{"weights":  [{"at": "2026-10-22T07:15:00-04:00", "value": 154.3, "unit": "lb", "source": "Health"}],
 "readings": [{"at": "2026-10-22T07:20:00-04:00", "systolic": 122, "diastolic": 78, "source": "Omron Connect"}]}
```

Checks, in order (each answers before the next runs):

| Check | Answer |
|---|---|
| Body over `MAX_BODY_BYTES` (1 MiB, the middleware); `Origin` present and not this server's own or `PUBLIC_URL` (`CsrfMiddleware`, exact path `/push/v1/body`, every method; the cookie checks do not apply: no cookie is read) | `413` / `403 {"detail": "Cross-site request refused"}` |
| Any method but `POST` | `405`, `Allow: POST` |
| A device token with `body:write` ("The second token family"); a session cookie is never read | the generic `401` with `WWW-Authenticate: Bearer` (switch off: the same, no lookup), or `429` with `Retry-After` for a blocked address |
| Per-token limit (`ratelimit` `push_body`): **60 requests an hour**, key `token:<id>`, every request that got this far counts | `429` with `Retry-After` |
| `Content-Type: application/json` | `415` |
| Body of at most **32 KiB** (from `Content-Length` before anything is read, and counted while it streams) | `413` |
| One JSON object (strict: NaN, Infinity, invalid UTF-8 refused); **at most 50 rows** in `weights` and `readings` together; unknown fields refused (`extra="forbid"`: `pulse`, `glucose`, `insulin` and every other kind are 400s); at least one row | `400` |
| Every row valid, **all or nothing**: the first invalid row is a `400 {"detail": "weights.0.at: …"}` naming it | `400` |
| Per-day limits (20 weights, 30 readings per person and date), counting rows the person typed or imported | `400 "weights.8: too many weights for one day (max 20)"`, nothing written |

* **`at`**: ISO 8601 date and time **with its zone** (`2026-10-22T07:15:00-04:00` or `Z`; a space for the `T`, no seconds, a fraction of a
  second (dropped) and an offset such as `-0400` or `-04` are also read, so the Health export's own `2026-10-22 07:15:00 -0400` works).
  The row's `date` and `time` are the **wall clock as written**, not converted. No zone is a `400` ("send the time with its zone"): its
  wall clock would be a guess. A date more than one day after the server's today, or before 1900, is a `400` (the models'
  `validate_past_date`). Digits are ASCII only.
* **`value`** (weights): a JSON number (read as it is, so `154.29999999999998` works), or a plain decimal string, 1 to 3 digits, optionally a point
  and 1 to 3 more (`"154.3"`; not `"1e2"`, `"-5"`, `"1,5"`); `unit` is exactly `kg` or `lb`; `kg = lb × 0.45359237`, rounded half up to 0.01 kg (`lb_to_kg`, `round_kg`), then
  the range of `WeightCreate` (20 to 400 kg). **`systolic` and `diastolic`**: a JSON integer or a string of 1 to 3 digits (`122.0` is read as
  122; a fraction is a `400`); the ranges and `systolic > diastolic` are those of `BloodPressureCreate`. Each row is checked **by the same model
  classes as `POST /api/body/weights` and `/blood-pressure`**, so the rules cannot drift.
* **`source`**: 1 to 60 characters after cleaning (NFC, no control characters, single spaces). It is not stored; it goes into the
  `source_key` and tells a watch from a cuff.
* **Context from the clock time** (`body.context_for(kind, time)`, the Apple Health reader's rule; not the person's choice here):
  weight `morning` from 04:00 to 10:59, else `other`; reading `morning` 04:00 to 10:59, `evening` 17:00 to 23:59, else `other`.
  `KH.appleHealth.contextOf` is held to it by `context_cases` in `tests/data/body_vectors.json`.
* **Watch-like readings are refused, not stored**: a reading whose `source` contains "watch" in any letter case
  (`body.is_watch_source`, the reader's `isWatchSource`; `watch_cases` hold both to the same answers) is counted as `refused.watch`. The import
  sheet starts such readings unticked; a Shortcut has no review step, and note 10 does not recommend cuffless devices for checking blood
  pressure. A weight from a watch is kept. A watch reading must still be a valid reading (else `400`).
* **Rows written** (one transaction, `BEGIN IMMEDIATE`): `source = 'shortcut'`, `api_token_id` = the token, no note, `context` as above.
  `source_key` = the first 32 hex characters of the SHA-256 of **the text the Health export reader builds** (note 10 §4.8):
  `HKQuantityTypeIdentifierBodyMass|<at as YYYY-MM-DD HH:MM:SS +HHMM>|<value as sent>|<source>` or
  `BloodPressure|<at>|<systolic>/<diastolic>|<source>`. When the Shortcut's value and source text match the export's, a later import of
  the export skips the row by key (`tests/test_push.py` rebuilds every key text of `tests/data/apple_health_vectors.json`).
* **The same reading** (`known_weight_marks`, `known_reading_marks`): a row is "already there" when the person has the same `source_key`, or
  a row **not `manual`** with the same date, `HH:MM` and kilograms (a reading: the same two numbers), whatever its key. Rows of the
  request count for later rows of the same request. The two batch import routes apply the same check and count such a row as `skipped`,
  so push-then-import and import-then-push each leave one row. A `manual` row never matches (a person may type the same reading twice on
  purpose) and a row with no time cannot match. The browser twin is in `js/mock/body.js` (checked by the body vectors).
* **The answer is counts only**: `{"added": {"weights": n, "readings": n}, "already_there": {"weights": n, "readings": n}, "refused":
  {"watch": n}}`, `Cache-Control: no-store`. No row, id, flag, name or value is echoed, so a token reads nothing. **Values are never logged**: the
  log line is `push: token <id> added … weights and … readings, … already there, … refused`.

### Storage and "Delete what it sent" (schema step 19, `m019_body_token.py`)

`weights.api_token_id` and `blood_pressures.api_token_id` (`INTEGER REFERENCES api_tokens(id) ON DELETE SET NULL`; NULL for every earlier row
and every row not sent by a token) and two partial indexes `(user_id, api_token_id) WHERE api_token_id IS NOT NULL`. Purging a token 30 days
after it ended sets the column to NULL and **keeps the row** (still `source: shortcut`, with `via: null`); deleting the account deletes rows
and tokens. `GET /api/body/*` rows carry `via` (the token's name, joined on the token **and** its owner); `PUT` on a row makes it `manual`
and clears `api_token_id`.

`DELETE /api/me/tokens/{id}/body-rows` (`current_user`, scoped by `user.id`, a token that is not the person's own **device** token is
`404`; no recent password needed) deletes the rows whose `api_token_id` is that token and the person's id, in both tables, in one
transaction: `{"deleted": {"weights": n, "readings": n}}`, audit `body.token_rows_deleted` (target `api_token`, details `weights`, `readings`;
in the person's own activity list). It works for a revoked or expired token that is still in the list. The token that sent the rows cannot
call it (it is a session route).

### Export, import, privacy

`api_token_id` and `via` are **not exported** (server-local ids); `source: "shortcut"` and the `source_key` are, and import like the other
sources (`BodySourceKey` accepts it; imported rows have no token). Rows sent by a token are never read by `app/ai/`, `app/mcp/` or
`app/guidance/` (the same test as for the rest of the log), and are never sent to an AI provider.

### The screens (note 12 §4.4 to §4.6)

* **Settings → Account → Your data → Phone shortcuts** (`pushBlock` in `js/views/settings.js`, after the Apple Health import block; ids
  `set-push`, `set-push-body`, `set-push-name`, `set-push-expiry`, `set-push-create`, `set-push-list`): in the style of Assistant access, but
  always present. It says what it is for ("A shortcut on your iPhone can send your latest weight and blood pressure here. Its token can only
  add readings: it cannot see your log."), links the handbook's recipe (`KH.learn`, `…/weight-and-blood-pressure/#from-a-phone-shortcut`; the plain
  words where the handbook is not served), lists the person's device tokens (name, `khd_` start, created, last used or "never used", expires,
  and "sent 1 weight and 1 blood pressure reading" from `sent`) and, while the switch is on, the form: a name (60 characters), an expiry
  (30 days, 90 days, 1 year; 90 to start) and Make token. Making a token is `POST /api/me/tokens` with `family: "device"`; the recent
  password rule is the one `request()` already handles (the "Enter your password again" sheet opens and the call is repeated). **The token is
  in that answer only**: the page keeps it in one variable until a draw has put it on screen, shows it once with **Copy token** and the
  address to send to (`location.origin` + `/push/v1/body`, with its own Copy address), and a later draw never has it. A token that could not
  be drawn because the list failed to load is still shown. At 5 active tokens the form is replaced by one line.
* **The iPhone app's token** (note 38 §5.5): the block also says "A token for the Kidney Health iPhone app can also add the food, lab
  results and symptoms you log on the phone. No token can see, change or delete anything.", and the form has **What it is for**
  (`set-push-kind`: "A Shortcut: weight and blood pressure only", the default, or "The iPhone app: also food, lab results and symptoms").
  Choosing the app sends `kind: "app"`; a Shortcut's token is made with exactly the request it always was. An app token's row says
  "for the iPhone app", its counts name every kind ("sent 3 food entries, 1 lab result and 2 weights"), and its Delete what it sent
  says that what the person typed or imported stays, and so does a food they also used. The activity list says "The iPhone app added
  to your log" with the counts and the token's name (`app.rows_added`).
* **Revoke** asks in the page (`confirm.inline`) and says what stays; **Delete what it sent** is offered for any listed token with rows
  still in the log (an ended token too: the lost-phone order is Revoke, then Delete), asks naming the count and the token ("Delete the 1 weight
  and 1 blood pressure reading that “Morning weight” sent? Weights and readings you typed or imported yourself stay. This cannot be undone."),
  calls `DELETE /api/me/tokens/{id}/body-rows`, forgets the loaded Today and Trends data and says what it deleted.
* **Switch off** (`enabled: false` in the list): "Turned off on this server" and "Your admin has not turned this on."; no form; tokens that
  are still listed can be revoked and their rows deleted (and the block says they do not work while it is off); an admin sees where the switch
  is. Turning the switch on or off in Server administration redraws the block and the People list.
* **Weight and blood pressure rows**: `KH.bodyUi.originText(row)` words the origin from `source` and `via`: "from a shortcut (NAME)" (or "from a
  shortcut" when `via` is null: the token was purged), "from the Health app", "from a file"; nothing for a typed row. Today draws it as a
  `.body-origin` span next to the time, and the Trends tables add a "From" column while some row of the period has an origin. Every word
  goes through `textContent` (`h()`), so a token named with markup shows the markup. Visit prep shows no per-row sources and is unchanged.
* **Admin** (Server administration → People): the revoke button shows while `assistant.enabled` or `push.enabled` is on and the person
  has an active token of either family (`assistant_tokens + device_tokens` of `GET /api/admin/users`), labelled "Revoke tokens (n)". The
  Activity log labels `api_token.created` / `api_token.revoked` by `details.family` ("Phone shortcut token created / revoked"; the
  self-revoke audit row now carries `family`) and `body.token_rows_deleted` ("Phone shortcut data deleted", with the counts).
* **The demo** (`?mock=1`, `js/mock/auth.js`): the block says "The preview has no server to send readings to…" and draws no form and no
  list, and makes no request. For parity the mock answers `GET /api/me/tokens?family=assistant|device` like a server with the switches off
  (`enabled: false`, no tokens, a bad family is 400), `POST /api/me/tokens` is refused with 409 and the preview's words, and
  `DELETE /api/me/tokens/{id}` and `…/body-rows` are 404. `tools/e2e/parity.py` section 10 compares all of these with the server; the admin
  user list of the mock has `device_tokens: 0`.
* **Not built**: a webhook out, push notifications and any watching of the readings by the app. A reading sent by a shortcut is checked
  when the app is opened, like any other; the handbook says so and points to Get help now.

### Security review

| Threat | Answer |
|---|---|
| A token leaks (a shared Shortcut, a lost phone) | add-only: 50 rows a request, 60 requests an hour, plausible ranges, 20 and 30 rows a day; last use is visible; Revoke, then Delete what it sent; expiry at most 365 days; every token ends on a password change |
| False readings planted to alarm or mislead | only inside the ranges and day limits; each row is marked `shortcut` with the token's name; nothing is acted on automatically; the 180/120 flag is shown when the app is opened, as for any reading |
| A token used elsewhere | prefix pattern and scope checked before lookup: `/mcp` refuses `khd_`, `/push` refuses `kha_`, every `/api` route ignores `Authorization` (`tests/test_auth_coverage.py`, `tests/test_api_tokens.py` use a token of each family) |
| Guessing | 256-bit tokens, hash lookup, the generic 401, the address throttle (`429`) |
| CSRF / a web page posting | no cookie is read; a cookie-only request is `401`; a foreign `Origin` is `403`; no CORS |
| A leak through the answer or the log | counts only; the log line holds the token's id and counts |
| Health-data rules | only weights and blood pressure; every other kind is a `400` by `extra="forbid"`; no glucose, insulin or medicines; nothing goes to an AI provider or the assistant |
| An app token leaks (`app:add`) | add-only as above, also entries, own foods, labs and symptoms: 200 rows a request, 60 requests an hour, 2,000 new rows a day per token, every row checked by its create model; no route reads, edits or deletes; a shared food row is never made; every added row has a receipt with the token, so Delete what it sent removes it; a low treatment is never refused or warned about |

### Versioning and what comes later

`/push/v1` is a promise: a breaking change gets `/push/v2` and v1 keeps working for at least one release. The app token's `app:add`
(`POST /push/v1/sync`, above) followed this pattern: one scope, one versioned route under `/push/`, add-only, counts-only answers. The ROADMAP's native iOS app would post HealthKit samples to this route with a `khd_` token kept in the Keychain. Its rules
are in the Swift package `ios/KidneyHealthCore` (design note 15 §4.1): the ranges, the context, the watch rule, the kilogram rounding, the
`source_key` and requests of at most 50 rows. It has no dependencies and no HealthKit code, so CI tests it on Linux against
`tests/data/body_vectors.json`, `apple_health_vectors.json`, `push_vectors.json` and `pairing_vectors.json`. The app checks each row as
this route does before sending, because one refused row makes the whole request a `400`.

## Connected devices (schema step 29; design note 27)

**New runtime dependency: `tzdata`** (Apache-2.0, pure data, no code). `zoneinfo` needs time-zone files and the Chainguard
runtime image has none, so without it a Withings reading's time would fall back to UTC. Locked with hashes in `requirements.lock`.

The server signs in to a device company with the person's consent and fetches only that person's own readings into their log.
Nothing about the person is sent out. 0.16 has Withings (weight, blood pressure, pulse); Whoop (0.17) adds a provider module
(see "Activity and recovery" below).

* **Switches.** `devices.enabled` (`DEVICES_ENABLED`, off) and `devices.sync_hours` (`DEVICES_SYNC_HOURS`, 1 to 24, default 4)
  are settings. The provider app is env only (`app/config.py` `WithingsEnv`): `WITHINGS_ENABLED`, `WITHINGS_CLIENT_ID`,
  `WITHINGS_CLIENT_SECRET_FILE` (`WITHINGS_CLIENT_SECRET` is a `ConfigError`); on needs `PUBLIC_URL`. While `devices.enabled` is
  off `GET /api/devices` answers `enabled: false`, every other `/api/devices` route is 404 and nothing syncs; a provider that is not set up is 404 for its routes.
* **Modules.** `app/devices/base.py` (`Provider`, `TokenSet`, `Reading`, `ProviderError` with the codes `auth`, `rate_limited`,
  `unreachable`, `provider_error`, `scope`, `account_taken`, `connection_changed`), `withings.py` (the client, through `egress.CheckedTransport`, no
  redirects, 2 MiB, 15 s), `store.py` (connections, sealed tokens, the ledger, adding rows), `sync.py` (one sync, the loop,
  `app.state.devices`), `api.py` (the routes, the in-memory flow store, `about_view`).
* **Withings.** Authorize at `account.withings.com/oauth2_user/authorize2` with `scope=user.metrics` (the browser only); tokens at
  `wbsapi.withings.net/v2/oauth2` (`action=requesttoken`); measures at `/measure` (`action=getmeas`, `meastypes=1,9,10,11`,
  `category=1`, `lastupdate`, `offset` while `more`); revoke on disconnect with a signed nonce (`/v2/signature`). A group is
  taken only with `attrib` 0, 2, 5, 7 or 8 (not 1, ambiguous, or 4); `value × 10^unit` exactly; the date and time in the group's
  or the account's time zone, else UTC. A reading needs both 10 and 9; a pulse alone is left out.
* **Tokens** are sealed with `Keyring.seal(purpose="device:<provider>", owner=user_id)`; `device_connections.tokens_enc` is in
  `ENCRYPTED_COLUMNS`. They are never logged, never in an audit row and never in a response. A refresh is saved at once (Withings
  ends the old refresh token 8 hours after a new one).
* **Sign-in completion** remembers the connection present at the start. Disconnecting or completing another sign-in cancels
  an older flow, including one already exchanging its code. After the provider answers, a write transaction rechecks that
  connection, the server switch, the person and (in local mode) the original session's validity before storing credentials
  and the connect audit row. Sync receipt timestamps alone do not cancel a sign-in. Provider calls hold no write transaction.
* **Sync** (`sync_connection`): refresh when the access token has under 5 minutes left; fetch since `sync_cursor` (the first time,
  365 days back); on `auth` one refresh and one retry, then `needs_reconnect` (tokens deleted); `rate_limited` pauses the
  connection for an hour (`next_sync_after`); other errors are kept as `last_error`. One `device.sync_failed` audit row when the
  error changes. `store.add_readings` (one `BEGIN IMMEDIATE` transaction) only inserts: it skips a measure in the ledger, a reading
  the person has at the same date and `HH:MM` with the same numbers **from any source, typed ones included**, a `source_key` already
  there, a value the request models refuse (a pulse out of range drops the pulse), and a full day; every measure seen goes into
  `device_imports`, so a deleted reading never comes back. Rows: `source = 'withings'`, `source_key = 'withings:<grpid>:weight|bp'`,
  context by `body.context_for`.
  Every refresh, error update and import checks the connection's id, sealed credentials, provider account and active status,
  the person's active/non-test status and the current server switch. A disconnect, reconnect or account change while the
  provider is answering cancels the old sync (`connection_changed`), without changing the new connection or importing the old
  account's data. The fetched readings, activity, ledger and cursor commit in one write transaction; provider calls hold no
  write transaction. A disconnect after that transaction can delete the whole committed batch.
* **The loop** (`sync.loop`, started in the lifespan): every 10 minutes, in a worker thread, while `devices.enabled` is on, each
  active connection of an account that is not disabled and not a test account whose last try is older than
  `devices.sync_hours`, one after another (0.6 s apart). A connection being synced is claimed (`Devices.claim`), so Sync now and
  the loop never run it twice at once.
* **Test accounts** cannot connect (403, and `test_account` on the way back). **Care team**: the rows follow the `body` area.
  **Export**: they are weights and readings like any other; `BodySourceKey` has `withings`, so an export with them imports.

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/devices` | signed in | `{enabled, can_connect, sync_hours, providers: [{id, name, what, available, connection: null \| {status, connected_at, last_sync_at, last_success_at, last_error, imported: {weights, readings}}}]}` |
| `POST /api/devices/{provider}/start` | signed in | `{url}`: the state (32 random bytes, 10 minutes, single use, tied to the person and the SHA-256 of the session id; at most 5 waiting a person). 403 test account, 409 already connected, 429 too many waiting |
| `GET /api/devices/{provider}/callback?code=&state=&error=` | signed in | 303 to `/#/devices/<word>/<provider>`: `connected`, `cancelled`, `expired`, `wrong_account`, `scope`, `taken`, `test_account`, `unavailable`, `failed`. The code is used only after the state, person and session matched |
| `POST /api/devices/{provider}/sync` | signed in | `{connection, result: {added: {weights, readings}, already_there, skipped, left_out} \| null, error}`. `connection_changed` means the old sync was cancelled. 404 not connected (including disconnect while waiting), 409 needs reconnect or already running, 429 within 10 minutes or while paused |
| `DELETE /api/devices/{provider}?delete_readings=` | signed in | `{removed: {weights, readings}, revoked}`. Deletes the connection (and with `delete_readings` the rows still `source = 'withings'` and the ledger), then asks Withings to revoke |

`GET /api/admin/about` has `devices: {enabled, providers: [{id, name, enabled, client_id, secret: "set"|"not set", hosts,
connected: {status: count}, redirect_uri}]}`. Audit (person-visible): `device.connected`, `device.disconnected`
(`deleted_weights`, `deleted_readings`), `device.sync_failed` (`provider`, `error`).

**Screens.** `js/views/devices.js` (`KH.devices`): Settings → Connected devices (`#set-devices`, hidden while `GET /api/devices`
is 404), the "Before you connect" box, Sync now, Disconnect with "Also delete the readings that came from Withings". The way back
`#/devices/<word>/<provider>` is taken out of the address when the page opens and shown once someone is signed in (`openPending`,
called from `js/main.js`), which syncs at once after `connected`. `KH.bodyUi.originText` says "from Withings". Server
administration shows the switch group and the About rows. The demo (`js/mock/devices.js`) has a sample connection and marks the
sample morning readings `withings`; Connect is refused there. Tests: `tests/test_connected_devices.py` (a fake Withings behind the
real checked transport, `tests/devices_support.py`), `tests/test_connected_devices_ui.py`, `tests/js/devices_demo.mjs`.

**The iPhone app** (owner, 2026-11-26: "Should Withings and Whoop be set up from the phone?" "yes"). Settings → Connected devices
shows in device mode. Each company is used one of two ways, the server's first (`js/mock/devices.js` device branch; details in
"Device mode" below):

* **Through the paired server** (a token both ways, the company set up there): the status, Sync now and Disconnect go through
  the gateway. Connect opens the server's own page `/#/devices/open/<provider>` (`openPending` with the word `open` opens Settings
  at this section, with no toast) in Safari's sheet; the person signs in to the server there, so the callback still finds the
  session that started it. The readings reach the phone through the change feed (`source` and `source_key` kept; pinned by
  `tests/test_devices_gateway.py`). Whoop days are not a feed kind: the phone reads `GET /api/activity` through the gateway and
  keeps the answer, so no migration or version twin is needed for read-only rows.
* **On the phone** with the person's own developer app: the app (`ios/KidneyHealth/Services/Devices.swift`) signs in and fetches the
  raw answers; the page reads them with `js/engine/device_map.js` (twin of `readings_from_groups`, `build_days`, `build_workouts`;
  `tests/data/device_map_vectors.json`) and adds rows with the twins of `store.add_readings` and `store.add_activity`. The way back
  is the static page `handbook/oauth/` on the handbook's Pages site (`DeviceLinks.relayURL`), because Withings takes only an
  https callback it can match. A phone fetch keeps the connection it started with and checks it again before importing.
  Disconnecting or completing a newer sign-in discards an older reply without importing rows or changing its ledger,
  cursor or status. Automatic sync also rechecks each connection after server discovery, so a connection removed while
  discovery was pending is skipped.

## Activity and recovery: Whoop and the active-day calorie extra (schema step 30; design note 28)

Whoop is the second provider of Connected devices. Its days and workouts are shown on Trends; the person may let Whoop's
calories on active days raise that day's calorie target. Nothing about the person is sent to Whoop.

* **Switch and app.** The same `devices.enabled` switch; the app is env only (`WhoopEnv`): `WHOOP_ENABLED`, `WHOOP_CLIENT_ID`,
  `WHOOP_CLIENT_SECRET_FILE` (`WHOOP_CLIENT_SECRET` is a `ConfigError`); on needs `PUBLIC_URL`.
* **`app/devices/whoop.py`.** Authorize at `api.prod.whoop.com/oauth/oauth2/auth` with `offline read:cycles read:recovery
  read:sleep read:workout` (never `read:profile` or `read:body_measurement`); tokens at `/oauth/oauth2/token` (form-encoded,
  client id and secret in the form; refresh with `scope=offline`; **rotation**: the old refresh token ends at once, so
  `store.save_refreshed` commits before the fetch). The token answer has no user id: `exchange` reads `user_id` from
  `GET /developer/v2/cycle?limit=1`, else the first sync sets it (`store.set_external`; another person's = `account_taken`,
  needs reconnect). Fetch: the four v2 collections, `limit=25`, `nextToken`, at most 40 pages each, from the cursor minus 3 days
  (the first time `first_days` = 90). 401 `auth`, 429 `rate_limited`, 403 on recovery, sleep or workout = not allowed (skipped),
  on cycles `scope`. Only `SCORED` records give numbers; kcal = kJ ÷ 4.184 half up; a cycle belongs to the date 12 hours after
  its start in its `timezone_offset`; two cycles on one date keep the later; sleep minutes = light + slow wave + REM of the
  non-nap sleeps; plausibility ranges leave a value empty. Revoke: `DELETE /developer/v2/user/access` with the person's access
  token (refreshed first when it has run out). Every request through `egress.CheckedTransport` (no redirects, 2 MiB, 15 s).
* **Storage.** `store.add_activity` (one `BEGIN IMMEDIATE` transaction): a day or workout seen before (`device_imports`, kinds
  `activity_day` and `workout`) **replaces** its values (the day in progress grows) while its row still exists with the same
  `source_key`; a deleted row stays deleted; days after tomorrow are skipped. Disconnect with `delete_readings` deletes the
  `whoop` days and workouts and the ledger. `imported` and `removed` counts gain `days` and `workouts`.
* **The extra** (`app/activity.py`, pure functions + `day_extra`; JS twin `js/engine/activity.js`, vectors
  `tests/data/activity_vectors.json` from `tests/data/gen_activity_vectors.py`): with `activity_extra.enabled`, a calorie target
  (number, or a range: the top, else the bottom) and a Whoop `kcal` for the day, `quiet` = the lower quartile (nearest rank,
  `ceil(25·n/100)`) of the finished days' kcal in `[day−28, day−1]`, at least 14 days (else no extra); `extra =
  min(ceiling, ((max(0, burned − quiet) × share + 500) div 1000) × 10)`; the target becomes base + extra (both ends of a range).
  `log.day_summary` returns `calorie_extra` (`{base_kcal, extra_kcal, burned_kcal, quiet_kcal,
  share_pct, ceiling_kcal, history_days, source}` or null) and the raised target; `guidance.context.load_profile(conn, user, day)`
  uses the same targets, so "What fits now", swaps and plan-day agree with Today. Period summaries and Trends compare with the
  base. HRV, recovery, sleep and strain never reach the engine.
* **The other targets and "I was more active today"** (note 28 §4.5; schema step 70 `more_active_days`; `activity.active_day`, twin
  `activeDay`). The person's own level 1 or 2 adds 10 % or 20 %; the larger of that and Whoop's extra counts. `SCALED` (carbohydrate,
  protein, fat, saturated fat, sugars, fiber) rises in the same proportion; protein by half at most, and not at all with kidney disease.
  Minerals, fluid and carbohydrate per meal never move. `day_targets(conn, user, day, profile)` is the one place that works the day's
  targets out; `GET /api/log` returns `active_day` (`{level, source, percent, raised}` or null).
* **Care team.** `sharing.AREAS` gains `activity`. `GET /api/shared/{id}/activity` needs it. `GET /api/shared/{id}/log` uses
  `day_summary(..., activity_extra=False)` without it (base target, `calorie_extra` null). A Care helper's plan-days uses the
  person's own guidance context (the extra of a day with a Whoop figure, usually today, is in it).
* **Export.** `export.json` gains `activity_days`, `activity_workouts`, `activity_extra`; the archive `activity.csv` and
  `workouts.csv`. Import skips the three (`SKIPPED_SECTIONS`, and a line in `NOT_IMPORTED`).

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/activity?start=&end=` | signed in | `{start, end, days: [{date, kcal, strain, recovery_pct, resting_hr, hrv_ms, sleep_minutes, sleep_performance_pct, finished, source}], workouts: [{date, start_time, end_time, minutes, sport, kcal, strain, source}], extra: {enabled, share_pct, ceiling_kcal}}`. Default the last 30 days, at most 366. Always 200 (Trends asks on every open) |
| `PUT /api/activity/extra` | signed in | `{enabled, share_pct (10–100), ceiling_kcal (50–3000 or null)}` → the same. Audit `activity.extra_on` / `activity.extra_off` when it changes and is or was on |
| `PUT /api/activity/more` | signed in | `{date, level}`, level 0 (take it back), 1 or 2 → the same. `GET /api/activity` lists them as `more` (always empty in a Care team view); `export.json` as `more_active_days`; the import skips them |
| `GET /api/shared/{share_id}/activity?start=&end=` | signed in, area `activity` | the days and workouts, `extra: null` |

**Screens.** `js/views/activity.js` (`KH.activityViews`): the Trends card `#activity-trends` (hidden without data or without the
area), a bar chart of kcal with a table of every day under it, the workouts, the accuracy line; Today's block under the daily
status' heading (the "I was more active today" button, what rose, "Why these numbers"); the setting in Profile → Daily targets
(`setting`, saved by itself), with one line in Settings → Withings and Whoop that leads there (`whereToTurnOn`). `js/views/devices.js` says its sentences with the provider's name.
The demo (`js/mock/activity.js`) has 45 sample days and workouts, the extra off; `_dayExtra` raises the demo's day and guidance
targets with the engine. Tests: `tests/test_whoop.py` (a fake Whoop in `tests/devices_support.py`), `tests/test_activity.py`,
`tests/test_activity_ui.py`, `tests/test_migration_m030.py`, `tests/test_migration_m070.py`.

## Your own list app (schema step 32; design note 30)

A person sends the Plan's shopping list to their own Grocy, KitchenOwl or Mealie. Only the foods' names and amounts leave.

* **Switch and config.** `lists.sync_enabled` (`LIST_SYNC_ENABLED`, off) is a setting. `LIST_SYNC_ALLOWED_HOSTS` is env only
  (`Settings.list_sync_allowed_hosts`): host names, IP addresses or networks; `0.0.0.0/0`, `::/0`, wildcards, ports and URLs are
  a `ConfigError`. While off, `GET /api/list-sync` answers `enabled: false` and every other route is 404.
* **Modules.** `app/list_sync/apps.py`: `check_base_url` (http or https, a host, no user info, no query or fragment; a path kept;
  plain `http` refused when the allowlist is empty), `HostAllowlist`, `ListTransport` (a `CheckedTransport` with private
  addresses allowed only when the host name, the address or its network is listed; denied addresses always refused; an `http`
  request to a public address refused), `Net` (`app.state.list_sync_net`; tests set `resolver`, `direct`, `use_env_proxy`), and
  `Grocy`, `KitchenOwl`, `Mealie` (requests in `docs/list-sync.md`; no redirects, 1 MiB, 15 s; `ListAppError` codes
  `unreachable`, `blocked`, `redirect`, `auth`, `not_found`, `app_error`, and `.sent` for a send that stopped half way).
  `app/list_sync/api.py`: the routes, `servings_words` and `list_item` (the words of Plan's "Share list").
* **The key** is sealed with `Keyring.seal(purpose="list-sync", owner=user_id)`; `list_sync.key_enc` is in `ENCRYPTED_COLUMNS`.
  It is write-only (`key_set` only), registered with the log redaction when read, never in a log line, an audit row or a
  response. `PUT` without a key is accepted only while the app and the address stay the same.
* **Limits** (`app.auth.ratelimit`): `list_send` 6 an hour, `list_test` 30 an hour per person; 200 foods a send.
* **Test accounts** get 403 on `PUT`. Audit (person-visible): `list_sync.set_up` (`app`), `list_sync.removed` (`app`),
  `list_sync.sent` (`app`, `items`). Not in the export (a key is a secret); deleted with the account.

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/list-sync` | signed in | `{enabled, can_use, private_hosts, apps: [{id, name, key_name, key_help}], connection: null \| {app, base_url, list_id, list_name, key_set, last_test_at, last_test_error, last_sent_at, last_sent_count}}`. Always 200 |
| `PUT /api/list-sync` | signed in | `{app: grocy\|kitchenowl\|mealie, base_url, key?, list_id?, list_name?}` → the connection. 400 address or "enter the key again"; 403 test account |
| `DELETE /api/list-sync` | signed in | 204; 404 when there is none |
| `POST /api/list-sync/test` | signed in | `{ok, error, message, lists: [{id, name}], connection}`. The one list is chosen; a chosen list keeps its name up to date |
| `POST /api/list-sync/preview` | signed in | `{start, end}` → `{app, app_name, list_name, ready, items: [{food_id, name, amount, text}], last_sent_at, last_sent_count}` |
| `POST /api/list-sync/send` | signed in | `{start, end, food_ids (1–200)}` → `{sent, error, message, connection}`. Only foods of that range's list; 400 none of them; 409 no list chosen; 429 |

**Screens.** `js/views/list_sync.js` (`KH.listSync`): Settings → Shopping list app (`#set-lists`, hidden while off), the key box
(password type, empty, "Saved"), Test with a list picker, Remove; Plan → Shopping list → **Send to <app>** (`#shopping-send`) and
its sheet `#sheet-list-send` (the exact lines, ticked foods on this phone start unticked). The demo (`js/mock/lists.js`) has a
sample Grocy and a fake list app in the page. Preview and send replies belong to the opening that requested them: closing or
opening another week drops their UI updates. A send already issued may finish after closing; its lock lasts until it settles,
so reopening or changing a checkbox cannot start another send in the meantime. Tests: `tests/test_list_sync.py` (fakes of the three apps behind the real transport,
`tests/lists_support.py`), `tests/test_lists_recipes_ui.py`, `tests/js/lists_recipes_demo.mjs`.

List-app Test and Send use a connection snapshot during the network call, then check the configuration again under a write
transaction. A changed/removed connection or switched-off feature answers 409 with `reason: connection_changed`; old Test
results cannot change the new list. An issued Send may still finish at the previous list. Its confirmed count is returned as
`sent` with the conflict and audited, but is never written as the new list's receipt. The person checks the previous list
before sending again. Changing app, address, key or chosen list clears the previous destination's last-send receipt.

## Recipe import (design note 30)

A recipe from pasted ingredients (always) or from a web page the server reads (`recipes.import_enabled`,
`RECIPE_IMPORT_ENABLED`, off). The owner's decision (2026-10-31) replaces "web fetching stays in the chat client".

* **`app/recipe_import/parse.py`** (pure; JS twin `js/engine/recipe_import.js`, vectors `tests/data/lists_recipes_vectors.json`
  from `tests/data/gen_lists_recipes_vectors.py`): `ld_json_blocks` (stdlib `html.parser`, `application/ld+json` scripts only,
  at most 20 blocks of 1 MiB; JS twin `ldJsonBlocks`, a port of `html.parser`, used on the iPhone), `find_recipe` (an object, an array, `@graph`, `mainEntity`; `@type` a string or a
  list, `…/Recipe` or `schema:Recipe`; depth 6), `recipe_from_jsonld` (`name` ≤ 200, `recipeYield` → the first number 0–100,
  `recipeIngredient` or `ingredients` ≤ 60 lines of 300, `recipeInstructions` as text, lists, `HowToStep`, `HowToSection` →
  ≤ 20 steps of ≤ 500, longer ones split at sentence ends; tags and entities removed; `nutrition` ignored), `parse_line`
  (`{text, amount, unit, food_text, note}`), `search_terms`, `recipe_servings` (weight via `serving_g`; volume via a volume
  serving; a count via a count serving; else `null`; rounded to 0.01, 0.01–1000), `lines_of_text`.
* **`app/recipe_import/fetch.py`** (`RecipeFetcher`, `app.state.recipe_fetcher`): `check_page_url` (`check_source_url`, ports 80
  and 443), `CheckedTransport` with private addresses refused, redirects followed by hand (3, each checked again), 2 MiB, 15 s
  in all, HTML only, the charset of the header or a `<meta>`. `PageError` codes: `bad_link`, `blocked`, `unreachable`, `timeout`,
  `too_large`, `not_html`, `http_error`, `too_many_redirects`. The page is never stored.
* **`app/recipe_import/kitchen.py`** (pure; JS twin `js/engine/recipe_kitchen.js`, vectors `tests/data/recipe_kitchen_vectors.json`):
  `read_line` → `{fdc_id, sure, grams, close, leave_out}` from `data/recipe_foods.json` (`words`; `close`: USDA's closest food for one
  it does not list, counted and named as such; `near`: a stand-in that is always asked about; `foods`: USDA weights of a cup, a slice, "medium"…), written with the foods by `scripts/build_food_db.py` from
  `scripts/recipe_ingredients.py`. `sure`: every word that names a food was understood. `leave_out`: a seasoning with no amount.
  `up_to_the_cook` (a whole recipe): any other line with no amount, except meat and fish, when at least half of three or more lines have one.
  `drained`: the part of a can that is not liquid; -1 where USDA does not say, so a drained can gets no weight.
  `split_each`: "1 tsp each salt and cumin" is a line for each. A weight with bones becomes the weight without them where USDA gives the
  share; else the line is not sure. The foods come from USDA's SR Legacy, Foundation Foods and the survey foods (FNDDS). The foods it adds have the `ingredient` flag, so guidance never suggests them.
* **`app/recipe_import/api.py`** (`match_line`): the table's food first (or the person's own food of that name), then
  `foods.search_foods` with the first search term that finds any: 12 are read, 3 offered, ready-made and fried forms last
  (`is_ready_made`) unless the line asks for one. A line the table does not know is never `sure`. `plain_link` drops tracking parts
  from the link that is kept. Limit `recipe_page` 20 an hour per person.

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/recipe-import` | signed in | `{web, search, max_lines, estimate}`. Always 200 |
| `POST /api/recipe-import/search` | signed in | `{q (2–100)}` → `{recipes: [{title, url, site, text}]}`, at most 10. 404 without `RECIPE_SEARCH_URL` or with pages off; 502 `search_failed`; 429 after 40 an hour |
| `POST /api/ai/read-recipe` | signed in | `{url}`, `?dry_run`, `?ai` → `{status, recipe}` as a recipe photo gives. The Recipes route and consent. 404 without `RECIPE_READER_URL` |
| `POST /api/ai/recipe-lines` | signed in | `{lines (1–40 of ≤ 300), makes?}`, `?dry_run`, `?ai` → `{status, lines: [{n, food, closest, grams}]}`: a name and a weight for lines the app is not sure of, never nutrients. The Recipes route and consent (local first, then cloud) |
| `POST /api/recipe-import/page` | signed in | `{url}` → a draft. 404 while off; 400 `bad_link`; 422 with `code` (a fetch error, `no_recipe`, `no_lines`); 429 |
| `POST /api/recipe-import/text` | signed in | `{text (≤ 20,000), name?, servings? (0–100)}` → a draft; 422 `no_lines` |

A draft: `{name, servings_made, steps, steps_cut, lines_cut, source_url, lines: [{text, amount, unit, food_text, note,
grams, sure, close, leave_out, matches:
[{food: {id, name, brand, category, source, serving_desc, serving_g, nutrients, flags, warnings, kidney_rating, hidden},
servings}]}], notice, estimate}`. Nothing is saved: the screen saves with `POST /api/meals` (every saved-meal rule runs).

**On the web** (owner, 2026-12-24; `app/recipe_import/search.py`). `RECIPE_SEARCH_URL` (SearXNG, `GET /search?format=json`) and
`RECIPE_READER_URL` (Firecrawl, `POST /v2/scrape`) are env only and may be private; both go through `CheckedTransport`. A result's
link is only opened by `/page`, with every page check. When the site refuses the app, `/page` asks the reader, after checking here
that the link is public. `no_recipe` carries `readable`: the screen then offers `/api/ai/read-recipe`. The iPhone app searches
through its paired server.

**Screens.** `js/views/recipe_import.js` (`KH.recipeImportView`): Plan → Saved meals → **Import a recipe** (`#sheet-recipe-import`).
Step 1: the link (only with `web`) or pasted lines, a name and Makes. Step 2: a `sure` line is one row (food, weight, **Change**); a `leave_out` line says it is left out;
the others are open with the reason, a food choice (the matches, "Search
for another food…" or **Find this food** when nothing matched, "Leave this out"), an amount in the recipe's own unit (`recipeUnit`: spoons, cups, cloves), grams, ounces or servings (empty
when unknown; weights only when the food has `serving_g`) and **Checked**; **Add an ingredient** adds a line. The food search ends
in `KH.foodPick.more`, shared with the recipe editor, Plan, Prep and Cook: USDA results where they may be asked, then **Add “…” as
a new food**. A recipe link pasted in Add's search offers **Read the recipe**. The button says what is left (`Enter 1 amount`, `Check 3 lines`) and goes
there, and a line with no amount cannot be checked. One serving's key numbers ("≥", "not listed"; a missing value is never 0), the warnings for one serving
(`KH.rules.evaluateWarnings` over the chosen foods, additive flags, each food's `avoid_ckd` note; carbohydrate left out only when
every counted food is a low treatment), and the fixed estimate sentence. Lines left out go into the note ("Not counted: …").
**AI for the open lines** (owner, 2026-12-26): with `features.recipe_lines`, `#ri-fill` offers it, and after consent without "show me the
request" it runs by itself. The screen looks the AI's food up through `/api/recipe-import/text` and takes it only when the table is
sure of it. The recipe's own weight wins over the AI's. A filled line carries the mark **AI**. A line changed meanwhile is kept. The
iPhone app asks through its paired server. Tests: `tests/test_recipe_lines_ai.py`, `tools/e2e/recipe_ai.py`.
Each opening owns its capability read, draft requests and save callback. Closing or reopening drops old read replies and
errors; an issued save still completes and refreshes its original caller, but cannot close or alter the newer sheet. Controls
stay disabled while saving; failure restores the same checked draft. Searches are ordered per ingredient row, so independent
rows do not discard each other's results; an abandoned search cannot report an error over another choice.
The demo answers any link with a sample page (`js/mock/lists.js`); the iPhone app with no server reads the page itself ("Device
mode", "A recipe page read on the iPhone"). Tests: `tests/test_recipe_import.py`,
`tests/test_lists_recipes_ui.py`, `tools/e2e/lists_recipes.py`.

## Open the shopping list at Instacart (design note 33; v0.22 work)

v0.22 work, built 2026-11-01 for release 0.22 (the integrator bumps the version). A person opens the Plan's shopping list at
Instacart, which makes a page where they pick a store, check the items and pay. Only the food list leaves the server. No schema
change.

* **Switch and config.** `lists.instacart_enabled` (`INSTACART_ENABLED`, instance, off) is a setting (Server administration group
  "Instacart"). The server owner's key is env only and a file only: `INSTACART_API_KEY_FILE` (`INSTACART_API_KEY` is a
  `ConfigError`), `Settings.instacart.api_key`, in `secret_values()` for the log redaction, out of `repr`. `INSTACART_BASE_URL`
  (env only, default `https://connect.instacart.com`; `https://` and a host, a port allowed, no path, user info, query or
  fragment; another host than the two Instacart hosts is a start-up warning). On means the switch **and** the key; while either is
  missing, `GET /api/instacart` answers `{enabled: false}` and the other routes are 404.
* **Module** `app/instacart.py`: `line_of` (a shopping list row as a `Line`: the name with control characters removed, ≤ 200, the
  amount and line of `app.list_sync.api.list_item`, grams when ≥ 1), `request_body` (`{title: "Shopping list", link_type:
  "shopping_list", expires_in: 7, line_items: [{name, display_text, line_item_measurements?: [{quantity: whole grams, unit:
  "g"}]}]}`; nothing about the person, no linkback), `check_link` (`https://`, host `instacart.com`, `instacart.tools` or a
  subdomain, no user info, ≤ 2,048 characters), `InstacartClient` (`app.state.instacart`; tests set `resolver`, `direct`,
  `use_env_proxy`, `deadline_s`): `POST {base}/idp/v1/products/products_link` with `Authorization: Bearer <key>` and
  `User-Agent: shopping-list` (`brand.USER_AGENT_INSTACART`), through `egress.CheckedTransport(allow_private=False)` (the env proxy
  is used, like the other fixed public hosts), no redirects, 64 KiB, 15 s a request, 20 s in all
  (`egress.run_with_deadline("instacart", …)`). `InstacartError` codes: `unreachable`, `blocked`, `auth` (401, 403), `rejected`
  (400, 404, 409, 413, 422), `busy` (429, 5xx), `bad_answer` (a redirect, another status, not JSON, too large, a bad link),
  `timeout`. Log lines name only the code and the status.
* **Limit** `instacart_send` 10 an hour per person; 200 foods a send. **Audit** (person-visible) `instacart.sent` with `items` only,
  for every send that may have reached Instacart (not `blocked`). The list and the link are never stored. Test accounts may use
  it. Only the person's own Plan (the Care team's shopping list has no button).

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/instacart` | signed in | `{enabled, max_items}`. Always 200 |
| `POST /api/instacart/preview` | signed in | `{start, end}` → `{title, items: [{food_id, name, amount, text}]}`. 404 while off |
| `POST /api/instacart/send` | signed in | `{start, end, food_ids (1–200)}` → `{url, items, error, message}`: the link, or `url: null` with an error code and its sentence (200). Only foods of that range's list; 400 none of them; 404 while off; 429 |

**Screens.** `js/views/instacart.js` (`KH.instacart`): Plan → Shopping list → **Open in Instacart** (`#shopping-instacart`, shown
while `enabled` and the week has foods) and its sheet `#sheet-instacart`: the exact lines with a box each (ticked on this phone:
unticked), what is sent, "Instacart is another company. Its own terms and privacy policy apply when you use its page.", and
**Send N items to Instacart**. The answer's link (only `https://`) opens with `window.open(url, '_blank', 'noopener,noreferrer')`
and is shown as a button (`#instacart-open`, `rel="noopener noreferrer"`, no referrer) in case the tab was blocked. The browser
never calls Instacart's API. Preview and send replies update only the opening that requested them. Closing or opening another
week drops old replies and prevents an old send from opening a tab. An issued send may still finish after closing, and Send
stays disabled across reopening until it settles. Shopping button status replies apply only to the latest render, for both
integrations, so an old reply cannot show a button on an empty week.
The demo (`js/mock/lists.js`) answers `#instacart-demo` and the sheet says nothing was sent.
Activity label "Shopping list sent to Instacart" with the number of items. Tests: `tests/test_instacart.py` (a fake Instacart
behind the real transport), `tests/test_instacart_ui.py`, `tests/js/instacart_demo.mjs`. Guide: `docs/instacart.md`.

## The API document and `GET /api/meta` (design note 14 changes 2 and 4)

Design note 14 (§3, §4 changes 2 and 4, decided in §6) asks for what a second client needs first: a document of the API that is true, kept in
the repository and checked, and a route that tells a client what this server offers. Nothing else about any route changes; the ids and the
document are the only things rewritten. The guide for people who write programs against the server is [`docs/api/README.md`](docs/api/README.md).

### The document (`app/openapi_doc.py`, `scripts/gen_openapi.py`, `docs/api/openapi.json`)

* **A snapshot, checked.** `python scripts/gen_openapi.py` builds the app in-process (a temporary `DATA_DIR`, no server, no network, the
  caller's environment left out) and writes `docs/api/openapi.json`: sorted keys, 2-space indent, a trailing newline. `--check` exits `1` with a
  short list of what differs (operations and components added, removed or changed) when the committed file is stale, like the vector
  generators' `--check`; `tests/test_openapi_snapshot.py` runs it, so a changed route fails the suite until the file is regenerated and committed.
  `ENABLE_API_DOCS` is unchanged: the live `/openapi.json` and `/docs` stay off by default, and when on they serve the same document.
* **Operation ids** (`generate_unique_id_function=openapi_doc.operation_id`): `<first tag>_<route function name>`, the tag left off when the
  name already starts with it (`auth_login`, `log_create_entry`, `meta_info`). The default (`login_api_auth_login_post`) carried the path and
  the method and changed when a route moved. A test asserts they are unique; the two routes that register one function for several methods
  (`/mcp`, `/push/v1/body`) name their ids with `operation_id=`.
* **Validation errors are `400`**, with the body `security.validation_error_handler` sends (`{detail, errors: [{type, loc, msg}]}`,
  schema `ValidationProblem`). FastAPI's 422 (`HTTPValidationError`) is removed from every operation; the one 422 a route really returns
  (`GET /api/profile/suggested-targets`, out of scope, `{detail, code}`) is declared by the route and stays.
* **One error shape.** `Problem` is `{detail: string, ...}` with the keys routes add (`reason`, `field`, `code`, `problems`, `retry_after`,
  `reauth_required`, `password_change_required`, `setup_required`, `https_required`, `locked_by_env`). Shared `components.responses` carry it:
  `BadRequest` (400), `Unauthorized` and `BearerUnauthorized` (401; the second has `WWW-Authenticate`), `Forbidden` (403), `NotFound` (404),
  `Conflict` (409), `PayloadTooLarge` (413), `UnsupportedMediaType` (415), `TooManyRequests` (429, `Retry-After`), `MethodNotAllowed` (405) and
  `Error` (the `default` of every `/api` operation and of `POST /push/v1/body`). A log entry's `412` keeps its own words and gains
  `EntryConflictProblem` (`{detail, current: Entry}`); `POST /mcp`'s `400` is a JSON-RPC error object (`JsonRpcError`).
  Which operation lists which status follows from how the app is built, not from a guess per route: `400` where FastAPI would have added its
  422 (the operation has parameters or a body); `401` and `403` on every route that depends on `current_user` (the CSRF and `Origin` checks
  make `403` true of every unsafe `/api` call and of both bearer routes); `404` where the path has a parameter, where `require_ai_enabled`
  gates the route, and on `/mcp`; `413` on `POST`/`PUT`/`PATCH` (the body limit); and a short reviewed table in `openapi_doc.py` (`CONFLICT`,
  `UNSUPPORTED_MEDIA`, `RATE_LIMITED`, by operation id) for the `409`, `415` and `429` that only a handler knows. A status a handler raises that
  these rules miss is still described by `default`. The 405 stubs of `/mcp` and `/push/v1/body` say `405` (and `404` for `/mcp` while assistant
  access is off), not the `200` FastAPI would show.
* **Security schemes** (`components.securitySchemes`; an operation's `security` is read from its dependencies, not from its path):

  | Scheme | Type | Routes | Notes |
  |---|---|---|---|
  | `session` | `apiKey` in a cookie, `kh_session` (`__Host-kh_session` over HTTPS, named in the text) | every `/api` operation that depends on `current_user`: all of them except `GET /api/auth/status` and `POST /api/auth/{login,setup,register,reset,reset/info}` | the text also says every unsafe `/api` request needs `X-Requested-With: kidney-health` |
  | `assistantToken` | `http` bearer, `kha_` + 43 characters | `POST /mcp` | while `assistant.enabled` is on; no cookie is read |
  | `deviceToken` | `http` bearer, `khd_` + 43 characters | `POST /push/v1/body`, `GET /push/v1/check` | while `push.enabled` is on; no cookie is read |

  The 405 stubs, `/healthz` and `/sw.js` have none. `openapi_doc.BEARER_OPERATIONS` is held equal to `security.BEARER_PATHS` by a test, and the
  routes without `security` under `/api` are held equal to the public list of `tests/test_auth_coverage.py`.
* **Versions.** `info.version` is `APP_VERSION`; `info.x-api-version` is `API_VERSION` (`app/api_version.py`, `1`). **Raise it on a breaking
  change** (removing or renaming a route, a field, an enum value or an id; making an optional request field required; narrowing what a request
  may hold; changing a type, a meaning or a status), never for an additive one (a new route, an optional request field, a field or enum value in
  an answer, a capability key, a documented error). `/push/v1` has its own version in its path. The rule is written in `app/api_version.py` and
  `docs/api/README.md`.
* **Not covered yet**, and said so in the guide: no request schema for the routes that read a raw body (`/mcp`, `/push/v1/body`, the photo
  routes, `/api/ai/transcribe`, `/api/me/import`), and some answers are untyped objects. Filling them in is additive.

### `GET /api/meta` (`app/meta.py`)

Signed in only (`current_user`; an anonymous caller gets the generic `401`, so a server's features are not listed to strangers). Not cached
(`no-store` like every `/api` answer). The answer:

```json
{"app_version": "0.24.1", "api_version": 1,
 "capabilities": {"ai": false, "ai_next_meal": false, "ai_parse_meal": false, "ai_label": false, "ai_plate": false, "ai_lab_report": false,
                  "chat": false, "voice": false, "assistant": false, "push": false,
                  "barcode": false, "barcode_off": false, "barcode_usda": false, "handbook": false},
 "nutrients": [{"key": "calories_kcal", "label": "Calories", "unit": "kcal", "role": "goal"}, "... 12 in all, in registry order"],
 "meals": ["breakfast", "lunch", "dinner", "snack"]}
```

* `capabilities` are booleans: true when **this person can use the thing now**. Each is read from an existing switch or status function and
  worked out nowhere else: `ai`, `ai_next_meal`, `ai_parse_meal`, `ai_label`, `ai_plate`, `ai_lab_report`, `chat`, `voice` from
  `app.ai.routes.status_view` (the body of `GET /api/ai/status`: `available` and `features`; all `false` while `ai.enabled` is off, when that route
  is a `404`), so they follow the admin switches, the person's opt-in, each feature's route, `ai.chat_enabled`, `ai.voice_enabled` and the speech
  server; `assistant` and `push` from `api_tokens.is_enabled` (`assistant.enabled`, `push.enabled`); `barcode_off` (the admin switch `food.off_enabled`
  **and** this person's `food.off_consent`) and `barcode_usda` (`food.usda_branded_barcode` **and** a USDA key this person can use) from
  `barcode.providers_available`, `barcode` being either (a person's own foods are found by barcode with neither); `handbook` from
  `handbook.info(...)["available"]` (the server serves the built handbook at `/learn`; a `HANDBOOK_PUBLIC_URL` alone is `false`).
  A new capability is a new key: an additive change.
* `nutrients` is `nutrient_core.NUTRIENTS` in the server's order (`key`, `label`, `unit` `kcal`/`g`/`mg`/`mL`, `role` `goal`/`range`/`track`/`limit`/`info`);
  `meals` is `nutrient_core.MEALS`.
* **No secret, no host, no key and nothing of another person.** There are no provider names, addresses, models, counts, tokens or settings values,
  only the booleans above; two people on one server get the same answer until their own choices (opt-in, consent) differ. `tests/test_meta.py`
  configures every kind of key and token and greps the answer for them and for the words `key`, `token`, `secret` and `password` (the only `key`
  is the name of a nutrient's field).
* **Not used by the screens yet.** The pages still read the nutrient labels and order from `js/engine/rules.js` and `js/core.js`; moving them to
  this route is the second step of design note 14 change 4 (ROADMAP "Open items").
* **Parity.** The demo answers the same route from `js/mock/meta.js`: no AI, no assistant or phone-shortcut tokens, no USDA key, no handbook of
  its own; Open Food Facts follows the demo's own settings, as its barcode lookup does; the nutrients and meals come from `js/engine/rules.js`.
  `tests/data/meta_vectors.json` (`tests/data/gen_meta_vectors.py`, pytest `--check`-style) is the server's answer on a fresh server (the API version, the
  capability keys and values, the registry and the meals; `app_version` left out) and `node tests/js/run_vectors.mjs` replays it on the demo;
  `tools/e2e/parity.py` section 10 compares the shape, the registry and the capabilities of both sides on a real server.

## Brand strings (design note 14, change 3)

The strings that say which product this is are in one file, `app/brand.py`. The page uses a few of them, and their copy is
`app/static/js/engine/brand.js` (`KH.brand`). A second product built on this code changes them there and does not have to search
for them. Gathering them changed no value.

* **Compatibility surface.** Some strings are already stored, sent or remembered by something outside the process. Each constant in
  `app/brand.py` says whether it is one. They are the cookie names (`kh_session` and its `__Host-` form, `kh_device`), the
  `X-Requested-With` value, the `X-KDL-Version` header, the token prefixes `kha_` and `khd_`, the iPhone app's link scheme, the bearer realm, the database file
  `kidney.db`, the backup prefix, the `format` of `export.json`, the MCP server name and `source`, the HKDF labels (`kidney-health/v1/...`),
  the logger root and, in the browser, the IndexedDB name `kdl`. Changing one on an install in use signs people out, breaks tokens, makes
  stored API keys unreadable, starts an empty database or turns away the export files people kept. Names and display texts (`NAME`, `SCREEN_NAME`, `SLUG`, the User-Agent
  texts, the CSV file name) are not.
* **Written out in full.** No value is built from another, so changing the product name never moves a compatibility string. A new
  product picks its values before its first start and keeps them.
* **No imports.** `app/brand.py` imports nothing, so `config`, `crypto` and `security` can use it. Where `brand` is also a food's field
  (`foods.py`, `off.py`, `data_import.py`, `mcp/tools.py`) the module imports the names, not the module. The old module-level names
  (`sessions.COOKIE_HTTP`, `api_tokens.PREFIX`, `account.EXPORT_FORMAT` and so on) stay and now point at the constants.
* **The browser's copy.** `KH.brand` holds `name`, `screenName`, `slug`, `logCsvPrefix`, `csrfHeaderValue`, `versionHeader`, `exportFormat`
  and `idbName`. It loads last of the engine files in `index.html`, right before `js/core.js`, and is in the `sw.js`
  precache list; `scripts/build_preview.py` reads `index.html` and needs no list. `idbName` is the one value Python does not have.
* **Left alone, on purpose.** Migration steps (released steps are never edited); the three AI prompts, which say "Kidney Health" (prompt
  text is pinned by the golden tests); `APP_WORDS` in `app/auth/policy.py` and `js/mock/auth.js`; the `Literal` of `ExportFile.format`
  (it needs the text itself); the MCP `INSTRUCTIONS` sentence; the start-up password self-test text; the Trusted Types policy names
  (`kh-sw`, `kh-xml`, `kh-pdf`), which `security.py` and three scripts name together; the other `kdl-` names in the browser (local storage
  keys, cache names, the Web Lock, `kdl-demo-local`), because `sw.js` and `theme-init.js` run outside `KH` and those names are in people's
  browsers already; the vector-checked twins `js/engine/settings.js` and `js/engine/off.js`; and the static files (`index.html`,
  `manifest.webmanifest`, the style sheets), which cannot import anything.
* **Tests.** `tests/test_brand.py` pins every constant, checks that each site still produces its value (the HKDF labels against a known
  answer, the cookie and token names, the export README and file name, the API document), checks that `KH.brand` agrees with `app/brand.py`
  where they overlap and loads before its readers, and fails when one of the main literals (`kh_session`, `kha_`, `khd_`, `kidney.db`,
  `kidney-health`, ...) appears in `app/` or `app/static/js/` outside the two brand files and an allowlist of the places above.

## Offline edits and deletes (ROADMAP; note 02 R5 "Queueable offline actions")

Editing an entry already on the server (its amount, meal, day, eaten or planned, note) and deleting it wait in the outbox like
a new entry does. The rule is **never overwrite silently**. Profile, target, lab and settings changes stay online-only (least
trust: a care team's targets must never be overwritten by a stale offline copy); they say "… it needs a connection" as before.
No schema step: nothing is stored for any of this.

### Entry version and `If-Match` (`app/log.py`, `Entry` in `app/models.py`)

* **`Entry.version`** (every route that answers an entry: the day, `POST`, `PUT`, `/batch`, `/quick`, copy-day, saved meals
  apply and from-log): 16 hex digits, FNV-1a (64 bit) over a canonical text of what the person sees and edits.
  The text is, in order, `date`, `meal`, `food_name`, `servings`, `grams`, `note`, `status`, `purpose` and the 12 nutrient values
  (registry order), taken from the entry JSON (so already rounded: servings 3 decimals, grams 1, nutrients as shown), each as
  `~` for none, `n<number>;` (a whole number without a point, else Python's shortest repr) or `s<UTF-8 byte length>:<text>`.
  The same content has the same version on every device and server: `id` (the address), `food_id` (never changes for an
  entry, and differs between servers), `client_id`, `created_at` and `updated_at` are not in it, so an edit that is undone
  elsewhere is no conflict. It is a change token, not a secret. FNV and not SHA because the demo (`js/mock/log.js`
  `entryVersion`, synchronous, no Web Crypto) must give the identical value.
* **`PUT /api/log/{id}` and `DELETE /api/log/{id}`** take an optional **`If-Match: "<version>"`** (RFC 9110 §13.1.1, strong
  comparison: a quoted or bare tag, a comma list, or `*` for "any entry that exists"; a weak `W/"…"` or an empty value never
  matches). Order of the checks: sign-in and CSRF, the body (400), the entry is the person's and exists (**404, with or without
  a valid version, so another person's entry is not revealed**), then the version. A mismatch answers **412
  `{"detail": "This entry was changed on another device", "current": <Entry as stored now>}`** and changes nothing. With the
  header the write is `… WHERE id = ? AND user_id = ? AND updated_at = <the row that was checked>`, so a request that gets in
  between the check and the write also answers 412 (or 404 when it deleted the entry). **Without the header both routes behave
  exactly as before** (last write wins), so every existing client works.
* The export (`export.json`) drops `version` (derived, so a new export stays importable by an older server); the import accepts
  and ignores it. The CSV is unchanged. Documented in the OpenAPI schema (`If-Match` header parameter, the 412 response).

### The outbox (`js/offline.js`, hooks in `js/core.js`)

* **What the client sends.** `api.updateEntry(id, body, entry)` / `api.deleteEntry(id, entry)` pass the entry as the person
  saw it: `KH.request` sends `If-Match: "<entry.version>"` (only a hex string is ever put in a header) and hands `entry` to the
  hooks as `opts.base`. An entry without a `version` (an old saved copy) is sent without the header, as before.
* **Queueing.** A failed or timed-out (6 s) edit or delete is queued, kind `edit` or `delete`:
  `{client_id, user_id, kind, method, path: "/api/log/<id>", entry_id, body, version, base: <entry as seen>, state, …}`; the
  caller gets the entry as it will look (`pending: true`) or `{pending: true}` for a delete. Without `opts.base` nothing is
  queued (there is no version to check) and the usual "needs a connection" message stands. The Ask chat's **Undo**
  is such a call (`deleteEntry(id)` with no entry), so it is never queued (`tests/test_ask_ui.py` pins the exact text of that API line). The queued body is cut to **what
  differs from the entry the person saw** (the entry sheet always sends the meal, day, status and note; `changedFields`), so
  "Use mine" never rewrites a field the person did not change, and a save that changes nothing queues nothing. **One item per entry:** a second
  edit joins the first (bodies merged, the original version kept, moved to the end of the queue so it still goes after a
  "mark eaten" queued in between), a delete replaces it, an edit of an entry with a delete waiting is "This entry no longer
  exists". `KH.net.intercept` sends an edit made while a change for that entry already waits into the queue even when online
  (the order the person acted in holds), and handles `pending:<client_id>` entries locally.
* **An entry that was made offline and is still waiting** (id `pending:<client_id>`): editing it **rewrites the queued create**
  (the same `client_id`, so it is still created exactly once) and deleting it **removes the queued create** with no request.
  If it has just been sent the person is told to open it again.
* **Changes made while a send is on its way** are never lost (the server may have the entry before the page hears back):
  * A create (`entry`, `quick`, `mark`) is marked **`sent`** in the same IndexedDB transaction that reads the body it sends
    (`startSend`). From then on, editing it still rewrites the row but also sets **`edited_after_send`**, and deleting it keeps
    the row as **`deleted`** (hidden from Today, listed as "Delete: …"). A row never sent, or refused, is removed as before.
  * When the answer comes (`settleCreate`; the batch's entry is found by its `client_id`) the row is done, unless it was edited
    or deleted meanwhile: then it becomes an ordinary `edit` (only the fields that differ from the server's entry,
    `changedFields`) or `delete` of that entry, with the server's `version`, sent next with `If-Match` like any other change.
    A lost answer leaves the row waiting; the resend answers `existing` with the entry, and the same follow-up goes.
    A deleted row the server refuses (4xx) is simply removed: nothing was made.
  * A change being sent carries **`rev`**, raised when another edit or a delete joins it. On a 2xx with a newer `rev` the row
    stays, now made on the entry the server answered (its `version`, and only what still differs).
  * **A sheet opened before the answer came** still holds the waiting entry (`pending:<client_id>`). Saving it, or its
    Delete, goes to the server's entry (`reachedServer`), never as a second entry: when the row is now the follow-up edit or
    delete, the change joins it (`enqueueChange` with `joinOnly`, which raises `rev`); when the row is done, it is sent as
    an edit (only what the person changed in the sheet) or delete of the server's entry with the version the server answered,
    through `If-Match`, the 412 card and the queue like any change. The page keeps the server's entry of each settled create
    by `client_id` (`settled`, in memory, cleared by the purge); a row settled in another tab is found by reading that day.
  * **Discard while it is being sent** (Settings → This device, **Discard all**, **Sign out and lose them**): a create that
    was sent and not refused (`mayBeOnServer`) may be on the server, so discarding it keeps the row as `deleted`, as a delete
    on Today does, and the answer turns it into the delete of the server's entry (`made_here`). Anything else is dropped as
    before. **Discard all** also keeps a `made_here` delete. **Sign out and lose them** (`loseAll`) discards everything,
    waits for the run and sends those deletes while still signed in; what is still left is named in the sheet ("… may already
    be on your server, and it could not be deleted there"), with **Sign out anyway** and **Stay signed in**. Discarding a
    "Delete: …" row itself still drops it, and says the entry then stays on the server.
  * Every write the sync makes to a row (sent, settled, failed, conflict, new version) is a read-modify-write in one
    transaction (`store.update`), so it never writes over what the person did in between. In memory (demo, no IndexedDB)
    rows are copied in and out, as IndexedDB does.
  * Today shows an entry that is on the server and still being sent once, as it waits here (`withWaiting` hides the server's
    copy by `client_id`), and not at all once deleted.
  * No server change: it uses `client_id` idempotency, the batch answer's `client_id` and `If-Match`. A low treatment goes
    through all of this like any other entry; nothing looks at `purpose`.
* **Today** draws what waits: an edited entry in its new form (amount and nutrients worked out from the food this device knows,
  else by scaling the entry's own numbers; warnings from the rules twin), a deleted one gone, one moved to another day on both
  days, all marked "waiting to sync" and counted in the totals (`withWaiting`, the same day maths as the demo). A waiting
  entry opens the editor like any other.
* **Replay** is FIFO under the same lock, one request per change, and stops at the first network error, 5xx, 429, 401 or 403
  like every other item. Each change is sent with its stored `version` as `If-Match`:
  * **2xx**: done and removed (the day is read again).
  * **404**: the entry is gone (or never was the person's; the server does not say which, nor does the app): "This entry no
    longer exists (<name>), so your change was dropped", the item is removed. A **delete** that meets 404 is removed
    quietly: the entry is gone, as asked (typically its first answer was lost after the server deleted it).
  * **412**: the entry changed on the server. If `current` is the entry the change was made on **with the change applied**
    (the person's own edit reached the server and its answer was lost), the item is done, quietly: no card, no message. If the
    server's `current` still equals the entry the change was made on (the
    eight fields above; this is the person's own queued "mark eaten" having been sent first, and queueing a mark updates the
    expected entries of the changes already waiting), the change is sent again **once** with `current.version`. Otherwise the
    item becomes a **conflict** (`state: 'conflict'`, `server: current`): nothing is sent, nothing is retried, the badge says
    "N to review", Today marks the entry "needs review" with the server's version (it opens Settings → This device, not the
    editor), and a toast says what happened.
  * **another 4xx** (for example 400): kept as "not saved" with the server's reason, Retry / Discard, as for a new entry.
* **A copy saved before versions existed** (an entry in this device's saved days that has no `version`, from before the
  upgrade) is queued without one. A change with no version is never sent unchecked: at replay the app reads that day from the
  server first (`GET /api/log?date=`, answered as the server has it, without what waits drawn on it) and compares the entry
  with the one the change was made on. Equal: the server's `version` is sent as `If-Match`. Different: a conflict card. Gone:
  "This entry no longer exists". The read failing: "not saved".
* **The conflict card** (Settings → This device, `conflictCard` in `js/offline.js`): "This entry was changed on another device
  while you were offline", the entry as the server has it ("Saved on your server") and the person's change ("Your change":
  the server's entry with the person's changes on top, which is what "Use mine" leaves) side by side (food, day, meal, amount,
  status, note; a value that differs is bold and underlined and said so to a screen reader; a delete shows "Delete <name>"),
  and two buttons. **Keep the saved one** drops the change. **Use mine** sends it again with
  the version the server has now; if the entry changed again meanwhile that is a new conflict, never an overwrite. All text goes
  in as text nodes (notes are the person's own words). An edit made online that gets a 412 (the entry was changed elsewhere
  since the day was read) becomes the same card (`KH.net.onConflict`) and the sheet closes with a message.
* The queue holds this person's items only; sign-out and **Clear offline data** remove it as before. Items are in the badge
  ("Offline · 2 to sync", "1 to review", the aria-label says "2 changes are waiting to sync") and the list.
* **Safety.** A low treatment (`purpose` `hypo`) is edited and deleted offline like any other entry: nothing in the queue, the
  card or the replay looks at the purpose, and nothing warns about or blocks treating a low. No clinical number is added.

### Parity and checks

* `entryVersion`, `versionMatches` and the `PUT` / `DELETE` routes of the demo (`js/mock/log.js`; `js/mock/core.js` passes the
  request headers to routes as `header(name)`) are checked against the server by `tests/data/entry_version_vectors.json`
  (generated by `tests/data/gen_entry_version_vectors.py`: 23 entries and their versions, 19 `If-Match` headers, one request
  script with its answers: match, 412 with the current entry, no header, `*`, a list, a weak tag, a bad body, a missing entry,
  deletes), replayed by `node tests/js/run_vectors.mjs`; `tests/test_entry_version_vectors.py` fails when the file is stale.
  `tools/e2e/parity.py` compares entries as before (`version` is the same on both sides).
* `tests/test_log_if_match.py` (server: version, match, 412, no header, 404 first, the race, export and import),
  `tests/test_offline_edits_ui.py` (static: queueable kinds, `If-Match`, the card's words and text-only rule, no inline script or
  style) and `tests/js/outbox_changes.mjs` (the queue logic in Node, with the demo API as the server: queue, coalesce, rewrite,
  replay with `If-Match`, 412 and both answers, 404, a mark queued first, profile and targets still online-only), and the
  `changes` section of `tools/e2e/device.py` (Chromium with `context.set_offline`: edit and delete offline, reload offline,
  reconnect, the conflict card and both buttons, a deleted entry, an entry made offline, "Eaten", a low treatment).
* `tests/js/outbox_inflight.test.mjs` (run by `tests/test_outbox_inflight.py`) holds a request open after the demo server has
  applied it and changes the entry meanwhile: an entry and a quick add edited or deleted while sent, a lost answer, a refusal,
  a second edit or a delete while a PUT is on its way, a low treatment, and one request only when nothing changed; a sheet
  saved after the entry reached the server (done, a follow-up on its way, a conflict, offline, Delete, a low treatment); and
  Discard, Discard all and `loseAll` while sending, after a lost answer, and when the delete cannot be done. Steps 5b to 5d of
  the `outbox` section of `tools/e2e/device.py` do the same in Chromium (`page.route` holds the batch answer): an edit and a
  delete in flight, a sheet left open, and Discard in Settings.

## Keep my data in this browser (demo only)

ROADMAP "Ideas from the owner"; user page [docs/demo.md](docs/demo.md). The Pages demo (`scripts/build_preview.py --pages`) answers every
`/api` call from the demo API in the page (`js/mock/*`). Normally that state is in memory and gone on reload. An **opt-in** mode stores
the whole state in the browser's IndexedDB so a person can use the demo as a small log without a server, with **export** and **import** of
`export.json` (the server's export format) so the data can later move to a real server through `POST /api/me/import`. The self-hosted
server stays the full version; this mode never exists in the installed app.

* **Off unless chosen, and only in the demo build.** `KH.mock.local.allowed()` is true only when `window.KDL_PREVIEW === true` (the Pages
  build and the self-contained preview) and the demo API is running; a development server's `?mock=1` page and the installed app never
  use it, never open the database (`boot`, `probe` and `enable` all start with `if (!allowed())`), and `KH.demoLocal` is an inert stub
  there. `js/main.js` calls `KH.mock.local.boot()` once, inside `if (MOCK)`, before the first request. Starting the demo only **looks**
  for a saved copy and never leaves a database behind (an upgrade means there was none, and is aborted); nothing is written until the
  person ticks **I understand** in the sheet and presses the button. `tests/test_demo_local_ui.py` checks the gating in the source and
  that the files that name `indexedDB` are exactly `offline.js`, `pwa.js` and `mock/persist.js`; `tests/js/demo_local_storage.mjs` checks it at
  run time (no database call at all with the flag off).
* **The sheet** (`index.html` `#sheet-demo-local`, `js/views/demo_local.js`, `css/demo-local.css`; opened from the banner's **Keep my data in
  this browser** button or from Settings → Your data) says, in this wording (checked by the static test): the data stays only in this browser
  on this device and nothing is sent anywhere; clearing site data, private browsing or the browser freeing space can delete it, export regularly;
  on a shared device others can see it (the demo has no real sign-in); for real use run your own server. "I understand" must be ticked.
  The person chooses to start from an **empty log** (`new MockApi({seed: false})`: a fresh server's account) or from the **sample data as it is
  now**. `navigator.storage.persist()` is asked for when it is turned on and the answer is shown (`persisted()` is read back at each start).
  **Stop keeping data here** asks in the page (`KH.confirm.inline`, no browser dialog), deletes the database and reloads into the in-memory
  sample demo. The banner reads "kept in this browser only" while it is on, shows a save error or conflict, and says why a copy was not loaded.
* **Storage** (`js/mock/persist.js`, `KH.mock.local`). One record, key `current` of object store `state` in database `kdl-demo-local`:
  `{format: "kidney-health-demo-local", schema: 1, rev, savedAt, foodsVersion, state}`; `state` is the own properties of the `MockApi` instance
  (Maps and Sets included, by structured clone; `_guidanceVectors`, a derived cache, is left out). A long list (more than 1,000 rows of `_entries`,
  `_readings`, `_weights`, `_labs` or `_symptoms`) is kept beside the record in parts of 500 rows, keys `<name>#0`, `<name>#1`, …, and left out of
  `state`; the record is then **schema 2** with `parts: {_entries: 55, ...}`. A save writes the record and only the parts whose rows differ from a
  copy of what was stored (read again, a few parts at a time, after the start), so one change in years of data writes one part, not the whole
  log. Record and parts are read and written in one transaction; a missing part makes the copy unreadable (not loaded, not overwritten). A short
  log stays schema 1. `KH.mock.onWrite(api, method, path)` is called from
  `MockApi.request` after every non-`GET` that did not throw (an import's dry run does not count) and schedules a **debounced save** (1.5 s; also
  when the page is hidden). A copy is read at start (`applyState` replaces the instance's properties) before the first request. Rules:
  * `schema` is the shape of `state`. A copy with a **newer** schema, or one that cannot be read, is **not loaded and never overwritten or deleted**
    by this page (`status().blocked`; the banner and sheet say why; no turn-on, no stop). Changing the state's shape in a way an old copy cannot
    satisfy bumps `SCHEMA` and adds a step to `migrate()`; properties the mock creates lazily (`_auth`, `_labs`, `_symptoms`, `_weights`, `_readings`, `_settings`, ...) need none.
  * `rev` counts the saves. A save is **one transaction** that reads the stored record and writes the next revision only if the stored `rev` is the
    one this page loaded or wrote last (`'none'` when turning on): a second tab that saved first makes this page set `conflict`, **stop saving**
    and say so, so a tab never overwrites another's data. A failed save (quota, a refusing browser) sets `error`, keeps the data in the page and
    tries again after the next change. `flush()` waits for a save that is already running, then saves what it did not hold, so its answer means the
    data is stored (`window.KHDevice.addBody` answers the iPhone app after it).
  * **Every IndexedDB call is inside try/catch** and rejects with a plain sentence; with no IndexedDB, a `SecurityError` (private browsing, blocked
    site data, a sandboxed frame such as the claude.ai preview host) or a full disk the sheet says so and the demo stays in memory.
  * While the mode is on `KH.net.offlineNow()` is false (there is no server to be offline from), so writes go straight into the stored copy and
    never wait in the demo's in-memory outbox.
* **Export** (`js/mock/export.js`): `GET /api/me/export.json` is a demo-only route returning the document of `app/account.py export_data`: the
  same keys in the same order (`tests/test_demo_local_storage.py` compares them), `log_entries` without the derived `version`, `custom_foods`,
  `linked_foods` (`linked_at: null`), `meal_templates`, `lab_results`, `symptoms`, `weights` and `blood_pressures` in the export shapes, `food_preferences`, `builtin_foods`, the
  person's own settings and the activity list; the AI sections are empty and nothing secret is ever in it. The page downloads the server's
  archive, built in the page (`KH.demoLocal.exportFile()` → `MockApi._exportArchive()`; Settings → Your data shows **Export my data
  (.zip)** while the mode is on, and says what is needed otherwise): `M.exportZip` writes `export.json` (`JSON.stringify(doc, null, 2)`),
  the CSV files and `README.txt` of `app/account.py build_export` in its order, as a zip with the STORE method and a CRC-32 per file,
  named by `account.export_filename`. The CSV text is the server's (`_csv`, `log.csv_safe`; each column knows whether Python held a
  float, a rounded nutrient or a bool, which JSON loses), and `log.csv` takes each entry's food source and licence from the food row.
  Parity: `tests/data/export_vectors.json` (`tests/data/gen_export_vectors.py`) replayed by `node tests/js/export_vectors.mjs`.
* **Import** (`js/mock/import.js`): `POST /api/me/import?dry_run=&merge=&replace_profile=` is the twin of `app/data_import.py` for the existing
  "Import from a file" screen (`js/views/settings.js`, which shows it instead of "no server to import into" while the mode is on). The same
  rules: `format` `kidney-health-export` version 1; **depth limit 32**; NaN/Infinity refused; every record kind a small schema (the server's pydantic models
  with `extra="forbid"`, strict types, bounded lists and strings) checked in the same order, so the **first problem is the same one**, named by record
  kind and position and never repeating a value; the `user` and AI sections accepted but never read; **`settings` carries over only the eight
  allowlisted keys** (`guidance`, `ui.theme`, `user.units.labs`, `food.scan_prefer_camera`, `user.units.weight`, `user.units.height`, `body.weight_alarm`, `body.bp_goal`) and only with `replace_profile` (`ai` and the consents never);
  ids remapped; an own food identical to one already there is reused; built-in foods found by FoodData Central id (older files: id and name);
  shared foods linked or kept as the person's own copy or reported; an account that has data is refused (409, or `can_import: false` on a dry
  run) unless `merge`; what is already there is left out; the profile and targets are replaced, not merged; a dry run runs the same code and puts
  every table back (`snapshotTables`/`restoreTables`). Size: the page's 16 MiB limit and a 413 in the route. **Parity:** `tests/data/import_vectors.json`
  is generated by `tests/data/gen_import_vectors.py` against the real server (about 240 requests: every kind of refusal, the flow, an older file, and
  what the account holds afterwards through the ordinary routes) and replayed by `node tests/js/run_vectors.mjs`; `tests/test_import_vectors.py`
  fails when it is stale and checks the twin's limits against `app/data_import.py`. Differences the browser cannot avoid (it has already run
  `JSON.parse`): a float written `2.0` is the integer 2, a whole number beyond 2**53 is refused even when the file wrote it as a float
  (`1e20`), case folding uses `toLowerCase`.
* **A server fix found on the way:** the built-in list gives glucose tablets, gel and shots and the salt substitutes a negative `fdc_id`
  (`data/foods.json`), a copy keeps it, and `ImportFood` / `ImportBuiltinRef` required `fdc_id >= 1`, so an export of a log that used glucose tablets
  was refused by the import. `FdcId` in `app/data_import.py` accepts any database integer (a number that matches no food is "a built-in food this
  server does not have"); `tests/test_data_import.py` runs the round trip on the real list.
* **Files:** `js/mock/persist.js`, `js/mock/export.js`, `js/mock/import.js`, `js/views/demo_local.js`, `css/demo-local.css`, the banner button and the
  `#sheet-demo-local` dialog in `index.html` (all in `sw.js`'s shell list), `MockApi({seed})` and the `KH.mock.onWrite` call in `js/mock/core.js`, the boot
  hook in `js/main.js`, the Settings → Your data entry points in `js/views/settings.js`, `offlineNow()` in `js/offline.js`, `tests/js/fake_idb.mjs`,
  `tests/js/demo_local_storage.mjs`, `tests/test_demo_local_ui.py`, `tests/test_demo_local_storage.py`, `tests/test_import_vectors.py`,
  `tests/data/gen_import_vectors.py`, `tests/data/import_vectors.json`, `tools/e2e/demo_local.py`, `docs/demo.md`.
  The browser walk (`python tools/e2e/demo_local.py`, no server): nothing stored before the choice, the sheet's wording, turn on, add an entry, reload and it
  is still there, export, stop (confirm, cancel, delete), import into an empty log, two tabs, a browser that refuses IndexedDB, a newer copy, no request to
  another host, no console or CSP error, no sideways scroll.

## When a day fails to load (the 2026-10-29 review)

`loadDay` in `js/views/today.js` numbers each request (`dayRequest`); only the newest may draw. When it fails and the chosen day
was never drawn (`state.dayLoadedFor !== state.date`), `renderUnavailable` clears everything that belongs to a day (meals, alerts,
projected alerts, status bars, the all-totals list, the guidance cards) and shows a `role="alert"` card, "<date> could not be
loaded, so nothing is shown for it", with **Retry** (`#day-retry`, which calls `loadDay` again). A failed reload of a day already
on the page keeps it and shows a toast, as before. Symptoms and weight load on their own for the chosen day. Checked by
`tests/test_reliability_ui.py` and in Chromium by `tools/e2e/reliability.py`, which also checks the saved-meal "not listed"
values and the 100-serving limit of a fitted recipe.

## A failed save on a sheet (ROADMAP item 1)

Sheets open with `showModal()`, so an open sheet is in the top layer and the page under it is inert. A toast left in `body` was
drawn under the sheet and not read out. `toast()` in `js/core.js` now puts `#toast` into the open modal dialog (`toastHost`, the
last one when sheets are stacked), and `setupDialog` moves it back to `body` when that dialog closes. A failed save on a sheet
keeps the sheet open, what was typed and the button. Checked by `tests/js/reliability_ui.test.mjs` (run by
`tests/test_reliability_ui.py`) and in Chromium by `tools/e2e/reliability.py`, on the entry sheet, Plan's saved meal editor and
"Add to a day", Labs, Profile and the weight and blood pressure sheets.

## Password reset by email (design note 34)

Built 2026-11-07, not yet released. Schema step 34. A person adds an email in Settings → Account and confirms it; then
"Forgot your password?" on the sign-in page emails a reset link for 1 hour. Off unless the operator sets a mail server.

* **Config** (env only, `app/config.py` `EmailEnv`, `Settings.email`): `EMAIL_ENABLED` [false], `SMTP_HOST`, `SMTP_PORT` [587],
  `SMTP_SECURITY` [`starttls`; `tls`; `none` only to `localhost`, `127.0.0.1`, `::1`], `SMTP_USERNAME`, `SMTP_PASSWORD_FILE` (only as
  a file: `SMTP_PASSWORD` is a `ConfigError`; in `secret_values()`, out of `repr`), `SMTP_FROM` (an address or `Name <address>`),
  `SMTP_TIMEOUT_S` [15]. On needs `AUTH_MODE=local`, `PUBLIC_URL`, `SMTP_HOST` and `SMTP_FROM`, or the start stops with a sentence.
  Not in the settings registry: where mail goes is never changed at run time.
* **Sending** (`app/mail.py`): `Mailer` (`app.state.mailer`) builds a plain-text `EmailMessage` (From, To, Subject, Date,
  Message-ID, `Auto-Submitted: auto-generated`) and sends it with `smtplib` (`SMTP` + `starttls(context=ssl.create_default_context())`,
  or `SMTP_SSL` with that context, or plain to this machine), `local_hostname` the host of `PUBLIC_URL` (no DNS lookup), login when
  a user name and password are set. `send` waits at most `2 × SMTP_TIMEOUT_S` (`egress.run_with_deadline`, pool `email`) and raises
  `MailFailed(kind, message)`; `send_later` sends from a pool of its own and does not wait (used by forgot). The log says only
  `email sent` or `email failed: <class>`. The letters (`reset_letter`, `confirm_letter`, `test_letter`) hold the user name, the
  instance name and the link; no health data.
* **Routes** (`app/auth/email_api.py`): `GET/PUT/DELETE /api/me/email`, `POST /api/auth/email/confirm`, `POST /api/auth/forgot`,
  `POST /api/admin/email/test` (the M1 API tables above). Reset links sent by email are ordinary `auth_tokens` reset rows with
  `note = "email"`, so `POST /api/auth/reset` and `reset/info` work unchanged; `reset` records `via: email_link`. Changing or removing
  the address voids the reset links sent to it. `tokens.open_reset_links` adds `via` (`email` or `link`).
  Forgot takes a write lock before reading the account and confirmed address, and keeps it through link creation and audit.
  Overlapping address changes/removal, password changes and account disable/deletion cannot leave a link outside their
  revocation. The no-target path rolls back; SMTP is scheduled only after the transaction commits.
* **Audit**: `email.set` (`changed`, `again`), `email.confirmed`, `email.removed`, all in `USER_VISIBLE_ACTIONS`; never the address.
* **Export**: `export.json` `user` gains `email` and `email_confirmed_at`; the import skips `user`.
* **Frontend**: the sign-in page's **Forgot your password?** (shown when `email_reset`) opens the `forgot` screen (`#/forgot`);
  `#/confirm-email/<token>` is read at boot or on `hashchange`, removed from the address bar, and posted (`js/views/auth.js`).
  Settings → Account → **Email for password resets** (`js/views/settings.js`, "email block"): address, state, **Change**, **Send
  the link again**, **Remove**; hidden for test accounts and without password sign-in. Server administration → About this server:
  the email row and **Send a test email**; People: an **Email confirmed** badge and "asked for by email" on a link.
* **Parity**: `js/mock/auth.js` answers the same routes and sends nothing: an address counts as confirmed at once, forgot answers
  `{detail, demo: true}`, the test email `{sent: false, to, demo: true}`. `tests/data/email_vectors.json`
  (`tests/data/gen_email_vectors.py`: `app.mail.check_address` cases and the fixed sentences) is replayed by
  `node tests/js/run_vectors.mjs` against `KH.mock.emailAddress` and `EMAIL_TEXTS`.
* **Tests**: `tests/test_reset_email.py` (a small SMTP server in `tests/fake_smtp.py` on 127.0.0.1; TLS checked at the `smtplib`
  seam), `tests/test_reset_email_ui.py`, `tests/test_migration_m034.py`.

## Reminders by phone notification (design note 35)

Built 2026-11-12, not yet released. Schema step 35. A person turns on notifications on each phone or computer in Settings →
Reminders and sets times to log a meal, plan tomorrow, log their weight or prep meals (`meal_prep`, schema step 63). Off unless the operator sets `REMINDERS_ENABLED`.
**Reminders are a convenience. Do not rely on them for low blood sugar; use your CGM's alerts.** There is no kind about lows,
insulin, medicines or glucose (a CHECK on `reminders.kind`), never dosing, and the words are generic.

* **Config** (env only, `app/config.py` `RemindersEnv`, `Settings.reminders`): `REMINDERS_ENABLED` [false], `VAPID_SUBJECT`
  (`mailto:` with an `@`, or `https://` with a host; required when on), `VAPID_PRIVATE_KEY_FILE` [`$DATA_DIR/vapid_private.pem`,
  `Settings.vapid_key_path`; only as a file: `VAPID_PRIVATE_KEY` is a `ConfigError`; a missing file outside `DATA_DIR` is a
  `ConfigError`], `REMINDERS_TIMEOUT_S` [10, 1–60]. On needs `PUBLIC_URL` with `https` (or `http` on `localhost`, `127.0.0.1`,
  `::1`) and `AUTH_MODE` other than `none`. Not in the settings registry. Its own switch: `PUSH_ENABLED` is phone shortcuts.
* **Web Push** (`app/webpush.py`, no new dependency, on `cryptography`): `load_or_create_key` reads the P-256 PEM key, or makes it
  once with `O_EXCL` and mode 0600 inside `DATA_DIR`; the PEM is registered with the log redaction. `Vapid` signs ES256 JWTs
  (`aud` the push service's origin, `exp` now + 12 h, `sub`), reused for up to 1 hour per `aud`; `Authorization: vapid t=…, k=…`.
  `encrypt` is RFC 8291 `aes128gcm` (one record, rs 4096, a new key and salt per message, at most 3,993 bytes of payload);
  `decrypt` is the browser's side, for tests and the e2e fake. `check_endpoint`: `https`, port 443, no user info or fragment, at
  most 1,024 characters, host `fcm.googleapis.com`, `updates.push.services.mozilla.com`, or a name under `.push.apple.com` or
  `.notify.windows.com`. `check_keys`: a P-256 point and a 16-byte secret. `Sender` (`app.state.webpush`; tests set `resolver`,
  `direct`, `use_env_proxy`) posts through `egress.CheckedTransport(allow_private=False)`, no redirects, 16 KiB, with
  `TTL: 3600`, `Urgency: normal`, `User-Agent: reminders` (`brand.USER_AGENT_PUSH`), within `2 × REMINDERS_TIMEOUT_S`
  (`egress.run_with_deadline("webpush", …)`). Results: `None` (2xx), `gone` (404, 410: the caller deletes the device), `auth`,
  `busy`, `rejected`, `bad_answer`, `blocked`, `timeout`, `unreachable`.
* **The message**: Declarative Web Push `{"web_push": 8030, "notification": {title, body, navigate, lang: "en"}}`. `title` is the
  instance name when the admin changed it, else "Food log" (the default "Kidney Health" names a condition). `body`: "Time to log
  breakfast." / lunch / dinner / "Time to log a snack.", "Time to plan tomorrow's meals.", "Time to log your weight.", "Time to prep your meals.", the test
  "This is a test. Your reminders will look like this.". `navigate`: `<PUBLIC_URL>/#add`, `#plan`, `#today`, `#settings`.
* **The loop** (`app/reminders.py` `loop`, started in the lifespan only when on): 20 s after start, then at each minute. `run_due`
  finds enabled reminders of active, non-test people who have a device; `is_due`: the reminder's day bit in its time zone, and the
  local time from `time_local` to 5 minutes after; not already `last_sent_on` today. It claims the day with a conditional
  `UPDATE … SET last_sent_on` (at most once a day, also with two workers), skips a `log_meal` reminder when the person has an
  `eaten` entry for that meal on that local date, then sends to each device and records `last_ok_at` / `last_error`.

| Method and path | Auth | Body → response |
|---|---|---|
| `GET /api/reminders` | signed in | `{enabled, can_use, public_key, max_reminders: 10, max_devices: 5, safety, kinds: [{kind, label, meals}], reminders: [Reminder], devices: [{id, endpoint_hash, user_agent, created_at, last_ok_at, last_error}]}`. Always 200; while off `enabled: false` and empty lists. `endpoint_hash` is the first 32 hex digits of SHA-256(endpoint): the page finds "this device" without the endpoint; the endpoint and keys are never returned |
| `POST /api/reminders` | signed in | `{kind, meal?, time "HH:MM", days 1–127 (127), time_zone? (IANA, ""), enabled? (true)}` → 201 Reminder `{id, kind, meal, time, days, time_zone, enabled, created_at, last_sent_on}`. 400 with a sentence and `field` (meal needed or not allowed, time, days, time zone); 409 at 10; 403 test account; 404 while off |
| `PATCH /api/reminders/{id}` | signed in | any of the fields → Reminder. A new time, days or zone clears `last_sent_on`. 404 not yours |
| `DELETE /api/reminders/{id}` | signed in | 204. 404 not yours |
| `POST /api/reminders/subscriptions` | signed in | `PushSubscription.toJSON()` (`{endpoint, keys: {p256dh, auth}}`, other keys ignored) → 201 device, or 200 with the same device for an endpoint already this person's (the keys are updated). 400 an endpoint off the list or bad keys; 409 at 5 devices; 403 test account. An endpoint another account had moves here (one browser profile has one subscription per site; that account's activity gets `reminder.device_removed` `via: other_account`). `User-Agent` is kept, cut to 300 characters |
| `DELETE /api/reminders/subscriptions/{id}` | signed in | 204. 404 not yours |
| `POST /api/reminders/test` | signed in | → `{devices, sent, failed, removed, demo: false}`: one test to each of the person's devices. 409 no device; 429 after 5 an hour (`reminders_test`); 403 test account |

* **Audit** (all in `USER_VISIBLE_ACTIONS`): `reminder.set` (`kind`, `new`), `reminder.removed` (`kind`),
  `reminder.device_added`, `reminder.device_removed` (`via`: `person`, `push_service` on 404/410, `other_account`). Never the
  words or the endpoint.
* **Export**: `export.json` has `reminders` (the Reminder shape); never the devices or their keys. The import skips it
  (`SKIPPED_SECTIONS`). Deleting an account deletes both tables (cascade).
* **Service worker** (`app/static/sw.js`): `push` parses the same JSON and always calls `showNotification` (title at most 80,
  body at most 200, icon, `tag: kh-reminder`), so a browser without Declarative Web Push shows the same thing and Safari never
  sees a silent push; `notificationclick` focuses an open window of this origin and navigates it, or opens one, and only ever to
  a page of this origin with path `/` (`ownPage`).
* **Screens** (`js/views/reminders.js`, `KH.reminders.render`, section `#set-reminders` before This device, hidden while off):
  the safety words; **This device** (Turn on notifications on this device: `Notification.requestPermission()` only from that tap,
  then `pushManager.subscribe({userVisibleOnly: true, applicationServerKey})` and `POST /subscriptions`; Send a test; Turn off on
  this device: `DELETE` then `unsubscribe()`); on iOS outside `display-mode: standalone` a Home Screen how-to instead of the
  button; **Your reminders** (what, time, days, On; up to 10; the browser's `Intl` time zone is saved with each); **Devices with
  notifications on** (`KH.deviceName`, This device, the last error in words, Remove). Activity labels for the four actions.
* **Parity**: `js/mock/reminders.js` answers every route like a server with it on, keeps the reminders for the export, never
  sends (`/test` answers `demo: true`, the page says "Demo: no notification was sent.") and the page never asks the browser for
  a subscription in the demo. No JS twin of the loop, so no vectors. `tests/js/reminders_demo.mjs` with
  `tests/test_reminders_ui.py` checks the words and shapes against `app/reminders.py`.
* **Tests**: `tests/test_webpush.py` (RFC 8291 Appendix A byte for byte, round trips, the JWT claims and reuse, the host list,
  the key file, a fake push service behind the real transport, private addresses, the deadline), `tests/test_reminders.py`
  (routes, isolation, the loop at a fixed time in a time zone, the meal skip, 404/410, start-up refusals, the key never in an
  answer or the log), `tests/test_reminders_ui.py`, `tests/test_migration_m035.py`; the Chromium walk `tools/e2e/reminders.py`
  (`reminders_app.py`: a fake push service in the app process). Guide: `docs/reminders.md`. Not yet tried on a real iPhone or
  Android phone (ROADMAP).

## Device mode: the web app inside the iPhone app

Design note 38 (step 1). `scripts/build_preview.py --device DIR` writes the Pages demo's static site with `device-flag.js`, which sets
`window.KDL_PREVIEW` and `window.KDL_DEVICE`. `KH.flags.DEVICE` is true only when both are set, so a server's page never runs it.

* **The engine** is the demo's in-page API (`js/mock/*`) with three changes: `KH.mock.start({ seed: false })` starts an empty account;
  `_authState()` has one person, `me`, who is not an admin; and `KH.mock.local.boot()` stores the empty account at the first start with
  no question and asks the browser to keep it. Everything else, including saving after each write and reading back, is "Keep my data in
  this browser" (the section above).
* **The screens** show no demo pill, banner or Keep my data button. Settings → Account has only the name and Your data: no username,
  role, password, email, two-step sign-in, passkeys, device list, sign-in activity, sign-out or **Delete my account** (one line points
  to This device → Start over with an empty log); the in-page audit rows carry no IP. This device says the data is kept on this iPhone
  and, from `KH.mock.serverApi.pairedHost()`, which server it is paired with (also **Your server** before the first send), with
  **Apple Health and server**, which posts `settings` to the app's `phone` message handler. Fixed text of `index.html` that speaks of
  "this server" carries its iPhone wording in `data-device-text`, which `js/main.js` puts in place at the start; the texts drawn in
  JavaScript (About, Food data, the scan sheet's Open Food Facts question) check `KH.flags.DEVICE`. Food data has no in-page USDA key
  widget (the key is in Keys and services). `js/main.js` redraws the Ask tab (`KH.views.ask.refreshTab`, the microphone too) when
  `serverChanges.active()` or the first both-ways sync changes, so an open Ask screen turns on without leaving it.
* **The safety copy**: after a save that changed the person's data, `persist.js` builds the export's document
  (`_exportDocument`, what `GET /api/me/export.json` answers, entries without working out their version) and posts it to the app's `safetyCopy`
  handler as compact JSON (no indentation; it imports back the same way). With a small log this happens after each such save. When a copy took
  longer than 100 ms (before the first one is timed: more than 3,000 log entries), the next one waits 3 minutes after the change, so several
  changes share one copy and the page does not pause after each change; whatever waits is copied at once when the page is hidden (the app goes
  to the background). **Start over** first copies a change the copy does not hold yet, then posts `'startOver'` to the app's `phone` handler;
  the new start is not copied until the person changes something in it, so the copy of the old log stays in Files. It does not go through
  the route, so it writes no `export.created` row: the activity list shows the exports the person made, as the server's own
  automatic copies are not listed there either. A save of the sync's own bookkeeping alone (`M.onWrite` with
  `/api/device/server-sync`, `-changes` or `-account`; status `changedAt` stays) makes no copy. Nothing else leaves the page.
* **The handbook in the app** (owner, 2026-11-26): the iOS jobs of `ci.yml` and `testflight.yml` build the handbook
  (`handbook/requirements.lock`, `mkdocs build --strict`, about a minute) and run `build_preview.py --device ios/WebApp --handbook
  SITE`. `pack_handbook` copies it into `learn/` (about 12 MB): each inline script of the theme becomes
  `learn/assets/javascripts/inline/<sha-256>.js` in the same place, every page gets a `<meta>` CSP (`HANDBOOK_CSP`: `'self'` only,
  no inline script or style), `navigation.instant*` is removed from `__config` (it reads the sitemap), and source maps, other
  languages' search, the sitemap, the 404 page and types the app does not serve are left out. A page with an inline style or
  anything from the network stops the build. `device-flag.js` then says `{url: "learn/", local: true, public}` and
  `js/mock/handbook.js` answers `available: true` with the published copy as `public_url`. In the app, `WebAppView` cancels a
  navigation to `learn/…` and shows `WebShell/HelpPages.swift`: a sheet with its own web view (data store not kept), its own scheme
  handler (only files under `WebShellConfig.helpFolder`; a folder address is its `index.html`; query and fragment ignored), Done
  and Back; a tapped `https` or `tel:` link opens outside the app, every other navigation is cancelled. Built without
  `--handbook`, Learn links go to the published copy in Safari, as before. Search works if the web view runs the theme's worker.
* **Voice for Ask** (owner, 2026-11-26): `js/views/ask-voice.js` in device mode never records in the page. While Ask can run it
  asks the bridge `{kind: 'speechStatus'}` → `{ok, available, reason: not_on_device | not_allowed | not_ready | null}` and shows the
  microphone only when `available`. A tap sends `{kind: 'dictate'}`: `Phone/Dictation.swift` shows a sheet (live words, Done, Cancel,
  60 s at most, leaving the app cancels) and runs `SFSpeechRecognizer` with `requiresOnDeviceRecognition = true` (a recognizer whose
  `supportsOnDeviceRecognition` is false is `not_on_device`). Answer: `{ok, text}` (at most 2,000 characters) or `{error: cancelled |
  not_allowed | unavailable | busy | failed, message}`. The words go into the question box as the server's transcript does; only Send
  sends. No file, no network, nothing kept. `NSMicrophoneUsageDescription` and `NSSpeechRecognitionUsageDescription` are set in the
  project's Info.plist settings. Read answers aloud (this device's own voices) works in device mode too. `GET /api/ai/status` still
  says `voice: false`: that is the server's transcription, which the phone never uses.
* **Export** (owner, 2026-11-26): Settings → Your data → **Export my data (.zip)** gives the server's archive, made in the page
  (`M.exportZip` in `js/mock/export.js`, "Keep my data in this browser" above), as a `blob:` download; `WebAppView` writes it to a
  temporary file and opens the share sheet. No Swift change: the export.json download took the same way.
* **The iPhone side** (`ios/KidneyHealth/WebShell/`, product-neutral): `WebAppSchemeHandler` serves the packed folder at
  `kidneyhealth-app://app/` (no `..`, no hidden files, only listed types, resolved inside the folder); `WebAppView` keeps the data in
  `WKWebsiteDataStore(forIdentifier:)`, cancels every navigation but its own files, opens a tapped `https` link in Safari, accepts
  messages only from its own origin, writes the safety copy to Documents atomically, and offers a download (Export) with the share sheet
  (the temporary file is deleted when the sheet closes).
  * **Writing the safety copy** (`SafetyCopy`, rules `SafetyCopyRules` in `KidneyHealthCore`, reached through
    `WebShellConfig.CopyRules` so the shell stays product-neutral): the `safetyCopy` handler has a reply. The body is the export's
    text, or `{text, reason: "start_over"}`. The file is written on a serial queue, inside background time. The copy before stays as
    `<name> (previous).json` (a hard link). A copy with no rows of the person's data (`dataKeys`: the log, own foods, saved meals,
    labs, symptoms, weights, readings, preferences, activity days, reminders, care notes and suggestions) never replaces one with
    rows: that one is first moved to `<name> before start over <yyyy-MM-dd HHmm>.json` (or `before an empty log`). Not an export,
    over 256 MB, or a failed write leave the old copy and answer `{ok: false, error: not_export | too_large | write_failed,
    message}`; the message shows in the app's own settings until a copy is written. Otherwise `{ok: true}`.
  * **Start over** (`phone` message `startOver`, or `{kind: 'startOver'}`; also the bridge kind `startOver`): the copy with data is
    set aside as "before start over", `phoneAnchors` and `phoneSince` are deleted (a running phone sync stops keeping its place and
    runs again), so the next sync adds the last three months to the new log; the batch routes skip what is already there by
    `source_key`. The app then asks whether to remove the token and every key (`SyncModel.removeEveryKey`: each Withings and Whoop app
    as Remove does, the USDA and own AI keys, the token, then every Keychain item of the app's service). The same button is in the
    app's own settings.
  * **A reinstall**: Keychain items outlive the app. At launch, once protected data is available, `FreshInstall.check` deletes every
    Keychain item of the app's service when the app's UserDefaults domain is empty (a fresh install), and only sets its marker
    after an update.
  * **Native screens** (`WebShell/Presenter.swift`): the scanner, dictation, a server's page, help pages and the share sheet wait
    up to 2 s for a screen that is coming or going, present on the top screen, and check 3 s later at most that theirs showed. The
    page gets `busy` when it did not. Dictation starts the microphone only once its sheet shows. The scanner asks for camera
    access first when it was never asked.
* **Food services (step 2)**: `js/mock/device.js` `KH.mock.device.lookup` asks the app's `bridge` reply handler
  (`ios/KidneyHealth/Services/FoodServices.swift`) for a service's raw JSON; the page maps it with the twins of the server's rules
  (`KH.off.trimProduct`, `mapProduct`, `row`; `KH.usda.searchItem`, `mapRecord`, `row`; parity in `tests/data/barcode_vectors.json`
  `off_map_cases` and `tests/data/usda_vectors.json`). In device mode `POST /api/foods/barcode` and `/api/foods/usda/*` answer with
  the server's statuses and texts, and the mock's `request()` awaits a route that answers later. The app keeps every service off
  until the person turns it on (Settings → This device → Apple Health and server → Keys and services); the USDA key is in the
  Keychain, sent as `X-Api-Key`, never shown again; Open Food Facts is asked with the server's API version (3.4) and `KH.off.FIELDS`
  (`app/off.py` FIELDS). The server's consent question for Open Food Facts turns the app's switch on once the person agrees. Fixed
  hosts, no cookies, no cache, no redirects, and limits below each service's own (USDA 900 an hour, Open Food Facts 12 a minute).
* **Apple Health into the phone's log (step 3)**: `SyncModel.syncToPhone()` runs the same `Sync.run` as the server sync with
  `LocalLogTransport`, which plans each request's rows with `Push.plan` (the server's rules and source keys), leaves out watch
  readings, and hands the rest to `window.KHDevice.addBody` (`js/mock/device.js`), which adds them through the batch routes and
  saves before it answers. The phone's anchors (`phoneAnchors`) move on only after that, so readings that come in while the app is
  closed are added when it opens. A page that refuses the rows answers `{error, status}`; the app passes its words on as a 400, so
  `Sync.describePhone` says "Some readings were not added: …", never "Up to date". A Health wake or page load during a sync sets a
  flag and that sync runs again when it ends (the server sync too); a Health wake runs inside background time. A weight or reading
  deleted or changed in Health stays in the phone's log: `HKDeletedObject` has only the sample's UUID, and the source key is a hash
  of time, value and source. The optional lock (`Phone/AppLock.swift`) is off by default. When on, `LockCover` shows a window of
  its own above alerts (`UIWindow.Level.alert + 1`, never key) while the scene is inactive (the app switcher's picture) and while
  locked (after the background). One unlock question runs at a time. When the device passcode was removed, `unlock()` turns the
  lock off and RootView says why.
* **The barcode scanner (native)**: in device mode the Scan sheet asks the bridge for `services`; when `scan` is true its camera
  button says Scan with the camera and sends `scanBarcode`. `Phone/BarcodeScanner.swift` shows Apple's `DataScannerViewController`
  for EAN-13, EAN-8 and UPC-E only and answers `{ ok, code, format }` or `{ error: "cancelled" }`. The page then runs its usual
  look-up, so the food rules stay in one place. It starts on its own when Prefer live camera is on.
* **Home Screen shortcuts and Siri** (2026-12-19): `Phone/QuickActions.swift` sets four shortcuts on the app's icon (Scan food,
  Add a receipt, Scan a recipe, Add to the pantry); `Phone/AppShortcuts.swift` offers those and Photo of my meal to Siri and the
  Shortcuts app (App Intents, `openAppWhenRun`; each phrase names the app, as Apple requires). The scene delegate or the intent
  keeps the chosen one until the page has loaded, then calls `KH.quickAction(name)` (`js/main.js`), which waits for the page to
  start and only opens that screen: `scan` opens the camera's menu, and `meal`, `receipt`, `recipe` and `pantry` fall back to the
  nearest screen when their AI is off. It accepts only its names (also `add` and `quick`), and only in device mode.
* **Siri, hands free** (2026-12-26, design note 67): log food, water, weight and blood pressure, add to the shopping list, hear what
  is left today, and undo, without opening the app. `Phone/VoiceIntents.swift` holds the App Intents and no rules. `Phone/VoiceTalk.swift`
  sends `{op, key, now, locked, answers…}` to `window.KHDevice.voice(json)` (`js/mock/voice.js`, device mode only) and does what the answer
  says: `{done, say}`, `{ask: pick | confirm | amount | text, slot, say, options?}` or `{stop, say}`. Each question is asked by Siri and
  the whole request is sent again with the answer in its slot; `key` makes a repeat save nothing twice. `js/engine/voice.js` (`KH.voiceText`)
  turns the words into foods, amounts and numbers. Foods are looked up as in Ask: own and saved ones first, then USDA when it is on.
  It asks when several foods fit, when the only match is not named in what was said, and when an amount is unclear. No AI is used.
  * **One page.** `WebPage` (`WebShell/WebAppView.swift`) can start the page with no screen, inside background time; the screen takes the
    same page over later, so two pages never save the same log. After a save by Siri, `KH.app.logChanged()` redraws Today and the list.
  * **Locked phone.** Logging works and repeats only what was said. What is left, undo, and the usual or planned meal need the phone unlocked.
    With the app's own Face ID lock on, Siri never reads the log, and the food names Siri knows are cleared.
  * **Names.** `voice` op `names` gives up to 40 names (saved meals, usual and planned meals, foods logged most). They are kept in
    `UserDefaults` (`voice.names`), written only when they change, and given to Siri on the device.
  * Settings → Siri (`js/views/siri.js`) lists the phrases; `tests/test_voice.py` checks them against `Phone/AppShortcuts.swift`.
* **Reminders (design note 35 §7)**: Settings → Reminders works with no server, as the iPhone's own notifications. The routes of
  `js/mock/reminders.js` keep the reminders with the log (and in the export). `js/mock/phone_reminders.js` plans the next 7 days
  (`plan`: reminders that are on, on their days, still in the future, at most 60, soonest first; today's meal reminder is left out
  when that meal has an eaten entry today, as `run_due` does; local dates and times; vectors `tests/data/phone_reminder_vectors.json`,
  checked against `app/reminders.py` `is_due`) and sends it after each save of the log, after a reminder changes, and when the page
  becomes visible. The bridge kind `reminders` (`Phone/LocalReminders.swift`): `status` and `allow` → `{ok, permission: allowed |
  denied | not_asked, pending}` (`allow` asks iOS, only from the button); `schedule` with `items: [{id: "reminder-<id>-<date>", at:
  "YYYY-MM-DDTHH:MM", kind, meal}]` removes every pending `reminder-` request and adds one `UNCalendarNotificationTrigger` each
  (no time zone: the phone's own; nothing while not allowed) → `{ok, scheduled, permission}`; `test` adds one in 5 s; `openSettings`
  opens the app's page in iOS Settings. The app writes the words (title "Food log", `BODIES`, `TEST_BODY`); the page sends no text.
  A tap opens `PAGES[kind]` (the test: Settings) through `KH.openScreen(name)` (`js/main.js`: `add`, `plan`, `today`, `settings`,
  device mode only, after the start). The screen says the reminders stay on this iPhone and to open the app at least once a week (it plans 7 days
  ahead); they are not synced to a paired server. The device build packs `js/views/reminders.js` (`data-device="keep"`); the web demo still leaves it out.
* **Sending to your server (step 4, the phone side)**: the page owns the queue and the rules; the app only carries the request.
  `js/mock/server_sync.js` (device mode only) finds the rows the server has not taken, builds the `POST /push/v1/sync` body
  ("`POST /push/v1/sync`" above) and asks the `bridge` with `serverInfo` (paired? the host), `serverSyncCheck` (`GET /push/v1/sync`)
  or `serverSync` (`body`: the JSON text). `Services/ServerSync.swift` posts it to `Settings.syncURL` of the paired address (HTTPS
  only) with the Keychain token through `URLSessionTransport` (no cookies, no cache, no redirects) and answers
  `{ ok, status, json, retryAfter? }` or `{ error: "not_paired" | "offline" | "bad_request" }`. The token never reaches the page and
  nothing is logged.
  * **The queue** is saved with the log in `_serverSync`: `rows[kind][row id] = { c: client_id, s: sent | refused | stuck, t: tries,
    g: group, w: why, v: version when sent, d: 1 }`, plus `server` (host), `sentAt`, `outcome`, `message`, `waitUntil`, `checkOk`,
    `checkedAt`. An entry keeps its own `client_id` (the export carries it). The log is saved before a row with a new ID leaves the
    phone. Starting over makes a new log and so a new queue; another server host sends everything again.
  * **What was sent is remembered** (design note 39, step 1): when the server takes a row, `v` keeps its version: for an entry the
    server's own entry version (`log.entry_version`, the twin `KH.mock.entryVersion`), for the other kinds `b:` and a 64-bit FNV-1a
    hash of the row as sent (sorted keys), until note 39 step 5 gives each kind its own version. A sent row deleted on the phone
    keeps its mark with `d: 1` (a food counts as deleted only when the person no longer has it). `status()` counts
    `changedSince` and `deletedSince`, and Settings says how many while the token only adds. The first two-way sync (§8.7) uses it;
    the mark goes once the server has the row deleted too.
  * **What is sent**: entries, the person's own foods, the USDA and Open Food Facts foods an entry uses (in `foods`, with `fdc_id` or
    `gtin`; the entry names them by `client_id`), built-in foods as `{builtin: {fdc_id, name}}`, labs as typed, symptoms, weights and
    readings (with the Health `source_key`). Foods first, oldest first, at most 200 rows and 256 KiB a request, at most 10 requests a
    run. With a token that only adds, a planned entry waits until its day is over; both ways it is sent at once. The sample data
    (`_sample`) is never sent. Edits and deletes go only both ways, through `js/mock/server_changes.js` (below).
  * **Answers**: 200 marks the rows sent. The server counts skipped rows without naming them, so the rows that could have been
    skipped are sent again in halving groups until it is clear which; one skipped alone three times is `stuck`. 400 naming a row
    (`entries.3.date`) marks it `refused` and the rest goes on. 401 stops (automatic runs check again at most hourly); 404/405 says the
    server is too old; 413 halves the request; 429 waits for `Retry-After`; offline keeps the queue; anything else pauses 5 minutes.
  * **When**: 10 s after a save that changed the person's data (`changedAt`, not a save of the sync's own bookkeeping), when the
    page becomes visible, at start, and every 15 minutes while it is open with a token both ways. A feed read with nothing new, and
    a run with nothing to send, save nothing; only while paired and after the token check passed (kept a day). `run()` is: the account check of
    `server_changes.js` (`gate`), this queue, then `afterSend` (below). Settings → This device → **Your server** shows the server, the
    rows waiting, when it last sent, refused and stuck rows, the two-way part below, and **Sync now**.
* **The iPhone's own AI (step 5)**: describe a meal (`POST /api/ai/parse-meal`) and the text of a lab report page
  (`POST /api/ai/read-lab-report-text`) run on Apple's on-device model; the other AI features stay off. `js/mock/ai.js` asks the
  app `{kind: 'aiStatus'}` (answer `{ok, available, reason: not_eligible | not_enabled | not_ready | null}`) and
  `{kind: 'ai', task: 'parse_meal' | 'read_lab_report_text', text}` (answer `{ok, answer}` with the shape of `ParseMealAnswer` or
  `LabReportAnswer`, or `{error: ai_unavailable | ai_failed | refused | bad_request, message}`).
  * The prompt is the server's, in one place. `scripts/build_preview.py --device` writes `ai-prompts.json`:
    `{"system": TASK_SYSTEM_PROMPT, "tasks": {"parse_meal": {"template"}, "read_lab_report_text": {"template"}}}`. A template is
    `prompts.user_message(task, data, mode="json_schema")` (no schema line: guided generation enforces the shape) with the data
    block's JSON replaced by `{text}`. The page sends that JSON as `text`, cleaned and escaped as the server does
    (`KH.aiJudge.dataPayload`: `{"text": ...}` with `prompts.clean`, or `{"lines": [...]}` with `features.lab_text_lines`), so the
    app's message is the server's byte for byte. A lab page whose JSON is over 8,000 characters is 413 `too_long_for_ai`, as on
    the server, without asking. `tests/test_ai_device_vectors.py` checks the file against `app/ai/prompts.py`.
  * Before anything is asked, the server's prefilter runs (`KH.aiJudge.prefilter`): a low, an emergency or a dose, lab or
    diagnosis question gets the server's card. The model's answer is untrusted: a top level that does not fit the schema is a failed
    answer (`schema`), and one item or row that does not fit is left out (`malformed_item`, or `dropped.malformed` with a note; the
    server would fail the whole answer). Then the server's judges run: `guard.name_policy`, `servings_for` with matches from the
    in-page food search, and `lab_report.judge_text`. Twins: `js/engine/aijudge.js`, `js/engine/lab_report.js`, pinned by
    `tests/data/ai_device_vectors.json`.
  * The answers have the server's shape, with `provider` the on-device model and `audit_id` null: nothing about a prompt or a reply
    is stored. `GET /api/me/ai` is `enabled` only while the model can answer, and says why not under `device`; the person turns the
    features on with `opt_in` (Settings → AI features shows one switch). Nothing leaves the phone, so consent is given with
    `skip_preview` and there is no consent sheet; "What will be sent?" shows the request to the app. The device build also packs the
    vendored pdf.js so a lab PDF can be read on the phone.
* **The Care team, paired both ways** (owner, 2026-11-26; `js/mock/server_care.js`). `js/mock/care.js` registers the person's own
  notes and suggestions routes with `mineRoute`, which asks `M.serverCare.answer` first. Not paired: the phone's own answer, as
  before (an empty start has no Care team). Paired: always the server's, through the gateway (`GET /api/me/notes` with `before` and
  `limit` only; `POST …/read` with the page's `If-Match`; `DELETE`; the reply routes; `GET /api/me/suggestions`; accept, decline), never kept: no note
  text in the saved log, the safety copy or the export, and nothing reaches `js/mock/ai.js`. No answer → `503` "Your server cannot be
  reached right now…"; a token that only adds (or an old server) → `409` saying a token both ways is needed. Accept needs
  `M.serverChanges.active()` (else `409`): the server makes the planned entries, a sync runs at once, and the answer names this phone's
  rows by `client_id` (`waiting` counts those not here yet; `js/views/suggestions.js` says they come with the next sync).
  `GET /api/device/care-team` answers `{paired, state, server, care_team}` from `about`'s `care_team` (`M.serverApi.readAbout` →
  `careTeam`). Settings → Care team (`KH.sharing.deviceBlock`) shows it read-only while paired, with "Change … in your server's web
  app"; with no server the section, its menu chip and Profile's Care team card are left out.
* **The server's services, paired both ways (design note 39, steps 3 and 4)**. A token "For the iPhone app, both ways" (scope
  `app:sync`) lets the phone use the server's gateway `/push/v1/api/<path>`. The page builds each request and reads each answer;
  the app only carries it.
  * **The bridge**: `{ kind: 'serverApi', method, path, body?, jpeg?, ifMatch? }` → `{ ok, status, json, retryAfter? }` or
    `{ error: not_paired | offline | refused | bad_request }`. `path` is the `/push/v1/...` path with its query; `body` is JSON text;
    `jpeg` is a photo in base64. `Services/ServerSync.swift` refuses anything not on the allow-list in
    `KidneyHealthCore/ServerAPI.swift` before it looks for a server: `GET /push/v1/about`; `GET /api/foods/usda/search` (`q`),
    `POST /api/foods/usda/import`, `POST /api/foods/barcode`, `PATCH /api/me/settings` (body only `food.off_consent`);
    `GET /api/ai/status`, `PATCH /api/me/ai` (body only `opt_in`), `POST /api/ai/consent`, `next-meal`, `parse-meal`, `recipes`,
    `chat`, `read-lab-report-text` (each with `dry_run`), and the photo routes `POST /api/ai/read-lab-report`, `/api/vision/label`
    and `/api/vision/plate` (JPEG only), and since step 9 `GET /api/recipe-import`, `POST /api/recipe-import/page`,
    `GET /api/instacart`, `POST /api/instacart/preview` and `/send`, `GET /api/list-sync`, `POST /api/list-sync/preview` and `/send`,
    all under `/push/v1/api/`. It sends to the paired HTTPS address with the Keychain token
    through `URLSessionTransport` (no cookies, no cache, no redirects; 180 s for an answer; JSON up to 512 KiB, a photo up to 6 MiB,
    an answer up to 4 MiB). No key of the phone's is ever sent, and nothing is logged.
  * **Which token**: `js/mock/server_api.js` asks `GET /push/v1/about` at most every five minutes: 200 is `both`, 401 or 403
    `add_only` (an old token, or `push.app_sync` off), 404 or 405 `old_server`, no answer `offline` (asked again after a minute).
    `about` is read leniently: `account`, `api_version`, and per feature `usda_search`, `barcodes` and `ai` at the top or under
    `features`; one it does not mention is tried. The app's pairing screen asks `about` after a save and after Test connection
    (`SyncModel.tokenKind`) and says which kind of token is saved; Settings → This device shows the same in a Token row.
  * **Food services** (§7): with `both`, USDA search and import and barcode look-ups go to the server, with the key it would use
    for the person. A food it answers is kept on the phone at once (`_storeServerFood`: a USDA food by `fdc_id` and an Open Food
    Facts food by barcode as the one shared row, linked; the person's own as their own food) and named by the phone's id. A 503 or
    no answer moves to the phone's own key (Keys and services), else the built-in list. **Also use Open Food Facts**
    is one switch: a change on the phone counts there at once and is sent to the server (`M.serverAccount.tellOff`, also before each
    look-up while the server has not heard it), and with nothing to send the server's is copied. The phone refuses an Open Food Facts
    answer while its switch is off. Any other answer is the server's.
  * **The AI** (§6, D2, D3), in `js/mock/ai.js`: per feature, the server's AI when `GET /api/ai/status` says it is available for the
    person, else the iPhone's own (describe a meal, lab text), else none. Only no answer, 503 or 404 moves on; every other answer,
    a safety card, a consent question (409), a limit (429) or a failure, is the server's and is shown as it is. "Use only this
    iPhone's AI" (`GET`/`PUT /api/device/ai-choice`, kept with the log) skips the server. `GET /api/ai/status` merges the two: the
    server's route, features and consent for what it runs, the iPhone's for the rest; voice is off. Lab text and photos go only to
    the server's lab routes (local AI only) or the iPhone's model. Answers pass `M.serverApi.localize`: foods sent in full
    are kept and renamed to the phone's ids, other `food_id`s are matched by the built-in food of that exact name or the one food of
    that name, and an idea or card naming a food the phone lacks is left out (`dropped: not_on_this_iphone`); server row ids
    (`entry_id`, `meal_id`) are never kept; a safety answer is never cut. Requests drop `exclude_food_ids` (the phone's ids).
    Photos go from `KH.ai.uploadPhoto` to the in-page API, which sends them as `jpeg`.
  * **Ask on the phone** (`POST /api/ai/chat` in `js/mock/ai.js`): the server's AI first, while the phone syncs both ways
    (`M.serverChanges.active()`), since the assistant reads the person's log on the server. When it cannot answer, or there is no
    server, Ask runs on the device (**Ask without a server**, below). Waiting phone rows are sent first (5 s at
    most). The page always sends `trust: "ask"`, which the server honours whatever the person stored (`chat_save.effective_trust`),
    so the server writes nothing and answers with a card. The card's foods are renamed to the phone's ids (`M.serverApi.foodHere`:
    the built-in food of that name, else the one food of that name, else the one with that brand); a card that names a food the
    phone lacks becomes a question. Save on the card posts to the phone's own routes with the server's `client_id`, and step 4 sends
    the row up once. The rule-based low and emergency answers pass untouched. An older server that saved at once: the `saved`
    cards lose Undo (`undo: null, on_server: true`) and a sync follows. Voice is the phone's own (below). `GET /api/me/ai` → `phone.ask` and
    `phone.photos` give why Ask or photos cannot run now, and `phone.ask_server` why the server's AI cannot run Ask (`turn_on`: AI features are off here; `not_paired`, `not_both_ways`, `offline`, `device_only`,
    `not_synced`, `not_opted_in`, `server_off`); the Ask tab is always shown on the phone and words the reason (`js/views/ask.js`),
    and the Add screen says where a meal photo comes from when Scan offers no plate photo (`js/views/ai.js`). The phone never
    shows the web demo's Ask text.
* **The person's own AI key (design note 39 §6.5, the owner's decision of 2026-11-25)**, with or without a server. The order per
  feature is: the server's AI (D2, unchanged) → the own key → the iPhone's model → no AI; "Use only this iPhone's AI" skips the
  own key too. Only an unreachable or failing provider (`offline`, `not_available`) moves on; a refusal or a checked answer is
  shown as it is.
  * **The app** (`ios/KidneyHealth/Services/OwnAI.swift`, Keys and services): providers are the server's `user_allowed` presets
    (OpenAI `api.openai.com/v1`, OpenRouter `openrouter.ai/api/v1`, Nous Portal `inference-api.nousresearch.com/v1`), with their
    token field, structured mode, temperature and extra body fields; a model name; the key in the Keychain (`ownAIKey`, this
    device only). Bridge kinds: `{kind: 'ownAIStatus'}` → `{ok, set, provider, label, host, model, photos}` (never the key);
    `{kind: 'ownAI', task, text | jpeg}` → `{ok, content, refusal, finish}` or `{error: own_off | photos_off | key_refused |
    rate_limited | not_available | offline | ai_failed | bad_request, message}`. Tasks: `parse_meal`, and `read_label` and
    `plate` only with the photo switch on (off by default). The app builds the Chat Completions body from `ai-prompts.json`
    `own_key` (the server's `TASK_SYSTEM_PROMPT`, task messages for `json_schema` and `prompt` mode, schemas and names, written
    by `scripts/build_preview.py --device` from `app/ai`), and posts it over HTTPS to the fixed host with the key in
    `Authorization`, through the transport with no cookies, no cache and no redirects, with size limits; nothing is logged or kept.
  * **The page** (`js/mock/ai.js`): the server's prefilter first; then the own key, after a consent sheet naming the provider and
    host (purpose `text` or `photos`, provider id `-1`, kept with the log); the answer is read with the twin of
    `client.extract_json` and checked with the server's judges (`js/engine/aijudge.js`: `checkParseMeal`/`judgeParseMeal`,
    `checkLabel`/`labelDraft`, `checkPlate`/`judgePlate`, vectors in `tests/data/ai_device_vectors.json`). The data for these tasks
    has no name or birth field, and a request whose data holds the profile's name or birth month is not sent to the own key
    (`identityIn`): it goes to the iPhone's model or answers 503 `identity`. Lab text and lab photos never reach `viaOwnKey`.
    `GET /api/me/ai` → `phone.own_key` and `phone.where` (`server`, `own`, `iphone`); `phone.photos` adds `own_photos_off`.
  * **A typed address** (design note 59): provider `custom`, an AI the person runs or pays for. `AIAddress` (KidneyHealthCore) accepts
    HTTPS, and plain HTTP only for a private IP address, a `.local` name or a name with no dots; the ATS exceptions in
    `KidneyHealth-Info.plist` are the same ranges. The key is optional, and a saved key is dropped when the provider or the typed host
    changes. `ownAIStatus` adds `local`. It does every task the keys do, with the schema in the message.
  * **Not on the person's own AI**: lab reports, voice.
* **Ask without a server (design note 59)**. The app's own rules first (a low, an emergency: no AI, even with AI off), then the
  person's own AI, then Apple's model. `?only=` names the ticked AIs (`local`, `cloud`, `own`, `device`). Only an AI that cannot be
  reached at its first call passes the message on.
  * **Twins**: `js/engine/askjudge.js` (`app/ai/chat.py`: history, the step loop, the dose and number checks, the figures shown) and
    `js/engine/askfood.js` (`app/mcp/measures.py`, `app/guidance/taste.py`), pinned by `tests/data/ask_vectors.json`;
    `js/mock/ask_here.js` (the tools and cards), compared with the server call by call in `tests/test_ask_here.py`.
  * **`js/mock/ask_run.js`**: `ChatBody`'s checks, one message with one AI, the answer in the shape of `_chat_answer`. `trust` is always
    `ask`, so a save is a card. `find_recipes`, `find_web_recipes` and `file_feedback` need a server and are not offered
    (`chat.SERVER_TOOLS`; `prompts.chat_system_here`).
  * **The person's own AI**: `{kind: 'ownAI', task: 'chat', messages, condition, person, date}`. The app checks each part (`AskRequest`) and
    adds the system message from `ai-prompts.json` `own_key.chat`. Consent purpose `chat`. The name and birth month check (`identityIn`)
    covers every message and result, at every step.
  * **Apple's model**: `{kind: 'ai', task: 'chat', text, condition}` with `prompts.CHAT_SHORT_PROMPT`. `text` is at most 5,000 characters;
    results are cut by whole parts (`shortResult`). The flat reply (`AskReply`) becomes a step in `fromShort`.
* **More on the phone's own AIs (design note 39 §6.6, §6.7)**. Meal ideas, AI order, AI swaps and AI day plans (the four modes of
  `POST /api/ai/next-meal`) and AI recipes (cooking steps off) run on the own key and on the iPhone's model in the same order; on
  iOS 27 the iPhone's model also reads a label or plate photo, after the own key.
  * **Twins** (`js/engine/aimeal.js`, `KH.aiMeal`; vectors `tests/data/ai_meal_vectors.json` from `tests/data/gen_ai_meal_vectors.py`):
    `candidates_for_ai` (ideas), `validate_ai_items`, `lower_to_fit`, `guard.judge_ideas`, `guard.fallback`,
    `recipes.recipe_candidates`, `recipes.judge_recipes`, `prompts.next_meal_context`, `recipe_context`, `person_block`,
    `condition_text`, and the V2 checks of `IdeasAnswer` and `RecipesAnswer`; for AI order, swaps and day plans also
    `candidates_for_ai` with modes `rerank`, `swap` (the rule swaps) and `plan` (the plan's options), `validate_ai_plan`,
    `guard.judge_rerank`, `judge_swap`, `judge_plan`, `prompts.swap_extra`, `plan_extra` and the V2 checks of `RerankAnswer`,
    `SwapAnswer` and `PlanAnswer`.
  * **The page** (`js/mock/ai.js` `mealIdeasHere`, `recipesHere`): the server's route checks and guidance gate, the candidates,
    trimmed lowest-ranked first until the data block fits (`DATA_CHARS`: 60,000 characters for the own key, 5,000 for the iPhone's
    model), then the server's judge. Requests: `{kind: 'ownAI', task: 'next_meal' | 'recipes', text, condition, ids}`,
    `{kind: 'ownAI', task: 'rerank' | 'swap' | 'plan', text, condition}` (no ids: the answer names refs and meals) and
    `{kind: 'ai', task, text, condition}`; `condition` is `prompts.condition_text` of the person block. Swap and plan candidates are
    never trimmed on the server; for the iPhone's model they may be trimmed to none (the answer picks among `swaps` or `plan`), and
    the judge uses the whole list as the server does. A swap of a low treatment (the food, or an entry with purpose `hypo`) answers
    the rule card `treating_a_low` and no AI is asked. **Swaps and day plans never go to the server** (`PHONE_ONLY_MODES`): the request
    names this phone's entry or food and a plan names its saved meals by this phone's ids; with no AI on the phone they answer 503
    `not_on_server`. AI order goes to the server first; `guard.judge_rerank` puts each food's `name` on its `order` and `rest` rows,
    so `serverApi.localize` finds the same food here. `GET /api/ai/status` in device mode adds `swap_plan: {available, label, stays}`
    (which of the phone's AIs runs swaps and plans; the guidance view names it and hides the buttons when there is none), and
    `GET /api/guidance/next-meal`'s `ai` block comes from the phone's AI status (`KH.mock.aiGuidance`), so What fits shows AI order.
  * **The app**: `ai-prompts.json` holds `systems` (the meal ideas and recipe rules with `[[CONDITION]]`), `conditions` (every
    wording `condition_text` can give; anything else is refused) and per task `{template, system, image}`. `own_key` gets
    `next_meal` and `recipes` with the schema holding `"__CANDIDATE_IDS__"` where the server puts its id list
    (`scripts/gen_own_key_prompts.py`); `OwnAI.swift` puts the page's whole-number ids in the schema and in the schema line.
    `rerank`, `swap` and `plan` use the meal ideas rules with the condition and no ids; their schemas list no refs
    (`plan_schema(MEAL_SLOTS, AI_PLAN_OPTIONS_MAX - 1)`).
    `OnDeviceAI.swift` answers with `@Generable` shapes of the server's schemas (the ids are plain whole numbers there; the judge
    drops any that is not a candidate; `RerankReply`, `SwapReply`, `PlanReply` name refs and meals). Photos: `OnDeviceVision.swift`, iOS 27 or later (the photo is a
    `FoundationModels.Attachment` in the prompt); `aiStatus` says `photos`.
  * **Ask** stays the server's: free text checked by the server's chat checks, which have no twin here.
* **Sync both ways (design note 39, steps 6 and 7)**: `js/mock/server_changes.js` (device mode only, `M.serverChanges`) reads the
  change feed and sends the phone's edits and deletes ("The change feed" above), through `M.serverApi.call` and the app's
  `serverApi` message (allow-list: `GET /push/v1/changes` with `after` and `limit`, `POST /push/v1/changes`, `POST /push/v1/match`).
  Kinds: `entry`, `food` (own), `meal` (step 8), `lab`, `symptom`, `weight`, `reading`. A row's ID is its `client_id`: an entry's
  own, every other kind's step-4 mark `c`, which is also the row's own `client_id`. Active only with `about` 200, an `account`, and the same
  account as saved.
  * **Saved** with the log in `_serverChanges`: `{ v: 1, account, host, cursor, first, full, rows: { kind: { client_id: { b, l?, r?,
    w? } } }, items: [...], notices: [...], ask, syncedAt, outcome, message, waitUntil }`. `b` is the server's version the phone
    agreed on; `l` the phone's own version of that state when its twin's rounding differs (so a done edit never loops); `r` the
    phone's version (or `delete`) the server refused, with `w` why. A row's change waits when the phone no longer has it (delete)
    or its version (`KH.rowVersions` over the API view) differs from `l || b` (edit). Lab results are only added and deleted.
  * **The account check** (`gate`, §8.8): before anything is sent, the gate requests an uncached `about` check and compares
    `about.account` and the host with the saved ones. Once a two-way account is established, a missing identity, an offline
    server or an add-only token pauses sending; it cannot silently fall back to one-way sending for an unknown account.
    The first pairing, or a phone with no rows, takes the account. A different account, or a different host after one, sets `ask`
    and stops everything until the person answers: **Send this iPhone's data to <host>** (step 4's marks cleared, so all is sent as
    new; the receipts and `client_id`s keep it from adding twice; cursor 0), **Replace this iPhone's data with <host>'s** (saved
    first, so the Files app safety copy holds it; then the log's synced rows are removed and read again from cursor 0; profile,
    this iPhone's own settings stay), or **Cancel** (nothing changes; sync stays stopped).
  * **One run** (`afterSend`, §8.5): at the first sync, `POST /push/v1/match` renames the phone's rows to the server's IDs (a
    duplicate with the same version is dropped), then the feed is read from cursor 0 with §8.7's rules. Then the waiting changes go
    out (`POST /push/v1/changes`, at most 200 and 256 KiB a request, 5 requests a run) with `base` = `b` and `version` = the phone's,
    and the feed is read from the cursor, 500 a page, 20 pages a run. Each page's rows and the new cursor are saved in one save.
    401/403 stops (token), 404/405 says the server cannot sync both ways, 429 waits for `Retry-After`, offline keeps everything,
    410 reads everything again from 0 and then removes the rows the server no longer has (`full`; the cursor is saved only at the end).
  * **Receiving** (note 02's rule): no change waits → the server's copy is taken; a change waits and the server still has `b` →
    it stays and is sent; a change waits and the server's version differs → a conflict item, unless the two versions are equal (the
    same change on both sides). A delete of a row with a waiting edit drops the edit and says "This entry no longer exists, so your
    change was dropped". A row with no agreed version (the first sync, or step 4's new row coming back) uses step 1's `v`: only the
    phone changed it → sent as an edit; only the server → taken; both, or no record → the review item `differ` (the server's copy is
    shown, the phone's kept in the item). A row deleted here after sending → `deleted_here` at the first sync (shown again until the
    person chooses), else the delete is sent. A server delete of a row changed here → `deleted_there`. Entries name their food by the
    feed's reference: an own food by `client_id` (from `foods` if new), a built-in by `fdc_id` then name, USDA and Open Food Facts
    foods by `fdc_id`/`gtin` (`_storeServerFood`); an unknown one becomes a hidden food with the entry's values. Rows that came from
    the server get a step-4 mark `sent`, so they are never sent back as new.
  * **Sending answers**: `done` stores the new `b` (and `l` when the phone's version differs); `conflict` makes a conflict item with
    the server's row; `gone` drops an edit with the notice above; `refused` keeps the change on the phone, listed with why, and sends
    it again only after it changes. Rows under review are never sent and never overwritten.
  * **The person's answers** (`decide`): a conflict's **Keep the saved one** takes the server's copy; **Use mine** sets `b` to the
    server's current version, so the next run sends again (if it changed again meanwhile, that is a new conflict). The first sync's
    `differ`: **Keep your server's** / **Keep this iPhone's**; `deleted_here`: **Keep it** / **Delete it there**; `deleted_there`:
    **Delete it here** / **Keep this iPhone's** (sent again as a new row with a new ID). Settings → This device → Your server shows
    "Both ways", when it last synced, the changes waiting, the number to review, each card (both copies side by side, with what
    differs marked), the dropped-change notices (OK clears them) and refused changes. Today reloads when rows came from the server
    (`takeChanged`, `js/main.js`). Nothing looks at `purpose`: a low treatment is synced, edited and reviewed like any entry.
  * **Saved meals and recipes** (step 8) sync like the other kinds (`meal`; versions over `_templateView`). A phone that synced before
    step 8 reads the feed once more from cursor 0 for them alone (`meals`, `mcursor`); a saved meal of the phone with the same name as a
    new one of the server's, never sent, takes the server's ID (the same version: one row; different: the review). Step 4 sends the
    phone's saved meals (`meals` in `POST /push/v1/sync`) only after that (`mealsReady`), with the foods they use; their items and edits
    name foods by reference (`M.serverSync._refOf`: a built-in by `fdc_id`/name, an own food by `client_id`, a USDA or Open Food Facts
    food read from the server, mark `f: 'server'`, by `fdc_id`/`gtin`). An edit whose new food waits to be sent waits too.
  * **One ID per row**: step 4's mark `c` is the row's own `client_id` while it is not sent (the twins give every row one), a sent row
    keeps the ID it was sent with and the row takes it; rows from the server, a match or "Keep this iPhone's" set both.
  * **The profile, targets, account settings and food preferences** (step 8, D5), `js/mock/server_account.js` (`M.serverAccount`):
    after each run it reads `GET /push/v1/api/profile` and (at most every 5 minutes unless Sync now) `/me/settings` and
    `/guidance/preferences`, and copies them into the phone's profile, its user settings of `ACCOUNT_KEYS` (`user.units.labs`,
    `user.units.weight`, `user.units.height`, `body.weight_alarm`, `body.bp_goal`, `guidance`; the `guidance` lists that name this phone's ids,
    `repeat_ok_foods`, `repeat_ok_meals`, `hidden_usual_meals`, stay as they are here) and its food preferences, each food found by
    `GET /push/v1/api/foods/{id}` and remembered (`foodIds`). While the phone is paired both ways with an account (offline too), the
    phone's `PUT /api/profile`, `PATCH /api/me/settings` (the account keys; the theme and the camera stay local), `PUT`/`DELETE
    /api/guidance/preferences/{id}` and the "Not for me" routes go to the server first (a food's server id by `foodIds` or
    `GET /push/v1/api/foods?q=`; unknown: `409` "not on your server yet") and are applied here only when it took them; offline they are
    `503` "This needs a connection to your server." The first read (§8.7 point 5): when the phone had its own profile and it differs,
    `card` keeps both; the server's is shown; **Keep this iPhone's** sends the phone's with `PUT /push/v1/api/profile` (targets the
    server has and the phone does not as `null`). Preferences only the phone had are sent once. Saved in `_serverAccount`.
    `base` is the phone's profile as the server last had it: when it was changed since, while not paired both ways, the card comes back.
    `failed` says which part did not come, and Settings, Profile and the pull say so.
  * **The page's own copy** (`js/fresh.js`, the web app too): `KH.state.profile` is read again when the page comes to the front, when Today,
    Plan, Trends or Profile opens, at the first tap or key after a minute (no polling), and in the app after each sync. A cached or older
    answer is not taken. Profile with changes that are not saved keeps them (`takeFresh`), and Save reads first: when the same field was
    changed elsewhere it shows both and waits for a second Save.
  * **Pull down to sync** (`js/pull_sync.js`, device mode only): `KH.pullSync.run()` syncs everything and answers `{ ok, text, button }`; Sync
    now uses the same. It starts only at the top of a main screen, never under an open sheet or in something that scrolls by itself.
    Walked by `tools/e2e/sync_targets.py`.
  * **"N to review"** (§8.6, `js/views/server_review.js`): the header's `#sync-badge` says "N to review" (the review items and the
    profile card) and opens Settings → This device at the cards; Today marks an entry under review "needs review" and opens the same.
  * **Recipe pages, Instacart and the list app** (§7, step 9), in `js/mock/lists.js`: in device mode never the demo's stand-ins.
    With `both` and the service on in `about.services` (`recipe_import`, `instacart`, `list_sync`; one not mentioned is tried), each
    goes through the gateway; otherwise, and while the server cannot be reached, it answers as a server with it off (`web: false`,
    `enabled: false`, the other routes `404`; a failed send is `503` "Your server cannot be reached right now"). A recipe page is
    the exception (owner, 2026-11-26): when the server does not read it (not paired both ways, `recipe_import` off, `web` false, or
    unreachable, also between the GET and the POST), the iPhone reads it, below. A page's draft keeps
    the server's name, steps and lines, and the lines are matched again with the phone's own food search, so the saved recipe uses
    the phone's foods. Pasted ingredients are read on the phone. The server makes the Instacart and list app lines from its own Plan;
    the page shows each with the phone's id for the food of that name (or a negative id when the phone has no such planned food), so
    "ticked on this phone" works, and maps them back to the server's ids on Send (in memory, per range). The list app's set-up routes
    are `404` on the phone. `views/instacart.js` shows the demo's sentence only when `MOCK && !DEVICE`; on the phone the server's
    `https` link opens in Safari when pressed.
* **A recipe page read on the iPhone** (owner, 2026-11-26; design note 30 §3). `GET /api/recipe-import` adds `read_on`:
  `'server'`, `'phone'` (the app's `services` answer has `recipePage: true`) or `null` (an older app: paste only). On the phone,
  `POST /api/recipe-import/page` asks the bridge `{kind: 'fetchRecipePage', url}` (only the link) and gets `{ok, html}` or
  `{error: code}`, with the server's codes plus `rate_limited`; the page answers them as the server does (`bad_link` 400,
  `rate_limited` 429, the rest 422, in the server's words, the phone's for `bad_link`, `blocked` and `unreachable`). The page reads
  the HTML with `KH.recipeImport.pageRecipe`, a port of `parse.ld_json_blocks` over Python's `html.parser` (nothing is put into a
  document and nothing on the page runs), then `findRecipe` and `recipeFromJsonld`; the draft has `read_on: 'phone'` and the review
  says "Read on this iPhone". `Services/RecipePageFetcher.swift` keeps the server's rules (`KidneyHealthCore/RecipePage.swift`):
  the link must pass `check_page_url` and be `https`, ASCII, with no user name or `%` and a plain host; every address the host
  resolves to (`getaddrinfo`) must be `global` by `egress.classify_address`, and the connection's own address (task metrics) is
  checked again; redirects by hand, at most 3, each checked again; 2 MiB, 15 s in all, HTML only, the header's or `<meta>`
  charset; an ephemeral session with no cookies, cache or stored credentials; the server's User-Agent; 20 pages an hour. Vectors:
  `tests/data/recipe_page_vectors.json` (`gen_recipe_page_vectors.py`; the same on Python 3.12 to 3.15), replayed by
  `run_vectors.mjs` and `RecipePageTests.swift`. Tests: `tests/js/phone_recipe_page.mjs`, `tests/test_phone_recipe_import.py`,
  `tools/e2e/device_mode.py` `recipe_walk`.
* **Withings and Whoop (owner, 2026-11-26)**. Settings → Connected devices shows on the phone (no longer in `DEVICE_LEFT_OUT` or
  base.css). `js/mock/devices.js` answers `GET /api/devices` with each provider's `where` (`server`, `phone` or null),
  `connect_via` (`server` when the server has it set up, else `phone` when the person saved a developer app), and both sides'
  connections. The server's connection wins: while it has the company, the phone's own waits (`syncDue` skips it).
  * **Server administration** (owner, 2026-12-26): `{kind: 'serverPage', page: 'admin'}` opens `DeviceLinks.adminPage` (`/#admin` of the
    paired https address) in the same sheet. `#admin-open` and `#settings-nav-admin` show while `M.serverAdmin.is()` (`js/mock/server_admin.js`): the last
    `about` said so, kept per server address in `localStorage` for when the server can't be reached. No token goes to the page; the
    person signs in, so `require_admin` and its two-step rule decide. A sign-in started at a view comes back to it, also through a
    provider (`KH.oidc.keepReturn`). Tests: `tests/js/app_admin.mjs`, `tests/test_app_admin_page.py`, `tools/e2e/app_admin.py`.
  * **Bridge kinds** (`Services/Devices.swift`): `{kind: 'serverPage', page: 'devices', provider}` → Safari's sheet at
    `DeviceLinks.serverPage` (the paired https address only), answered on Done; `{kind: 'deviceStatus'}` → `{ok, relay,
    providers: {p: {app, connected}}}` (never an ID, secret or token); `{kind: 'deviceConnect', provider}` → `{ok}` or `{error:
    no_app | busy | cancelled | state | scope | refused | offline}`; `{kind: 'deviceFetch', provider, since}` → `{ok, now, json}`
    (Withings `{pages: [body]}`, Whoop `{cycles, recoveries, sleeps, workouts}`) or `{error: not_connected | auth | rate_limited |
    scope | offline | provider_error}`; `{kind: 'deviceDisconnect', provider}` → `{ok, revoked}` (tokens deleted first).
  * **The app**: the developer app (client ID and secret) and the tokens in the Keychain (`withingsApp`, `whoopApp`,
    `withingsTokens`, `whoopTokens`, this device only), typed in Keys and services and never shown again. Sign-in with
    `ASWebAuthenticationSession` (ephemeral) at the server's authorize addresses and scopes, `redirect_uri` the relay page, `state`
    32 random bytes compared in constant time (`DeviceLinks.back`); the code is exchanged here. Requests to `wbsapi.withings.net`
    and `api.prod.whoop.com` only, HTTPS, no cookies, no cache, no redirects, 15 s, 2 MiB an answer; a refresh under 5 minutes
    left, kept at once; `auth` once refreshes and retries, a refused refresh deletes the tokens (connect again). Revoke: Whoop
    `DELETE /developer/v2/user/access`, Withings the signed nonce (CryptoKit HMAC-SHA256). Pure parts in
    `KidneyHealthCore/DeviceLinks.swift` (`DeviceLinksTests.swift`).
  * **The page**: `since` is the server's (Withings the cursor, else 365 days back; Whoop the cursor minus 3 days, else 90); the
    cursor is Withings' first `updatetime` or the app's `now`. `_addDeviceReadings` and `_addDeviceActivity` are the twins of
    `store.py`, with the ledger in `_devicesState.phone[provider].seen` (saved with the log; Disconnect with "Also delete" drops
    it). It syncs when the app opens or comes back (`POST /api/device/devices/sync-due`, at most every 10 minutes) and on Sync now
    (10 minutes apart, as the server's). The phone's own rows are sent to the server by step 4 like any row (`source_key`
    `withings:<grpid>:...` matches the server's own Withings row); Whoop days are not sent.
  * **Whoop days with a server**: `GET /api/activity` in device mode asks the server when it is both ways and keeps the answer in
    `_activityServer`; when that has days or the extra on, Today's extra (`_activitySource`) and `PUT /api/activity/extra` are the
    server's; offline, the kept copy answers.
  * Tests: `tests/js/phone_devices.mjs` (run by `tests/test_phone_devices.py`, which also pins the Swift side and the relay page),
    `tests/test_devices_gateway.py`, `DeviceRouteTests.swift`, `DeviceLinksTests.swift`, `tools/e2e/device_mode.py` `devices_walk`.
* **Tests**: `tests/js/server_sync.mjs` and `tests/test_server_sync_phone.py` (the queue against a stand-in app, and the page's
  body through the real route), `tests/js/server_services.mjs` and `tests/test_server_services_phone.py` (note 39 steps 3 and 4
  against a fake gateway), `tests/js/server_lists.mjs` (step 9, run by the same pytest file), `tests/js/server_changes.mjs` (steps 6
  to 8 against a fake feed and gateway) and `tests/test_server_changes_phone.py` (the same page against the real routes, through the
  allow-list, playing the web app too), `tests/test_sync_meals.py` (saved meals on the server side), `ServerAPITests.swift` (the
  allow-list), `tests/js/device_mode.mjs` (the engine, against a fake IndexedDB), `tests/test_device_mode.py` (the build and the
  wiring), `PhoneTests.swift`, `tests/test_ios_app.py` (the shell's rules), `WebShellTests.swift` (the simulator),
  `tools/e2e/device_mode.py` (Chromium, with a sync walk: an entry from the server on Today, a conflict card, Use mine, the review
  badge and mark, a saved meal and the profile from the server).

## The kitchen scale (ROADMAP "A kitchen scale that fills in the grams")

The food entry sheet reads grams from a Half Decent Scale: over the home network through the server, or over Bluetooth from the
iPhone app. `docs/kitchen-scale.md` is the guide; the protocol details are from the maker's firmware, not yet checked on a scale.

* **One answer shape for every source.** `{available, state, grams, recent, holder, mine}`. `state` is `idle`, `connecting`,
  `ready`, `unreachable`, and in the iPhone app also `bluetooth_off` or `not_allowed`. `recent` is the last 2 s of readings,
  `[[age_ms, grams], ...]`, newest last, grams to 0.1 g. `{available: false}` when there is no scale.
* **Steadiness is the page's.** `js/engine/scale.js` (`KH.scaleEngine.steady(recent)`): at least 3 readings in the last
  1200 ms spanning 800 ms, the newest at most 700 ms old, all within 0.3 g or 0.2 % of the weight. The value is their median.
  The scale has no reliable steady flag, so the server and Swift only pass readings on. `fillable` refuses under 0.5 g.
* **Server** (`app/scale/`). `KITCHEN_SCALE_URL` (env only, checked at start) names the scale: `ws://` is a Half Decent
  Scale, `http://` (the address only) a home-made ESPHome scale (`deploy/esphome/kitchen-scale.yaml`) or an ESP32 board that
  listens to an Arboleaf CK10A over Bluetooth (`deploy/esphome/arboleaf-scale-bridge.yaml`, the same `Weight` and `Tare`
  names, so the server cannot tell them apart), or one that reads a lab scale's RS-232 port
  (`deploy/esphome/serial-scale-bridge.yaml`). For ESPHome,
  `esphome.EventStream` reads `GET /events` and passes on `state` events for the `Weight` sensor, and a tare is a separate
  `POST /button/Tare/press` (`/button/tare/press` before ESPHome 2025). It has the WebSocket's shape, so the hub is the same. `hub.Hub` holds one
  WebSocket while anyone looked in the last 30 s (`GET /api/scale?live=true`), keeps readings in memory for 2 s, drops a
  connection that is silent for 5 s, retries after 2, 5, then 10 s, and sends `{"command":"rate","value":"10k"}` once after
  connecting. One process (uvicorn without `--workers`) makes memory enough. Nothing is written to the database or to disk.
* **Routes** (`app/scale/api.py`; all `current_user`, CSRF on writes; on the iPhone gateway's list):
  * `GET /api/scale[?live=true]`: the answer above. Without `live` it does not connect.
  * `POST /api/scale/claim` `{take_over}`: hold the scale. Someone else's hold is `409` `{detail, error: "held", holder}`.
  * `POST /api/scale/release`: let go of your own hold.
  * `POST /api/scale/tare`: only the holder (`409` otherwise), `503` while not connected.
  A hold lapses 20 s after the holder's page stops asking. `holder` is `{name, since_s}`, the display name or user name.
* **Shared on purpose.** The scale is the household's, so every account sees the same reading and the holder's name: the one
  exception to "every query is scoped by `user.id`". There is no query and nothing stored, and the holder's name is the only
  personal thing shown. `docs/kitchen-scale.md` tells the server owner.
* **Page.** `js/views/scale.js` puts **Use the kitchen scale** in the grams field (it goes when grams do) and a panel below it:
  the live number (`aria-hidden`), a polite status line, Zero, Take over and Done. It asks `?live=true` every 250 ms while open
  and visible, claims on open, releases on Done or when the sheet closes, and fills the grams field with a steady, fillable
  weight by setting its value and firing `input`, so add.js treats it as typed. The grams field takes 0.1 g (`step="0.1"`),
  and an edited entry shows its grams to 0.1 g.
* **One reader for every screen** (`KH.scaleLive`: `there`, `reader`, `picker`). The entry sheet, pantry, Make it, cooking and meal prep
  all find and read the scale the same way. A scale that gives nothing for 5 s is left, and the others are tried. The pantry has
  **Take over** and **Try the scale** too. Swift gives up on a Bluetooth connection after 8 s and looks again.
* **Other units** (`js/engine/amount.js`, the entry sheet's "Or in"): oz and lb for every food; mL, fl oz, cup, tbsp and tsp
  only when the food's `serving_desc` gives a volume ("(500 mL)" at 1 g/mL as `app/foods.py` counts it, or "1 cup (245 g)").
  It only fills in grams; nothing about units reaches the server.
* **Several scales** (`KITCHEN_SCALE_NAME`, `KITCHEN_SCALES`, at most 5 in all). Every `/api/scale` route takes `?scale=<id>`
  (`1` = `KITCHEN_SCALE_URL`, then in order); answers name the scale (`scale`) and list them (`scales: [{id, name}]`); each
  has its own hub and its own hold. The page keeps the choice in memory only (`KH.scaleEngine.choose`/`at`), like everything
  about the scale. Opening the panel with more than one scale asks each `?live=true` for up to 4 s and offers only those
  `ready`; one alone is used with no picker. In the iPhone app the phone's own Bluetooth is the scale `phone`, and its switch
  (`service.kitchenScaleOff`, default on) is in Settings → Kitchen scales (bridge kind `scaleSetOn`).
* **Demo and iPhone app** (`js/mock/scale.js`). The demo answers with a pretend scale (empty for 2 s, then 152.4 g that
  settles; Zero subtracts). The iPhone app uses the paired server's scale when `GET /api/scale` there says `available`, else its
  own Bluetooth through the bridge kinds `scaleStatus` (asks nothing), `scaleRead`, `scaleTare` and `scaleStop`. There is no
  switch for it (the old `service.kitchenScale` default is removed at start); iOS asks for Bluetooth at the first `scaleRead`.
  An older app answers `available: false, reason: "off"`, and the page then shows no scale. A server choice is kept
  5 minutes; a phone choice is checked again when the panel opens, and while the phone's scale is not `ready` after 8 s the
  server's live scale is asked every 8 s and used, after `scaleStop`, when it answers and is not `unreachable`. The scale's
  routes never make `js/mock/persist.js` save.
* **iPhone Bluetooth** (`ios/KidneyHealth/Phone/KitchenScale.swift`, `KidneyHealthCore/KitchenScale.swift`). Service `FFF0`,
  notifications on `FFF4`, commands to `36F5`. A weight packet is `[0x03, 0xCE, hi, lo, 0, 0, xor]`, a signed big-endian count
  of tenths of a gram; xor is `0x03 ^ bytes 1…5`. The heartbeat `03 0A 03 FF FF 00 0A` goes every 2 s (the scale drops a quiet
  connection after 5 s). Tare is `03 0F 00 00 00 01 0D`. The `CBCentralManager` is made, and iOS asks for Bluetooth, only on
  the first `scaleRead`. The app lets go 10 s after the page stops asking, and stops looking after 15 s. Readings stay in memory.
* **Tests.** `tests/test_scale.py` (a pretend WebSocket scale on loopback; the address rules; taking turns; the routes),
  `tests/test_kitchen_scale_ui.py` with `tests/js/kitchen_scale.test.mjs` and `kitchen_scale_panel.test.mjs`,
  `KitchenScaleTests.swift`, and pins in `tests/test_ios_app.py` and `tests/test_app_gateway.py`.

## Make it (design note 40)

Saved meals as a menu with pictures, made one ingredient at a time.

* **Menu and screens** (`js/views/make.js`, `#btn-make` on Add, `#sheet-make`). The menu shows each saved meal with the person's
  photo or a drawing from `img/make/`. A meal shows its ingredients in making order with ↑ and ↓. **Start making** shows one
  ingredient per screen; with a scale (`GET /api/scale`, as in the entry sheet) the steady weight fills the amount, and moving on
  sets the scale to zero (`POST /api/scale/tare`). The scale is let go when the sheet closes. **Log it** sends
  `POST /api/meals/{id}/apply` with `amounts`; today is `eaten`, tomorrow `planned`.
* **Order and pictures** (`js/engine/make.js`, `tests/js/make.test.mjs`). A meal named smoothie, shake or blend is made liquid
  first and ice last; any other meal dry things first, then liquid, then fruit and toppings. The person's order
  (`make_order`) wins; foods it does not name follow.
* **Data** (schema step 40, `meal_making`; `app/making.py`). A photo (JPEG rewritten by `check_jpeg`, at most 400 KB) and an
  order per saved meal, in their own table, so neither is a change of the saved meal (no row version, no sync change). Saved
  meals show `photo`, `make_order` and each item's `serving_g`. Routes: `GET`, `PUT`, `DELETE /api/meals/{id}/photo` (base64 JPEG
  in JSON) and `PUT /api/meals/{id}/make-order`. Not-yours is 404. The demo's twin is in `js/mock/meals.js`.
* **Photos stay where they were added.** They are not synced between the iPhone app and the server and not in the export yet.
* **Drawings** (`app/static/img/make/*.svg`): made for this app, nothing loaded from outside, listed in `sw.js` and copied by
  `scripts/build_preview.py` into the demo and the iPhone app.

## One item made of several foods (design note 49, schema steps 50 and 51)

A shake or a burger logged from a saved meal is one item. Each ingredient stays its own `log_entries` row, so totals, warnings,
targets, exports and the low-treatment rules are unchanged. The rows share `group_id` (a UUID) and `group_name` (1 to 80
characters); both are set or both are null. `Entry`, `LogCreate` (both or neither, else 400) and the export carry them.

* `POST /api/meals/{id}/apply` groups the rows it makes when it makes two or more, named after the saved meal. Make it uses it.
* `POST /api/log/copy-day` and an import give each copied group a new id, so a copy never joins the first.
* Today (`js/views/today.js` `groupItem`) shows a group as one row: name, the sums of the row numbers ("at least" when some rows do
  not list a value), and a `<details>` with each ingredient as its own row. **Eaten** marks each planned part eaten.
* Apple Health (`HealthWrite.grouped`): the rows of a group become one food correlation named after it (`HKMetadataKeyFoodType`).
  Inside it, each ingredient's own samples carry the ingredient's name as `HKMetadataKeyFoodType` (owner, 2026-12-18: "I'd like
  Apple Health to know the ingredients"), so Health has both the item and what was in it; `Food.values` are the totals. The tag
  holds "i" and a hash of every row id and version, so changing any part replaces the food in Health, and an item sent before
  as one sum is replaced once.
* `log_entries.group_meal_id` (schema step 51) names the person's saved meal the group came from, set by `apply` and kept by
  copy-day; an import drops it (saved meals get new ids). Today shows the meal's photo beside the item (`KH.views.make.thumb`,
  hidden when the meal is gone or has no photo; the photo route is scoped by `user.id`, so another person's id is a 404).
* The demo and device mode do the same (`js/mock/log.js`, `meals.js`, `import.js`, `device.js` `eatenEntries`).

## Cook a batch (design note 43)

A pot of soup or stew that bowls are logged from by weight.

* **Screens** (`js/views/make.js`). Make it's done screen has **Save it as a batch**: a name, and the grams of water and anything
  else not in the list, added to what the app weighed. The menu lists **Your batches**. A batch's screen fills the grams of a
  bowl from the scale (empty bowl on, **Zero**, fill), shows what the bowl holds, and logs it with **Log the bowl**. **Change the
  weights** takes a new weight for a pot that cooked down.
* **Arithmetic** (`app/batches.py share`, `left_after`; twin `js/engine/batch.js`). A bowl of `g` grams is `g / total_g` of every
  food. Grams are whole tenths, as in the pantry (`tests/data/batch_vectors.json`).
* **Logging.** `POST /api/batches/{id}/serve` writes one entry per food with the note "From <name>", through `insert_entry` and
  `resolve_purpose`, so totals, ratings and a food that treats a low work as for a saved meal. Saving a batch logs nothing. A
  bowl is refused, and nothing is logged, when a food of the batch no longer exists.
* **Data** (schema step 42, `batches`). Scoped by `user.id`, or by the household (below); not-yours is 404; a new batch may only
  name foods the person may use. At most 50 batches a person or household. Routes: `GET`, `POST /api/batches`, `PUT`, `DELETE /api/batches/{id}`,
  `POST /api/batches/{id}/serve`. The demo's twin is `js/mock/batches.js`.
* **The iPhone app** uses the server's batches while it is paired both ways ("Cook together" below).
* **Not yet**: the export. The entries logged from a batch are
  ordinary entries and do sync and export.

## A household (design notes 44 §2.1 and 68)

People on one server who share one pantry and its batches. Each keeps their own log, profile, labs, targets, notes and foods.
The household belongs to everyone in it: each may rename it, invite, look after its locations and Kitchen Wall, and leave.

* **Data** (schema step 43). `households`, `household_members` (a person is in one household at most; `role` is always `owner` since step 74 and is not read) and
  `household_invites` (the SHA-256 of a one-time code, 48 hours). `pantry_items.household_id` and `batches.household_id` mark the
  shared rows; `user_id` stays the person who added each one.
* **The one check** (`app/household.py scope`). Every query on `pantry_items` and `batches` uses it: in a household, the
  household's rows; otherwise the person's own rows that are in no household. Another household's row, or another person's, is 404.
* **Foods** (`household.food_for`). A shared row names a food that the member who added it may use. Others read it through the
  row: names in the pantry and batches, a bowl logged from a batch, the same food named on a new pantry item. It does not join
  their food list.
* **Leaving** (`household.release`, also run by `account.delete_user` and the test-account reset before the account goes). The
  person's shared rows pass to the first to join of those who stay. A custom food of theirs that a shared row names is copied to that person, hidden from their food list, and the rows
  point at the copy. Grocy links are cleared from the rows. The last person out keeps the rows as their own, and the household
  ends. There is no route to delete a household or to take another person out of it. Only the server's admin can take someone out
  (`DELETE /api/admin/users/{id}/household`).
* **Routes** (`/api/household`): `GET`, `POST` (make, with `move_mine`), `PUT` (rename), `POST /invites`, `DELETE /invites/{id}`,
  `POST /join` (rate limited; a wrong, used or old code and a test account joining a real household are the same 404),
  `POST /leave`. All are 404 with `AUTH_MODE=none`.
  `GET /api/pantry` names the household. Each change is in the person's activity list (`household.*`).
* **Invites by user name** (schema step 74, `household_asks`; `app/household_asks.py`; note 68). `GET /people` lists the active
  accounts not in the household, by name and user name only, to people in a household. `household.people_list` [true] turns it off,
  and it is never shown while anyone may register. With it off, an invite to a name nobody has answers like any other.
  `POST /asks` `{"username"}` (20 an hour) waits 7 days; `DELETE /asks/{id}` cancels it. The person asked reads `GET /asks/mine`
  and answers with `POST /asks/{id}/accept` `{"move_mine", "leave_current"}` or `/decline`. Another person's is 404. Someone in another household must send
  `leave_current`, else 409. An invite ends when the one who sent it leaves. `tell` sends a notification and an email where the server
  can, with no name in either, at most one a day for each person and household.
* **Screens** (`js/views/household.js`). Settings → Household, the invite card at the top of Today, and a line on Add. The iPhone app
  has them when its server says `services.household`; the gateway carries the routes, never `/kitchen-tokens`. Not in the demo.
  The app looks for invites in the background (`ios/KidneyHealth/Phone/InviteCheck.swift`: `BGAppRefreshTask`, at most once an hour,
  only with notifications allowed) and shows its own notification.
* **The meal plan** (schema step 44, `household_plan`; `app/household_plan.py`, `/api/household/plan`). What the house is cooking:
  a date, a meal, and a saved meal of the person who plans it or a food they may use, with servings and a note. `GET` takes a
  range of up to 62 days; `POST`, `PUT /{id}` (date, meal, servings, note) and `DELETE /{id}` are open to everyone in the household.
  It is not anyone's log. A row keeps the name it was planned with, and says `gone` when its saved meal or food was deleted, or
  when the person whose saved meal it was left. Plan shows it as **What the house is cooking** (`js/views/house_plan.js`), and so
  does Kitchen Wall (note 44 §4). `GET /api/household/menu` lists the dishes to pick. `POST /{id}/eat` `{"servings"}` logs the
  person's own share, in their own log only; the foods of a planned meal may be used by everyone in the household for that.
  `POST /cooked` `{"date", "meal"}` marks that meal's rows cooked and takes their grams out of the pantry, once (409 after):
  a food is servings times its serving in grams; a saved meal is each of its foods scaled by planned servings over the servings it
  makes. Nothing goes in anyone's log.
* **Kitchen Wall** (schema step 45, `kitchen_tokens`; `app/kitchen.py`; guide `docs/kitchen-wall.md`; note 44 §3). Anyone in the household makes a
  token (`khk_` + 43 characters; only the SHA-256 is kept; shown once; read only or read and change; 5 a household) at
  `/api/household/kitchen-tokens`, and removes it there (the row is deleted). Everyone in the household sees the list. The wall's
  routes are under `/push/v1/kitchen/`: `about`, the pantry (list, add, change, remove, use) and the plan (list, add, change,
  remove, cooked), each calling the same functions as the `/api` routes. Checks: the instance switch `kitchen.enabled` (off by
  default), the token, the address's sign-in throttle (the same generic 401 as the other tokens), 600 requests an hour a token,
  403 on a change for a read-only token. The security middleware refuses any `Origin` or browser `Sec-Fetch-Site` there, as on
  the gateway, and no cookie is read. A request runs as one person in the household with the role `user` (the maker, or for the
  server's own token whoever joined first and can use the app now). A token goes when its maker leaves (`household.release`) and with the
  household. The wall can name only built-in foods, foods the household's rows name, and saved meals on the menu or in the plan (else 404). Each change adds a `kitchen.changed` row (the kind only) to that person's activity. The wall's
  changes never reach anyone's Grocy. `last_used_at` is written at most every 5 minutes.
* **The menu** (schema step 62, `household_members.menu`; `app/menu.py`; note 44 §7). `GET /push/v1/kitchen/menu` lists the saved
  meals and recipes of each person who shows theirs, grouped by what the pantry of today's home has; `menu/{meal_id}/photo` is a
  dish's photo. `PUT /api/household/menu` `{"show"}` is the person's own choice; it starts on for the person
  who made the household and off for the others. It has names, amounts, steps, links and photos, never nutrition, ratings or notes. `POST plan`, from the wall or the app, takes
  any dish on it. `menu.stock`, `group` and `picture` are twins of `js/engine/make.js`.
* **A token set by the server** (schema step 47, `kitchen_tokens.from_server`; `kitchen.sync_server_token`). The operator may give
  a `khk_` token in `KITCHEN_WALL_TOKEN_FILE` (file only), with `KITCHEN_WALL_HOUSEHOLD` (by name, case ignored; may be left out
  when there is one household) and `KITCHEN_WALL_CAN_CHANGE` [false], so one secret-store value sets up both apps. At each start
  the server keeps exactly one `from_server = 1` row for it: added, moved, changed, or deleted when the setting is gone, names
  another token or no household matches (a warning in the log says why). When that exact token is presented with no row yet
  (compared in constant time), the same step runs once more, so a household made after the start needs no restart. The row shows
  as "Set by the server", its delete is `409`, and it does not count toward the 5. The row keeps the name it was tied by
  (`asked_name`, step 74), so it stays with its household when that is renamed or another one is made. Tokens made in Settings are never touched.
* **What changed** (schema step 46, `kitchen_changes` and `kitchen_purged`; `GET /push/v1/kitchen/changes?after&limit`). Triggers
  on `pantry_items` and `household_plan` keep one row per pantry item or planned meal of a household, its latest change, with an
  `AUTOINCREMENT` id as the wall's cursor. A person's own pantry (no household) is never in it. A deletion, or an item that leaves
  the household, is a tombstone. The answer is `{"changes": [{"kind", "id", "op": "put", "row"} | {"kind", "id", "op": "delete"}],
  "next", "more"}`, at most 200 a page, read in one snapshot; `row` has the shape of `GET pantry` or `GET plan`. Tombstones older
  than 180 days are removed daily (housekeeping `kitchen_tombstones`), and a cursor below what was removed is `410`
  `{"resync": true}`. Each read counts toward the token's 600 an hour.
* **Locations** (schema step 48, `homes`, `pantry_items.home_id`; `app/homes.py`; design notes 47 and 68). A household is the people. A
  location is a place they cook in, such as Home, Lake or an address, each with its own pantry. On screen the word is always "location"; the
  code and the API say `home`. The first one is the main one; a household always has one (`homes.main_home` makes "Home"). An item in a
  household always names its home; one with none counts as the main home's. Routes: `GET/POST /api/household/homes`,
  `PUT/DELETE /api/household/homes/{id}` (the main one, or one with items, cannot be removed: `409`). `GET /api/pantry?home_id=` lists one; items
  carry `home_id` and `home`; a create or change may name `home_id` (another household's is 404).
* **Which pantry food comes out of.** `POST /api/pantry/use`, `POST /api/household/plan/cooked`, `POST /api/recipes/{id}/cooked` and
  `POST /api/shopping-lists/{id}/clear-ticked` (where it goes in) take an optional `home_id`, and `GET /api/household/menu?home_id=` looks in that
  pantry. Without it, it is the main one (`homes.home_to_use`). Never another one's. An entry that is changed is put right in the pantry it came
  from (`pantry.home_of_items`). The server does not know where anyone is and there is no schedule: `household_days` (step 48) is unread since 0.64.
  An app sends `home_id` only to a server whose `/push/v1/about` has `services.locations`; the wall's `GET about` has `locations`. The wall's `GET homes`
  has `today: null` and its `GET days` answers `{"days": []}`, for walls from before.
* **The location you are at** (schema step 74, `homes.lat`, `homes.lon`; `js/engine/home_place.js`; note 68). `PUT /api/household/homes/{id}/place`
  `{"lat", "lon"}` keeps where a location is, rounded to 3 decimals (about 100 m), and `DELETE` forgets it. Only people in the household
  read it. The wall's `GET homes` never has it. In the iPhone app a person can turn on **Use my location**: the page asks the app for one position
  (`{kind: "homePlace"}`, `Phone/HomePlace.swift`, while the app is open) and compares it on the phone. The phone's position is never sent or
  stored. A location within 1 km is where the person is. Otherwise, and always in a web browser, it is the main one. `KH.homePlace.mine()` answers it for the
  screens that use food up; `pick()` also remembers which other pantry someone is looking into, which moves nobody.

## Photos of pantry items

Design note 63, schema step 69, `app/pantry_photos.py`, `js/views/pics.js`. An item shows the person's own photo, else the product's from
Open Food Facts when `food.off_consent` is on. With it off, neither the site nor its saved photos are used.

* `GET /api/pantry` gives each item `photo` (`{"id", "source": "own"|"off", "url"}` or null) and the list `photos_wanted`, how many
  products have not been looked up yet. The page then calls `POST /api/pantry/photos/find` `{"food_id"?}` → `{"found", "more", "wait"}` in parts.
* `GET /api/pantry/photos?ids=` → base64 JPEGs by id, at most 16. `GET /api/pantry/photos/foods` → the foods other screens can show one for.
* `PUT /api/pantry/{id}/photo` `{"jpeg"}` and `DELETE` → what the item shows now. At most 120,000 bytes, through `imagecheck.check_jpeg`.
* `pantry_photos` hangs on its item, so `household.scope` decides who sees it. `product_photos` is by barcode and names no person.
* Outbound: `OffClient.fetch_photo`, only `images.openfoodfacts.org`, from the spare part of the Open Food Facts allowance.

## Android and other browsers

* **Bluetooth scale** (`js/web_scale.js`). Web Bluetooth in Chrome and Edge. `KH.request` offers it every `/api/scale` request first; it
  answers those for `?scale=ble`, and all of them when the server has no scale and the person connected one in Settings. The rest go to
  the server. Packets are read in `js/engine/scale.js`, the twin of `KidneyHealthCore/KitchenScale.swift`.
* **Shared recipes.** The manifest's `share_target` opens `/?share_url=…&share_text=…`. `js/pwa.js` takes that out of the address, keeps it
  in `sessionStorage` through sign-in, and opens the recipe import with the link filled in. It is never read without a tap, because
  any site can make such a link.
* **Installing.** On Android the tip after the third visit has an **Install app** button, when Chrome allows it.

## Weighing, checking and logging from the pantry (schema step 66)

* **Weigh** (`js/views/pantry.js showWeigh`). What it is for is picked first: I took some, Check the amount, or It is full. The
  arithmetic is `KH.pantry.openBox`, `fullBox` and `checkBox`; a check counts 3 g, or 1 % of a heavy box, as the same. With no weight for
  the empty box, two weighings give the difference. Nothing is logged without a tap. `PUT /api/pantry/{id}` with `weighed: true` sets `weighed_at`.
* **The stock follows the entry** (`app/pantry.py take_for_entry`, `follow_entry`). `POST /api/pantry/use` takes `entry`, the `client_id` of
  the person's own log entry, and `item_id` for one box. `pantry_takes` keeps what came out of which item. Sending it again takes it
  once. `PUT` and `DELETE /api/log/{id}` put the stock right, also when a phone syncs the change. **Left some** does not: a leftover never
  went back in the box. Grocy is told what was taken, not what came back.
* **The phone** (`js/mock/pantry.js`, checked by `tests/data/pantry_vectors.json`) sends `weighed`, `entry` and `item_id` only to a server
  whose `/push/v1/about` has `services.pantry_takes`.
* **A food's numbers** (`js/views/foodfacts.js`, `KH.foodFacts`): one block with the numbers, the source and the warning on an Open Food
  Facts food, in the pantry form and, on a tap, in lists of scanned, photographed and receipt foods. "Not listed" is never 0.

## Meal prep (design note 56)

Several containers of one recipe, made at once and eaten one at a time.

* **Screens** (`js/views/preps.js`, `#kitchen/prep`, `#sheet-prep`). Ready to eat, To prep and Used up. New prep picks a recipe, or a
  food that is searched, scanned or taken from the pantry (`js/views/foodpick.js`, `KH.foodPick`, also in Cook together); more foods can be
  added the same way, and a scanned food is not put in the pantry. Then the number of containers, and for each food now or on the day (`KH.make.forLater` guesses). Filling can be ticked off or weighed.
* **Data** (schema step 60). `preps`: `items_json` is what one container holds, `[{food_id, servings, later}]`; `containers` (1 to
  60), `gone`, `made_at` (NULL while still to prep), `prep_on`, `best_before`, `place`, `meal`. `prep_uses`: one container on one
  person's day, with the `client_id` of each log entry. Planned or eaten is read from those entries, so nothing is counted twice.
* **Routes** (`app/preps.py`). `GET`, `POST /api/preps`; `PUT`, `DELETE /api/preps/{id}`; `POST /api/preps/{id}/plan` `{dates, meal}`
  (409 when fewer are free); `POST /api/preps/{id}/eat` `{date, meal, amounts?}` (409 when not prepped or none left). Eating one that
  is planned for that day and meal marks that plan eaten; with `amounts`, what was in it takes the plan's place.
* **Scope.** `household.scope`, as for batches: a household shares the containers and sees counts; `days` lists only the viewer's own.
  Someone who leaves hands their preps on with copies of their foods. At most 50 a person or household.
* The demo's twin is `js/mock/preps.js` (`tests/data/prep_vectors.json`). Not yet: the export.

## Cook together (design note 57)

One pot that several people in a household fill from their own devices. It ends as a batch.

* **Screens** (`js/views/cook.js`, `#sheet-cook`). Start, the pot, one food, find a food, everything is in. Kitchen → Prep lists the
  pots under Cooking now, and the batches with Log a bowl. An open pot is read again every 3 seconds while it is on the screen.
* **Data** (schema step 61). `cooks`: `items_json` is `[{id, food_id, servings, by}]`; `by` is the user who put it in, or NULL while it
  is still to add. `next_item` gives each row an id that is not used twice.
* **Routes** (`app/cooks.py`). `GET /api/cooks` gives `{cooks, shared}`; `POST /api/cooks` `{name, meal_id?}`; `GET`, `DELETE
  /api/cooks/{id}`; `POST /api/cooks/{id}/items` `{food_id, servings}`; `PUT /api/cooks/{id}/items/{item}` `{servings, adding?}` (409 when
  `adding` and someone already did); `DELETE` the same; `POST /api/cooks/{id}/finish` `{total_g}` makes the batch and removes the pot (422
  when nothing is in it). Each change is one row in one transaction, so people do not overwrite each other.
* **Scope.** `household.scope`, as for batches. `by` is shown as You, a member's name, or null for someone who left.
* The demo's twin is `js/mock/cooks.js` (`tests/data/cook_vectors.json`).
* **The iPhone app** (`js/mock/server_kitchen.js`). Paired both ways with a server whose `GET /push/v1/about` says `services.kitchen`, the
  phone uses the server's batches, preps and pots through the gateway. Foods are matched by name, as for the pantry. A server food that
  is not on the phone is shown under its server id made negative, and goes back as that food. A food made on the phone is sent first.
  After a bowl or a container is logged, the phone runs its sync, so Today shows it. What it kept before pairing is sent once.
  Offline, the page says the server cannot be reached. `tests/js/server_kitchen.mjs` runs it against the real routes.

## Send a label to Open Food Facts (design note 62)

A person's own food with a barcode, sent by hand. Off unless `OFF_ACCOUNT_USER` and `OFF_ACCOUNT_PASSWORD[_FILE]` are set and
`food.off_enabled` is on.

* **Screen** (`js/views/off_send.js`). `#entry-off-send` on the entry sheet, only for `source: custom` with a `gtin`, opens `#sheet-off-send`.
* **Routes** (`app/off_send.py`). `GET /api/foods/off/send` gives `{on, account}`. `POST /api/foods/off/preview` takes the label's facts and gives
  each line with what is there now, and `seen`. `POST /api/foods/off/send` takes the same facts, the ticked `fields`, `seen` and
  `from_label: true`; 409 when the product is no longer what was shown. Limits: 40 previews and 15 sends an hour for each person.
* **What leaves.** The barcode, the ticked facts, the account, a fixed comment and a general app name. Nothing about the person. One
  write to `/cgi/product_jqm2.pl` through the checked transport, never repeated.
* **Kept.** Only an audit row `food.off_sent`, without the food. The cached lookup for that barcode is dropped.

## Share a meal (design note 61)

A logged meal, offered to people in the household who are eating the same thing.

* **Screens** (`js/views/shared_meals.js`). **Share this meal** under a meal on Today opens `#sheet-share-meal`: who, and which foods. The
  other person sees it in `#today-shared-meals` on Today, and one line on Add (`#add-shared-meals`).
* **Data** (schema step 68). `meal_offers`: one meal from one person to one other, with a snapshot of the sender's entries in
  `items_json`. `state` is `waiting`, `added` or `declined`. An answered row keeps only entry ids. Rows expire after 7 days and go when
  either person leaves the household (`household.release`).
* **Routes** (`app/meal_offers.py`). `GET /api/household/meal-offers` gives `{people, offers, sent}`; `POST` it `{date, meal, to, entries |
  client_ids}`; `GET /{id}/fit?portion=` is the person's own day with it, as `projected_status`; `POST /{id}/add` `{portion}`; `POST
  /{id}/decline`. Only the person it was sent to can read or answer an offer. Entries with `purpose: hypo` are left out.
* **Foods.** A custom food becomes the person's own copy, without its kidney note. An identical copy is used again.
* **Pantry.** `pantry.take_for_entry` runs for the new entry when the sender's entry has a `pantry_takes` row. `entry_food` in that row keeps
  the pantry's food next to the copy, so a changed amount still finds it.
* **The iPhone app** (`js/mock/server_kitchen.js`) asks its server when `services.shared_meals` is true. The demo has no household.

## The pantry (design note 41)

What is in the cupboard, fridge and freezer, so Make it can take what a meal used out of stock.

* **Screens** (`js/views/pantry.js`, `#btn-pantry` on Add, `#sheet-pantry`). A list by place, and one screen per item: name, the
  food it is, place, unopened packs and their size, grams in the open pack, the empty container's weight, best before and barcode.
  **Weigh** puts the whole box on the scale, or takes a typed weight. A full, unopened box less `pack_g` is what the packaging
  weighs, kept in `tare_g`; after that a weighing gives `open_g` and how much went since the last one, which **Save and log it**
  logs with `POST /api/log` (`fullBox` and `openBox` in `js/engine/pantry.js`, `tests/js/pantry_box.test.mjs`). `POST
  /api/foods/barcode` answers `pack` (`{amount, unit}`, g or ml, or null): the whole pack's printed size from the cached Open Food
  Facts `quantity` or FoodData Central `packageWeight` (`off.pack_size`, twin `KH.off.packSize`). A pantry photo's items carry the
  same `pack` when the AI could copy it. There is one scanner, Add many, from Add and from the Kitchen.
  Each item editor captures its turn: a completed Add, Save or Remove returns to the list only if that editor is still current.
  A late failure is announced without placing its error on a new item draft.
* **Taking stock out** (`app/pantry.py take`, twin `js/engine/pantry.js`). An open pack first, then the soonest best-before date,
  then the oldest item; a pack of known size is opened when the open one runs out; stock never goes below 0. Grams are worked in
  whole tenths so both sides round alike (`tests/data/pantry_vectors.json`). The Make it done screen offers **Take it out of the
  pantry** when a food of the meal is in the pantry, and calls `POST /api/pantry/use` after the meal is logged or planned.
* **Units** (schema step 44, `pantry_items.unit`). An item counts grams (`g`), millilitres (`ml`) or pieces (`pcs`); `pack_g`,
  `open_g` and `on_hand_g` are in that unit. Only `g` items are taken out by `POST /api/pantry/use`; an item of the food in another
  unit is listed under `unknown` and left as it is. The demo's twin, the export and the import carry the unit.
* **Data** (schema step 41, `pantry_items`, `pantry_links`). Items are the person's own: every query is scoped by `user.id`, an item
  may only name a food the person may use, and not-yours is 404. An item stays when its food is deleted (`food_id` becomes NULL).
  `pantry_links` holds the Grocy and Tandoor addresses and sealed keys. Routes: `GET`, `POST /api/pantry`, `PUT`, `DELETE
  /api/pantry/{id}` and `POST /api/pantry/use`. The demo's twin is `js/mock/pantry.js`.
* **Links** (`app/pantry_links.py`, `app/pantry_apps.py`; `/api/pantry/links`). The person's own Grocy and Tandoor, under the
  shopping list link's switch (`lists.sync_enabled`) and address rules (`LIST_SYNC_ALLOWED_HOSTS`, the checked transport, no
  redirects). Keys are write-only, sealed with purpose `pantry-link`. **Bring in from Grocy** adds or updates one item per Grocy
  product; `POST /api/pantry/use` also consumes the grams in Grocy for products Grocy counts by weight, after the pantry here has
  changed and without undoing it when Grocy fails. **Mark on hand in Tandoor** sets `food_onhand` by exact name. The demo, and
  the iPhone app with no server, answer as a server with the switch off.
* **The iPhone app** (`js/mock/pantry.js`). Paired both ways with a server whose `GET /push/v1/about` says `services.pantry`, the
  phone's pantry is the server's, through the gateway: one list, never two. The phone's own items are sent there once, then
  removed from the phone. Food ids differ between the two, so a food is named by its name: the server's `food_name` finds the
  food on the phone (`serverApi.foodHere`), and a phone food is found on the server by its exact name and brand
  (`GET /api/foods`). An item whose food is not found is kept without it, and a used food the server does not know is `missing`.
  Offline, the pantry says the server cannot be reached; it never shows a stale copy. Grocy and Tandoor are used from the phone
  (`services.pantry_links`), and set up only in the web app (`setup_here: false`), so no key moves.
* **Set up from a photo** (note 41 §8; `POST /api/vision/pantry`, `app/vision.py`, `features.prepare_pantry_photo`). Local AI
  only: `routing.resolve_local_photo` picks the shared provider holding the role `local`, pinned to the private network, whatever
  the photos route says, and never a person's own provider or a fallback. It follows the photos switch and the `photos` consent
  (the consent route accepts that host for photos too). `GET /api/ai/status` says `features.pantry_photo`. The answer lists foods
  seen with up to three of the person's own foods each; nothing is saved and the activity row keeps no content. The Pantry sheet
  walks through the ticked items one at a time. **Read a barcode photo** decodes on the device (`KH.scan.decodeFile`).
* **Add many** (owner, 2026-12-21; `js/views/pantry.js` `showPhoto`). **Scan to add** opens it, scanner first. In the iPhone app
  `KH.scan.scanMany()` asks the native scanner for `{ kind: "scanBarcode", many: true }`: the camera stays open, each code read is
  counted (the same code within 1.5 s is one read), Take photo adds a photo, and Done, ✕ or swiping it away answers once with
  `{ ok, many, codes, photos }` (at most 20 photos, 200 codes; `Phone/BarcodeScanner.swift`). In a browser `KH.scan.open({ onPick,
  onClose })` opens again after each code, once the sheet has closed, until it is closed with nothing picked. Each code is looked
  up once with `POST /api/foods/barcode`; a repeat counts as another pack. Photos are read as before. The list ticks everything,
  a row of Fridge / Cupboard / Freezer puts the ticked ones there, and **Add now** POSTs each named one (a barcode already in the
  pantry gets the packs added by PUT); unnamed ones open in the walk.
* **The food is picked for you** (owner, 2026-12-21). A scanned product is its own food; a photo match marked sure or fairly
  sure uses its first candidate; an item typed by hand takes the top `GET /api/foods?q=<name>&limit=1` result as the name is
  typed, shown so it can be changed. Picking or unlinking a food by hand stops the guessing.
* **Export and import** (note 41 §4). `export.json` → `pantry` (the items as stored, oldest first, without `user_id`, with
  `food_name`; their foods are in `custom_foods`, `linked_foods` or `builtin_foods`) and `pantry_links` (`[{app, base_url}]` only,
  never a key), and the archive gains `pantry.csv` (formula-escaped). The import (`ImportPantryItem`, `Importer.import_pantry`)
  checks each item like `POST /api/pantry`, maps its food through `food_map` (an unmatched food keeps the item without it, listed
  under `skipped`), leaves out an item already here on merge (same name, food, place, amounts, date and barcode) and skips the rest
  when the pantry is full. `link_app`, `link_id` and `link_unit` are never kept: the Grocy link is not moved, and stock must never
  be taken out of one Grocy with another's product id. `pantry_links` is in `SKIPPED_SECTIONS`. Twins: `js/mock/export.js`,
  `js/mock/import.js` (`tests/data/export_vectors.json`, `tests/data/import_vectors.json`).
* **A photo in the iPhone app** (`js/mock/ai.js`). Paired both ways, the photo goes through the gateway to the server's own
  `POST /api/vision/pantry`, and only there: never to the person's own AI key and never to Apple's model, so the local-only rule
  holds on the phone too. The scanner takes photos exactly when the server's `GET /api/ai/status` says `features.pantry_photo`
  (and "Use only this iPhone's AI" is off). The consent question is the server's, answered through the gateway. Each matching
  food is the server's; the phone names it by its own food of the same name and brand, and leaves out one it does not have.
* **Not yet**: the demo and the iPhone app with no server do not offer setting up from a photo.

## Meals from recipe apps (design note 42)

Saved recipes from the person's own Mealie, Tandoor, KitchenOwl or Grocy, brought into Make it as saved meals.

* **Links** (`app/recipe_apps.py`, `/api/recipe-apps`). No new link and no new key. Mealie and KitchenOwl are read with the
  shopping list link (`list_sync`), Tandoor with the pantry link (`pantry_links`), Grocy with the pantry link if there is one,
  else the shopping list link. Same switch (`lists.sync_enabled`), same checked transport and address rules. While the switch is
  off, `GET /api/recipe-apps` answers `enabled: false` and every other route is 404. No link for an app is 404.
* **Routes.** `GET /api/recipe-apps`: the apps the person can read, or `help` that says where to link one.
  `GET /api/recipe-apps/{app}/recipes?q=`: at most 50 recipes by name, `more` when there are others; a failure of the app is a
  short code in a 200. `GET /api/recipe-apps/{app}/recipes/{id}`: the recipe as recipe import's draft (`draft_of_lines` in
  `app/recipe_import/api.py`, the same `match_line`), plus `app` and `app_name`; a failure of the app is 422 with its code. Both
  reads share the limit `recipe_app` (120 an hour). Nothing is written: the person saves with `POST /api/meals`.
* **Amounts** (`line_of`). A weight is turned into grams (g, kg, oz, lb and German names); a volume or count unit the recipe
  parser reads is kept; any other unit leaves the amount for the person. An ingredient with no food is read as a pasted line.
  Grocy keeps an ingredient's amount in the product's stock unit unless it is counted in single units.
* **Screens.** Make it's menu shows **Bring in a recipe from <app>** for each app (`js/views/make.js`), then a list with a search
  box, then recipe import's check screen (`KH.recipeImportView.openDraft` in `js/views/recipe_import.js`). The demo, and the
  iPhone app with no server, answer as a server with the switch off (`js/mock/pantry.js`, `tests/data/pantry_vectors.json`).
  Recipe pictures are not shown.
* **The iPhone app** (`js/mock/pantry.js`). Paired both ways with a server whose `GET /push/v1/about` says `services.recipe_apps`,
  the apps, the list and the search are the server's, through the gateway. The server's draft names the server's foods, whose ids
  differ on the phone, so the phone keeps the recipe's name, servings, steps and each line's words, amount and unit, and matches
  every line again with its own foods (`_importDraftOfLines`, the twin of `draft_of_lines`). No server food id reaches the phone:
  saving is the phone's own `POST /api/meals`, which then syncs, and a line with no food on the phone is left for the person to
  search. The links are set up in the web app only, so no key moves.

## Report a problem, suggest something, and the roadmap (design note 51, schema step 52)

Send feedback (design note 26) is open to everyone who is signed in. `app/feedback.py`, `js/views/feedback.js`,
`app/github_issues.py`.

* **Storage.** Step 52 adds to `feedback`: `kind` (`bug`, `idea`), `title` (≤ 120), `status` (`new`, `accepted`,
  `declined`, `done`; rows marked done before become `done`), `admin_note` (≤ 1000), `issue_url`, `updated_at`; and
  `feedback_votes` (one per person per item, cascades). A trigger deletes a person's `new` and `declined` items when their
  account is deleted and renames the rest "deleted account"; test accounts are left alone (a reset keeps their feedback).
* **API.** `POST /api/feedback` takes `kind`, `title`, `details` (= `happened`) besides the old fields; an idea needs a title,
  a problem `trying` or `happened`. `GET /api/feedback` returns the person's own with status, note, issue link and +1s.
  `GET /api/feedback/roadmap` lists accepted (most +1s first) and done items that have a title: `id, kind, title, status,
  votes, voted, mine`, no names. `POST`/`DELETE /api/feedback/{id}/vote`: accepted items only, not your own (`409`).
  `GET /api/admin/feedback` adds `status` and `kind` filters, counts per status, `github_issues`, and per item
  `issue_preview` (the exact title and text an issue would carry, links cut at `?` or `#`; there with issues off too, to copy). `PATCH /api/admin/feedback/{id}` takes `status`,
  `admin_note`, `title`, `details`, `open_issue` (and the older `done`); accepting needs a title; audited as
  `feedback.changed` / `feedback.issue_opened` with field names only.
* **Screenshots.** Step 67, `feedback_screenshots` (cascades with the item and with the person). An item has at most ten, 900,000 bytes
  each, 200 MB on the server. The page sends the text first, then `POST /api/feedback/{id}/screenshots` `{screenshot}` (base64 JPEG) once
  for each; the sender only, `409` `reason` `closed`, `full` or `server_full`, and the same picture twice is kept once. `POST
  /api/feedback` still takes up to three itself (`screenshots`), for older iPhone apps: they read `max_screenshots` (3), newer pages
  `max_screenshots_total` (10). `check_jpeg` rewrites each without metadata. Items
  carry `screenshots: [{id}]`. `GET`/`DELETE /api/feedback/{id}/screenshots/{n}` for the sender, `GET /api/admin/feedback/{id}/
  screenshots/{n}` for admins, 404 for anyone else. Done and declined delete them. Never on the roadmap, in the CSV or on GitHub.
* **GitHub issues.** Off unless `GITHUB_ISSUES_TOKEN[_FILE]` and `GITHUB_ISSUES_REPO` are set. `POST
  /repos/{repo}/issues` on `api.github.com` through `egress.CheckedTransport` (private addresses refused, no redirects, 64 KiB,
  20 s). Body: the title, the text from `issue_text()`, "Problem/Idea sent from the app, version …", label `from-app`. The
  answer's `html_url` must be a `https://github.com/…/issues/N` link. Failures are `503` with a plain reason; the rest of the
  change is saved first.
* **Screens.** The header button shows for every signed-in person. In the iPhone app it goes to the paired server through the
  gateway (`app/app_gateway.py` ALLOWED, `ServerAPI.swift`, `js/mock/lists.js`): the person's own routes only, never the
  admin's; without a both-ways pairing it says how to pair.
  Settings' chip row starts with **Report a problem or suggest something**. The sheet has the kind choice, the form, **What
  you sent** and **Coming up** with +1 buttons. "Was this screen useful" stays for test accounts. Server administration →
  Feedback: filters, **Answer or change** (status, title, text, reply), **Send to GitHub** (the exact text, then **Send it**) or
  **Copy the report** while issues are off, and **Save the screenshots**.
* **Ask's `file_feedback`** (`app/ai/chat_feedback.py`, prompt rule 14, prompt version 2026-12-18.4): a card-only save tool
  like `set_food_preference` (`chat.CARD_ONLY_TOOLS`), in every trust mode; `save_now` refuses it. The card holds `kind`,
  `title`, `details` and `screen` "Ask AI" in editable boxes; on **Send** the page posts them to `POST /api/feedback`. Not an
  MCP tool.

## Left some (design note 52, schema step 53)

* **Data.** Schema step 53 (`app/migrations/m053_left_some.py`) adds `log_entries.weighed_g`, `left_g`, `left_food_id` and
  `left_food_name`. `grams`, `servings` and the nutrient columns hold what was eaten, so totals, Trends, the export, Apple
  Health and the Kitchen Wall link need nothing new. `Entry` carries the four fields.
* **Maths.** `app/left.py` `after_leftover`: the same food scales to the eaten grams; another food takes off that food's own
  values, never below zero. A value the leftover food does not list is not taken off. Twin: `afterLeftover` in
  `js/mock/log.js`, vectors `tests/data/left_some_vectors.json` (`tests/data/gen_left_some_vectors.py`).
* **Routes.** `POST /api/log/{id}/left` `{grams, food_id?}` and `DELETE /api/log/{id}/left`, both with the optional
  `If-Match` of `PUT /api/log/{id}`. Not-yours entry or food is 404, a leftover not lighter than what was weighed is 422, a
  food without a usable weight is 400. A second `POST` replaces the first and always starts from `weighed_g`. A `PUT` that
  changes the amount clears the leftover; any other `PUT` keeps it and the values.
* **Export and import.** The export lists `left_food_id`'s food; the import takes the values off again, or keeps the eaten
  weight of the entry's own food when the leftover food is not on the new server.
* **Screen.** `js/views/left.js` in the entry sheet's edit mode (`#entry-left-part`): grams typed or from the kitchen scale
  (`js/views/scale.js` `bind`, prefix `left`), "Some of the same food" or "Something else" found in the food list, **Undo**.
  It closes the sheet and reloads the day after each change. It is not queued offline (`noQueue`), and an entry still waiting
  to sync has no **Left some**. Today's row says "· 40 g of Beef fat left".
* **Not yet.** The iPhone app's two-way sync sends an entry's eaten grams, not its leftover. A same-food leftover arrives
  right; a leftover of another food arrives as the eaten weight of the entry's own food until the sync carries the fields.

## Fill in from Apple Health (2026-12-19)

* **iPhone.** `HealthProfile` in `ios/KidneyHealth/HealthSource.swift`, bridge kind `healthProfile`, `services.healthProfile`.
  On a tap it asks to read date of birth, sex, height and weight (`toShare: []`), answers `{ok, birth_month, sex, height_cm,
  weight_kg, weight_date}` with what Health has, and keeps nothing. The birth day is never sent: only the month.
* **Page.** `js/views/health_profile.js` (`KH.healthProfile`: `available`, `read`, `clean`, `lines`) checks the values against the
  profile's ranges. Profile shows them and fills the boxes on **Fill these in**; Save profile saves. The setup's About you saves
  them with Next while **Save these to my profile** is ticked. On dialysis the weight is left out (the box is the dry weight).
  A server gets them through the usual profile sync. Nothing changes in a browser, where the button is hidden.

## Blood sugar log (design note 54, schema step 54)

* **Data.** `glucose_readings (id, user_id, date, time, mg_dl 20..600, context, note ≤ 200, source, source_key, client_id,
  created_at, updated_at)`, at most 50 a day. Readings only: no insulin, no medicines, no dose.
* **Routes.** `GET /api/glucose?start=&end=` → `{readings, show}`, `POST /api/glucose`, `PUT` and `DELETE /api/glucose/{id}`.
  Every route needs `current_user`, is scoped by `user.id`, and not-yours is 404. No `If-Match` yet.
* **Bands.** `app/glucose.py` `band()`: very low below 54 mg/dL, low below 70, in range up to 180, high up to 250, very high
  above (TIR19, A26-6). `mmol_l` = mg/dL ÷ 18.0, one decimal, halves up. Twin: `js/engine/glucose.js`, demo routes
  `js/mock/glucose.js`, vectors `tests/data/glucose_vectors.json`.
* **Who sees it.** `show` is true with a chosen diabetes type or any saved reading. **Add → Blood sugar** is always there. The
  Today card (`#glucose-today`) and the Trends card (`#glucose-trends`, an SVG chart with the 70 to 180 band) follow `show`.
  The unit choice is kept on the device (`kh.glucoseUnit`).
* **Export and import.** `glucose_readings` in `export.json` and `blood_sugar.csv`; the import adds them like weights.
* **Not yet.** Apple Health read and write, the iPhone two-way sync, and a share with the Care team.

## Kitchen tab (design note 53 step 1)

* The tab bar is Today, Add, Plan, **Kitchen**, Ask AI (when offered) and Profile (`TAB_VIEWS` in `js/core.js`). Trends is a view
  without a tab, opened by Today's **See Trends** (`#week-strip-trends`) or `#trends`.
* `#view-kitchen` (`js/views/kitchen.js`) has three cards, reached from the "On this page" row (`js/views/jumpbar.js`):
  * **Pantry**: counts by place and past best-before from `GET /api/pantry`; **Open the pantry** opens `#sheet-pantry`. The
    summary reloads when that sheet closes.
  * **Recipes**: saved meals with `servings_made` other than 1, with **Add to a day** and **Edit** (the Plan sheets), plus
    **Import a recipe** and **Suggest recipes with AI**, which moved from Plan.
  * **Shopping list**: the card that was in Plan, for the week Plan shows. `KH.views.plan.loadShopping` fetches it;
    Plan no longer asks for it and shows **Open in Kitchen** (`#plan-open-shopping`) instead.
* No new data, routes or settings.

## Shopping lists (design note 53 step 2, schema step 55)

* **Data.** `shopping_lists (id, user_id, household_id, name ≤ 40, position, client_id, created_at, updated_at)`: with a
  `household_id` the list is **Household**, without it **Just me**. `shopping_items (id, list_id, name ≤ 80, amount ≤ 40, note ≤ 120,
  food_id, aisle, added_by, ticked, ticked_at, …)`. At most 50 lists per person and per household, 500 items per list.
* **Routes** (`app/shopping_lists.py`): `GET/POST /api/shopping-lists`, `GET/PATCH/DELETE /api/shopping-lists/{id}`,
  `POST /api/shopping-lists/{id}/items`, `PATCH/DELETE …/items/{item_id}`, `POST …/clear-ticked {to_pantry}`,
  `POST …/from-plan {start, end}`, `GET /api/shopping-lists/suggest?q=`. Every route needs `current_user`. A person sees their own
  Just me lists and their household's lists; anything else is 404. Only a list's maker can make a Household list Just me (403).
* **Starting lists.** The first `GET` makes them once: one Household list per home, named after the home, or **My list**.
  A title is the name only; the screen shows the tag Household or Just me under it.
* **Rows.** The same name twice in a list (case and spaces ignored) merges into the unticked row, amounts joined with " + ".
  The aisle comes from the person's last choice for that name, else from keywords. Unticked rows sort by aisle, then name;
  ticked rows go last. Rules twin: `js/engine/shopping.js`, demo routes `js/mock/shopping_lists.js`, vectors
  `tests/data/shopping_vectors.json`.
* **Pantry and plan.** **Move checked to pantry** adds each ticked row as one pack, then clears them. **Add to my list** on
  "What the plan needs" adds the week's planned foods in grams, less what the pantry holds in grams.
* **Households.** When someone leaves, their Household lists pass to the person who takes their rows; the last person out
  keeps the lists as Just me. Deleting an account deletes the lists it made that are Just me.
* **Export.** `shopping_lists` in `export.json`; the import skips it.
* **Ask's `add_to_list`** (`app/ai/chat_shopping.py`, prompt rule 15, prompt version 2026-12-19.1): card-only in every trust
  mode, like `file_feedback`. The server finds the named list among the ones the person can see and writes nothing. The card
  (`js/views/ask.js` listPendingCard) offers the lists, or "New list: <name>" (made Just me), and editable items; **Add** uses
  the routes above. Undo removes the rows it made, puts a merged row's old amount back, and removes a list it made if empty.
  On the iPhone the card finds the list again by name (`js/mock/ai.js` cardHere).
* **Ask's `change_entry`** (`app/ai/chat_entry.py`, prompt rule 16, prompt version 2026-12-19.5): card-only in every trust
  mode. The app, not the model, finds the entry: the day's entries (and meal) are matched by the words of the name; none or
  several is a tool error that lists that day's entries, so the model can call again. The new food or amount is placed with
  `place_items`; with no new amount the entry keeps its grams (its servings when the new food has no usable weight). The
  card carries `payload` and `undo_payload` for `PUT /api/log/{id}`, which now takes `food_id`: another food the person may
  use (404 otherwise); with no new amount it keeps the grams when the new food has a weight, else the servings, and a
  leftover is cleared (twin: `js/mock/log.js`). On the iPhone the card finds the phone's own entry and foods
  (`js/mock/ai.js` cardHere).
* **Undo AI work keeps the day** (`js/views/ask.js`): the button is always shown and disabled while nothing is open. Each
  save's undo data (ids and old values, kinds `save`, `taste`, `list`, `entry`) is kept in `localStorage`
  `kh.ask.work.<user id>` with the local date; only today's are loaded, and sign-out removes the key. A new conversation
  keeps them.
* **Ask knows the date** (prompt version 2026-12-19.2): the chat's system message ends with `prompts.today_line`, today's
  date, weekday and yesterday's date on the server clock, as `get_today`. A cloud AI gets the dates as privacy-filter labels.
* **Not yet.** The Kitchen Wall, the change feed for live updates, and two-way sync with list apps.

## Recipe book (design note 53 step 8, schema step 56)

* **What a recipe is.** A saved meal that makes other than one serving, or has steps (`recipes.is_recipe`; step 21 columns).
  `/api/meals` still saves and changes the meal itself.
* **Data.** `recipe_details (meal_id PK, user_id, prep_min, cook_min, tags_json, rating 1..5, favourite)` and
  `recipe_cooks (id, meal_id, user_id, cooked_on, servings)`. Both cascade with the saved meal and the account.
* **Routes** (`app/recipes.py`): `GET /api/recipes?q=&tag=&favourite=&can_make=`, `GET /api/recipes/{id}?servings=`,
  `PATCH /api/recipes/{id}`, `POST /api/recipes/{id}/cooked {servings, use_pantry}`, `POST /api/recipes/{id}/to-list {list_id,
  servings}`. All need `current_user`; another person's recipe, a plain saved meal, or a list the person cannot see is 404.
* **Rules.** Timers are read from each step ("20 to 25 minutes" takes the larger end, "1 hour 30 minutes" is one timer, at most 6
  per step). Each food is `have` (the pantry holds the grams), `some` (it holds the food, but less or in pieces) or `missing`.
  Cooked it with `use_pantry` uses `pantry.use_stock`, the same as Make it. Twin: `js/engine/recipes.js`, demo routes
  `js/mock/recipes.js`, vectors `tests/data/recipe_vectors.json`.
* **Screen** (`js/views/recipes.js`): the Kitchen card (search, chips, rows), `#sheet-recipe` (servings, pantry marks, list
  picker, steps with timer buttons, details), cook mode with the Screen Wake Lock where the browser has it. At 900 px and wider
  the sheet is two columns (foods, steps) and cook mode fills the screen with every step beside it. `recipeRules.stepFoods` picks
  the foods a step names (screen only). Swipe or the arrow keys move between steps.
* **Export.** `recipe_book {details, cooked}` by saved meal id; the import skips it.

## The Kitchen as its own section (design note 55, schema steps 57 and 58)

* **Menu and addresses.** `js/views/kitchen.js` draws a sidebar at 900 px and wider, and the switch and picker on a phone.
  Places: `#kitchen/recipes[/fav|want|cooked|can|c/<id>]`, `#kitchen/recipe/<id>`, `#kitchen/new`, `#kitchen/edit/<id>`,
  `#kitchen/lists[/<id>]`, `#kitchen/pantry`, `#kitchen/prep`. The router keeps the part after the slash; Back uses `pushState` and `popstate`.
* **Recipe data (step 57).** `recipe_details` gains `notes ≤ 2000`, `want_to_try` and `lines_json` (one
  `{section ≤ 40, note ≤ 80}` per food, by position). `recipe_collections (id, user_id, name ≤ 40, position)` and
  `recipe_collection_meals (collection_id, meal_id, user_id)`, both cascading with the account. Routes:
  `GET/POST /api/recipes/collections`, `PATCH/DELETE /api/recipes/collections/{id}` (a duplicate name is 409, another person's
  collection is 404); `PATCH /api/recipes/{id}` takes `notes`, `want_to_try`, `lines` and `collections`; `GET /api/recipes` takes
  `want_to_try` and `collection`. Twin: `cleanLine`, `cleanNotes`, `cleanLines` in `js/engine/recipes.js`.
* **Recipe editor.** `js/views/recipe_edit.js`, a page, not a sheet. Save sends `PUT`/`POST /api/meals`, then `PATCH
  /api/recipes/{id}` with the lines for every food, then the photo. A saved meal edited elsewhere can leave the lines out of step;
  the editor always sends them again.
* **Shopping (step 58).** `shopping_items.cleared_at`: clearing ticked rows keeps them, off the list, for **Buy again**
  (`GET /api/shopping-lists/{id}/again`, rule `buy_again`, twin `buyAgain`). The newest 400 cleared rows per list are kept. A
  food another person made is sent as a name only. The page shows a progress bar and three helpers: Buy again, Running low
  (from the pantry) and From a recipe (`POST /api/recipes/{id}/to-list`).
* **Pantry page.** `js/views/pantry_page.js` renders `#kx-pantry` from `GET /api/pantry`: chips, Use soon (3 days), Running low
  (no packs and a quarter or less open; screen only), pack buttons (`PUT /api/pantry/{id}` with the whole item), To the list.
  Edit, add, scan and photo open the pantry sheet (`KH.views.pantry.edit/add/scan/photo`), which closes when done.
* **Export.** Collections and the new recipe fields go in `recipe_book`; cleared shopping rows are not exported.

## Prices and receipts (design note 53 steps 3 and 4, schema step 59)

What the person paid for food, typed in or read from a receipt by the server's own local AI.

* **Data.** Schema step 59 (`app/migrations/m059_food_prices.py`) adds `food_prices (id, user_id, food_id, name ≤ 120,
  price_cents 0..10 000 000, amount > 0 and ≤ 100 000 or null, unit g|ml|pcs, store ≤ 60, bought_on, source receipt|manual,
  created_at)`. `user_id` cascades with the account; `food_id` is `ON DELETE SET NULL`, so a deleted food keeps its prices by
  name. Indexes `(user_id, food_id, bought_on)` and `(user_id, bought_on)`. The newest 5000 rows per person are kept.
* **Routes** (`app/prices.py`). `GET /api/prices` (`food_id`, `limit` ≤ 500), `GET /api/prices/latest` → `{foods: {id: row}}`,
  the last price of each food; `POST /api/prices` (201) takes `{store, bought_on, source, items[≤ 100]: {name, price, food_id?,
  amount?, unit?}}`; pounds, ounces and kilograms become grams and litres millilitres. A food must be one the person can see
  (their own or the household's); not yours is 404. `DELETE /api/prices/{id}` (204, 404). Each row carries `per_unit`, the price of
  100 g, 100 ml or one piece. Twins: `js/engine/prices.js` (`KH.priceRules`, `tests/data/prices_vectors.json`) and
  `js/mock/prices.js` for the demo and the iPhone app on its own.
* **Reading a receipt** (`app/ai/receipt.py`). `POST /api/vision/receipt` (a JPEG) and `POST /api/ai/read-receipt-text` (`{text ≤
  20 000}`, a pasted order email or the text of an invoice PDF read on the device). Local AI only, like a photo of the pantry
  (`routing.resolve_local_photo`, never a fallback), because a receipt can show a card number or a name. Both follow the photos
  switch and the `photos` consent and take `dry_run`. `GET /api/ai/status` says `features.receipt_photo` and `receipt_text`. The
  answer is `{status, store, date, lines, dropped, notice}`; each line has a name, a price, an amount and up to three of the
  person's own foods. The checks drop a line whose price is not in the text, fold a discount into the line above, and drop a line
  read twice from a photo. Nothing is saved. Text too long for the local AI's prompt is 413 `too_long_for_ai`.
* **Screens.** `js/views/receipt.js` (`#sheet-receipt`): Photo, PDF or Text, then every line to check (tick, name, price, food),
  the store and the day. **Save prices** sends `POST /api/prices` with `source: receipt`. **Then add them to the pantry** walks the
  ticked lines through the pantry sheet (`KH.views.pantry.receipt`). The pantry page shows **Add a receipt** when either feature is
  on, and the last price paid on each linked item's card.
* **iPhone app.** Paired both ways, both routes go through the gateway to the server (`js/mock/ai.js`), never to the person's own
  key or Apple's model. The foods each line matches are named by the phone's food of the same name.
* **Export.** `export.json` → `food_prices` (every row, without `user_id`); the import skips it for now (`SKIPPED_SECTIONS`).

## A menu photo with a meal photo (2026-12-20)

* **Route.** `POST /api/vision/menu` (a JPEG, `dry_run`): the switch, consent, route and limits of a plate photo (`plate=True`).
  `features.prepare_menu_photo` asks for `schemas.MenuPhotoAnswer` (`status ok|not_menu|unsure`, up to 12 `dishes` of `dish` and
  `description` as printed; `TASK_LINES["menu_photo"]`, `PROMPT_VERSION` 2026-12-20.2). `menu_photo_judge` drops repeats and
  gives `{status, dishes: [{dish, text}], notice}`, each `text` cut to the plate note's 300 characters. Nothing is saved.
* **Screen.** Under a meal photo's **Tell the AI more**, **Add a menu photo** reads the menu. One dish fills the note; with more,
  the person taps theirs. The note then goes with the meal photo as `note`, like typed text. The iPhone app sends it to the
  server through the gateway only.

## A recipe from a photo (2026-12-19)

* **Route.** `POST /api/vision/recipe` (a JPEG, `dry_run`): the photos route, switch, consent and limits of a label photo
  (`_before_reading`, `local_then_cloud` fallback included). `features.prepare_recipe_photo` asks for `schemas.RecipePhotoAnswer`
  (`status ok|not_recipe|unsure`, `name`, `servings`, up to 60 ingredient lines and 30 steps as printed;
  `TASK_LINES["recipe_photo"]`, `PROMPT_VERSION` 2026-12-19.4). `recipe_photo_judge` cuts it to the recipe import's limits with
  `app/recipe_import/parse.py` (headings out, 60 lines, 20 steps of 500 characters, a name of 200, servings only up to 100).
  The answer is `{status, recipe: {name, servings_made, lines, lines_cut, steps, steps_cut}, notice}`; nothing is saved.
  `GET /api/ai/status` says `features.recipe_photo`.
* **Screen.** Import a recipe (`js/views/recipe_import.js`) shows **Photo of a recipe** when that feature is on. The copied lines
  go to `POST /api/recipe-import/text`, so every amount and food match is the app's own, and step 2 checks each line; the steps
  ride along. The iPhone app sends the photo to the server only (`js/mock/ai.js`, the gateway and `ServerAPI.swift`) and reads the
  lines against its own foods.

## Scan menu and Blood sugar on Add (2026-12-19)

* **Scan** (`#btn-scan`, a camera icon) opens `#scan-menu`: Barcode, and Nutrition label, Meal photo, Receipt, Recipe and Pantry
  shelf, each shown when it is on (`scanOptions` in `js/scan.js`: `KH.ai.photoOptions` for label, plate and `recipe_photo`,
  `KH.views.receipt.offered`, `KH.views.pantry.photoOffered`). With none on it opens the barcode sheet as before. Recipe opens
  Import a recipe at the photo field (`open({ photo: true })`).
* **Add → Blood sugar** (`#btn-glucose`) starts hidden and follows `show` from `GET /api/glucose`, like the Today card. Settings →
  Profile has **Log a blood sugar reading** (`#pf-glucose-log`) for anyone else.

## Scan opens the camera first (2026-12-20)

* **Scan** (`#btn-scan`) opens `#sheet-scan` at once; `#scan-menu` is gone. A barcode is still read by itself. When
  `KH.ai.photoOptions` says plate or label is on, the viewfinder shows `#scan-shoot-meal` and `#scan-shoot-label`: the frame
  becomes a JPEG (long edge 1600 px), the sheet closes and `KH.ai.openPlate`/`openLabel({ photo })` opens with the photo loaded
  and reads it at once (`photoFlow` clicks its own button). **Use a saved photo** has `#scan-saved-meal`, `-label` and
  `-barcode`, which share the hidden `#scan-file`; the person says what the photo is, so a label is never read as a meal.
  The X focuses those buttons. Pick mode (the Pantry asking for a product) offers no photo buttons.
* Receipts, recipes and pantry photos are no longer under Scan; they stay in Kitchen. Siri's "Photo of my meal" opens Scan.
* **iPhone app.** `scanBarcode` takes `photos` (`meal`, `label`). Apple's scanner then has **Meal photo** and **Label photo**
  (`DataScannerViewController.capturePhoto`) and **Saved photo** (`PHPickerViewController`; a menu of Meal, Nutrition label,
  Barcode). The answer is `{ ok, photo, jpeg }`: base64 JPEG redrawn at most 1600 px, nothing kept. The page sends a meal or
  label photo to its reading and reads a barcode photo itself.
* **Plate note.** `POST /api/vision/plate?note=` (at most 300 characters) adds `{"note": ...}` as the data block of the plate
  prompt (`prompts.plate_data`, `PROMPT_VERSION` 2026-12-20.1). No note, no data block. The iPhone gateway passes `note` to the
  server; the own key and on-device paths do not send it.

## AI on the phone before opting in, Retake, scale on a meal photo (2026-12-20)

* `/push/v1/about` says `ai.enabled` (AI on on the server) apart from `features.ai` (on for this person). `js/mock/server_api.js`
  reads it as `aiServer`; `js/mock/ai.js` asks the server's `/api/ai/status` and `/api/me/ai` whenever `aiServer` is on, so a
  person not yet opted in there sees **Use AI features** unticked with the Local and Cloud ticks, and the PATCH also goes
  to the server. Ask's reason is then `not_opted_in`, not `server_off`.
* `route_choice.local` and `.cloud` carry `photos` (the provider has a vision model). "Try another AI" offers a server AI for a
  photo only then. On the phone a 503 from that AI is shown in the server's words.
* The app tells the page its device (`services.device`: iPhone, iPad or Mac). On iPad and Mac, `main.js` rewrites "iPhone" in
  shown text and labels.
* A meal or label sheet opened with a Scan photo has **Retake** (`KH.scan.open`). A meal answer has a scale panel
  (`KH.scale.bind`) that fills the chosen food's servings from its serving weight.

## Health coach in Feed Me (2026-12-20)

The owner asked that Feed Me not say "Care team". The screens keep one wording. `KH.ui.TEAM_WORDS` in `js/core.js` holds the
general edition's rules, in order, longest phrase first: "Care team" becomes "Health coach", "people on your Care team" becomes
"your health coaches", and a lowercase "care team" in advice becomes "doctor". The list is empty in Kidney Health. `rewordPage()`
in `main.js` applies them to every text node and to `aria-label`, `placeholder`, `title` and `alt`, now and as screens draw (a
MutationObserver). The iPad and Mac device name uses the same function. Server messages shown on the page are reworded too.
`tests/js/health_coach_words.mjs` checks the rules in both editions.

## Which AIs each feature may use (2026-12-20)

The owner found the admin's AI table confusing: one route per feature, and an "Auto" nobody could explain. Each feature now
has two ticks, Local AI and Cloud AI, stored in `ai.route_allow` (`AI_ROUTE_ALLOW`, default `both`). The route
(`ai.route.*`) stays as what Auto uses and must fit the ticks: `routing.plan` refuses a route that uses an unticked AI, and
`local_then_cloud` needs both. `route_choice.allowed_roles` is read on every request: a person's choice of an unticked AI is
refused (409 `blocked_by_admin`) and a stored one is ignored, *Try another AI* gets 503 `blocked_by_admin`, and Auto never
uses it (`route_choice.auto_role`). `GET /api/me/ai` → `route_choice.features[]` carries `allowed` and `auto`, so the switch
can say what Auto means, leave a blocked feature on Auto, and hide a blocked AI. Lab report photos keep their own local-only
rule and have no field.

## iPhone setup order (2026-12-20)

`js/views/welcome.js` now has five steps, in the owner's order: welcome and "Do you have a server?" (pairing, then
`serverAccount.pull` and `loadProfile` so About you starts with the server's profile), About you, Backups and your other
devices (iCloud backups include the log; the server, or iCloud sync without one, keeps several devices in step), AI (one line per AI this device can use, privacy against accuracy; `PATCH /api/me/ai {opt_in: true}` only on **Turn on
AI**, then the one switch), and Done. The sample data is a button on the first step.

## iCloud sync (design note 58)

Device mode only, off until the person turns it on, and resting while a server is paired. `js/mock/icloud_sync.js` owns the rules
and keeps its state with the log in `_icloudSync`. It decides row by row with the server sync's own code
(`KH.mock.serverChanges.engine`: `applyChange`, `settle`), so conflicts and cards work the same way.
`ios/KidneyHealth/Services/CloudSync.swift` carries four bridge messages (`icloudStatus`, `icloudFetch`, `icloudSave`, `icloudErase`)
to one zone, `FoodLog`, of the person's private CloudKit database. `CloudRules.swift` checks every save again.

* **What goes:** the person's own foods, saved meals and recipes, food log entries, and the kitchen (below). **What never goes:** weight, blood pressure, labs,
  symptoms, the profile, targets, and any entry with a `purpose` (a treated low). Apple's rules forbid health information in iCloud.
* A record is `<kind>-<client_id>` with two encrypted fields, `rowVersion` and `rowData`. A save names the version it was made on and
  is refused as a conflict when iCloud holds another. A delete empties the record and keeps it.
* The Journal's notes go as records named `note-…`. Its symptoms, mood, energy and sleep stay.
* `js/mock/icloud_settings.js` keeps the settings in one record, `settings`: `{ set: { key: { v, at } } }`. Each setting is merged on its
  own and the last change wins, so there are no cards. Its `KEYS` is the whole list of what goes, and `CloudRules.settings` is the same
  list in the app. `tests/test_icloud_sync.py` fails when a new personal setting is on neither list. Food likes, "OK to repeat" and
  "Not this meal" name foods by what they are, never by a device's row numbers. The weight alarm, blood pressure goal, carbs for a
  low, keys and passwords stay.
* **The kitchen** (`js/mock/icloud_kitchen.js`, 2026-12-30): records `pantry-`, `list-`, `item-`, `batch-`, `prep-`, `cook-` and `price-…`.
  No cards. Fields merge one by one against the copy both devices knew (`m` in the row's mark), amounts by what was taken, uses by the
  entry's `client_id`, and the same thing made on two devices becomes one. `sending` holds up to three versions whose answer was not heard.
  `level` in the state makes a device read iCloud from the start once when new kinds join. What a low took is never in a record. An
  item's photo is in its record. `KH.views.kitchen.fresh()` draws the place on screen again after a sync, unless the person is busy there.
* **Paired with a server** the kitchen is the server's (`server_kitchen.js`, `server_shopping.js`), and iCloud rests. Shopping lists go
  through the gateway when `services.shopping` is true, with a copy and a queue on the phone for a shop with no signal. The phone's own rows
  are posted once with `client_id`; `app/phone_rows.py` (step 78, `phone_rows`) answers 409 `already_here` to a second one. `handedOver`
  then clears iCloud's marks of these rows, so their leaving is not a delete.
* The app offers it only when Info.plist has `KHICloudContainer`, which goes in together with the iCloud entitlement.
* Another Apple Account, or a copy deleted elsewhere, turns it off and keeps the log. A quiet sync writes nothing to the device.

## One search on Add (2026-12-20)

`runSearch` in `js/views/add.js` still asks `GET /api/foods` first. For a typed search (no category chip) it then adds, above
the foods, the person's recipes (`GET /api/recipes?q=`), saved meals (the `state.meals` cache) and pantry items
(`GET /api/pantry`) that match, and after 700 ms with no typing, up to 8 USDA results (`GET /api/foods/usda/search`) below
them, leaving out any FoodData Central id already listed. Every row is tagged with its source (`SOURCE_TAG`). Each part checks
`searchRequest`, so an older search never adds to a newer list. A USDA error adds nothing. The Search USDA button is gone; the
USDA sheet opens from **More from USDA** (`KH.views.add.openUsda`). No new route.

## How to use this page (`js/views/help.js`)

The **?** in the header (`#help-open`, signed-in people only) opens `#sheet-help` for the page the person is on. It never opens
by itself, and nothing is read or stored.

* `TOPICS` has one list per view, one per Kitchen place, and `app` for the header and tabs. A new view needs a list.
* `[[Name]]` in the text is the name of a button or card, drawn bold. `tests/test_help_ui.py` fails when the app no longer has
  that name, or when a part that **Show me** points at (`at`) is gone. So renaming a button means updating its help.
* `needs` leaves an item out while its part is hidden. `kidney`, `generalOnly` and `general` hold what differs in the general
  edition. "Care team" and "iPhone" are reworded by `js/main.js` as on every other screen.
* Below 820 px the ? takes the place of the book (`#learn-link`) in the header, and the sheet's last button opens the handbook.

## Meal guidance in the general edition (Feed Me)

`rules.general()` (`R.GENERAL` in the browser) reads `brand.EDITION` when it is called. In the general edition:

* Potassium, phosphorus, phosphate additives and the "avoid with kidney disease" flag do not lower a food's score, and no reason
  says "Low in potassium" or "Low in phosphorus". Sodium still counts.
* A good source of fiber or potassium goes up and a portion high in saturated fat goes down (`GOOD_SOURCE`,
  `GENERAL_SAT_FAT_HIGH_G`; FDA label rules, 21 CFR 101.54). The reason is "Good source of fiber (6 g)".
* A potassium or phosphorus target with a minimum is a goal, so it takes no room from a meal. A plain limit the person typed still does.
* The energy note, the additive insights and the notes under the Trends summary leave out their kidney text.

The AI reason codes follow the same rule (`app/ai/guard.py` `true_reasons`, `js/engine/aimeal.js` `trueReasons`).

## Health history (design note 64)

The page `#history` looks at everything a person recorded over months and years. Buttons on Today (Last 7 days) and Trends open it.

* **Route.** `GET /api/history?start=&end=` → `{start, end, first, series: {key: [[n, value, missing?], …]}}`, one number a day per
  measure, `n` days after `start`. `missing` counts that day's foods that do not list the nutrient. At most 3,660 days; no `start`
  means from the first day with data. It needs `current_user` and reads only that person's rows. It writes nothing.
* **Years and habits** (design note 66). `GET /api/history/years?end=` → `{first, end, start: "YYYY-MM", months, series: {key: [[month,
  average, days], …]}}`, the same measures by month. `GET /api/history/habits?start=&end=&zone=` → the foods eaten most (at most 30 by
  times and 30 by calories), calories by meal and by hour, workouts by sport and minutes per heart rate zone. The log keeps a meal and
  not a time, so an hour is when the food was logged, and only for food logged on the day it was eaten. Both read the rows each time
  and store nothing: six years take about 0.2 seconds.
* **What a day means.** `app/history.py` lists the keys. A day with nothing recorded is left out, never 0. Weights before and after
  dialysis have their own keys. A Whoop day that is still running gives no calories burned or strain.
* **The arithmetic runs in the browser** (`js/engine/history.js`), so looking around costs the server nothing. Worked examples:
  `tests/js/history_engine.test.mjs`. Demo twin: `js/mock/history.js`, vectors `tests/data/history_vectors.json`.
* **What it may say.** A comparison needs 5 days on each side. "Changed more than usual" means more than twice the measure's own ups
  and downs, after neighbouring days that repeat each other are counted as fewer. "Moved with it" needs 21 days and passes a limit on
  chance finds. The page never names a cause, never changes a target and gives no advice.
* **The years at a glance** sit on top of the overview: Body, Food, Sleep and recovery, Activity. Each opens its own page of charts,
  `#history/area/<name>` (`js/views/history_areas.js`). A month with nothing recorded is a space in the line.
* **Schema step 72** adds Whoop's night and workout details, `body_composition` (Withings), and how far back each connection has been
  fetched (docs/devices.md).
* **Five looks** (`js/views/history.js`): Overview, One measure, Compare, Before and after, One day. The place is in the address, so
  Back works.
* **Private.** The page is only for the signed-in person. A Care team share does not open it, and no AI or assistant can read it.
* **iPhone app.** With a server, the phone asks it through the gateway and fills in days it does not have itself, such as Whoop's.

## Peptide log (design note 65)

Schema step 71. A record of what the person typed. It never suggests, works out or judges an amount, has no mixing calculator and no
estimated level, and no AI, assistant, Care team or iCloud code reads it (`tests/test_peptides.py`, marked `safety`).

| Route | |
|---|---|
| `GET /api/peptides?start=&end=` | `{logs, peptides, show}`: the logs of those days, and every peptide with its first and last log, count, `every_days` and `next` |
| `POST /api/peptides` | `{name, amount, unit, date, time?, site?, note?, client_id?}`; a repeated `client_id` answers 200 with the stored log |
| `PUT`, `DELETE /api/peptides/{id}` | not yours is 404 |
| `PUT /api/peptides/schedule` | `{name, every_days}`; `next` is only the last date plus these days, and null takes it away |

* Units: `mcg`, `mg`, `mL`, `IU`, `units`, `sprays`, `tablets`. At most 30 logs a day and 100 names. Insulin names and brands are a 400.
* Export: `peptide_logs`, `peptide_schedules` and `peptides.csv`. The import takes both back.
* iPhone app: the same five routes under `/push/v1`. `services.peptides` in `/push/v1/about` says the server has them.
* **An optional reminder** (schema step 73), off by default: `PUT /api/peptides/schedule` takes `remind_at` (HH:MM, null: off) and `time_zone`.
  It goes out once, on the last log plus the person's own days, and only says "Time to log your peptide." The iPhone app gives it by itself.
* Screens: `js/views/peptides.js`. The cards on Add and Today show after a first log. Add leaves out a peptide not logged for 180 days.
  **Log again** saves the person's own last name, amount and unit, now; it never copies a place on the body. Charts are on Health history.

### Food sources and checked foods (0.73, schema step 79, design note 76)

* `app/food_checks.py`: `GET /api/foods/checks` → `{checks: [{gtin, mark, checked_at}], double_check: [food_id]}` and `PUT /api/foods/checks/{gtin}`
  with `{mark: str | null, at?}` → the same. `mark` is the serving weight and every nutrient the API shows, in thousandths, `-` for a number
  that is not listed. A check fits only while the mark does. The newest `checked_at` wins, and a later one than now counts as now.
  `double_check` also names foods in the household's kitchen. Both routes are on the gateway's list (`/push/v1/api/foods/checks`).
* `js/engine/food_checks.js` (`markOf`) is the twin. `js/mock/food_checks.js` keeps the checks in device mode and trades them with the server.
  `check:<gtin>` is their key in the iCloud settings record.
* `KH.foodSource` (`js/views/food_sources.js`): `tag`, `warn` and `byId` draw the tag, `checkRow` the button, `list` the sources. Every
  screen that lists foods uses one of them. `KH.foodSource.extra` lets the other edition add a source.
