"""The SSRF-checked transport for the server's own outbound calls (USDA, Open Food Facts)."""
from __future__ import annotations

import gzip

import httpx2
import pytest

from app import egress
from app.egress import BlockedAddress, CheckedTransport, classify_address


@pytest.mark.parametrize("address, expected", [
    ("8.8.8.8", "global"), ("2606:4700::1111", "global"), ("::ffff:8.8.8.8", "global"),
    ("10.0.0.1", "private"), ("172.16.5.4", "private"), ("192.168.1.10", "private"), ("127.0.0.1", "private"),
    ("::1", "private"), ("100.64.0.1", "private"), ("fd12:3456::1", "private"), ("::ffff:127.0.0.1", "private"),
    ("169.254.169.254", "denied"), ("169.254.170.2", "denied"), ("fd00:ec2::254", "denied"), ("100.100.100.200", "denied"),
    ("169.254.1.2", "denied"), ("fe80::1", "denied"), ("0.0.0.0", "denied"), ("0.1.2.3", "denied"), ("::", "denied"),
    ("224.0.0.1", "denied"), ("ff02::1", "denied"), ("255.255.255.255", "denied"), ("240.0.0.1", "denied"),
    # IPv4 carried inside IPv6 forms that ipaddress calls global (note 04 R5)
    ("::ffff:169.254.169.254", "denied"), ("64:ff9b::a9fe:a9fe", "denied"), ("64:ff9b:1::a9fe:a9fe", "denied"),
    ("::a9fe:a9fe", "denied"), ("2002:a9fe:a9fe::1", "denied"), ("64:ff9b::a00:1", "private"),
])
def test_classify(address: str, expected: str) -> None:
    assert classify_address(address) == expected


def test_kubernetes_api_address_is_denied(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.96.0.1")
    assert classify_address("10.96.0.1") == "denied"
    assert classify_address("10.96.0.2") == "private"


class Capture(httpx2.BaseTransport):
    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return httpx2.Response(200, json={"ok": True})


def transport(addresses: list[str], **kwargs) -> tuple[CheckedTransport, Capture]:
    capture = Capture()
    return CheckedTransport(resolver=lambda host, port: addresses, direct=capture, use_env_proxy=False, **kwargs), capture


def test_connects_to_the_checked_address_with_the_original_host_and_sni() -> None:
    t, capture = transport(["2606:4700::6810:1"])
    with httpx2.Client(transport=t) as client:
        assert client.get("https://world.openfoodfacts.org/api/v3.4/product/1?fields=a").status_code == 200
    sent = capture.requests[0]
    assert sent.url.host == "2606:4700::6810:1" and sent.url.path == "/api/v3.4/product/1"
    assert sent.headers["Host"] == "world.openfoodfacts.org"
    assert sent.extensions["sni_hostname"] == "world.openfoodfacts.org"


def test_an_internationalised_host_is_resolved_and_pinned_by_its_ascii_form() -> None:
    asked: list[str] = []
    capture = Capture()
    t = CheckedTransport(resolver=lambda host, port: asked.append(host) or ["93.184.215.14"], direct=capture, use_env_proxy=False)
    with httpx2.Client(transport=t) as client:
        assert client.get("https://bücher.example/api").status_code == 200
    assert asked == ["xn--bcher-kva.example"]
    sent = capture.requests[0]
    assert sent.headers["Host"] == "xn--bcher-kva.example" and sent.extensions["sni_hostname"] == "xn--bcher-kva.example"


@pytest.mark.parametrize("addresses", [["10.0.0.5"], ["127.0.0.1"], ["169.254.169.254"], ["8.8.8.8", "192.168.0.1"], ["8.8.8.8", "::ffff:169.254.169.254"]])
def test_every_resolved_address_must_be_allowed(addresses: list[str]) -> None:
    t, capture = transport(addresses)
    with httpx2.Client(transport=t) as client, pytest.raises(BlockedAddress):
        client.get("https://world.openfoodfacts.org/")
    assert capture.requests == []


def test_private_addresses_only_for_an_operator_configured_host() -> None:
    t, capture = transport(["192.168.1.20"], allow_private=True)
    with httpx2.Client(transport=t) as client:
        client.get("https://off.lan/api")
    assert capture.requests[0].url.host == "192.168.1.20"
    t, capture = transport(["169.254.169.254"], allow_private=True)
    with httpx2.Client(transport=t) as client, pytest.raises(BlockedAddress):
        client.get("https://off.lan/api")


def test_dns_failure_and_garbage() -> None:
    def fail(host: str, port: int) -> list[str]:
        raise OSError("no such host")

    for resolver in (fail, lambda h, p: [], lambda h, p: ["not-an-ip"]):
        t = CheckedTransport(resolver=resolver, direct=Capture(), use_env_proxy=False)
        with httpx2.Client(transport=t) as client, pytest.raises(BlockedAddress) as info:
            client.get("https://world.openfoodfacts.org/")
        assert str(info.value).startswith("dns_failed")


def test_only_http_and_https() -> None:
    t, _ = transport(["8.8.8.8"])
    with pytest.raises(BlockedAddress):
        t.handle_request(httpx2.Request("GET", "ftp://example.org/x"))


def clear_proxy_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.upper(), raising=False)


