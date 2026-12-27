"""The household's kitchen scale on the server: one connection, shared by everyone signed in (ROADMAP "A kitchen scale").

* The connection is held only while someone looks at the scale: each ``GET /api/scale`` keeps it for :data:`IDLE_S` more
  seconds. Then the reader thread closes it and ends, so the scale is free and its battery is spared.
* The last :data:`KEEP_S` seconds of readings are kept **in memory only**. Nothing about the scale is written to disk.
* **Taking turns.** The first person to weigh holds the scale. Their hold lapses :data:`HOLD_S` seconds after their page
  stops asking, or when they let go. Anyone can see who holds it, and can take over. Only the holder can tare it.
* One reader thread owns the socket. A tare is queued and sent by that thread, so the socket needs no lock.

The scale's own messages are read and written by a :class:`Driver` (``app/scale/hds.py`` for the Half Decent Scale).
"""
from __future__ import annotations

import collections
import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from .. import brand
from .ws import WebSocket, WebSocketError

log = logging.getLogger(f"{brand.LOGGER_NAME}.scale")

IDLE_S = 30.0  # the connection stays open this long after the last look
HOLD_S = 20.0  # a hold lapses this long after the holder's page stops asking
KEEP_S = 2.0  # the readings kept for the page to judge steadiness
SILENT_S = 5.0  # no reading for this long: the connection is dropped and made again
CONNECT_TIMEOUT_S = 4.0
POLL_S = 0.25  # how long one read waits before the thread checks its queue
RETRY_S = (2.0, 5.0, 10.0)  # waits between failed connections


class Driver(Protocol):
    def grams(self, opcode: int, payload: bytes) -> float | None:
        """The weight in one of the scale's messages, or ``None`` for a message that carries none."""

    def tare(self) -> tuple[int, bytes] | None:
        """The message that sets the scale to zero, as ``(opcode, payload)``; ``None`` if it has none."""

    def keepalive(self) -> tuple[float, int, bytes] | None:
        """``(every_s, opcode, payload)`` if the scale must hear from us now and then."""

    def hello(self) -> list[tuple[int, bytes]]:
        """Messages sent once, right after connecting."""


@dataclass
class Hold:
    user_id: int
    name: str
    since: float
    seen: float


Opener = Callable[[str], WebSocket]


