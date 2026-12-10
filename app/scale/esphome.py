"""A home-made kitchen scale running ESPHome, read over its built-in web server (``docs/kitchen-scale.md``).

The scale is a cheap kitchen scale with its board swapped for an ESP32 and an HX711, flashed with
``deploy/esphome/kitchen-scale.yaml``. That file gives the scale a sensor named ``Weight`` (grams) and a button named
``Tare``. ESPHome's web server (https://esphome.io/web-api/) then offers:

* ``GET /events``: a stream of server-sent events. Each ``state`` event carries JSON such as
  ``{"id": "sensor/Weight", "value": 25.6, "state": "25.6 g"}`` (``sensor-weight`` before ESPHome 2025; both are read).
  While the scale is not calibrated, ``value`` is ``null``. Checked against ESPHome 2026.11's ``web_server.cpp``.
* ``POST /button/Tare/press``: press the Tare button (``/button/tare/press`` on ESPHome before 2025).

:class:`EventStream` gives the hub the same shape as :class:`app.scale.ws.WebSocket` (``recv``, ``send``, ``settimeout``,
``close``), so the hub, taking turns and the routes are the same for every scale. Like the WebSocket client, it connects only
through :func:`app.egress.connect_home`, and every line and message is capped.
"""
from __future__ import annotations

import json
import math
import socket
from urllib.parse import urlsplit

from .. import egress
from .ws import OP_TEXT, WebSocketError

MAX_HEADER = 8 * 1024
MAX_LINE = 4 * 1024
MAX_EVENT = 16 * 1024
MAX_GRAMS = 50_000.0  # a 5 kg scale, with room for a bigger load cell; anything far beyond is not a reading
TARE = b"tare"  # what the driver hands the stream; the stream turns it into the button press
WEIGHT_IDS = {"sensor-weight", "sensor/weight"}
# ESPHome 2025 and later match the entity by its name; older versions by its object id.
TARE_PATHS = ("/button/Tare/press", "/button/tare/press")


def check_url(url: str) -> tuple[str, int, str]:
    """``(host, port, path)`` of an ``http://`` address; :class:`ValueError` with a plain sentence otherwise."""
    text = (url or "").strip()
    if not text or len(text) > 300 or any(ch.isspace() or not ch.isprintable() for ch in text):
        raise ValueError("Enter the scale's address, such as http://192.168.1.40.")
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        raise ValueError("The scale's address cannot be read. Write it as http://192.168.1.40.") from None
    if parts.scheme.lower() != "http" or not parts.hostname or port == 0:
        raise ValueError("The scale's address must start with http:// and name the scale.")
    if parts.username or parts.password or parts.fragment or parts.query or parts.path not in ("", "/"):
        raise ValueError("Give only the scale's address, such as http://192.168.1.40, with nothing after it.")
    return parts.hostname.lower(), port or 80, "/events"


def _host_header(host: str, port: int) -> str:
    name = f"[{host}]" if ":" in host else host
    return name if port == 80 else f"{name}:{port}"


def _read_head(sock: socket.socket) -> tuple[str, bytes]:
    head = bytearray()
    while b"\r\n\r\n" not in head:
        chunk = sock.recv(1024)
        if not chunk:
            raise WebSocketError("the scale closed the connection before it answered")
        head += chunk
        if len(head) > MAX_HEADER:
            raise WebSocketError("the scale's answer is too long")
    raw, rest = bytes(head).split(b"\r\n\r\n", 1)
    return raw.decode("latin-1").split("\r\n")[0], rest