def test_env_proxy_is_used_when_the_operator_set_one(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_proxy_env(monkeypatch)
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.internal:3128")
    monkeypatch.setenv("NO_PROXY", "localhost")
    used: list[str] = []
    capture = Capture()

    def proxied(proxy: str) -> httpx2.BaseTransport:
        used.append(proxy)
        return capture

    t = CheckedTransport(resolver=lambda h, p: ["10.0.0.1"], direct=Capture(), proxied=proxied)
    with httpx2.Client(transport=t) as client:
        client.get("https://world.openfoodfacts.org/x")
    assert used == ["http://proxy.internal:3128"]
    assert capture.requests[0].url.host == "world.openfoodfacts.org"  # the proxy resolves the name
    with httpx2.Client(transport=t) as client, pytest.raises(BlockedAddress):
        client.get("https://localhost/x")  # NO_PROXY: direct, and 10.0.0.1 is private


def test_no_proxy_means_a_direct_checked_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_proxy_env(monkeypatch)
    capture = Capture()
    t = CheckedTransport(resolver=lambda h, p: ["8.8.4.4"], direct=capture, proxied=lambda p: pytest.fail("no proxy expected"))
    with httpx2.Client(transport=t) as client:
        client.get("https://api.nal.usda.gov/fdc/v1/foods/search?query=1")
    assert capture.requests[0].url.host == "8.8.4.4"


def test_read_capped_counts_decoded_bytes() -> None:
    body = b"a" * 300_000
    compressed = gzip.compress(body)

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers={"Content-Encoding": "gzip"}, content=compressed)

    with httpx2.Client(transport=httpx2.MockTransport(handler)) as client:
        with client.stream("GET", "https://x.org/") as response:
            assert egress.read_capped(response, 400_000) == body
        with client.stream("GET", "https://x.org/") as response, pytest.raises(egress.ResponseTooLarge):
            egress.read_capped(response, 100_000)


def test_every_outbound_client_in_the_app_uses_a_checked_transport() -> None:
    """CLAUDE.md "Security": outbound HTTP goes through the SSRF-checked transport. Every ``httpx2.Client`` /
    ``AsyncClient`` the app builds passes ``transport=`` (``egress.CheckedTransport`` for fixed hosts, the AI
    layer's ``PinnedTransport`` for providers); no other HTTP client or raw socket is used, except the container
    healthcheck, which talks to this server on loopback with proxies switched off."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "app"
    clients, other = [], []
    for path in sorted(root.rglob("*.py")):
        rel = str(path.relative_to(root))
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"httpx2\.(?:Async)?Client\(", text):
            depth, end = 0, match.end() - 1
            for end in range(match.end() - 1, len(text)):
                depth += {"(": 1, ")": -1}.get(text[end], 0)
                if depth == 0:
                    break
            call = text[match.start(): end + 1]
            clients.append(rel)
            assert "transport=" in call, f"{rel}: {call[:120]} has no checked transport"
        for pattern in (r"\burllib\.request\b", r"\bhttp\.client\b", r"\bsocket\.(?:socket|create_connection)\(",
                        r"^\s*import (?:requests|aiohttp|urllib3)\b"):
            if re.search(pattern, text, re.M):
                other.append(rel)
    assert sorted(set(clients)) == ["ai/transport.py", "auth/oidc.py", "auth/policy.py", "devices/whoop.py", "devices/withings.py", "foods.py",
                                    "github_issues.py", "instacart.py", "list_sync/apps.py", "off.py", "off_send.py", "recipe_import/fetch.py",
                                    "recipe_import/search.py", "webpush.py"], clients
    assert sorted(set(other)) == ["egress.py", "healthcheck.py"], other  # proxy settings lookup; loopback probe


def test_an_address_written_in_the_link_is_checked_before_a_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    """The proxy resolves names, so a private or cloud-internal address typed into the link is refused here first
    (security review of 0.19)."""
    clear_proxy_env(monkeypatch)
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.internal:3128")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.internal:3128")
    capture = Capture()
    t = CheckedTransport(resolver=lambda h, p: pytest.fail("the proxy resolves"), direct=Capture(), proxied=lambda p: capture)
    with httpx2.Client(transport=t) as client:
        for url in ("http://169.254.169.254/latest/meta-data", "https://10.0.0.5/x", "https://[::ffff:192.168.1.2]/x",
                    "https://127.0.0.1/x"):
            with pytest.raises(BlockedAddress):
                client.get(url)
        assert client.get("https://8.8.8.8/x").status_code == 200  # a public address still goes to the proxy
    assert [str(r.url.host) for r in capture.requests] == ["8.8.8.8"]
    private_ok = CheckedTransport(allow_private=True, direct=Capture(), proxied=lambda p: capture)
    with httpx2.Client(transport=private_ok) as client:
        assert client.get("https://10.0.0.5/x").status_code == 200
        with pytest.raises(BlockedAddress):
            client.get("http://169.254.169.254/x")  # denied stays denied


def test_run_with_deadline_stops_waiting_at_the_deadline() -> None:
    import threading
    import time

    release = threading.Event()
    started = time.monotonic()
    with pytest.raises(egress.DeadlineExceeded):
        egress.run_with_deadline("test-deadline", lambda: release.wait(10), 0.2)
    assert time.monotonic() - started < 2
    release.set()
    assert egress.run_with_deadline("test-deadline", lambda: 42, 5) == 42
    with pytest.raises(ZeroDivisionError):
        egress.run_with_deadline("test-deadline", lambda: 1 / 0, 5)