class Hub:
    def __init__(self, url: str, driver: Driver, *, clock: Callable[[], float] = time.monotonic,
                 opener: Opener | None = None, start_thread: bool = True) -> None:
        self.url = url
        self.driver = driver
        self._clock = clock
        self._open = opener or (lambda u: WebSocket.open(u, timeout=CONNECT_TIMEOUT_S))
        self._start_thread = start_thread
        self._lock = threading.Lock()
        self._readings: collections.deque[tuple[float, float]] = collections.deque()
        self._state = "idle"
        self._wanted_until = 0.0
        self._thread: threading.Thread | None = None
        self._hold: Hold | None = None
        self._commands: collections.deque[tuple[int, bytes]] = collections.deque(maxlen=4)
        self._stop = threading.Event()

    # ---- what the routes call ----

    def look(self) -> None:
        """Someone is looking: keep (or start) the connection."""
        with self._lock:
            self._wanted_until = self._clock() + IDLE_S
            if self._start_thread and (self._thread is None or not self._thread.is_alive()):
                self._stop.clear()
                if self._state in ("idle", "unreachable"):
                    self._state = "connecting"
                self._thread = threading.Thread(target=self._run, name="kitchen-scale", daemon=True)
                self._thread.start()

    def view(self, user_id: int) -> dict[str, Any]:
        with self._lock:
            now = self._clock()  # inside the lock, so no reading can be newer than this
            self._lapse(now)
            if self._hold is not None and self._hold.user_id == user_id:
                self._hold.seen = now
            self._trim(now)
            recent = [[round((now - t) * 1000), g] for t, g in self._readings]
            hold = self._hold
            return {
                "available": True,
                "state": self._state,
                "grams": self._readings[-1][1] if self._readings and self._state == "ready" else None,
                "recent": recent if self._state == "ready" else [],
                "holder": None if hold is None else {"name": hold.name, "since_s": int(now - hold.since)},
                "mine": hold is not None and hold.user_id == user_id,
            }

    def claim(self, user_id: int, name: str, *, take_over: bool) -> bool:
        """Hold the scale. ``False`` when someone else holds it and ``take_over`` is not set."""
        now = self._clock()
        with self._lock:
            self._lapse(now)
            if self._hold is not None and self._hold.user_id != user_id and not take_over:
                return False
            if self._hold is None or self._hold.user_id != user_id:
                self._hold = Hold(user_id, name, now, now)
            else:
                self._hold.seen = now
            return True

    def release(self, user_id: int) -> None:
        with self._lock:
            if self._hold is not None and self._hold.user_id == user_id:
                self._hold = None

    def tare(self, user_id: int) -> str:
        """``ok``, ``held`` (someone else holds the scale), ``not_ready`` or ``unsupported``."""
        now = self._clock()
        with self._lock:
            self._lapse(now)
            if self._hold is not None and self._hold.user_id != user_id:
                return "held"
            if self._state != "ready":
                return "not_ready"
            message = self.driver.tare()
            if message is None:
                return "unsupported"
            self._commands.append(message)
            return "ok"

    def stop(self) -> None:
        """Close the connection now (shutdown and tests)."""
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)

    # ---- inside ----

    def _lapse(self, now: float) -> None:
        if self._hold is not None and now - self._hold.seen > HOLD_S:
            self._hold = None

    def _trim(self, now: float) -> None:
        while self._readings and now - self._readings[0][0] > KEEP_S:
            self._readings.popleft()

    def _wanted(self) -> bool:
        with self._lock:
            return not self._stop.is_set() and self._clock() < self._wanted_until

    def _set_state(self, state: str) -> None:
        with self._lock:
            self._state = state
            if state != "ready":
                self._readings.clear()

    def _run(self) -> None:
        failures = 0
        try:
            while self._wanted():
                self._set_state("connecting")
                try:
                    sock = self._open(self.url)
                except (OSError, WebSocketError, ValueError) as exc:
                    log.info("kitchen scale: could not connect (%s)", type(exc).__name__)
                    self._set_state("unreachable")
                    wait = RETRY_S[min(failures, len(RETRY_S) - 1)]
                    failures += 1
                    self._stop.wait(wait)
                    continue
                failures = 0
                try:
                    self._read(sock)
                except (OSError, WebSocketError) as exc:
                    log.info("kitchen scale: the connection ended (%s)", type(exc).__name__)
                    self._set_state("unreachable")
                finally:
                    sock.close()
        finally:
            with self._lock:
                self._state = "idle"
                self._readings.clear()
                self._commands.clear()

    def _read(self, sock: WebSocket) -> None:
        sock.settimeout(POLL_S)
        keep = self.driver.keepalive()
        last_keep = 0.0
        last_reading = self._clock()
        for message in self.driver.hello():
            sock.send(*message)
        self._set_state("ready")
        while self._wanted():
            now = self._clock()
            while True:
                with self._lock:
                    command = self._commands.popleft() if self._commands else None
                if command is None:
                    break
                sock.send(*command)
            if keep is not None and now - last_keep >= keep[0]:
                sock.send(keep[1], keep[2])
                last_keep = now
            try:
                opcode, payload = sock.recv()
            except TimeoutError:
                if self._clock() - last_reading > SILENT_S:
                    raise WebSocketError("the scale went quiet") from None
                continue
            grams = self.driver.grams(opcode, payload)
            if grams is None:
                if self._clock() - last_reading > SILENT_S:
                    raise WebSocketError("the scale went quiet")
                continue
            now = self._clock()
            last_reading = now
            with self._lock:
                self._readings.append((now, grams))
                self._trim(now)
