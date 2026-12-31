"""A person's own data: the export archive and account deletion (note 07 §4.14).

* :func:`build_export` returns a ``.zip`` with ``export.json`` (the documented shape below),
  ``log.csv``, ``foods.csv``, ``meals.csv``, ``labs.csv``, ``symptoms.csv``, ``weights.csv``, ``blood_pressure.csv``,
  ``activity.csv``, ``workouts.csv``, ``pantry.csv`` and ``README.txt``. It never contains
  passwords, session data or API keys (not even their last four characters). Every CSV cell that a
  spreadsheet would run as a formula is escaped (:func:`app.log.csv_safe`).
* :func:`delete_user` audits, then ``DELETE FROM users`` (every personal table cascades: entries,
  custom foods, saved meals, profile, settings, keys, sessions, usage, links), then checkpoints the
  WAL. Every connection uses ``PRAGMA secure_delete = FAST``; ``python -m app.admin vacuum`` removes
  what is left on free pages. Backups taken earlier still hold the data until they expire.

``export.json``::

    {"format": "kidney-health-export", "version": 1, "exported_at", "app_version",
     "user": {username, display_name, created_at}, "profile", "settings", "log_entries",
     "custom_foods", "linked_foods", "meal_templates", "lab_results", "symptoms", "weights", "blood_pressures", "ai_audit",
     "activity", "food_preferences", "ai_usage", "ai_consents", "ai_provider", "builtin_foods", "activity_days",
     "activity_workouts", "activity_extra", "body_composition", "care_suggestions", "reminders", "care_notes", "pantry", "pantry_links",
     "food_checks", "glucose_readings", "peptide_logs", "peptide_schedules", "shopping_lists", "recipe_book", "food_prices", "batches",
     "preps"}

``activity_days``, ``activity_workouts`` and ``activity_extra`` (schema step 30; design note 28) are the person's Whoop days
``[{date, kcal, strain, recovery_pct, resting_hr, hrv_ms, sleep_minutes, sleep_performance_pct, finished, source}]``, workouts
``[{date, start_time, end_time, minutes, sport, kcal, strain, source}]`` (``kcal`` is calories burned) and their active-day calorie
extra setting ``{enabled, share_pct, ceiling_kcal}``. Days and workouts also hold ``DAY_DETAIL`` and ``WORKOUT_DETAIL`` of
``app/activity.py``, and ``body_composition`` (schema step 72; note 66) is what a Withings scale measured. Optional additions to version 1. (``activity`` is the Activity list of
sign-ins and changes, as before.)

``food_preferences`` (v0.3, schema steps 5 and 17) lists the foods the person told meal guidance about:
``[{food_id, name, preference, created_at, source, updated_at}]``. ``preference`` is ``like``, ``less``, ``not_for_me`` or
``neutral`` ("stop using what you learned about this food"); ``source`` is ``person``, ``ask`` (a change the Ask chat
proposed and the person confirmed) or ``assistant`` (a change the person's own assistant made over MCP with an
``assistant:prefs`` token); ``updated_at`` is when the row last changed. A file written before step 17 has only
``not_for_me`` rows without ``source`` and ``updated_at``, and still imports. What the app learned from the log is not
stored and so not exported: it is computed again from the exported log. The food-group choices and the "Learn from my
log" switch are in ``settings.guidance``.

``symptoms`` (schema step 15) lists the symptoms the person recorded, oldest day first: ``[{id, date, symptom, label,
severity, note, created_at}]`` (the stored columns; ``severity`` is 1 mild, 2 moderate, 3 severe; ``label`` is the
person's own name for an ``other``). It is an optional list added to version 1: an older file without it still imports,
and the version stays 1 because nothing that was there changed.

``weights`` and ``blood_pressures`` (schema step 18; note 10 §4.11) list the weighings and blood pressure readings the person
recorded, oldest day first, as stored: ``[{id, date, time, kg, context, note, source, source_key, created_at, updated_at}]``
and ``[{id, date, time, systolic, diastolic, pulse, context, note, source, source_key, created_at, updated_at}]`` (``kg`` is
kilograms; ``time`` is ``HH:MM`` or null; ``source`` is ``manual``, ``apple_health``, ``import`` or ``shortcut`` (sent by a phone shortcut's device token, which
is not in the file) and ``source_key`` is the
key an import de-duplicates on, null for a typed row). Optional lists added to version 1, like ``symptoms``: an older file
without them still imports, and the version stays 1 because nothing that was there changed. The weight alarm and blood
pressure goal the person's care team gave them are in ``settings`` (``body.weight_alarm``, ``body.bp_goal``).

Import (``POST /api/me/import``, :mod:`app.data_import`) reads this same file. So that a food can be found on
another server, ``linked_foods`` items also carry ``gtin`` and ``food`` (the whole food record, shaped like a
``custom_foods`` item) and ``builtin_foods`` lists ``[{id, name, fdc_id}]`` for the built-in foods the person's
entries, saved meals and "Not for me" list point at. Both are additions to version 1: an older file without them
still imports (:mod:`app.data_import` says what it can and cannot match).

``pantry`` (schema step 41; design note 41) lists what is in the person's cupboard, fridge and freezer, oldest first, as stored:
``[{id, name, food_id, food_name, place, packs, pack_g, open_g, tare_g, best_before, barcode, link_app, link_id, link_unit,
created_at, updated_at}]`` (grams to 0.1 g; ``link_*`` name the Grocy product an item came from). ``food_id`` points at the food in
``custom_foods``, ``linked_foods`` or ``builtin_foods``, like a log entry's; ``food_name`` is that food's name. ``pantry_links`` lists
the person's Grocy and Tandoor as ``[{app, base_url}]`` only: never the key, its id or anything from a test. Optional additions to
version 1. The import brings the items back and never reads ``pantry_links``.

``shopping_lists`` (schema step 55; design note 53) holds the lists the person made, Just me and Household, oldest first:
``[{id, name, shared, created_at, updated_at, items: [{name, amount, note, aisle, ticked, created_at, updated_at}]}]``. The
import skips it.

``recipe_book`` (schema step 56; design note 53 step 8) holds the recipe details and cooked days, by saved meal id (the
``meal_templates`` ids above): ``{details: [{meal_id, prep_min, cook_min, tags, rating, favourite}], cooked: [{meal_id,
cooked_on, servings}]}``. The import skips it.

``food_prices`` (schema step 59; design note 53 step 3) holds what the person paid, oldest day first: ``[{food_id, name,
price_cents, amount, unit, store, bought_on, source}]``. The import skips it.

AI (v0.3, schema step 6; note 04 §9 A8): ``ai_audit`` is the person's AI activity (what was sent and
received while kept, never images), ``ai_usage`` the daily call and token counts, ``ai_consents`` the
hosts they agreed to send data to, and ``ai_provider`` their own provider without its key (``null``
when they have none).
"""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import zipfile
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