class EventStream:
    """One open ``/events`` stream. One reader thread owns it, as with the WebSocket."""

    def __init__(self, sock: socket.socket, host: str, port: int, *, timeout: float,
                 resolver: egress.Resolver | None, buffer: bytes = b"") -> None:
        self._sock = sock
        self._host, self._port = host, port
        self._timeout = timeout
        self._resolver = resolver
        self._buf = bytearray(buffer)
        self._event = "message"
        self._data: list[str] = []

    @classmethod
    def open(cls, url: str, *, timeout: float, resolver: egress.Resolver | None = None) -> "EventStream":
        host, port, path = check_url(url)
        sock = egress.connect_home(host, port, timeout=timeout, resolver=resolver)
        try:
            sock.settimeout(timeout)
            request = (f"GET {path} HTTP/1.1\r\nHost: {_host_header(host, port)}\r\nAccept: text/event-stream\r\n"
                       "Cache-Control: no-cache\r\n\r\n")
            sock.sendall(request.encode("ascii"))
            status, rest = _read_head(sock)
            parts = status.split(" ")
            if len(parts) < 2 or parts[1] != "200":
                raise WebSocketError(f"the scale answered {status[:60]!r}, not its events")
            return cls(sock, host, port, timeout=timeout, resolver=resolver, buffer=rest)
        except (OSError, WebSocketError):
            sock.close()
            raise

    def _line(self) -> str:
        while True:
            end = self._buf.find(b"\n")
            if end >= 0:
                line = bytes(self._buf[:end])
                del self._buf[:end + 1]
                return line.rstrip(b"\r").decode("utf-8", "replace")
            if len(self._buf) > MAX_LINE:
                raise WebSocketError("the scale's message is too long")
            chunk = self._sock.recv(4096)  # a timeout here keeps what was read, as the WebSocket does
            if not chunk:
                raise WebSocketError("the scale closed the connection")
            self._buf += chunk

    def recv(self) -> tuple[int, bytes]:
        """The next ``state`` event's data, as ``(OP_TEXT, payload)``. Pings, logs and other events are skipped."""
        while True:
            line = self._line()
            if line == "":
                event, data = self._event, "\n".join(self._data)
                self._event, self._data = "message", []
                if event == "state" and data:
                    return OP_TEXT, data.encode("utf-8")
                continue
            if line.startswith(":"):
                continue
            name, _, value = line.partition(":")
            value = value[1:] if value.startswith(" ") else value
            if name == "event":
                self._event = value[:40]
            elif name == "data":
                self._data.append(value)
                if sum(len(d) for d in self._data) > MAX_EVENT:
                    raise WebSocketError("the scale's message is too long")

    def send(self, opcode: int, payload: bytes) -> None:
        """Only the tare is ever sent: a short request of its own, so the stream is not disturbed."""
        if payload != TARE:
            return
        status = ""
        for path in TARE_PATHS:
            status = self._post(path)
            if status.split(" ")[1:2] != ["404"]:
                break
        parts = status.split(" ")
        if len(parts) < 2 or not parts[1].startswith("2"):
            raise WebSocketError(f"the scale answered {status[:60]!r} to the tare")

    def _post(self, path: str) -> str:
        sock = egress.connect_home(self._host, self._port, timeout=self._timeout, resolver=self._resolver)
        try:
            sock.settimeout(self._timeout)
            request = (f"POST {path} HTTP/1.1\r\nHost: {_host_header(self._host, self._port)}\r\n"
                       "Content-Length: 0\r\nConnection: close\r\n\r\n")
            sock.sendall(request.encode("ascii"))
            return _read_head(sock)[0]
        finally:
            sock.close()

    def settimeout(self, seconds: float) -> None:
        self._sock.settimeout(seconds)

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass


class EspHomeScale:
    """The driver for :class:`app.scale.hub.Hub`: the weight in a ``state`` event, and the tare."""

    def grams(self, opcode: int, payload: bytes) -> float | None:
        if opcode != OP_TEXT or len(payload) > 2048:
            return None
        try:
            message = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return None
        if not isinstance(message, dict):
            return None
        ident = message.get("id")
        if not isinstance(ident, str) or ident.lower() not in WEIGHT_IDS:
            return None
        grams = message.get("value")
        if isinstance(grams, bool) or not isinstance(grams, (int, float)) or not math.isfinite(grams):
            return None  # "NaN" while the scale is not calibrated yet
        if abs(grams) > MAX_GRAMS:
            return None
        return round(float(grams), 1)

    def tare(self) -> tuple[int, bytes]:
        return OP_TEXT, TARE

    def keepalive(self) -> None:
        return None

    def hello(self) -> list[tuple[int, bytes]]:
        return []


def is_esphome(url: str) -> bool:
    return (url or "").strip().lower().startswith("http://")
