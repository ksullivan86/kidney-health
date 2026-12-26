"""Server side of the installable app (note 02 R4, R6): /sw.js, content types, cache headers, public paths."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from app import pwa
from app.config import Settings
from app.main import create_app

from conftest import ADMIN_PASSWORD, ADMIN_USERNAME, DAY, TestClient, sign_in

SW_TEMPLATE = "const VERSION = '__VERSION__';\nconst SHELL = `kdl-shell-${VERSION}`;\nself.addEventListener('fetch', () => {});\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def make_static(root: Path) -> Path:
    static = root / "static"
    (static / "icons").mkdir(parents=True)
    (static / "js").mkdir()
    (static / "vendor").mkdir()
    (static / "index.html").write_text("<!doctype html><title>Kidney</title><script src=/js/app.js></script>", encoding="utf-8")
    (static / "sw.js").write_text(SW_TEMPLATE, encoding="utf-8")
    (static / "manifest.webmanifest").write_text('{"id": "/", "start_url": "/", "display": "standalone"}', encoding="utf-8")
    (static / "icons" / "icon-192.png").write_bytes(PNG)
    (static / "icons" / "icon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    (static / "apple-touch-icon.png").write_bytes(PNG)
    (static / "js" / "app.js").write_text("'use strict';\n" + "// padding\n" * 300, encoding="utf-8")
    (static / "vendor" / "zxing_reader.wasm").write_bytes(b"\x00asm\x01\x00\x00\x00")
    return static


@pytest.fixture
def static(tmp_path: Path) -> Path:
    return make_static(tmp_path)


def app_client(tmp_path: Path, foods_json: Path, static: Path, **kw) -> TestClient:
    kw.setdefault("admin_username", ADMIN_USERNAME)
    kw.setdefault("admin_password", ADMIN_PASSWORD)
    return TestClient(create_app(Settings(data_dir=tmp_path / "data", foods_json=foods_json, static_dir=static, **kw)))


def test_service_worker_is_versioned_and_not_cached(tmp_path, foods_json, static):
    with app_client(tmp_path, foods_json, static) as c:
        r = c.get("/sw.js")
        assert r.status_code == 200
        assert r.headers["content-type"] == "text/javascript; charset=utf-8"
        assert r.headers["cache-control"] == "no-cache"
        assert "content-security-policy" in r.headers
        version = re.search(r"const VERSION = '([0-9a-f]+)';", r.text).group(1)
        assert len(version) == 12 and version == pwa.shell_version(static)
        assert "__VERSION__" not in r.text
        assert c.app.state.pwa.version == version


def test_version_changes_when_a_shell_file_changes(tmp_path, foods_json, static):
    first = pwa.shell_version(static)
    assert pwa.shell_version(static) == first  # deterministic
    (static / "js" / "app.js").write_text("'use strict'; // release 2\n", encoding="utf-8")
    second = pwa.shell_version(static)
    assert second != first
    (static / "css").mkdir()
    (static / "css" / "base.css").write_text("body{}", encoding="utf-8")
    assert pwa.shell_version(static) not in (first, second)
    (static / ".DS_Store").write_bytes(b"junk")  # hidden files do not count
    third = pwa.shell_version(static)
    (static / ".DS_Store").write_bytes(b"other junk")
    assert pwa.shell_version(static) == third
    with app_client(tmp_path, foods_json, static) as c:
        assert f"'{third}'" in c.get("/sw.js").text


def test_kill_switch(tmp_path, foods_json, static):
    with app_client(tmp_path, foods_json, static, pwa_enabled=False) as c:
        r = c.get("/sw.js")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
        assert "registration.unregister()" in r.text and "caches.delete" in r.text
        assert "__VERSION__" not in r.text and "fetch" not in r.text


def test_missing_template_is_404(tmp_path, foods_json, static):
    (static / "sw.js").unlink()
    with app_client(tmp_path, foods_json, static) as c:
        assert c.get("/sw.js").status_code == 404


def test_static_content_types_and_cache_headers(tmp_path, foods_json, static):
    with app_client(tmp_path, foods_json, static) as c:
        r = c.get("/manifest.webmanifest")
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/manifest+json"
        assert r.headers["cache-control"] == "no-cache"
        for path, kind in (("/icons/icon-192.png", "image/png"), ("/apple-touch-icon.png", "image/png"),
                           ("/icons/icon.svg", "image/svg+xml"), ("/vendor/zxing_reader.wasm", "application/wasm")):
            r = c.get(path)
            assert r.status_code == 200, path
            assert r.headers["content-type"].startswith(kind), path
            assert r.headers["cache-control"] == "public, max-age=604800", path
        r = c.get("/")
        assert r.headers["cache-control"] == "no-cache" and r.headers["content-type"].startswith("text/html")
        r = c.get("/js/app.js")
        assert r.headers["content-type"] == "text/javascript; charset=utf-8" and r.headers["cache-control"] == "no-cache"
        # revalidation keeps the headers
        etag = r.headers["etag"]
        r = c.get("/js/app.js", headers={"If-None-Match": etag})
        assert r.status_code == 304 and r.headers["cache-control"] == "no-cache"
        assert c.get("/api/profile").headers["cache-control"] == "no-store"


def test_pwa_paths_and_the_shell_are_public_but_the_api_needs_a_session(tmp_path, foods_json, static):
    """v0.3: static files carry no data, so the shell, manifest, icons and /sw.js load before sign-in
    (iOS fetches the icon at install time); every /api route but the public auth ones needs a session."""
    with app_client(tmp_path, foods_json, static) as c:
        for path in ("/sw.js", "/manifest.webmanifest", "/icons/icon-192.png", "/apple-touch-icon.png", "/healthz", "/", "/js/app.js"):
            assert c.get(path).status_code == 200, path
        assert c.get("/api/profile").status_code == 401
        assert c.get("/api/auth/status").status_code == 200
        assert c.get("/sw.js", headers={"Host": "evil.example"}).status_code == 400


def test_is_public_path():
    assert pwa.is_public_path("/sw.js") and pwa.is_public_path("/icons/x.png") and pwa.is_public_path("/healthz")
    assert not pwa.is_public_path("/") and not pwa.is_public_path("/api/profile") and not pwa.is_public_path("/iconsX")


def test_static_is_gzipped_but_api_is_not(tmp_path, foods_json, static):
    with app_client(tmp_path, foods_json, static) as c:
        sign_in(c)
        r = c.get("/js/app.js", headers={"Accept-Encoding": "gzip"})
        assert r.headers.get("content-encoding") == "gzip"
        assert r.text.startswith("'use strict'")  # the client decodes it
        r = c.get("/api/log/range", params={"start": "2026-01-01", "end": DAY}, headers={"Accept-Encoding": "gzip"})
        assert r.status_code == 200 and len(r.content) > 1024
        assert "content-encoding" not in r.headers


def test_real_static_dir_template_if_present(client):
    """When the frontend ships app/static/sw.js, the served worker carries a real version."""
    template = Path(pwa.__file__).resolve().parent / "static" / "sw.js"
    r = client.get("/sw.js")
    if not template.exists():
        assert r.status_code == 404
        return
    assert r.status_code == 200 and "__VERSION__" not in r.text
    assert client.app.state.pwa.version in r.text



def test_every_api_response_names_the_shell_version(tmp_path, foods_json, static):
    """Note 02 §5/§6 item 9: X-KDL-Version (the /sw.js hash) on /api answers, errors and sign-in
    refusals included, so a page running an older cached shell can ask for the update; not on the
    shell, the worker or the health check."""
    with app_client(tmp_path, foods_json, static) as c:
        version = c.app.state.pwa.version
        assert c.get("/api/profile").headers["x-kdl-version"] == version  # 401
        assert c.get("/api/auth/status").headers["x-kdl-version"] == version
        sign_in(c)
        assert c.get("/api/profile").headers["x-kdl-version"] == version
        assert c.get("/api/foods/999999").headers["x-kdl-version"] == version  # 404
        r = c.post("/api/log", json={"date": "not a date"})
        assert r.status_code == 400 and r.headers["x-kdl-version"] == version
        assert c.get("/api/nope").headers["x-kdl-version"] == version
        for path in ("/", "/sw.js", "/healthz", "/js/app.js", "/manifest.webmanifest"):
            assert "x-kdl-version" not in c.get(path).headers, path
        assert c.get("/sw.js").text.count(version) == 1  # the same value the cached shell's worker carries


PWA_HARNESS = r"""
const fs = require('fs'); const vm = require('vm');
const src = fs.readFileSync(process.argv[2], 'utf8');
const updates = []; const posted = []; const swListeners = {};
const registration = { waiting: null, addEventListener() {}, update() { updates.push(Date.now()); return Promise.resolve(); } };
const controller = { postMessage(m) { posted.push(m); } };
const serviceWorker = {
  controller, ready: new Promise(() => {}),
  addEventListener(type, fn) { (swListeners[type] = swListeners[type] || []).push(fn); },
  startMessages() {}, register: async () => registration,
};
const el = () => ({ hidden: true, append() {}, addEventListener() {} });
const window = { isSecureContext: true, matchMedia: () => ({ matches: false }), addEventListener() {}, trustedTypes: undefined };
const ctx = {
  window, navigator: { serviceWorker, userAgent: 'node', maxTouchPoints: 0 }, document: { addEventListener() {} },
  console, setTimeout, setInterval: () => 0, Date, Promise,
};
window.KH = { h: () => el(), $: () => null, clear() {}, flags: { MOCK: false } };
ctx.KH = window.KH;
vm.createContext(ctx);
vm.runInContext(src, ctx);
(async () => {
  const KH = window.KH;
  await KH.pwa.register();
  const out = { asked: posted.slice() };
  out.beforeKnown = KH.pwa.versionSeen('bbbbbbbbbbbb');  // the shell's version is not known yet: nothing
  for (const fn of swListeners.message || []) fn({ data: { type: 'kdl-version', version: 'aaaaaaaaaaaa' } });
  out.same = KH.pwa.versionSeen('aaaaaaaaaaaa');
  out.missing = KH.pwa.versionSeen(null);
  out.newer = KH.pwa.versionSeen('bbbbbbbbbbbb');
  out.again = KH.pwa.versionSeen('bbbbbbbbbbbb');      // asked once per server version
  out.updates = updates.length;
  console.log(JSON.stringify(out));
})();
"""


QUIET_HARNESS = r"""
const fs = require('fs'); const vm = require('vm');
const src = fs.readFileSync(process.argv[2], 'utf8');
async function page({ press = [], hidden = false, last = null, dialog = false } = {}) {
  const posted = []; const winL = {}; const docL = {}; const store = {}; if (last != null) store['kdl-quiet-update'] = String(last);
  const bar = { hidden: true }; const btn = {};
  const registration = { waiting: null, addEventListener(t, f) { this.f = f; }, update: async () => {} };
  const worker = { state: 'installed', addEventListener(t, f) { this.f = f; }, postMessage(m) { posted.push(m); } };
  const serviceWorker = { controller: { postMessage() {} }, ready: new Promise(() => {}), addEventListener() {}, startMessages() {}, register: async () => registration };
  const window = { isSecureContext: true, matchMedia: () => ({ matches: false }), location: { reload() {} },
    addEventListener(t, f) { (winL[t] = winL[t] || []).push(f); } };
  const document = { visibilityState: 'visible', addEventListener(t, f) { docL[t] = f; }, querySelector: () => (dialog ? {} : null) };
  const sessionStorage = { getItem: (k) => store[k] ?? null, setItem(k, v) { store[k] = v; } };
  const el = () => ({ hidden: true, append() {}, addEventListener() {} });
  window.KH = { h: el, $: (s) => (s === '#update-toast' ? bar : s === '#update-reload' ? btn : null), clear() {}, flags: { MOCK: false } };
  const ctx = vm.createContext({ window, KH: window.KH, navigator: { serviceWorker, userAgent: 'node', maxTouchPoints: 0 }, document, sessionStorage, console,
    setTimeout, setInterval: () => 0, Date, Promise });
  vm.runInContext(src, ctx);
  await window.KH.pwa.register();
  for (const t of press) for (const f of winL[t] || []) f({});
  registration.installing = worker; registration.f(); worker.f();
  const first = posted.slice(), shown = !bar.hidden;
  if (hidden) { document.visibilityState = 'hidden'; docL.visibilitychange(); }
  return [first.length, shown, posted.length];
}
(async () => console.log(JSON.stringify({
  untouched: await page(), tapped: await page({ press: ['pointerdown'] }), left: await page({ press: ['pointerdown'], hidden: true }),
  typed: await page({ press: ['keydown', 'input'], hidden: true }), dialog: await page({ dialog: true, hidden: true }), again: await page({ last: Date.now() }),
})))();
"""


def test_an_update_reloads_an_untouched_page_and_never_one_with_typing(tmp_path):
    """A page nobody used, or one left in the background with nothing typed, takes the update by itself, at most once in ten minutes.
    Typing or an open dialog leaves it to the Reload button. [reloads at once, button shown, reloads after the page is left]"""
    import json
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    harness = tmp_path / "quiet.js"
    harness.write_text(QUIET_HARNESS, encoding="utf-8")
    done = subprocess.run([node, str(harness), str(Path(pwa.__file__).resolve().parent / "static" / "js" / "pwa.js")], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {"untouched": [1, False, 1], "tapped": [0, True, 0], "left": [0, True, 1], "typed": [0, True, 0],
                                       "dialog": [0, True, 0], "again": [0, True, 0]}


def test_a_newer_server_under_a_cached_shell_asks_the_worker_for_the_update(tmp_path):
    """The client half of X-KDL-Version: the page learns its shell's version from the controlling worker
    and, when an API answer names another one, fetches the new worker at once (its install shows the
    "Update ready · Reload" toast). Checked once in real Chromium for the v0.3.0 review: page on server A's
    cached shell, server B started, one API call, the toast, Reload → shell B; with the previous client
    code no toast appeared within 20 s."""
    import json
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        pytest.fail("node is required for the JavaScript checks (Node 18+)")
    static = Path(pwa.__file__).resolve().parent / "static"
    harness = tmp_path / "pwa_harness.js"
    harness.write_text(PWA_HARNESS, encoding="utf-8")
    run = subprocess.run([node, str(harness), str(static / "js" / "pwa.js")], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout.strip().splitlines()[-1])
    assert out["asked"] == ["VERSION"]
    assert out["beforeKnown"] is False and out["same"] is False and out["missing"] is False
    assert out["newer"] is True and out["again"] is False and out["updates"] == 1
    # The wiring on the other two sides: every KH.api answer is passed on, and the worker answers 'VERSION'.
    core = (static / "js" / "core.js").read_text(encoding="utf-8")
    assert "KH.pwa.versionSeen(res.headers.get(KH.brand.versionHeader))" in core
    sw = (static / "sw.js").read_text(encoding="utf-8")
    assert "event.data === 'VERSION'" in sw and "type: 'kdl-version', version: VERSION" in sw
