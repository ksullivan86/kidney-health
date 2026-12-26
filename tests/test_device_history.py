"""Years of older data from Whoop and Withings (design note 66): fetched a step at a time in the background, for people who connected
long ago too, and never in the way of the normal sync."""
from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from app.db import connect
from app.devices import sync as devices_sync, withings
from conftest import HTTPS_URL, TestClient, add_user, make_settings, signed_in_client
from devices_support import (FakeWhoop, FakeWithings, attach, attach_whoop, env, weight_group, whoop_cycle, whoop_env, whoop_recovery,
                             whoop_sleep, whoop_workout)
from test_connected_devices import NOW, connect_withings
from test_whoop import connect_whoop, local_date, night

YEAR = 365 * 86400


@pytest.fixture
def both(tmp_path: Path, foods_json: Path, monkeypatch):
    monkeypatch.setattr(devices_sync, "BETWEEN_PEOPLE_S", 0)
    s = make_settings(tmp_path, foods_json, public_url=HTTPS_URL, withings=env(), whoop=whoop_env())
    with signed_in_client(s, base_url=HTTPS_URL) as admin:
        assert admin.patch("/api/admin/settings", json={"devices.enabled": True}).status_code == 200
        yield admin, attach(admin.app, FakeWithings()), attach_whoop(admin.app, FakeWhoop())


def db(client: TestClient) -> sqlite3.Connection:
    return connect(client.app.state.settings.db_path)


def round_(client: TestClient) -> int:
    app = client.app
    return devices_sync.run_due(app.state.devices, app.state.keyring, app.state.settings_store, app.state.settings.db_path)


def one(client: TestClient, sql: str, *args) -> tuple:
    with db(client) as conn:
        return tuple(conn.execute(sql, args).fetchone())


def connection(client: TestClient, provider: str) -> dict:
    return next(p for p in client.get("/api/devices").json()["providers"] if p["id"] == provider)["connection"]


def worn(fake: FakeWhoop, days: list[int]) -> None:
    """A finished Whoop day for each number of days ago, with its recovery and sleep, and a workout on every tenth."""
    for n in days:
        s = night(n)
        fake.cycles.append(whoop_cycle(1000 + n, s, s + timedelta(hours=24)))
        fake.recoveries.append(whoop_recovery(1000 + n, s))
        fake.sleeps.append(whoop_sleep(f"00000000-0000-4000-8000-{n:012d}", 1000 + n, s))
        if n % 10 == 0:
            fake.workouts.append(whoop_workout(f"w{n}", s + timedelta(hours=15), 45))


def test_whoop_goes_back_to_the_first_day_over_a_long_gap(both) -> None:
    admin, _, fake = both
    worn(fake, [*range(2, 150), *range(900, 1100)])  # two years in a drawer between
    connect_whoop(admin, fake)
    assert round_(admin) == 1
    seen = connection(admin, "whoop")["history"]
    rounds = 1
    while not connection(admin, "whoop")["history"]["done"]:
        round_(admin)
        rounds += 1
        assert rounds < 6
    assert one(admin, "SELECT COUNT(*), MIN(date), COUNT(deep_minutes), COUNT(spo2_pct) FROM activity_days") == (348, local_date(1098), 348, 348)
    assert one(admin, "SELECT COUNT(*), COUNT(max_hr) FROM activity_workouts") == (34, 34)
    assert connection(admin, "whoop")["history"] == {"done": True, "first": local_date(1098)} and seen["first"] is not None
    before = len(fake.calls)
    round_(admin)
    assert len(fake.calls) == before  # all of it is here: nothing is asked for any more


def test_one_round_stays_far_under_the_limit_of_whoop(both) -> None:
    admin, _, fake = both
    worn(fake, list(range(2, 800)))
    connect_whoop(admin, fake)
    round_(admin)
    fake.calls.clear()
    round_(admin)
    assert 0 < len(fake.calls) <= 60  # Whoop allows 100 a minute, a round is every ten


def test_a_step_that_was_cut_off_goes_on_where_it_stopped_and_doubles_nothing(both) -> None:
    admin, _, fake = both
    worn(fake, list(range(2, 260)))
    connect_whoop(admin, fake)
    round_(admin)
    before = one(admin, "SELECT history_before, history_done FROM device_connections")
    fake.data_status = 500
    round_(admin)
    assert one(admin, "SELECT history_before, history_done FROM device_connections") == before
    assert connection(admin, "whoop")["last_error"] is None  # the newest data is fine, so nothing worries the person
    fake.data_status = 200
    asked = len(fake.calls)
    round_(admin)
    assert len(fake.calls) == asked  # after a failure it waits some hours
    admin.app.state.devices.history_wait.clear()
    for _ in range(4):
        round_(admin)
    assert one(admin, "SELECT COUNT(*), COUNT(DISTINCT date) FROM activity_days") == (258, 258)
    assert connection(admin, "whoop")["history"]["done"] is True


