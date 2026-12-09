"""A small WebSocket client (RFC 6455, the client side only) for a device on the home network: the kitchen scale.

The app has no WebSocket library and needs little of one: open a plain ``ws://`` connection through
:func:`app.egress.connect_home`, read the scale's messages, answer pings, and send a short command now and then. There is no
``wss://``: the scale is on the home network and offers none. Every message is capped, so a device that sends without end
cannot fill the server's memory.
"""
from __future__ import annotations

import base64
import hashlib
import os
import socket
import struct
from urllib.parse import urlsplit

from .. import egress

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_HEADER = 8 * 1024
MAX_MESSAGE = 64 * 1024

OP_CONT, OP_TEXT, OP_BINARY, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA


class WebSocketError(Exception):
    """The connection failed, the device broke the protocol, or it closed the connection."""


def check_url(url: str) -> tuple[str, int, str]:
    """``(host, port, path)`` of a ``ws://`` address; :class:`ValueError` with a plain sentence otherwise."""
    text = (url or "").strip()
    if not text or len(text) > 300 or any(ch.isspace() or not ch.isprintable() for ch in text):
        raise ValueError("Enter the scale's address, such as ws://192.168.1.40/snapshot.")
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        raise ValueError("The scale's address cannot be read. Write it as ws://192.168.1.40/snapshot.") from None
    if parts.scheme.lower() != "ws" or not parts.hostname or port == 0:
        raise ValueError("The scale's address must start with ws:// and name the scale.")
    if parts.username or parts.password or parts.fragment:
        raise ValueError("Leave any user name, password or # out of the scale's address.")
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    return parts.hostname.lower(), port or 80, path


def accept_for(key: str) -> str:
    return base64.b64encode(hashlib.sha1((key + GUID).encode("ascii")).digest()).decode("ascii")


class WebSocket:
    """One open connection. Not thread-safe: one reader thread owns it, and sends go through the same thread or a lock."""

    def __init__(self, sock: socket.socket, buffer: bytes = b"") -> None:
        self._sock = sock
        self._buf = bytearray(buffer)

    @classmethod
    def open(cls, url: str, *, timeout: float, resolver: egress.Resolver | None = None) -> "WebSocket":
        host, port, path = check_url(url)
        sock = egress.connect_home(host, port, timeout=timeout, resolver=resolver)
        try:
            sock.settimeout(timeout)
            key = base64.b64encode(os.urandom(16)).decode("ascii")
            host_header = host if port == 80 else f"{host}:{port}"
            if ":" in host and not host.startswith("["):  # an IPv6 address
                host_header = f"[{host}]" if port == 80 else f"[{host}]:{port}"
            request = (f"GET {path} HTTP/1.1\r\nHost: {host_header}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                       f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
            sock.sendall(request.encode("ascii"))
            head = bytearray()
            while b"\r\n\r\n" not in head:
                chunk = sock.recv(1024)
                if not chunk:
                    raise WebSocketError("the scale closed the connection before it answered")
                head += chunk
                if len(head) > MAX_HEADER:
                    raise WebSocketError("the scale's answer is too long")
            raw, rest = bytes(head).split(b"\r\n\r\n", 1)
            lines = raw.decode("latin-1").split("\r\n")
            status = lines[0].split(" ")
            if len(status) < 2 or status[1] != "101":
                raise WebSocketError(f"the scale answered {lines[0][:60]!r}, not a WebSocket")
            headers = {}
            for line in lines[1:]:
                name, _, value = line.partition(":")
                headers[name.strip().lower()] = value.strip()
            if headers.get("sec-websocket-accept") != accept_for(key):
                raise WebSocketError("the scale's answer does not match the request")
            return cls(sock, rest)
        except (OSError, WebSocketError):
            sock.close()
            raise

    def _read(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise WebSocketError("the scale closed the connection")
            self._buf += chunk
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _frame(self) -> tuple[bool, int, bytes]:
        b0, b1 = self._read(2)
        fin, opcode = bool(b0 & 0x80), b0 & 0x0F
        if b0 & 0x70:
            raise WebSocketError("the scale used an extension that was not agreed")
        if b1 & 0x80:
            raise WebSocketError("the scale masked its message")  # a server never masks (RFC 6455 §5.1)
        length = b1 & 0x7F
        if length == 126:
            (length,) = struct.unpack("!H", self._read(2))
        elif length == 127:
            (length,) = struct.unpack("!Q", self._read(8))
        if length > MAX_MESSAGE:
            raise WebSocketError("the scale's message is too long")
        return fin, opcode, self._read(length)

    def recv(self) -> tuple[int, bytes]:
        """The next whole message, ``(OP_TEXT or OP_BINARY, payload)``. Pings are answered here."""
        parts: list[bytes] = []
        first = None
        while True:
            fin, opcode, payload = self._frame()
            if opcode == OP_PING:
                self._send(OP_PONG, payload[:125])
                continue
            if opcode == OP_PONG:
                continue
            if opcode == OP_CLOSE:
                try:
                    self._send(OP_CLOSE, payload[:2])
                except OSError:
                    pass
                raise WebSocketError("the scale closed the connection")
            if opcode in (OP_TEXT, OP_BINARY):
                if first is not None:
                    raise WebSocketError("the scale started a message inside another")
                first = opcode
            elif opcode != OP_CONT or first is None:
                raise WebSocketError("the scale sent a frame this client does not know")
            parts.append(payload)
            if sum(len(p) for p in parts) > MAX_MESSAGE:
                raise WebSocketError("the scale's message is too long")
            if fin:
                return first, b"".join(parts)

    def _send(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        n = len(payload)
        if n < 126:
            head = struct.pack("!BB", 0x80 | opcode, 0x80 | n)
        elif n < 65536:
            head = struct.pack("!BBH", 0x80 | opcode, 0x80 | 126, n)
        else:
            head = struct.pack("!BBQ", 0x80 | opcode, 0x80 | 127, n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(head + mask + masked)

    def send(self, opcode: int, payload: bytes) -> None:
        self._send(opcode, payload)

    def send_text(self, text: str) -> None:
        self._send(OP_TEXT, text.encode("utf-8"))

    def send_binary(self, data: bytes) -> None:
        self._send(OP_BINARY, data)

    def settimeout(self, seconds: float) -> None:
        self._sock.settimeout(seconds)

    def close(self) -> None:
        try:
            self._send(OP_CLOSE, struct.pack("!H", 1000))
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass
