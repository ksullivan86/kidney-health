"""The Half Decent Scale over Wi-Fi (firmware 3.0 or later): its WebSocket messages.

From the maker's openscale firmware (``include/websocket.h``) and ``tools/ws_feature_test.py``, read 2026-12-09:

* The scale sends ``{"grams": 25.66, "ms": 12345}`` for each reading. A message with a ``type`` (``status``, ``rate``,
  ``error``, ``button``, ``power``) is not a reading.
* It sends 2 readings a second unless asked for more: ``{"command": "rate", "value": "10k"}`` asks for 10.
* ``{"command": "tare"}`` sets it to zero.
* No keep-alive is needed over Wi-Fi (the 5-second heartbeat is a Bluetooth rule).

The address the maker's test uses is ``ws://hds.local/snapshot``. These details are to be checked against a real scale.
"""
from __future__ import annotations

import json
import math

from .ws import OP_TEXT

MAX_GRAMS = 5000.0  # the HDS weighs up to about 2 kg; anything far beyond is not a reading


class HalfDecentScale:
    def grams(self, opcode: int, payload: bytes) -> float | None:
        if opcode != OP_TEXT or len(payload) > 2048:
            return None
        try:
            message = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return None
        if not isinstance(message, dict) or "type" in message:
            return None
        grams = message.get("grams")
        if isinstance(grams, bool) or not isinstance(grams, (int, float)) or not math.isfinite(grams):
            return None
        if abs(grams) > MAX_GRAMS:
            return None
        return round(float(grams), 1)

    def tare(self) -> tuple[int, bytes]:
        return OP_TEXT, b'{"command":"tare"}'

    def keepalive(self) -> None:
        return None

    def hello(self) -> list[tuple[int, bytes]]:
        """Sent once after connecting: 10 readings a second, so steadiness is judged from enough of them."""
        return [(OP_TEXT, b'{"command":"rate","value":"10k"}')]