def test_too_many_requests_pauses_it(both) -> None:
    admin, _, fake = both
    worn(fake, list(range(2, 400)))
    connect_whoop(admin, fake)
    round_(admin)
    fake.data_status = 429
    admin.app.state.devices.history_wait.clear()
    round_(admin)
    assert connection(admin, "whoop")["last_error"] == "rate_limited"
    asked = len(fake.calls)
    admin.app.state.devices.history_wait.clear()
    round_(admin)
    assert len(fake.calls) == asked


def test_withings_brings_every_year_and_what_the_scale_measured(both) -> None:
    admin, fake, _ = both
    body = {"measures": [{"value": 82000, "type": 1, "unit": -3}, {"value": 24350, "type": 6, "unit": -3}, {"value": 58120, "type": 76, "unit": -3},
                         {"value": 42000, "type": 77, "unit": -3}, {"value": 3010, "type": 88, "unit": -3}]}
    fake.groups = [weight_group(1, NOW - 86400), weight_group(2, NOW - 3 * YEAR, **body), weight_group(3, NOW - 11 * YEAR)]
    connect_withings(admin, fake)
    for _ in range(12):
        round_(admin)
    assert one(admin, "SELECT COUNT(*) FROM weights") == (3,)
    assert one(admin, "SELECT fat_pct, muscle_kg, water_kg, bone_kg, source FROM body_composition") == (24.4, 58.12, 42.0, 3.01, "withings")
    view = connection(admin, "withings")
    assert view["history"]["done"] is True and view["imported"]["body"] == 1
    steps = [c["form"] for c in fake.calls if "startdate" in c["form"]]
    assert steps[-1]["startdate"] == "1" and int(steps[-1]["enddate"]) >= withings.HISTORY_FIRST and len(steps) <= 20
    # A deleted weight stays deleted, also when its year is asked for again.
    with db(admin) as conn:
        conn.execute("DELETE FROM weights WHERE date < '2020-01-01'")
        conn.execute("UPDATE device_connections SET history_before = NULL, history_done = 0")
    for _ in range(12):
        round_(admin)
    assert one(admin, "SELECT COUNT(*) FROM weights") == (2,)


def test_someone_who_connected_long_ago_gets_the_older_data_too(both) -> None:
    admin, _, fake = both
    worn(fake, [*range(2, 50), *range(300, 350)])
    connect_whoop(admin, fake)
    round_(admin)
    with db(admin) as conn:  # as the update finds it: synced for months, nothing older, none of the new columns
        conn.execute("DELETE FROM activity_days WHERE date < ?", (local_date(90),))
        conn.execute("DELETE FROM device_imports WHERE external_id LIKE 'cycle:13%'")
        conn.execute("UPDATE activity_days SET deep_minutes = NULL")
        conn.execute("UPDATE device_connections SET history_before = NULL, history_done = 0, sync_cursor = ?", (str(NOW),))
    for _ in range(3):
        round_(admin)
    assert one(admin, "SELECT COUNT(*), COUNT(deep_minutes) FROM activity_days") == (98, 98)


def test_disconnecting_with_the_readings_takes_the_years_too(both) -> None:
    admin, fake, _ = both
    fake.groups = [weight_group(2, NOW - 3 * YEAR, measures=[{"value": 82000, "type": 1, "unit": -3}, {"value": 24, "type": 6, "unit": 0}])]
    connect_withings(admin, fake)
    for _ in range(3):
        round_(admin)
    r = admin.delete("/api/devices/withings", params={"delete_readings": True})
    assert r.json()["removed"] == {"weights": 1, "readings": 0, "days": 0, "workouts": 0, "body": 1}
    assert one(admin, "SELECT COUNT(*) FROM body_composition") == (0,)


def test_people_never_see_each_others_years(both) -> None:
    admin, fake, _ = both
    fake.groups = [weight_group(2, NOW - 86400, measures=[{"value": 82000, "type": 1, "unit": -3}, {"value": 24, "type": 6, "unit": 0}])]
    connect_withings(admin, fake)
    round_(admin)
    sam = add_user(admin, "sam", base_url=HTTPS_URL)
    assert "body_fat_pct" in admin.get("/api/history").json()["series"]
    assert sam.get("/api/history").json()["series"] == {}
    assert connection(sam, "withings") is None