from . import brand, food_checks, household
from .audit import USER_VISIBLE_ACTIONS, audit, list_events
from .db import table_columns, table_exists, utcnow

EXPORT_FORMAT = brand.EXPORT_FORMAT
EXPORT_VERSION = 1
FOOD_CSV_FIELDS = ("id", "name", "brand", "category", "source", "fdc_id", "serving_desc", "serving_g",
                   "gtin", "source_license", "source_url")  # v0.3 barcodes: the ODbL notice travels with the data
_README_TITLE = f"{brand.NAME} export"
README = f"""\
{_README_TITLE}
{'=' * len(_README_TITLE)}

This archive holds everything this server stores about your account, in two forms:

* export.json  - every record, in a documented JSON format ("{EXPORT_FORMAT}", version 1). To move
                 to another server, unzip it, then use Settings > Account > Your data > "Import from a
                 file" on the new server and choose export.json.
* log.csv      - your food log (eaten and planned entries) with the nutrient snapshot of each entry.
* foods.csv    - foods you created, and shared foods you imported or scanned.
* meals.csv    - your saved meals, one line per food.
* labs.csv     - your lab results (empty if you have none).
* symptoms.csv - the symptoms you recorded, with date and severity (1 mild, 2 moderate, 3 severe; empty if none).
* weights.csv  - the weights you recorded, in kilograms, with the date, time and when they were taken (empty if none).
* blood_pressure.csv - the blood pressure readings you recorded: top number (systolic) and bottom number (diastolic) in mmHg,
                 pulse, date, time and when they were taken (empty if none).
* activity.csv - your days from Whoop: calories burned, strain, recovery, heart rate, HRV, breathing, sleep (empty if none).
* workouts.csv - your workouts from Whoop: date, start, end, sport, calories burned, strain, heart rate (empty if none).
* body_composition.csv - body fat, muscle, water and bone from your Withings scale (empty if none).
* blood_sugar.csv - your blood sugar readings in mg/dL, with date, time and when they were taken (empty if none).
* peptides.csv - your peptide log as you typed it (empty if none).
* pantry.csv   - what is in your cupboard, fridge and freezer: packs, grams and best-before date (empty if none).

export.json also holds your food preferences (the foods you marked More like this, Less often or Not for me,
and the foods where you switched off what the app learned from your log; the food groups you chose are in
"settings"), your AI activity (what the app sent to an AI provider for you and what came back, for as long as
the server keeps it; never photos), your daily AI call counts and the AI providers you agreed to send data to.
If you linked your pantry to Grocy or Tandoor, it holds their addresses, never their keys.
It also holds the shopping lists you made, and your recipes' tags, ratings, favorites and the days you cooked them.

What is NOT in it: your password, your sign-in sessions, your assistant access tokens, your phone shortcut tokens and any
API keys you stored (not even part of them). The person who runs the server keeps backups of the
whole database; deleting your account does not reach those backups until they expire.

Where a food's data came from is in the "source" and "source_license" columns. Rows marked ODbL-1.0
contain information from Open Food Facts (https://world.openfoodfacts.org), which is made available
under the Open Database License (https://opendatacommons.org/licenses/odbl/1-0/). Rows marked CC0-1.0
come from USDA FoodData Central (public domain).

The numbers are what the app recorded. They are not medical advice; talk to your kidney team or
dietitian about your targets.
"""


