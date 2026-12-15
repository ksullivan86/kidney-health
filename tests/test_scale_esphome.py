"""A home-made kitchen scale running ESPHome (``app/scale/esphome.py``, ``deploy/esphome/kitchen-scale.yaml``).

Covered: ``KITCHEN_SCALE_URL`` takes an ``http://`` address and refuses one with a path; the event stream's parsing, limits
and the home-network check; the driver reads only the Weight sensor; the hub reads a pretend ESPHome scale on loopback and
presses Tare (by name, then by the older object id); and ``/api/scale`` works with it. No network: everything is on 127.0.0.1.
"""
from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path
from typing import Iterator

import pytest

from conftest import HTTPS_URL, TestClient, make_settings, sign_in
from app import egress
from app.config import ConfigError, load_kitchen_scale_url
from app.main import create_app
from app.scale import esphome
from app.scale import hub as hub_module
from app.scale.esphome import EspHomeScale, EventStream, check_url
from app.scale.hub import Hub
from app.scale.ws import OP_BINARY, OP_TEXT, WebSocketError


def _state(ident: str, value: object) -> bytes:
    return f"event: state\r\ndata: {json.dumps({'id': ident, 'value': value, 'state': 'x'})}\r\n\r\n".encode()


class PretendEspHome:
    """``GET /events`` streams ``events`` (and, with ``repeat_s``, a weight reading again and again); POSTs are recorded."""

    def __init__(self, events: list[bytes] | None = None, *, status: str = "200 OK", repeat_s: float | None = None,
                 press_status: dict[str, str] | None = None) -> None:
        self.events = events or []
        self.status = status
        self.repeat_s = repeat_s
        self.press_status = press_status or {}
        self.posts: list[str] = []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        threading.Thread(target=self._serve, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def _serve(self) -> None:
        self.sock.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except (TimeoutError, OSError):
                continue
            threading.Thread(target=self._talk, args=(conn,), daemon=True).start()

    def _talk(self, conn: socket.socket) -> None:
        try:
            head = b""
            while b"\r\n\r\n" not in head:
                head += conn.recv(1024)
            method, path = head.decode("latin-1").split(" ")[:2]
            if method == "POST":
                self.posts.append(path)
                conn.sendall(f"HTTP/1.1 {self.press_status.get(path, '200 OK')}\r\nContent-Length: 0\r\n\r\n".encode())
                return
            conn.sendall(f"HTTP/1.1 {self.status}\r\nContent-Type: text/event-stream\r\n\r\n".encode())
            conn.sendall(b": hello\r\n\r\nevent: ping\r\ndata: {}\r\n\r\n")
            for event in self.events:
                conn.sendall(event)
            deadline = time.monotonic() + 5
            while self.repeat_s is not None and not self._stop.is_set() and time.monotonic() < deadline:
                conn.sendall(_state("sensor/Weight", 12.34))
                time.sleep(self.repeat_s)
            if self.repeat_s is None:
                time.sleep(0.5)
        except OSError:
            pass
        finally:
            conn.close()

    def close(self) -> None:
        self._stop.set()
        self.sock.close()


@pytest.fixture
def pretend() -> Iterator[PretendEspHome]:
    scale = PretendEspHome(repeat_s=0.05)
    yield scale
    scale.close()


# ---- the address ----

@pytest.mark.parametrize("url", ["http://192.168.1.41", "http://kitchen-scale.local/", "http://10.0.0.5:8080"])
def test_an_http_address_is_an_esphome_scale(url: str) -> None:
    assert load_kitchen_scale_url({"KITCHEN_SCALE_URL": url}) == url
    assert esphome.is_esphome(url)
    assert check_url(url)[2] == "/events"


@pytest.mark.parametrize("url", ["http://192.168.1.41/events", "http://a@192.168.1.41", "http://192.168.1.41?x=1",
                                 "https://192.168.1.41", "http://"])
def test_a_bad_esphome_address_stops_the_start(url: str) -> None:
    with pytest.raises(ConfigError, match="KITCHEN_SCALE_URL"):
        load_kitchen_scale_url({"KITCHEN_SCALE_URL": url})


def test_the_stream_refuses_a_public_address() -> None:
    with pytest.raises(egress.BlockedAddress):
        EventStream.open("http://scale.example", timeout=1, resolver=lambda host, port: ["93.184.216.34"])


# ---- the stream and the driver ----

def test_the_stream_gives_state_events_only() -> None:
    events = [b"event: log\r\ndata: hello\r\n\r\n", _state("sensor/Weight", 25.66),
              b"event: state\ndata: {\"id\": \"button/Tare\"}\n\n"]
    scale = PretendEspHome(events)
    try:
        stream = EventStream.open(scale.url, timeout=2)
        try:
            opcode, payload = stream.recv()
            assert opcode == OP_TEXT and json.loads(payload)["value"] == 25.66
            assert json.loads(stream.recv()[1])["id"] == "button/Tare"  # \n line ends are read too
        finally:
            stream.close()
    finally:
        scale.close()


def test_a_wrong_answer_is_refused() -> None:
    scale = PretendEspHome(status="404 Not Found")
    try:
        with pytest.raises(WebSocketError, match="not its events"):
            EventStream.open(scale.url, timeout=2)
    finally:
        scale.close()


def test_an_endless_line_is_refused() -> None:
    scale = PretendEspHome([b"data: " + b"x" * (esphome.MAX_LINE + 10)])
    try:
        stream = EventStream.open(scale.url, timeout=2)
        try:
            with pytest.raises(WebSocketError, match="too long"):
                stream.recv()
        finally:
            stream.close()
    finally:
        scale.close()


@pytest.mark.parametrize(("payload", "grams"), [
    (b'{"id": "sensor/Weight", "value": 25.66}', 25.7),
    (b'{"id": "sensor-weight", "value": -3}', -3.0),
    (b'{"id": "sensor/Weight", "value": null}', None),  # not calibrated yet
    (b'{"id": "sensor/Weight", "value": NaN}', None),
    (b'{"id": "sensor/Weight", "value": true}', None),
    (b'{"id": "sensor/Weight", "value": 99999}', None),
    (b'{"id": "sensor/Battery", "value": 80}', None),
    (b'{"value": 12}', None),
    (b"[1]", None),
    (b"not json", None),
])
def test_the_driver_reads_only_the_weight(payload: bytes, grams: float | None) -> None:
    assert EspHomeScale().grams(OP_TEXT, payload) == grams
    assert EspHomeScale().grams(OP_BINARY, payload) is None


def test_the_hub_reads_an_esphome_scale_and_presses_tare(monkeypatch: pytest.MonkeyPatch, pretend: PretendEspHome) -> None:
    monkeypatch.setattr(hub_module, "IDLE_S", 1.0)
    hub = Hub(pretend.url, EspHomeScale(), opener=lambda u: EventStream.open(u, timeout=2))
    try:
        hub.look()
        deadline = time.monotonic() + 3
        view = hub.view(1)
        while view["state"] != "ready" or not view["recent"]:
            assert time.monotonic() < deadline, view
            time.sleep(0.05)
            view = hub.view(1)
        assert view["grams"] == 12.3
        assert hub.claim(1, "Ana", take_over=False) and hub.tare(1) == "ok"
        deadline = time.monotonic() + 3
        while "/button/Tare/press" not in pretend.posts:
            assert time.monotonic() < deadline, pretend.posts
            time.sleep(0.02)
        assert hub.view(1)["state"] == "ready"  # the tare did not break the stream
    finally:
        hub.stop()


def test_tare_falls_back_to_the_older_address() -> None:
    scale = PretendEspHome(press_status={"/button/Tare/press": "404 Not Found"})
    try:
        stream = EventStream.open(scale.url, timeout=2)
        try:
            stream.send(*EspHomeScale().tare())
        finally:
            stream.close()
        assert scale.posts == ["/button/Tare/press", "/button/tare/press"]
        stream = EventStream.open(scale.url, timeout=2)
        stream.send(OP_TEXT, b"anything else")  # only the tare is ever sent
        stream.close()
        assert len(scale.posts) == 2
    finally:
        scale.close()


def test_a_failed_tare_is_an_error() -> None:
    scale = PretendEspHome(press_status={"/button/Tare/press": "500 Oops"})
    try:
        stream = EventStream.open(scale.url, timeout=2)
        try:
            with pytest.raises(WebSocketError, match="to the tare"):
                stream.send(*EspHomeScale().tare())
        finally:
            stream.close()
    finally:
        scale.close()


# ---- /api/scale ----

def test_the_api_uses_the_esphome_scale(tmp_path: Path, foods_json: Path, pretend: PretendEspHome) -> None:
    settings = make_settings(tmp_path, foods_json, kitchen_scale_url=pretend.url)
    with TestClient(create_app(settings), base_url=HTTPS_URL) as client:
        sign_in(client)
        try:
            assert isinstance(client.get("/api/scale").json(), dict)
            assert isinstance(client.app.state.kitchen_scale.driver, EspHomeScale)
            deadline = time.monotonic() + 3
            view = client.get("/api/scale?live=true").json()
            while view["grams"] is None:
                assert time.monotonic() < deadline, view
                time.sleep(0.05)
                view = client.get("/api/scale?live=true").json()
            assert view["grams"] == 12.3
            assert client.post("/api/scale/claim", json={"take_over": False}).status_code == 200
            assert client.post("/api/scale/tare").status_code == 200
        finally:
            client.app.state.kitchen_scale.stop()


def test_the_firmware_file_matches_what_the_server_reads() -> None:
    """The ESPHome file names the sensor and button the server asks for, and has its web server on."""
    text = (Path(__file__).resolve().parents[1] / "deploy" / "esphome" / "kitchen-scale.yaml").read_text(encoding="utf-8")
    assert "    name: Weight\n" in text and "    name: Tare\n" in text
    assert "web_server:\n  port: 80" in text
    assert "update_interval: 100ms" in text  # 10 readings a second, for steadiness
    assert "!secret wifi_password" in text  # no password in the file
