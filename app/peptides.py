"""Peptide log (design note 65): a person writes down a peptide they took, and the app shows it back. Nothing more.

Routes (every one needs a signed-in person and reads or writes only that person's rows; a log that is not yours is a 404, like one
that does not exist):

* ``GET /api/peptides?start=&end=`` (both required, at most ten years) → ``{logs, peptides, show}``.
* ``POST /api/peptides`` ``{name, amount, unit, date, time?, site?, note?, client_id?}`` → 201, the stored log.
* ``PUT /api/peptides/{id}`` the same body → 200. ``DELETE /api/peptides/{id}`` → 204.
* ``PUT /api/peptides/schedule`` ``{name, every_days, remind_at?, time_zone?}`` → 200, the person's peptides. ``every_days`` null
  takes it away. ``remind_at`` (HH:MM) turns on a reminder for the next day by that schedule; null turns it off, and it is off until asked
  for. The reminder (``app/reminders.py``) says it is time to log. It never says the name or an amount.

**It records; it does not advise** (``docs/dev/two-apps.md``). There is no calculator, no mixing, no suggested amount or schedule, no
estimated level and no word about whether a peptide works or is safe: many are not approved medicines. ``next`` is only the last date
plus the number of days the person typed. Insulin is refused by name, because this app keeps no insulin amounts.

The logs are private health data: never written to the app's own log, never sent to an AI provider or the assistant, never shared with
the Care team, and they leave the server only in the person's own export. Deleting the account deletes them.
"""
from __future__ import annotations

import math
import sqlite3
from datetime import date as _date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response

from .auth.accounts import begin_immediate
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, utcnow
from .log import check_range, parse_date_param
from .models import (MAX_PEPTIDE_NAMES, MAX_PEPTIDES_PER_DAY, MAX_SQLITE_INT, PeptideCreate, PeptideList, PeptideLog, PeptideNames,
                     PeptideSchedule)
from .reminders import BAD_ZONE, is_due, zone_of

router = APIRouter(prefix="/api/peptides", tags=["peptides"], dependencies=[Depends(current_user)])

SITES: dict[str, str] = {
    "": "", "abdomen_left": "Left belly", "abdomen_right": "Right belly", "thigh_left": "Left thigh", "thigh_right": "Right thigh",
    "arm_left": "Left upper arm", "arm_right": "Right upper arm", "hip_left": "Left hip or buttock", "hip_right": "Right hip or buttock",
    "nose": "Nose", "mouth": "By mouth", "skin": "On the skin", "other": "Somewhere else"}
MAX_RANGE_DAYS = 3660  # ten years, as on the Health history page
COLUMNS = "id, date, time, name, amount, unit, site, note, client_id, created_at"
CSV_COLUMNS: tuple[str, ...] = ("id", "date", "time", "name", "amount", "unit", "site", "note", "created_at")
ORDER = "ORDER BY date, (time IS NULL), time, id"
NOT_FOUND = "Log not found"


def round4(x: float) -> float:
    """Four decimals, halves up, as the browser's ``Math.floor(x * 10000 + 0.5) / 10000``; never down to 0."""
    return max(0.0001, math.floor(float(x) * 10000 + 0.5) / 10000)


def key_of(name: str) -> str:
    return name.lower()


def row_to_log(row: sqlite3.Row) -> dict[str, Any]:
    return {"id": row["id"], "date": row["date"], "time": row["time"], "name": row["name"], "amount": row["amount"], "unit": row["unit"],
            "site": row["site"], "site_label": SITES.get(row["site"], ""), "note": row["note"], "created_at": row["created_at"]}


