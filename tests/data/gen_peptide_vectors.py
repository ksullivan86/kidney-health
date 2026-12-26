#!/usr/bin/env python3
"""Generate tests/data/peptide_vectors.json: parity vectors for the browser twin of the peptide log (design note 65).

    python3 tests/data/gen_peptide_vectors.py           # rewrite the file
    python3 tests/data/gen_peptide_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code, ``app/peptides.py``, and replayed by ``node tests/js/run_vectors.mjs`` against the demo API
``app/static/js/mock/peptides.js``. ``fixed`` is the lists and limits; ``script`` is requests run in order on a fresh server (here) and
a fresh demo (there), each with the server's answer without its ``created_at``.

Needs the app's dependencies (it starts the app against a temporary database).
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "peptide_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

D = [f"2025-03-{n:02d}" for n in range(1, 13)]
POST, GET, PUT, DELETE = "POST", "GET", "PUT", "DELETE"
CLIENT = "0f0e0d0c-0b0a-4908-8706-050403020100"


def script() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []

    def add(name: str, method: str, path: str, *body: Any) -> None:
        steps.append({"name": name, "method": method, "path": path, **({"body": body[0]} if body else {})})

    def log(what: str, **body: Any) -> None:
        add(what, POST, "/api/peptides", {"name": "Tirzepatide", "amount": 2.5, "unit": "mg", "date": D[0], **body})

    everything = f"/api/peptides?start={D[0]}&end={D[11]}"
    add("nothing yet", GET, everything)
    add("no schedule without a log", PUT, "/api/peptides/schedule", {"name": "Tirzepatide", "every_days": 7})
    log("a first log", time="08:15", site="abdomen_left", note=" with breakfast ")
    log("the same name in other letters keeps the first spelling", name="  tirzepatide ", date=D[7], site="thigh_right")
    log("another one, no time", name="BPC-157   blend", amount=250, unit="mcg", date=D[7])
    log("four decimals are kept", name="GHK-Cu", amount=0.12345, unit="mL", date=D[2], site="skin")
    log("never down to zero", name="GHK-Cu", amount=0.00001, unit="mL", date=D[3])
    log("a repeat from the phone, first time", date=D[8], client_id=CLIENT)
    log("a repeat from the phone, again", date=D[8], client_id=CLIENT, amount=5)
    for name in ("Insulin glargine", "my LANTUS pen", "Xultophy 100"):
        log(f"not for {name}", name=name, unit="units")
    for what, body in (("no amount", {"amount": 0}), ("a minus", {"amount": -1}), ("too much to be meant", {"amount": 100001}), ("a word for an amount", {"amount": "some"}),
                       ("an unknown unit", {"unit": "g"}), ("an unknown place", {"site": "knee"}), ("an empty name", {"name": "  "}),
                       ("a long name", {"name": "x" * 81}), ("two lines", {"name": "a\nb"}), ("a long note", {"note": "x" * 201}),
                       ("a bad date", {"date": "2025-02-30"}), ("a bad time", {"time": "25:00"}), ("a field of its own", {"dilution": 2})):
        log(what, **body)
    add("a schedule", PUT, "/api/peptides/schedule", {"name": "TIRZEPATIDE", "every_days": 7})
    add("a schedule of none", PUT, "/api/peptides/schedule", {"name": "GHK-Cu", "every_days": None})
    add("too rarely", PUT, "/api/peptides/schedule", {"name": "GHK-Cu", "every_days": 366})
    add("too often", PUT, "/api/peptides/schedule", {"name": "GHK-Cu", "every_days": 0})
    add("no days at all", PUT, "/api/peptides/schedule", {"name": "GHK-Cu"})
    schedule = "/api/peptides/schedule"
    add("a reminder", PUT, schedule, {"name": "Tirzepatide", "every_days": 7, "remind_at": "09:30", "time_zone": "America/Los_Angeles"})
    add("other days keep the reminder", PUT, schedule, {"name": "Tirzepatide", "every_days": 8})
    add("a reminder at no time", PUT, schedule, {"name": "Tirzepatide", "every_days": 7, "remind_at": "9:30"})
    add("a reminder in no place", PUT, schedule, {"name": "Tirzepatide", "every_days": 7, "remind_at": "09:30", "time_zone": "Mars/Base"})
    add("a reminder without a schedule goes nowhere", PUT, schedule, {"name": "GHK-Cu", "every_days": None, "remind_at": "09:30"})
    add("an amount has no place in a reminder", PUT, schedule, {"name": "Tirzepatide", "every_days": 7, "amount": 5})
    add("everything", GET, everything)
    add("the reminder off, the schedule stays", PUT, schedule, {"name": "Tirzepatide", "every_days": 7, "remind_at": None})
    add("two days", GET, f"/api/peptides?start={D[7]}&end={D[8]}")
    add("change one", PUT, "/api/peptides/2", {"name": "Tirzepatide", "amount": 5, "unit": "mg", "date": D[7], "time": "21:00"})
    add("change one that is not there", PUT, "/api/peptides/999", {"name": "Tirzepatide", "amount": 5, "unit": "mg", "date": D[7]})
    add("change to nonsense", PUT, "/api/peptides/2", {"name": "Tirzepatide", "amount": 0, "unit": "mg", "date": D[7]})
    add("change a word", PUT, "/api/peptides/first", {"name": "Tirzepatide", "amount": 5, "unit": "mg", "date": D[7]})
    for log_id in (1, 2, 999, 6):
        add("delete", DELETE, f"/api/peptides/{log_id}")
    add("the schedule went with the last log", GET, everything)
    add("no end", GET, f"/api/peptides?start={D[0]}")
    add("a bad start", GET, f"/api/peptides?start=yesterday&end={D[1]}")
    add("end before start", GET, f"/api/peptides?start={D[5]}&end={D[1]}")
    add("too long", GET, "/api/peptides?start=2010-01-01&end=2025-03-01")
    return steps


def build() -> dict[str, Any]:
    """The whole document (also what ``tests/test_peptides.py`` compares the committed file with)."""
    from starlette.testclient import TestClient as BareClient

    from app.main import create_app
    from app.models import MAX_PEPTIDE_AMOUNT, MAX_PEPTIDE_EVERY_DAYS, MAX_PEPTIDE_NAME, MAX_PEPTIDE_NAMES, MAX_PEPTIDES_PER_DAY, PeptideUnit
    from app.peptides import SITES
    from conftest import ADMIN_PASSWORD, ADMIN_USERNAME, CSRF_HEADERS, FIXTURE_FOODS, make_settings

    steps = script()
    with tempfile.TemporaryDirectory() as tmp:
        foods_file = Path(tmp) / "foods.json"
        foods_file.write_text(json.dumps(FIXTURE_FOODS), encoding="utf-8")
        with BareClient(create_app(make_settings(Path(tmp), foods_file)), base_url="http://localhost", headers=dict(CSRF_HEADERS)) as client:
            resp = client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
            assert resp.status_code == 200, resp.text
            for step in steps:
                r = client.request(step["method"], step["path"], **({"json": step["body"]} if "body" in step else {}))
                body = None if r.status_code == 204 else without_stamps(r.json())
                step["answer"] = {"ok": True, "body": body} if r.status_code < 300 else {"ok": False, "status": r.status_code, "detail": body["detail"]}
    fixed = {"units": list(PeptideUnit.__args__), "sites": [[k, v] for k, v in SITES.items()],
             "limits": {"max_name": MAX_PEPTIDE_NAME, "max_amount": MAX_PEPTIDE_AMOUNT, "max_per_day": MAX_PEPTIDES_PER_DAY,
                        "max_names": MAX_PEPTIDE_NAMES, "max_every_days": MAX_PEPTIDE_EVERY_DAYS, "max_note": 200}}
    return json.loads(json.dumps({"fixed": fixed, "script": steps}))


def without_stamps(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: without_stamps(v) for k, v in value.items() if k != "created_at"}
    return [without_stamps(v) for v in value] if isinstance(value, list) else value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the committed file is stale")
    args = parser.parse_args()
    doc = build()
    if args.check:
        if not OUT.exists() or json.loads(OUT.read_text(encoding="utf-8")) != doc:
            print(f"{OUT} is stale: run python3 tests/data/gen_peptide_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
