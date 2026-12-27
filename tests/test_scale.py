"""The kitchen scale over Wi-Fi (``app/scale/``; ROADMAP "A kitchen scale that fills in the grams").

Covered: ``KITCHEN_SCALE_URL`` is checked at start-up; ``egress.connect_home`` reaches only the home network; the WebSocket
client's handshake, pings, closes and limits against a pretend scale on loopback; the Half Decent Scale's messages; the hub's
taking turns, tare and memory-only readings; and ``/api/scale`` for two people on one server. No network: the pretend scale
listens on 127.0.0.1.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import socket
import struct
import threading
import time
from pathlib import Path
from typing import Iterator

import pytest

from conftest import HTTPS_URL, TestClient, add_user, make_settings, sign_in
from app import egress
from app.config import ConfigError, load_kitchen_scale_url
from app.main import create_app
from app.scale import hub as hub_module
from app.scale.hds import HalfDecentScale
from app.scale.hub import Hub
from app.scale.ws import GUID, OP_BINARY, OP_TEXT, WebSocket, WebSocketError, check_url


# ---- a pretend scale: a tiny WebSocket server on loopback ----

def _server_frame(opcode: int, payload: bytes, *, masked: bool = False) -> bytes:
    n = len(payload)
    head = bytes([0x80 | opcode])
    mask_bit = 0x80 if masked else 0
    if n < 126:
        head += bytes([mask_bit | n])
    elif n < 65536:
        head += bytes([mask_bit | 126]) + struct.pack("!H", n)
    else:
        head += bytes([mask_bit | 127]) + struct.pack("!Q", n)
    if masked:
        key = b"\x01\x02\x03\x04"
        return head + key + bytes(b ^ key[i % 4] for i, b in enumerate(payload))
    return head + payload


def _read_client_frame(conn: socket.socket) -> tuple[int, bytes]:
    def read(n: int) -> bytes:
        out = b""
        while len(out) < n:
            chunk = conn.recv(n - len(out))
            if not chunk:
                raise ConnectionError
            out += chunk
        return out
    b0, b1 = read(2)
    assert b1 & 0x80, "a client must mask every frame"
    n = b1 & 0x7F
    if n == 126:
        (n,) = struct.unpack("!H", read(2))
    key = read(4)
    data = read(n)
    return b0 & 0x0F, bytes(b ^ key[i % 4] for i, b in enumerate(data))


class PretendScale:
    """Accepts one connection at a time, answers the handshake, then sends ``frames`` and records what it is sent."""

    def __init__(self, frames: list[bytes] | None = None, *, accept: str | None = None, status: str = "101 Switching Protocols",
                 repeat_s: float | None = None) -> None:
        self.frames = frames or []
        self.accept = accept
        self.status = status
        self.repeat_s = repeat_s
        self.received: list[tuple[int, bytes]] = []
        self.paths: list[str] = []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/snapshot"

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
            lines = head.decode("latin-1").split("\r\n")
            self.paths.append(lines[0].split(" ")[1])
            key = next(line.split(":", 1)[1].strip() for line in lines if line.lower().startswith("sec-websocket-key:"))
            accept = self.accept or base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
            conn.sendall(f"HTTP/1.1 {self.status}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                         f"Sec-WebSocket-Accept: {accept}\r\n\r\n".encode())
            for frame in self.frames:
                conn.sendall(frame)
            conn.settimeout(0.05)
            deadline = time.monotonic() + 5
            while not self._stop.is_set() and time.monotonic() < deadline:
                if self.repeat_s is not None:
                    conn.sendall(_server_frame(OP_TEXT, b'{"grams": 12.34, "ms": 1}'))
                try:
                    self.received.append(_read_client_frame(conn))
                except (TimeoutError, socket.timeout):
                    time.sleep(self.repeat_s or 0.01)
                except ConnectionError:
                    return
        except OSError:
            pass
        finally:
            conn.close()

    def close(self) -> None:
        self._stop.set()
        self.sock.close()


@pytest.fixture
def pretend() -> Iterator[PretendScale]:
    scale = PretendScale([_server_frame(OP_TEXT, b'{"grams": 25.66, "ms": 12345}')])
    yield scale
    scale.close()


# ---- the address ----

@pytest.mark.parametrize("url", ["ws://192.168.1.40/snapshot", "ws://hds.local/snapshot", "ws://10.0.0.5:8080/", "ws://[fd00::5]/x"])
def test_a_ws_address_is_accepted(url: str) -> None:
    host, port, path = check_url(url)
    assert host and port and path.startswith("/")
    assert load_kitchen_scale_url({"KITCHEN_SCALE_URL": url}) == url


@pytest.mark.parametrize("url", ["https://192.168.1.40/", "wss://hds.local/", "ws://user:pw@hds.local/", "ws:///x", "ws://a b/",
                                 "ws://hds.local/#x", "ws://hds.local:0/"])
def test_a_bad_address_stops_the_start(url: str) -> None:
    with pytest.raises(ConfigError, match="KITCHEN_SCALE_URL"):
        load_kitchen_scale_url({"KITCHEN_SCALE_URL": url})


def test_no_address_means_no_scale() -> None:
    assert load_kitchen_scale_url({}) == ""


# ---- only the home network ----

@pytest.mark.parametrize("address", ["8.8.8.8", "2606:4700::1111", "169.254.169.254", "0.0.0.0", "224.0.0.1", "::ffff:8.8.8.8"])
def test_connect_home_refuses_anything_off_the_home_network(address: str) -> None:
    with pytest.raises(egress.BlockedAddress):
        egress.connect_home("scale.example", 80, timeout=1, resolver=lambda h, p: [address])


def test_connect_home_refuses_a_name_with_one_public_address() -> None:
    with pytest.raises(egress.BlockedAddress):
        egress.connect_home("scale.example", 80, timeout=1, resolver=lambda h, p: ["192.168.1.4", "8.8.8.8"])


def test_connect_home_refuses_a_name_that_does_not_resolve() -> None:
    def fail(host: str, port: int) -> list[str]:
        raise OSError("no such host")
    with pytest.raises(egress.BlockedAddress, match="dns_failed"):
        egress.connect_home("scale.example", 80, timeout=1, resolver=fail)


def test_connect_home_connects_to_the_checked_address(pretend: PretendScale) -> None:
    sock = egress.connect_home("scale.home", pretend.port, timeout=2, resolver=lambda h, p: ["127.0.0.1"])
    assert sock.getpeername()[0] == "127.0.0.1"
    sock.close()


# ---- the WebSocket client ----

def test_handshake_and_a_reading(pretend: PretendScale) -> None:
    ws = WebSocket.open(pretend.url, timeout=2)
    opcode, payload = ws.recv()
    assert (opcode, json.loads(payload)) == (OP_TEXT, {"grams": 25.66, "ms": 12345})
    ws.send_text('{"command":"tare"}')
    deadline = time.monotonic() + 2
    while not pretend.received and time.monotonic() < deadline:
        time.sleep(0.01)
    assert pretend.received[0] == (OP_TEXT, b'{"command":"tare"}')
    assert pretend.paths == ["/snapshot"]
    ws.close()


def test_a_ping_is_answered_and_fragments_are_joined() -> None:
    frames = [_server_frame(0x9, b"hi"),
              bytes([0x01, 3]) + b'{"g', bytes([0x00, 3]) + b'":1', bytes([0x80, 1]) + b"}"]
    scale = PretendScale(frames)
    try:
        ws = WebSocket.open(scale.url, timeout=2)
        assert ws.recv() == (OP_TEXT, b'{"g":1}')
        deadline = time.monotonic() + 2
        while not scale.received and time.monotonic() < deadline:
            time.sleep(0.01)
        assert scale.received[0] == (0xA, b"hi")
        ws.close()
    finally:
        scale.close()


@pytest.mark.parametrize("frames,message", [
    ([_server_frame(OP_TEXT, b"x", masked=True)], "masked"),
    ([_server_frame(OP_BINARY, b"x" * 70_000)], "too long"),
    ([_server_frame(0x8, struct.pack("!H", 1000))], "closed"),
    ([bytes([0x80 | 0x40 | OP_TEXT, 1]) + b"x"], "extension"),
])
def test_a_broken_or_closing_scale_ends_the_connection(frames: list[bytes], message: str) -> None:
    scale = PretendScale(frames)
    try:
        ws = WebSocket.open(scale.url, timeout=2)
        with pytest.raises(WebSocketError, match=message):
            ws.recv()
        ws.close()
    finally:
        scale.close()


def test_a_wrong_handshake_is_refused() -> None:
    for scale in (PretendScale(accept="wrong"), PretendScale(status="200 OK")):
        try:
            with pytest.raises(WebSocketError):
                WebSocket.open(scale.url, timeout=2)
        finally:
            scale.close()


def test_the_client_refuses_a_public_address() -> None:
    with pytest.raises(egress.BlockedAddress):
        WebSocket.open("ws://scale.example/snapshot", timeout=1, resolver=lambda h, p: ["1.1.1.1"])


# ---- the Half Decent Scale's messages ----

@pytest.mark.parametrize("payload,grams", [
    (b'{"grams": 25.66, "ms": 12345}', 25.7),
    (b'{"grams": -3.04, "ms": 1}', -3.0),
    (b'{"grams": 0, "ms": 1}', 0.0),
    (b'{"type": "status", "grams": 25.66}', None),
    (b'{"type": "error", "code": "unknown_command"}', None),
    (b'{"grams": "25"}', None),
    (b'{"grams": true}', None),
    (b'{"grams": 1e9}', None),
    (b'{"grams": NaN}', None),
    (b'not json', None),
    (b'[1, 2]', None),
])
def test_hds_readings(payload: bytes, grams: float | None) -> None:
    assert HalfDecentScale().grams(OP_TEXT, payload) == grams


def test_hds_binary_messages_are_not_readings() -> None:
    assert HalfDecentScale().grams(OP_BINARY, b'{"grams": 1}') is None


def test_hds_commands() -> None:
    hds = HalfDecentScale()
    assert hds.tare() == (OP_TEXT, b'{"command":"tare"}')
    assert hds.hello() == [(OP_TEXT, b'{"command":"rate","value":"10k"}')]
    assert hds.keepalive() is None


# ---- the hub ----

class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_taking_turns() -> None:
    clock = Clock()
    hub = Hub("ws://127.0.0.1/x", HalfDecentScale(), clock=clock, start_thread=False)
    assert hub.claim(1, "Ana", take_over=False)
    assert not hub.claim(2, "Ben", take_over=False)
    assert hub.view(2)["holder"] == {"name": "Ana", "since_s": 0}
    assert hub.view(2)["mine"] is False and hub.view(1)["mine"] is True
    clock.now += 5
    assert hub.tare(2) == "held"
    assert hub.claim(2, "Ben", take_over=True)
    assert hub.view(1)["holder"]["name"] == "Ben"
    hub.release(1)  # not Ana's any more: nothing changes
    assert hub.view(1)["holder"]["name"] == "Ben"
    hub.release(2)
    assert hub.view(1)["holder"] is None


def test_a_hold_lapses_when_the_holder_stops_looking() -> None:
    clock = Clock()
    hub = Hub("ws://127.0.0.1/x", HalfDecentScale(), clock=clock, start_thread=False)
    hub.claim(1, "Ana", take_over=False)
    clock.now += hub_module.HOLD_S - 1
    hub.view(1)  # Ana's page asks: the hold is kept
    clock.now += hub_module.HOLD_S - 1
    assert hub.view(2)["holder"]["name"] == "Ana"
    clock.now += 2
    assert hub.view(2)["holder"] is None
    assert hub.claim(2, "Ben", take_over=False)


def test_tare_needs_a_connected_scale() -> None:
    hub = Hub("ws://127.0.0.1/x", HalfDecentScale(), clock=Clock(), start_thread=False)
    assert hub.tare(1) == "not_ready"


def test_the_hub_reads_the_scale_and_lets_go(monkeypatch: pytest.MonkeyPatch) -> None:
    scale = PretendScale(repeat_s=0.05)
    monkeypatch.setattr(hub_module, "IDLE_S", 1.0)
    hub = Hub(scale.url, HalfDecentScale())
    try:
        hub.look()
        deadline = time.monotonic() + 3
        view = hub.view(1)
        while view["state"] != "ready" or not view["recent"]:
            assert time.monotonic() < deadline, view
            time.sleep(0.05)
            view = hub.view(1)
        assert view["grams"] == 12.3
        assert all(age >= 0 and grams == 12.3 for age, grams in view["recent"])
        assert all(age <= hub_module.KEEP_S * 1000 for age, _ in view["recent"])
        assert hub.claim(1, "Ana", take_over=False)
        assert hub.tare(1) == "ok"
        deadline = time.monotonic() + 3
        while (OP_TEXT, b'{"command":"tare"}') not in scale.received:
            assert time.monotonic() < deadline, scale.received
            time.sleep(0.02)
        assert scale.received[0] == (OP_TEXT, b'{"command":"rate","value":"10k"}')  # the hello comes first
        deadline = time.monotonic() + 4  # nobody looks for IDLE_S: the hub lets go
        while hub.view(1)["state"] != "idle":
            assert time.monotonic() < deadline
            time.sleep(0.05)
        assert hub.view(1)["recent"] == []
    finally:
        hub.stop()
        scale.close()


def test_a_reading_that_arrives_during_a_look_is_not_from_the_future() -> None:
    now = [100.0]

    def clock() -> float:
        # The reader thread gets in whenever the lock is free, just after the clock was read.
        seen = now[0]
        if not hub._lock.locked():
            now[0] += 0.01
            hub._readings.append((now[0], 12.3))
        return seen

    hub = Hub("ws://scale.invalid/snapshot", HalfDecentScale(), clock=clock, start_thread=False)
    hub._state = "ready"
    hub._readings.append((100.0, 12.3))
    assert all(age >= 0 for age, _ in hub.view(1)["recent"])


def test_an_unreachable_scale_is_said(monkeypatch: pytest.MonkeyPatch) -> None:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()  # nothing listens here
    hub = Hub(f"ws://127.0.0.1:{port}/snapshot", HalfDecentScale())
    try:
        hub.look()
        deadline = time.monotonic() + 3
        while hub.view(1)["state"] != "unreachable":
            assert time.monotonic() < deadline
            time.sleep(0.05)
        assert hub.view(1)["grams"] is None
    finally:
        hub.stop()


# ---- /api/scale ----

def test_no_scale_on_this_server(client: TestClient) -> None:
    assert client.get("/api/scale").json() == {"available": False}
    for path in ("/api/scale/claim", "/api/scale/release", "/api/scale/tare"):
        assert client.post(path).status_code == 404


def test_the_scale_needs_a_signed_in_person(tmp_path: Path, foods_json: Path) -> None:
    settings = make_settings(tmp_path, foods_json, kitchen_scale_url="ws://127.0.0.1:9/snapshot")
    with TestClient(create_app(settings)) as anon:
        for method, path in (("GET", "/api/scale"), ("POST", "/api/scale/claim"), ("POST", "/api/scale/release"),
                             ("POST", "/api/scale/tare")):
            assert anon.request(method, path).status_code == 401


def test_writes_need_the_csrf_header(tmp_path: Path, foods_json: Path) -> None:
    settings = make_settings(tmp_path, foods_json, kitchen_scale_url="ws://127.0.0.1:9/snapshot")
    with TestClient(create_app(settings)) as c:
        sign_in(c)
        bare = TestClient(c.app, headers={})
        bare.cookies = c.cookies
        assert bare.post("/api/scale/claim").status_code == 403


def test_two_people_share_one_scale(tmp_path: Path, foods_json: Path, pretend: PretendScale) -> None:
    settings = make_settings(tmp_path, foods_json, kitchen_scale_url=pretend.url)
    with TestClient(create_app(settings), base_url=HTTPS_URL) as admin:
        sign_in(admin)
        sam = add_user(admin, "sam")
        try:
            view = admin.get("/api/scale").json()
            assert view["available"] is True and set(view) == {"available", "state", "grams", "recent", "holder", "mine", "scale", "scales"}
            assert view["scale"] == "1" and view["scales"] == [{"id": "1", "name": "Kitchen scale"}]
            assert view["state"] == "idle"  # only asking whether there is a scale does not connect to it
            assert admin.get("/api/scale?live=true").json()["state"] in ("connecting", "ready")
            assert admin.post("/api/scale/claim", json={"take_over": False}).json()["mine"] is True
            held = sam.post("/api/scale/claim", json={"take_over": False})
            assert held.status_code == 409 and held.json()["error"] == "held"
            assert held.json()["holder"]["name"] and held.json()["detail"].endswith("is using the scale.")
            assert sam.post("/api/scale/tare").status_code == 409
            assert sam.get("/api/scale").json()["mine"] is False
            taken = sam.post("/api/scale/claim", json={"take_over": True})
            assert taken.status_code == 200 and taken.json()["mine"] is True
            assert admin.get("/api/scale").json()["mine"] is False
            assert sam.post("/api/scale/release").json()["holder"] is None
            assert sam.post("/api/scale/claim", json={"take_over": False, "extra": 1}).status_code == 400
        finally:
            admin.app.state.kitchen_scale.stop()


def test_nothing_about_the_scale_is_written_to_disk() -> None:
    """The readings and the hold live in memory: the scale's code has no database, file or settings write."""
    root = Path(__file__).resolve().parents[1] / "app" / "scale"
    for path in sorted(root.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for word in ("sqlite", "get_db", "conn.", "write_text", "write_bytes", "settings_store", "audit"):
            assert word not in text, (path.name, word)
        assert not re.search(r"(?<![.\w])(?<!def )open\(", text), path.name  # the built-in open(), not WebSocket.open


# ---- several scales (KITCHEN_SCALE_NAME, KITCHEN_SCALES) ----

def test_several_scales_are_named_and_checked() -> None:
    from app.config import load_kitchen_scales
    env = {"KITCHEN_SCALE_URL": "http://plate.home.arpa", "KITCHEN_SCALE_NAME": "Plate scale",
           "KITCHEN_SCALES": "Soup scale=http://soup.home.arpa; Fine scale = ws://fine.home.arpa/snapshot ;"}
    assert load_kitchen_scales(env) == (("Plate scale", "http://plate.home.arpa"), ("Soup scale", "http://soup.home.arpa"),
                                        ("Fine scale", "ws://fine.home.arpa/snapshot"))
    assert load_kitchen_scales({"KITCHEN_SCALE_URL": "http://plate.home.arpa"}) == (("Kitchen scale", "http://plate.home.arpa"),)
    assert load_kitchen_scales({}) == ()
    for bad in ("Soup scale", "=http://soup.home.arpa", "A=http://a.home.arpa;B=http://a.home.arpa/", "Soup=https://soup.home.arpa", "A=http://a.arpa;a=http://b.arpa",
                ";".join(f"S{i}=http://s{i}.home.arpa" for i in range(5))):
        with pytest.raises(ConfigError, match="KITCHEN_SCALES"):
            load_kitchen_scales({"KITCHEN_SCALES": bad})


def test_each_scale_is_held_on_its_own(tmp_path: Path, foods_json: Path, pretend: PretendScale) -> None:
    settings = make_settings(tmp_path, foods_json, kitchen_scale_url=pretend.url,
                             kitchen_scales=(("Plate scale", pretend.url), ("Soup scale", "ws://127.0.0.1:9/snapshot")))
    with TestClient(create_app(settings), base_url=HTTPS_URL) as admin:
        sign_in(admin)
        sam = add_user(admin, "sam")
        try:
            view = admin.get("/api/scale").json()
            assert view["scale"] == "1" and view["scales"] == [{"id": "1", "name": "Plate scale"}, {"id": "2", "name": "Soup scale"}]
            assert admin.post("/api/scale/claim?scale=1", json={"take_over": False}).json()["mine"] is True
            soup = sam.post("/api/scale/claim?scale=2", json={"take_over": False})
            assert soup.status_code == 200 and soup.json()["mine"] is True and soup.json()["scale"] == "2"
            assert sam.post("/api/scale/claim?scale=1", json={"take_over": False}).status_code == 409
            assert admin.get("/api/scale?scale=3").status_code == 404
            assert admin.get("/api/scale?scale=x").status_code in (400, 422)
        finally:
            admin.app.state.kitchen_scale.stop()
            for hub in admin.app.state.kitchen_scale_more.values():
                hub.stop()
