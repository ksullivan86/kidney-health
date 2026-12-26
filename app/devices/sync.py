"""Fetching each person's readings (design note 27 §2.1, §2.11): one connection at a time, and the loop that syncs everyone.

:func:`sync_connection` refreshes the access token when it is about to run out (and keeps the new pair at once), fetches what
changed since the connection's cursor (the first time: the last year), adds it with :func:`app.devices.store.add_readings` and
records how it went. A refusal of the tokens, even after one refresh, deletes them and marks the connection "needs reconnect";
"too many requests" pauses that connection for an hour; anything else is kept as an error code and tried again next time. The
Activity list gets one row when a connection's error changes, not one per retry.

The loop (:func:`loop`, started by the app's lifespan) wakes every 10 minutes and, while ``devices.enabled`` is on, syncs each
connection whose last try is older than ``devices.sync_hours``, one after another (Withings allows 120 requests a minute per
app). It then fetches a little older data for each connection until all of it is here (:func:`history_step`, design note 66). It never syncs a disabled account or a test account. No request path waits for it.
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .. import brand
from ..audit import audit
from ..auth.accounts import begin_immediate
from ..config import Settings
from ..crypto import Keyring
from ..settings_store import SettingsStore
from . import store
from .base import FetchResult, Provider, ProviderError
from .whoop import WhoopProvider
from .withings import WithingsProvider

log = logging.getLogger(f"{brand.LOGGER_NAME}.devices")

FIRST_DAYS = 365  # the first sync reaches this far back (a provider may say less: Whoop's ``first_days`` is 90)
REFRESH_MARGIN_S = 300
RATE_PAUSE_S = 3600
SYNC_NOW_MIN_S = 600  # Withings: "do not poll more than once every 10 minutes per user"
TICK_S = 600
FIRST_TICK_S = 120
BETWEEN_PEOPLE_S = 0.6
HISTORY_A_ROUND = 3  # steps of older data a company is asked for in one round: at most about 60 requests, under Whoop's 100 a minute
HISTORY_WAIT_S = 6 * 3600  # after a step that failed


class Devices:
    """``app.state.devices``: the providers this server knows, and which connections are being synced right now."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.providers: dict[str, Provider] = {"withings": WithingsProvider(settings.withings),
                                               "whoop": WhoopProvider(settings.whoop)}
        self.history_wait: dict[int, float] = {}  # connection id: when to ask for older data again, after a failure
        self._busy: set[int] = set()
        self._lock = threading.Lock()

    def provider(self, provider_id: str) -> Provider | None:
        return self.providers.get(provider_id)

    def claim(self, connection_id: int) -> bool:
        with self._lock:
            if connection_id in self._busy:
                return False
            self._busy.add(connection_id)
            return True

    def release(self, connection_id: int) -> None:
        with self._lock:
            self._busy.discard(connection_id)


def today_local() -> str:
    """The server's date, as ``app.log.today_local`` gives it."""
    return datetime.now().date().isoformat()