def summaries(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """Every peptide the person has logged, the last logged first."""
    every = {r["name_key"]: r for r in conn.execute("SELECT name_key, every_days, remind_at FROM peptide_schedules WHERE user_id = ?", (user_id,))}
    out: dict[str, dict[str, Any]] = {}
    for r in conn.execute(f"SELECT name_key, name, date, amount, unit, site FROM peptide_logs WHERE user_id = ? {ORDER}", (user_id,)):
        p = out.setdefault(r["name_key"], {"name": "", "count": 0, "first": r["date"]})
        p.update(name=r["name"], count=p["count"] + 1, last=r["date"], last_amount=r["amount"], last_unit=r["unit"], last_site=r["site"])
    for key, p in out.items():
        s = every.get(key)
        p["every_days"], p["remind_at"] = (s["every_days"], s["remind_at"]) if s else (None, None)
        p["next"] = (_date.fromisoformat(p["last"]) + timedelta(days=p["every_days"])).isoformat() if p["every_days"] else None
    return sorted(sorted(out.values(), key=lambda p: key_of(p["name"])), key=lambda p: p["last"], reverse=True)


def export_rows(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """Every log of ``user_id`` for the export, oldest first."""
    rows = conn.execute(f"SELECT {COLUMNS} FROM peptide_logs WHERE user_id = ? {ORDER}", (int(user_id),)).fetchall()
    return [{**{k: row[k] for k in CSV_COLUMNS}, "client_id": row["client_id"]} for row in rows]


def export_schedules(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    return sorted(({"name": p["name"], "every_days": p["every_days"], "remind_at": p["remind_at"]} for p in summaries(conn, int(user_id)) if p["every_days"]),
                  key=lambda s: key_of(s["name"]))


def _known_name(conn: sqlite3.Connection, user_id: int, name: str) -> str:
    """The name as the person wrote it before, so "bpc-157" and "BPC-157" stay one peptide."""
    row = conn.execute("SELECT name FROM peptide_logs WHERE user_id = ? AND name_key = ? ORDER BY id LIMIT 1", (user_id, key_of(name))).fetchone()
    if row:
        return row["name"]
    if conn.execute("SELECT COUNT(DISTINCT name_key) FROM peptide_logs WHERE user_id = ?", (user_id,)).fetchone()[0] >= MAX_PEPTIDE_NAMES:
        raise HTTPException(status_code=400, detail=f"too many different names (max {MAX_PEPTIDE_NAMES})")
    return name


def _check_day_not_full(conn: sqlite3.Connection, user_id: int, day: str, except_id: int = 0) -> None:
    n = conn.execute("SELECT COUNT(*) FROM peptide_logs WHERE user_id = ? AND date = ? AND id <> ?", (user_id, day, except_id)).fetchone()[0]
    if n >= MAX_PEPTIDES_PER_DAY:
        raise HTTPException(status_code=400, detail=f"too many logs for one day (max {MAX_PEPTIDES_PER_DAY})")


def _fetch(conn: sqlite3.Connection, user_id: int, log_id: int) -> sqlite3.Row:
    row = None
    if 1 <= log_id <= MAX_SQLITE_INT:
        row = conn.execute(f"SELECT {COLUMNS} FROM peptide_logs WHERE id = ? AND user_id = ?", (log_id, user_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return row


def _drop_unused_schedules(conn: sqlite3.Connection, user_id: int) -> None:
    conn.execute("DELETE FROM peptide_schedules WHERE user_id = ? AND name_key NOT IN (SELECT name_key FROM peptide_logs WHERE user_id = ?)",
                 (user_id, user_id))


def people_due(conn: sqlite3.Connection, now: datetime) -> list[int]:
    """Who gets a reminder at ``now`` (``app/reminders.py``): on the day their own schedule comes round, once, and only while nothing was
    logged since. Two peptides at the same minute make one notification. The answer has no name and no amount."""
    rows = conn.execute(
        "SELECT s.user_id, s.name_key, s.every_days, s.remind_at AS time_local, s.remind_zone AS time_zone, s.remind_sent_on AS last_sent_on, "
        "1 AS enabled, 127 AS days, (SELECT MAX(l.date) FROM peptide_logs l WHERE l.user_id = s.user_id AND l.name_key = s.name_key) AS last "
        "FROM peptide_schedules s JOIN users u ON u.id = s.user_id WHERE s.remind_at IS NOT NULL AND u.status = 'active' "
        "AND COALESCE(u.is_test_account, 0) = 0 AND EXISTS (SELECT 1 FROM push_subscriptions p WHERE p.user_id = s.user_id)").fetchall()
    due: set[int] = set()
    for row in rows:
        today = is_due(row, now)
        if today is None or row["last"] is None or (_date.fromisoformat(row["last"]) + timedelta(days=row["every_days"])).isoformat() != today:
            continue
        claimed = conn.execute("UPDATE peptide_schedules SET remind_sent_on = ? WHERE user_id = ? AND name_key = ? "
                               "AND (remind_sent_on IS NULL OR remind_sent_on != ?)", (today, row["user_id"], row["name_key"], today)).rowcount
        conn.commit()
        if claimed:
            due.add(int(row["user_id"]))
    return sorted(due)


@router.get("", response_model=PeptideList)
def list_logs(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db), start: str | None = None, end: str | None = None) -> dict[str, Any]:
    start_s, end_s = parse_date_param(start, "start"), parse_date_param(end, "end")
    check_range(_date.fromisoformat(start_s), _date.fromisoformat(end_s), MAX_RANGE_DAYS)
    rows = conn.execute(f"SELECT {COLUMNS} FROM peptide_logs WHERE user_id = ? AND date >= ? AND date <= ? {ORDER}", (user.id, start_s, end_s)).fetchall()
    known = summaries(conn, user.id)
    return {"logs": [row_to_log(r) for r in rows], "peptides": known, "show": bool(known)}


@router.post("", status_code=201, response_model=PeptideLog)
def create_log(body: PeptideCreate, user: CurrentUser, response: Response, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    begin_immediate(conn)
    if body.client_id is not None:
        had = conn.execute(f"SELECT {COLUMNS} FROM peptide_logs WHERE user_id = ? AND client_id = ?", (user.id, body.client_id)).fetchone()
        if had is not None:
            response.status_code = 200
            return row_to_log(had)
    _check_day_not_full(conn, user.id, body.date)
    name, now = _known_name(conn, user.id, body.name), utcnow()
    cur = conn.execute(
        "INSERT INTO peptide_logs (user_id, date, time, name, name_key, amount, unit, site, note, client_id, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (user.id, body.date, body.time, name, key_of(name), round4(body.amount), body.unit, body.site, body.note, body.client_id, now, now))
    conn.commit()
    return row_to_log(_fetch(conn, user.id, int(cur.lastrowid)))


@router.put("/schedule", response_model=PeptideNames)
def set_schedule(body: PeptideSchedule, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    begin_immediate(conn)
    key = key_of(body.name)
    if conn.execute("SELECT 1 FROM peptide_logs WHERE user_id = ? AND name_key = ? LIMIT 1", (user.id, key)).fetchone() is None:
        raise HTTPException(status_code=404, detail="Nothing is logged under that name")
    if body.every_days is None:
        conn.execute("DELETE FROM peptide_schedules WHERE user_id = ? AND name_key = ?", (user.id, key))
    else:
        conn.execute("INSERT INTO peptide_schedules (user_id, name_key, every_days, updated_at) VALUES (?, ?, ?, ?) "
                     "ON CONFLICT (user_id, name_key) DO UPDATE SET every_days = excluded.every_days, updated_at = excluded.updated_at",
                     (user.id, key, body.every_days, utcnow()))
        if "remind_at" in body.model_fields_set:
            if zone_of(body.time_zone) is None and body.time_zone:
                raise ApiProblem(400, BAD_ZONE, field="time_zone")
            conn.execute("UPDATE peptide_schedules SET remind_at = ?, remind_zone = ?, remind_sent_on = NULL WHERE user_id = ? AND name_key = ?",
                         (body.remind_at, body.time_zone, user.id, key))
    conn.commit()
    return {"peptides": summaries(conn, user.id)}


@router.put("/{log_id}", response_model=PeptideLog)
def update_log(log_id: int, body: PeptideCreate, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    begin_immediate(conn)
    _fetch(conn, user.id, log_id)
    _check_day_not_full(conn, user.id, body.date, log_id)
    name = _known_name(conn, user.id, body.name)
    conn.execute("UPDATE peptide_logs SET date = ?, time = ?, name = ?, name_key = ?, amount = ?, unit = ?, site = ?, note = ?, updated_at = ? "
                 "WHERE id = ? AND user_id = ?",
                 (body.date, body.time, name, key_of(name), round4(body.amount), body.unit, body.site, body.note, utcnow(), log_id, user.id))
    _drop_unused_schedules(conn, user.id)
    conn.commit()
    return row_to_log(_fetch(conn, user.id, log_id))


@router.delete("/{log_id}", status_code=204)
def delete_log(log_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    begin_immediate(conn)
    _fetch(conn, user.id, log_id)
    conn.execute("DELETE FROM peptide_logs WHERE id = ? AND user_id = ?", (log_id, user.id))
    _drop_unused_schedules(conn, user.id)
    conn.commit()
    return Response(status_code=204)