def export_template(template: dict[str, Any]) -> dict[str, Any]:
    """A saved meal as export.json keeps it: without Make it's fields (design note 40: ``photo``, ``make_order`` and each item's
    ``serving_g``), which the file's version 1 does not have and the import would refuse."""
    out = {k: v for k, v in template.items() if k not in ("photo", "make_order")}
    out["items"] = [{k: v for k, v in item.items() if k != "serving_g"} for item in template["items"]]
    return out


def _rows(conn: sqlite3.Connection, sql: str, params: Sequence[Any]) -> list[dict[str, Any]]:
    return [{k: r[k] for k in r.keys()} for r in conn.execute(sql, params).fetchall()]


def _per_user_table(conn: sqlite3.Connection, table: str, user_id: int) -> list[dict[str, Any]]:
    """Rows of an optional per-user table added by a later step (labs, AI audit); [] if absent."""
    if not table_exists(conn, table) or "user_id" not in table_columns(conn, table):
        return []
    return _rows(conn, f"SELECT * FROM {table} WHERE user_id = ? ORDER BY rowid", (int(user_id),))


def _food_preferences(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """The person's food preferences (schema steps 5 and 17: like, less, "Not for me", neutral); [] on an older schema."""
    if not table_exists(conn, "food_preferences"):
        return []
    return _rows(conn, """SELECT p.food_id, f.name, p.preference, p.created_at, COALESCE(p.source, 'person') AS source,
                                 COALESCE(p.updated_at, p.created_at) AS updated_at
                          FROM food_preferences p JOIN foods f ON f.id = p.food_id WHERE p.user_id = ? ORDER BY p.food_id""",
                 (int(user_id),))


def _ai_rows(conn: sqlite3.Connection, table: str, user_id: int, order: str) -> list[dict[str, Any]]:
    """Rows of a per-user AI table (``WITHOUT ROWID``, so ordered by its key); [] on an older schema."""
    if not table_exists(conn, table):
        return []
    return _rows(conn, f"SELECT * FROM {table} WHERE user_id = ? ORDER BY {order}", (int(user_id),))


def _own_ai_provider(conn: sqlite3.Connection, user_id: int) -> dict[str, Any] | None:
    """The person's own AI provider (schema step 6) without its key or key hint; None if they have none."""
    if not table_exists(conn, "ai_providers"):
        return None
    row = conn.execute(
        """SELECT preset, label, base_url, model, vision_model, created_at, updated_at, api_key_enc IS NOT NULL AS key_set
           FROM ai_providers WHERE scope = 'user' AND owner_user_id = ?""",
        (int(user_id),),
    ).fetchone()
    return None if row is None else {k: (bool(row[k]) if k == "key_set" else row[k]) for k in row.keys()}


def _linked_foods(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """The shared foods (FoodData Central, Open Food Facts) the person imported or scanned, each with the whole food
    record so another server can keep the food when it does not have the shared row itself."""
    from .foods import row_to_food

    out: list[dict[str, Any]] = []
    for r in conn.execute(
        """SELECT f.*, l.created_at AS linked_at FROM user_food_links l
           JOIN foods f ON f.id = l.food_id WHERE l.user_id = ? ORDER BY f.id""",
        (int(user_id),),
    ).fetchall():
        out.append({"id": r["id"], "name": r["name"], "source": r["source"], "fdc_id": r["fdc_id"],
                    "linked_at": r["linked_at"], "gtin": r["gtin"], "food": row_to_food(r)})
    return out


def _builtin_foods(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """``[{id, name, fdc_id}]`` of the built-in foods the person's entries, saved meals, food preferences, pantry, batches and preps use,
    so another server can find the same built-in food by its FoodData Central id."""
    from .meals import parse_items

    uid = int(user_id)
    ids = {r[0] for r in conn.execute("SELECT DISTINCT food_id FROM log_entries WHERE user_id = ?", (uid,))}
    # The food that was left of an entry (schema step 53, design note 52), so the import can take the same values off.
    ids.update(r[0] for r in conn.execute("SELECT DISTINCT left_food_id FROM log_entries WHERE user_id = ? AND left_food_id IS NOT NULL", (uid,)))
    for r in conn.execute("SELECT items_json FROM meal_templates WHERE user_id = ?", (uid,)):
        ids.update(item["food_id"] for item in parse_items(r[0]))  # tolerant of a malformed row, like the meals API
    if table_exists(conn, "food_preferences"):
        ids.update(r[0] for r in conn.execute("SELECT food_id FROM food_preferences WHERE user_id = ?", (uid,)))
    if table_exists(conn, "pantry_items"):
        ids.update(r[0] for r in conn.execute("SELECT food_id FROM pantry_items WHERE user_id = ? AND food_id IS NOT NULL", (uid,)))
    for made in ("batches", "preps"):
        if table_exists(conn, made):
            for r in conn.execute(f"SELECT items_json FROM {made} WHERE user_id = ?", (uid,)):
                ids.update(item["food_id"] for item in parse_items(r[0]))
    out: list[dict[str, Any]] = []
    wanted = sorted(ids)
    for start in range(0, len(wanted), 500):
        chunk = wanted[start:start + 500]
        out += _rows(conn, f"SELECT id, name, fdc_id FROM foods WHERE source = 'builtin' AND id IN ({', '.join('?' for _ in chunk)})", chunk)
    return sorted(out, key=lambda r: r["id"])


def _lab_results(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """Lab results (schema step 4) with the canonical unit, unrounded; [] on an older schema."""
    if not table_exists(conn, "lab_results"):
        return []
    from .labs import export_rows

    return export_rows(conn, user_id)


def _glucose(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """The blood sugar log (schema step 54), oldest first; [] on an older schema."""
    if not table_exists(conn, "glucose_readings"):
        return []
    from .glucose import export_rows

    return export_rows(conn, user_id)


def _symptoms(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """The symptoms log (schema step 15), oldest day first; [] on an older schema."""
    if not table_exists(conn, "symptoms"):
        return []
    from .symptoms import export_rows

    return export_rows(conn, user_id)


def _weights(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """The weight log (schema step 18), oldest day first; [] on an older schema."""
    if not table_exists(conn, "weights"):
        return []
    from .body import export_weights

    return export_weights(conn, user_id)


def _blood_pressures(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """The blood pressure log (schema step 18), oldest day first; [] on an older schema."""
    if not table_exists(conn, "blood_pressures"):
        return []
    from .body import export_readings

    return export_readings(conn, user_id)


def _activity(conn: sqlite3.Connection, user_id: int) -> dict[str, Any]:
    """Whoop days, workouts and the active-day extra setting (schema step 30); empty on an older schema."""
    if not table_exists(conn, "activity_days"):
        return {"activity_days": [], "activity_workouts": [], "activity_extra": None, "more_active_days": [], "body_composition": []}
    from .activity import export_rows

    rows = export_rows(conn, user_id)
    return {"activity_days": rows["days"], "activity_workouts": rows["workouts"], "activity_extra": rows["extra"], "more_active_days": rows["more"],
            "body_composition": rows["body"]}


def _csv(header: Iterable[str], rows: Iterable[Iterable[Any]]) -> str:
    from .log import csv_safe

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(list(header))
    for row in rows:
        writer.writerow([csv_safe(v) for v in row])
    return buffer.getvalue()


def export_data(conn: sqlite3.Connection, user_id: int, *, app_version: str, entries: list[sqlite3.Row] | None = None) -> dict[str, Any]:
    """The ``export.json`` document for ``user_id`` (only that person's rows). ``entries`` are the person's log rows when the
    caller has read them already (``fetch_entries(conn, user_id)``)."""
    from . import care_suggestions
    from . import care_notes
    from . import pantry, prices, recipes, shopping_lists
    from .foods import row_to_food
    from .log import entry_fields, fetch_entries
    from .meals import templates_of
    from .profile import get_profile

    uid = int(user_id)
    user = conn.execute("SELECT username, display_name, created_at, email, email_confirmed_at FROM users WHERE id = ?",
                        (uid,)).fetchone()
    settings = {
        r["key"]: json.loads(r["value_json"])
        for r in conn.execute("SELECT key, value_json FROM user_settings WHERE user_id = ? ORDER BY key", (uid,))
    }
    custom = conn.execute("SELECT * FROM foods WHERE owner_user_id = ? ORDER BY id", (uid,)).fetchall()
    templates = conn.execute("SELECT * FROM meal_templates WHERE user_id = ? ORDER BY id", (uid,)).fetchall()
    warnings: dict = {}  # entries of the same food and amount share their warnings
    return {
        "format": EXPORT_FORMAT,
        "version": EXPORT_VERSION,
        "exported_at": utcnow(),
        "app_version": app_version,
        # The email for password resets is the person's own (design note 34); the import never sets it.
        "user": {"username": user["username"], "display_name": user["display_name"] or "", "created_at": user["created_at"],
                 "email": user["email"], "email_confirmed_at": user["email_confirmed_at"]},
        "profile": get_profile(conn, uid),
        "settings": settings,
        "log_entries": [entry_fields(r, warnings) for r in (fetch_entries(conn, uid) if entries is None else entries)],  # no "version"
        "custom_foods": [row_to_food(r) for r in custom],
        "linked_foods": _linked_foods(conn, uid),
        "meal_templates": [export_template(t) for t in templates_of(conn, templates)],
        "lab_results": _lab_results(conn, uid),
        "symptoms": _symptoms(conn, uid),
        "weights": _weights(conn, uid),
        "blood_pressures": _blood_pressures(conn, uid),
        "ai_audit": _per_user_table(conn, "ai_audit", uid),
        "activity": list_events(conn, actor_user_id=uid, actions=USER_VISIBLE_ACTIONS, limit=500),
        "food_preferences": _food_preferences(conn, uid),
        "food_checks": food_checks.export_rows(conn, uid),  # schema step 79: Open Food Facts foods checked against the label; the import skips it
        "ai_usage": _ai_rows(conn, "ai_usage", uid, "day, provider_id"),
        "ai_consents": _ai_rows(conn, "ai_consents", uid, "provider_id, purpose"),
        "ai_provider": _own_ai_provider(conn, uid),
        "builtin_foods": _builtin_foods(conn, uid),
        **_activity(conn, uid),
        "care_suggestions": care_suggestions.export_rows(conn, uid),  # schema step 31 (note 29 §9); the import skips it
        "reminders": _reminders(conn, uid),  # schema step 35 (note 35): never the devices or their keys; the import skips it
        "care_notes": care_notes.export_rows(conn, uid),  # schema step 36 (note 37 §10); the person's notes only; the import skips it
        "glucose_readings": _glucose(conn, uid),  # schema step 54 (design note 54)
        **_peptides(conn, uid),  # schema step 71 (design note 65)
        "shopping_lists": shopping_lists.export_rows(conn, uid),  # schema step 55 (note 53): the lists the person made; the import skips it
        "recipe_book": recipes.export_rows(conn, uid),  # schema step 56 (note 53 step 8): details and cooked days; the import skips it
        "food_prices": prices.export_rows(conn, uid),  # schema step 59 (note 53 step 3): what the person paid; the import skips it
        "batches": _made(conn, uid, "batches", ("total_g", "left_g")),  # schema step 42 (note 43); the import skips them
        "preps": _made(conn, uid, "preps", ("containers", "gone", "meal", "place", "prep_on", "best_before", "made_at")),  # step 60 (note 56); so too
        "pantry": pantry.export_rows(conn, uid),  # schema step 41 (note 41 §4)
        "pantry_links": pantry.export_links(conn, uid),  # the addresses only, never a key; the import skips it
    }


def _peptides(conn: sqlite3.Connection, uid: int) -> dict[str, list[dict[str, Any]]]:
    """The peptide log and the person's own schedules; [] on an older schema."""
    if not table_exists(conn, "peptide_logs"):
        return {"peptide_logs": [], "peptide_schedules": []}
    from .peptides import export_rows, export_schedules

    return {"peptide_logs": export_rows(conn, uid), "peptide_schedules": export_schedules(conn, uid)}


def _made(conn: sqlite3.Connection, uid: int, table: str, columns: tuple[str, ...]) -> list[dict[str, Any]]:
    """The batches or preps the person made, oldest first, each with its foods. A food they may not see has no id or name."""
    if not table_exists(conn, table):
        return []
    rows = conn.execute(f"SELECT * FROM {table} WHERE user_id = ? ORDER BY id", (uid,)).fetchall()
    names = {r["id"]: r["name"] for r in conn.execute(
        f"""SELECT id, name FROM foods WHERE (owner_user_id IS NULL OR owner_user_id = ?) AND id IN
            (SELECT json_extract(j.value, '$.food_id') FROM {table} t, json_each(t.items_json) j WHERE t.user_id = ?)""", (uid, uid))}
    out = []
    for row in rows:
        items = [{"food_id": it["food_id"] if it["food_id"] in names else None, "food_name": names.get(it["food_id"]), "servings": it["servings"],
                  **({"later": bool(it.get("later"))} if table == "preps" else {})} for it in json.loads(row["items_json"])]
        out.append({"id": int(row["id"]), "name": row["name"], "meal_id": row["meal_id"], "items": items, **{c: row[c] for c in columns},
                    "created_at": row["created_at"], "updated_at": row["updated_at"]})
    return out


def _reminders(conn: sqlite3.Connection, uid: int) -> list[dict[str, Any]]:
    from .reminders import reminder_view, reminders_of

    return [reminder_view(r) for r in reminders_of(conn, uid)]


def build_export(conn: sqlite3.Connection, user_id: int, *, app_version: str) -> bytes:
    """The export archive (``.zip``) for ``user_id``."""
    from .log import CSV_COLUMNS, csv_row, fetch_entries
    from .nutrients import NUTRIENT_KEYS

    uid = int(user_id)
    entries = fetch_entries(conn, uid)  # read once for export.json and log.csv
    data = export_data(conn, uid, app_version=app_version, entries=entries)
    log_csv = _csv(CSV_COLUMNS, (csv_row(r) for r in entries))  # source and source_license are columns since v0.3

    food_rows = []
    for food in [*data["custom_foods"], *(row["food"] for row in data["linked_foods"])]:
        food_rows.append(
            [food.get(k) for k in FOOD_CSV_FIELDS]
            + [food["nutrients"].get(k) for k in NUTRIENT_KEYS]
            + [" ".join(food.get("flags") or []), food.get("kidney_notes")]
        )
    foods_csv = _csv((*FOOD_CSV_FIELDS, *NUTRIENT_KEYS, "flags", "kidney_notes"), food_rows)

    meal_rows = []
    for meal in data["meal_templates"]:
        for item in meal["items"] or [{}]:
            meal_rows.append([meal["id"], meal["name"], meal["note"], item.get("food_id"), item.get("food_name"), item.get("servings")])
    meals_csv = _csv(("meal_id", "meal_name", "note", "food_id", "food_name", "servings"), meal_rows)

    from .labs import CSV_COLUMNS as LAB_CSV_COLUMNS

    labs_csv = _csv(LAB_CSV_COLUMNS, ([lab.get(k) for k in LAB_CSV_COLUMNS] for lab in data["lab_results"]))

    from .symptoms import CSV_COLUMNS as SYMPTOM_CSV_COLUMNS

    symptoms_csv = _csv(SYMPTOM_CSV_COLUMNS, ([row.get(k) for k in SYMPTOM_CSV_COLUMNS] for row in data["symptoms"]))

    from .body import READING_CSV_COLUMNS, WEIGHT_CSV_COLUMNS

    weights_csv = _csv(WEIGHT_CSV_COLUMNS, ([row.get(k) for k in WEIGHT_CSV_COLUMNS] for row in data["weights"]))
    blood_pressure_csv = _csv(READING_CSV_COLUMNS, ([row.get(k) for k in READING_CSV_COLUMNS] for row in data["blood_pressures"]))

    from .activity import BODY_COLUMNS, DAY_COLUMNS, DAY_DETAIL, WORKOUT_COLUMNS, WORKOUT_DETAIL

    activity_csv = _csv(DAY_COLUMNS + DAY_DETAIL, ([row.get(k) for k in DAY_COLUMNS + DAY_DETAIL] for row in data["activity_days"]))
    workouts_csv = _csv(WORKOUT_COLUMNS + WORKOUT_DETAIL, ([row.get(k) for k in WORKOUT_COLUMNS + WORKOUT_DETAIL] for row in data["activity_workouts"]))
    body_csv = _csv(BODY_COLUMNS, ([row.get(k) for k in BODY_COLUMNS] for row in data["body_composition"]))

    from .pantry import CSV_COLUMNS as PANTRY_CSV_COLUMNS

    pantry_csv = _csv(PANTRY_CSV_COLUMNS, ([row.get(k) for k in PANTRY_CSV_COLUMNS] for row in data["pantry"]))

    from .glucose import CSV_COLUMNS as GLUCOSE_CSV_COLUMNS

    blood_sugar_csv = _csv(GLUCOSE_CSV_COLUMNS, ([row.get(k) for k in GLUCOSE_CSV_COLUMNS] for row in data["glucose_readings"]))

    from .peptides import CSV_COLUMNS as PEPTIDE_CSV_COLUMNS

    peptides_csv = _csv(PEPTIDE_CSV_COLUMNS, ([row.get(k) for k in PEPTIDE_CSV_COLUMNS] for row in data["peptide_logs"]))

    buffer = io.BytesIO()
    stamp = datetime.now(timezone.utc).timetuple()[:6]
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, text in (
            ("export.json", json.dumps(data, ensure_ascii=False, indent=2, default=str)),
            ("log.csv", log_csv),
            ("foods.csv", foods_csv),
            ("meals.csv", meals_csv),
            ("labs.csv", labs_csv),
            ("symptoms.csv", symptoms_csv),
            ("weights.csv", weights_csv),
            ("blood_pressure.csv", blood_pressure_csv),
            ("activity.csv", activity_csv),
            ("workouts.csv", workouts_csv),
            ("body_composition.csv", body_csv),
            ("blood_sugar.csv", blood_sugar_csv),
            ("peptides.csv", peptides_csv),
            ("pantry.csv", pantry_csv),
            ("README.txt", README),
        ):
            info = zipfile.ZipInfo(name, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, text.encode("utf-8"))
    return buffer.getvalue()


def export_filename(username: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in username)[:40] or "account"
    return f"{brand.SLUG}-{safe}-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.zip"


def delete_user(conn: sqlite3.Connection, user_id: int, *, actor_id: int | None, ip: str | None = None,
                action: str = "account.deleted") -> None:
    """Audit, delete the account and everything it owns (cascade), commit, checkpoint the WAL.

    Invites and reset/setup links the account created are deleted first: ``auth_tokens.created_by``
    is ``ON DELETE SET NULL``, so after the delete nothing would tie them to the removed admin and they
    would keep working (one could be a reset link for the remaining admin's account)."""
    from .auth.api_tokens import revoke_all
    from .auth.tokens import void_issued_by

    uid = int(user_id)
    household.release(conn, uid)  # the household's pantry and batches pass to someone who stays (design note 44 §2.1)
    voided = void_issued_by(conn, uid)
    revoke_all(conn, uid, reason="account_deleted", actor_id=actor_id, ip=ip)
    audit(conn, actor_id, action, "user", uid, ip=ip, **({"links_revoked": voided} if voided else {}))
    conn.execute("DELETE FROM users WHERE id = ?", (uid,))
    conn.commit()
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
    except sqlite3.Error:  # another connection is reading; the next checkpoint finishes the job
        pass