def _utc(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def seconds_since(text: str | None) -> float | None:
    at = _utc(text)
    return None if at is None else (datetime.now(timezone.utc) - at).total_seconds()


def _require_current(conn: sqlite3.Connection, row: sqlite3.Row, settings_store: SettingsStore | None) -> None:
    """Refuse an old snapshot after disconnect, reconnect, or an account/server change.

    Call inside the write transaction when a write follows. Comparing sealed credentials also catches
    reconnecting to the same provider account; timestamps alone cannot distinguish every replacement.
    """
    current = store.connection(conn, int(row["user_id"]), row["provider"])
    user = conn.execute("SELECT status, is_test_account FROM users WHERE id = ?", (row["user_id"],)).fetchone()
    if (current is None or current["id"] != row["id"] or current["status"] != store.STATUS_ACTIVE
            or current["tokens_enc"] != row["tokens_enc"] or current["external_user_id"] != row["external_user_id"]
            or user is None or user["status"] != "active" or user["is_test_account"]
            or (settings_store is not None and not settings_store.get(conn, "devices.enabled"))):
        raise ProviderError("connection_changed")


def _record_error(conn: sqlite3.Connection, row: sqlite3.Row, code: str, settings_store: SettingsStore | None,
                  **kwargs: Any) -> None:
    begin_immediate(conn)
    try:
        _require_current(conn, row, settings_store)
        if row["last_error"] != code:
            audit(conn, int(row["user_id"]), "device.sync_failed", "device", row["provider"], provider=row["provider"], error=code)
        store.mark(conn, row, error=code, **kwargs)
    except BaseException:
        conn.rollback()
        raise


def sync_connection(conn: sqlite3.Connection, keyring: Keyring, provider: Provider, row: sqlite3.Row,
                    settings_store: SettingsStore | None = None) -> dict[str, Any]:
    """Sync one connection and record the outcome (commits). Returns the counts; raises :class:`ProviderError` after recording
    a failure."""
    since = int(time.time()) - int(getattr(provider, "first_days", FIRST_DAYS)) * 86400
    result, row = _ask(conn, keyring, provider, row, settings_store,
                       lambda access: provider.fetch(access, cursor=row["sync_cursor"], since=since))
    return _keep(conn, provider, row, result, settings_store, lambda: store.mark(conn, row, error=None, cursor=result.cursor, commit=False))


def history_step(conn: sqlite3.Connection, keyring: Keyring, provider: Provider, row: sqlite3.Row,
                 settings_store: SettingsStore | None = None) -> dict[str, Any]:
    """Fetch one step of older data and remember how far back it came (design note 66). A refusal is recorded as
    for :func:`sync_connection`; a company that does not answer is only asked again later."""
    before = int(row["history_before"] or time.time())
    (result, older), row = _ask(conn, keyring, provider, row, settings_store, lambda access: provider.fetch_history(access, before=before), quiet=True)
    return _keep(conn, provider, row, result, settings_store, lambda: store.mark_history(conn, row, older))


def _ask(conn: sqlite3.Connection, keyring: Keyring, provider: Provider, row: sqlite3.Row, settings_store: SettingsStore | None,
         ask: Callable[[str], Any], *, quiet: bool = False) -> tuple[Any, sqlite3.Row]:
    """Call ``ask`` with a working access token. Returns its answer and the connection's row (newer when the tokens changed). A
    failure is recorded on the connection and raised. ``quiet``: only a failure that also stops the normal sync is recorded."""
    _require_current(conn, row, settings_store)
    pair = store.load_tokens(keyring, row)
    if pair is None:
        _record_error(conn, row, "auth", settings_store, needs_reconnect=True)
        raise ProviderError("auth", "no_tokens")
    access, refresh_token = pair
    refreshed = False

    def refresh() -> str:
        nonlocal refreshed, row
        _require_current(conn, row, settings_store)
        tokens = provider.refresh(refresh_token)
        begin_immediate(conn)
        try:
            _require_current(conn, row, settings_store)
            store.save_refreshed(conn, keyring, row, tokens, commit=False)
            # Capture our own rotated credentials while the lock still excludes reconnects.
            row = store.connection(conn, int(row["user_id"]), row["provider"])
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        refreshed = True
        return tokens.access

    try:
        expires = _utc(row["access_expires_at"])
        if expires is None or expires - datetime.now(timezone.utc) < timedelta(seconds=REFRESH_MARGIN_S):
            access = refresh()
        try:
            return ask(access), row
        except ProviderError as exc:
            if exc.code != "auth" or refreshed:
                raise
            access = refresh()  # an access token Withings ended early: one refresh, then once more
            return ask(access), row
    except ProviderError as exc:
        if exc.code == "auth":
            _record_error(conn, row, "auth", settings_store, needs_reconnect=True)
        elif exc.code == "rate_limited":
            _record_error(conn, row, "rate_limited", settings_store, pause_s=RATE_PAUSE_S)
        elif exc.code != "connection_changed" and not quiet:
            _record_error(conn, row, exc.code, settings_store)
        raise


def _keep(conn: sqlite3.Connection, provider: Provider, row: sqlite3.Row, result: FetchResult, settings_store: SettingsStore | None,
          done: Callable[[], None]) -> dict[str, Any]:
    """Save what was fetched together with ``done`` (how far the connection got), in one write. Returns the counts."""
    begin_immediate(conn)
    try:
        _require_current(conn, row, settings_store)
        if result.external_user_id and not row["external_user_id"]:
            store.set_external(conn, row, result.external_user_id)
        counts = store.add_readings(conn, int(row["user_id"]), row["provider"], result.readings, commit=False)
        activity = store.add_activity(conn, int(row["user_id"]), row["provider"], result.days, result.workouts,
                                      today=today_local(), commit=False)
        done()
        conn.commit()
    except BaseException as exc:
        conn.rollback()
        if isinstance(exc, ProviderError) and exc.code == "account_taken":
            _record_error(conn, row, "account_taken", settings_store, needs_reconnect=True)
        raise
    counts["added"].update(days=activity["days"], workouts=activity["workouts"])
    counts["updated"] = activity["updated"]
    counts["skipped"] += activity["skipped"]
    counts["left_out"] = result.left_out
    return counts


def due_connections(conn: sqlite3.Connection, provider_id: str, every_hours: int) -> list[sqlite3.Row]:
    """Active connections of active people (no test accounts) whose last try is older than ``every_hours`` and not paused."""
    rows = conn.execute(
        "SELECT c.* FROM device_connections c JOIN users u ON u.id = c.user_id "
        "WHERE c.provider = ? AND c.status = ? AND c.tokens_enc IS NOT NULL AND u.status <> 'disabled' AND u.is_test_account = 0 "
        "ORDER BY c.last_sync_at IS NOT NULL, c.last_sync_at, c.id", (provider_id, store.STATUS_ACTIVE)).fetchall()
    out = []
    for row in rows:
        age = seconds_since(row["last_sync_at"])
        pause = seconds_since(row["next_sync_after"])
        if (age is None or age >= every_hours * 3600 - 60) and (pause is None or pause >= 0):
            out.append(row)
    return out


def history_connections(conn: sqlite3.Connection, provider_id: str) -> list[sqlite3.Row]:
    """Active connections whose newest data is here and whose older data is not, the one that waited longest first."""
    rows = conn.execute(
        "SELECT c.* FROM device_connections c JOIN users u ON u.id = c.user_id WHERE c.provider = ? AND c.status = ? AND c.history_done = 0 "
        "AND c.last_success_at IS NOT NULL AND c.last_error IS NULL AND c.tokens_enc IS NOT NULL AND u.status <> 'disabled' "
        "AND u.is_test_account = 0 ORDER BY c.updated_at, c.id", (provider_id, store.STATUS_ACTIVE)).fetchall()
    return [row for row in rows if (pause := seconds_since(row["next_sync_after"])) is None or pause >= 0]


def _one(devices: Devices, conn: sqlite3.Connection, row: sqlite3.Row, work: Callable[[], Any]) -> bool | None:
    """Run ``work`` on a connection nobody else is syncing. True when it worked, False when it failed, None when it was busy."""
    if not devices.claim(int(row["id"])):
        return None
    try:
        work()
        return True
    except ProviderError:
        return False  # recorded on the connection
    except Exception:
        log.exception("connected devices: a sync failed")
        if conn.in_transaction:
            conn.rollback()
        return False
    finally:
        devices.release(int(row["id"]))
        time.sleep(BETWEEN_PEOPLE_S)


def run_due(devices: Devices, keyring: Keyring, settings_store: SettingsStore, db_path: Any) -> int:
    """Sync every connection that is due, then fetch a little older data (one pass of the loop). Returns how many syncs were tried."""
    from ..db import connect

    conn = connect(db_path)
    tried = 0
    try:
        if not settings_store.get(conn, "devices.enabled"):
            return 0
        every = int(settings_store.get(conn, "devices.sync_hours"))
        for provider_id, provider in devices.providers.items():
            if not provider.available:
                continue
            for row in due_connections(conn, provider_id, every):
                if _one(devices, conn, row, lambda row=row: sync_connection(conn, keyring, provider, row, settings_store)) is not None:
                    tried += 1
            for _step in range(HISTORY_A_ROUND):
                row = next((r for r in history_connections(conn, provider_id)
                            if devices.history_wait.get(int(r["id"]), 0) <= time.monotonic()), None)
                if row is None:
                    break
                if not _one(devices, conn, row, lambda row=row: history_step(conn, keyring, provider, row, settings_store)):
                    devices.history_wait[int(row["id"])] = time.monotonic() + HISTORY_WAIT_S
    finally:
        conn.close()
    return tried


async def loop(app: Any) -> None:
    """Every :data:`TICK_S`, sync what is due (in a worker thread; the server keeps answering requests)."""
    from starlette.concurrency import run_in_threadpool

    await asyncio.sleep(FIRST_TICK_S)
    while True:
        try:
            await run_in_threadpool(run_due, app.state.devices, app.state.keyring, app.state.settings_store,
                                    app.state.settings.db_path)
        except Exception:
            log.exception("connected devices: the sync loop failed")
        await asyncio.sleep(TICK_S)
