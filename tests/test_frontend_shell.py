"""The static frontend shell: CSP-clean markup and scripts, the module layout, the service worker's
shell list, the web app manifest and the committed icons (notes 01 §5.5 and 02 R1–R4, R11).

Server-side PWA behaviour (/sw.js versioning, headers, public paths) is tested with app/pwa.py.
"""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
HEAD, BODY = INDEX.split("</head>", 1)
SCRIPTS = sorted(p for p in STATIC.rglob("*.js") if "vendor" not in p.parts)
C_CDA_ENGINE = STATIC / "js" / "engine" / "ccda_labs.js"
PDF_ENGINE = STATIC / "js" / "engine" / "pdf_pages.js"
C_CDA_PARSE_LINE = "return new root.DOMParser().parseFromString(trustedXml(text), 'application/xml');"


def _png(path: Path) -> tuple[int, int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a PNG"
    assert data[12:16] == b"IHDR"
    width, height, _depth, colour = struct.unpack(">IIBB", data[16:26])
    return width, height, colour


def _tags(html: str, name: str) -> list[str]:
    return re.findall(rf"<{name}\b[^>]*>", html, re.I)


def _local_refs() -> list[str]:
    """Every same-origin file index.html loads (stylesheets, scripts, icons, manifest)."""
    refs = re.findall(r'<(?:script|link)\b[^>]*\b(?:src|href)="([^"]+)"', INDEX)
    return [r for r in refs if not re.match(r"^(?:[a-z]+:|//)", r)]


# --------------------------------------------------------------------------- CSP
def test_index_has_no_inline_script_style_or_handlers() -> None:
    for tag in _tags(INDEX, "script"):
        assert re.search(r"\bsrc=", tag), f"inline script: {tag}"
    assert not re.search(r"<style\b", INDEX, re.I), "inline <style> element"
    assert not re.search(r"\sstyle\s*=", INDEX, re.I), "style attribute in index.html"
    assert not re.search(r"\son[a-z]+\s*=", INDEX, re.I), "inline event handler attribute"
    assert "javascript:" not in INDEX
    assert "data:image" not in INDEX, "data: favicon (img-src has no data:)"


def test_scripts_use_no_html_sinks() -> None:
    """Under `require-trusted-types-for 'script'` these throw; the app builds DOM with KH.h / textContent."""
    sinks = re.compile(r"\.innerHTML\b|\.outerHTML\b|insertAdjacentHTML|document\.write|\beval\s*\(|new\s+Function\s*\(|"
                       r"setAttribute\(\s*['\"](?:style|on\w+)['\"]|createContextualFragment|parseFromString|\.srcdoc\b|"
                       r"set(?:Timeout|Interval)\(\s*['\"`]")
    for path in SCRIPTS:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if path == C_CDA_ENGINE and line.strip() == C_CDA_PARSE_LINE:
                continue  # the one exception: the C-CDA import's XML parse, through its own Trusted Types policy (below)
            assert not sinks.search(line), f"{path.relative_to(ROOT)}:{n}: {line.strip()}"


def test_only_three_files_create_a_trusted_types_policy_each_one_named_and_narrow() -> None:
    owners = [p for p in SCRIPTS if "createPolicy" in p.read_text(encoding="utf-8")]
    assert owners == [C_CDA_ENGINE, PDF_ENGINE, STATIC / "js" / "pwa.js"]
    # kh-xml: the patient-portal file import; its text goes through createHTML only if it is a string with no DOCTYPE or ENTITY
    cdaengine = C_CDA_ENGINE.read_text(encoding="utf-8")
    assert cdaengine.count("createPolicy(") == 1 and "tt.createPolicy('kh-xml'" in cdaengine
    assert "'default'" not in cdaengine and "allow-duplicates" not in cdaengine
    assert "if (typeof s !== 'string' || DTD_RE.test(s)) throw new TypeError('blocked XML');" in cdaengine
    # DOMParser is used by that one file, once, for application/xml, with the policy's output; nowhere else in the app
    assert [p for p in SCRIPTS if "DOMParser" in p.read_text(encoding="utf-8")] == [C_CDA_ENGINE]
    assert cdaengine.count("parseFromString") == 1 and C_CDA_PARSE_LINE in cdaengine
    # kh-pdf: the PDF lab report reader makes pdf.js's Worker; the policy returns its input only when it is the one vendored worker URL
    pdfengine = PDF_ENGINE.read_text(encoding="utf-8")
    assert pdfengine.count("createPolicy(") == 1 and "tt.createPolicy('kh-pdf'" in pdfengine
    assert "'default'" not in pdfengine and "allow-duplicates" not in pdfengine
    assert "createScriptURL: (url) => { if (url === WORKER_URL) return url; throw new TypeError('blocked worker URL'); }," in pdfengine
    assert "const WORKER_URL = '/vendor/pdfjs-dist-6.4.299/pdf.worker.min.mjs';" in pdfengine
    assert "createHTML" not in pdfengine  # a script URL only
    # the Worker constructor is called by that one file, once, with the policy's output; nowhere else in the app
    assert [p for p in SCRIPTS if re.search(r"new\s+(?:root\.)?(?:Shared)?Worker\(", p.read_text(encoding="utf-8"))] == [PDF_ENGINE]
    assert pdfengine.count("new root.Worker(workerUrl(), { type: 'module' })") == 1
    pwa = (STATIC / "js" / "pwa.js").read_text(encoding="utf-8")
    assert pwa.count("createPolicy(") == 1 and "createPolicy('kh-sw'" in pwa
    assert "'default'" not in pwa and "allow-duplicates" not in pwa
    assert "if (url === SW_URL) return url; throw new TypeError" in pwa
    assert "const SW_URL = '/sw.js';" in pwa
    # registered only in the installed app over a secure context, never in the demo / preview
    assert "!MOCK && window.isSecureContext === true && 'serviceWorker' in navigator" in pwa


def test_the_csp_lists_exactly_the_policies_the_code_creates_each_in_the_one_file_its_comment_names() -> None:
    from app import security

    created: dict[str, list[str]] = {}
    for path in SCRIPTS:
        for name in re.findall(r"createPolicy\(\s*'([^']+)'", path.read_text(encoding="utf-8")):
            created.setdefault(name, []).append(path.relative_to(STATIC).as_posix())
    assert created == {"kh-sw": ["js/pwa.js"], "kh-xml": ["js/engine/ccda_labs.js"], "kh-pdf": ["js/engine/pdf_pages.js"]}  # one file each
    listed = next(d for d in security.CSP_DIRECTIVES if d.startswith("trusted-types ")).split()[1:]
    assert listed == ["kh-sw", "kh-xml", "kh-pdf"] and sorted(listed) == sorted(created)
    # the comment above the directive in app/security.py names each policy with its file
    source = (ROOT / "app" / "security.py").read_text(encoding="utf-8")
    comment = source[source.index("# Three named policies"):source.index('"trusted-types kh-sw kh-xml kh-pdf"')]
    for name, files in created.items():
        assert name in comment and files[0].removeprefix("js/") in comment, name
    assert "Never add 'allow-duplicates' or a 'default' policy." in comment
    # nothing else in the CSP was loosened for it: a Worker still needs worker-src 'self', and no blob: or eval anywhere
    directives = {d.split()[0]: d.split()[1:] for d in security.CSP_DIRECTIVES}
    assert directives["worker-src"] == ["'self'"] and directives["script-src"] == ["'self'", "'wasm-unsafe-eval'"]
    assert "blob:" not in directives["worker-src"] + directives["script-src"] + directives["connect-src"]
    assert "'unsafe-eval'" not in security.CONTENT_SECURITY_POLICY


# --------------------------------------------------------------------------- module layout
def test_module_layout_and_load_order() -> None:
    body_scripts = re.findall(r'<script src="([^"]+)"', BODY)
    # the engine twins (pure, no DOM) come first, then core.js
    engines = [s for s in body_scripts if s.startswith("js/engine/")]
    assert body_scripts[: len(engines) + 1] == [*engines, "js/core.js"]
    assert engines[0] == "js/engine/rules.js" and "js/engine/settings.js" in engines
    # targets.js reads the lab tables of kidney_function.js when it loads (M2 targets)
    assert engines.index("js/engine/kidney_function.js") < engines.index("js/engine/targets.js")
    assert body_scripts[-2:] == ["js/pwa.js", "js/main.js"]
    mocks = [s for s in body_scripts if s.startswith("js/mock/")]
    views = [s for s in body_scripts if s.startswith("js/views/")]
    assert mocks[0] == "js/mock/core.js" and mocks[-1] == "js/mock/seed.js"
    assert body_scripts.index(mocks[-1]) < body_scripts.index(views[0])
    assert set(views) >= {f"js/views/{v}.js" for v in ("today", "add", "plan", "trends", "profile", "auth", "settings")}
    assert set(mocks) >= {"js/mock/auth.js", "js/mock/settings.js"}
    assert re.search(r'<script src="js/pwa.js" data-preview="omit"></script>', BODY)
    styles = re.findall(r'<link rel="stylesheet" href="([^"]+)">', HEAD)
    assert styles[0] == "css/base.css" and styles[-1] == "css/touch.css"
    assert re.findall(r'<script src="([^"]+)"', HEAD) == ["theme-init.js"]
    assert not (STATIC / "app.js").exists() and not (STATIC / "style.css").exists()
    for path in SCRIPTS:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(?:import|export)\s", text, re.M), f"{path.name}: plain scripts only (no ES modules)"


def test_every_referenced_file_exists() -> None:
    for ref in _local_refs():
        assert (STATIC / ref.lstrip("/")).is_file(), ref


def test_api_client_marks_writes_and_hands_401_to_auth() -> None:
    core = (STATIC / "js" / "core.js").read_text(encoding="utf-8")
    assert "if (method !== 'GET' && method !== 'HEAD') headers['X-Requested-With'] = KH.brand.csrfHeaderValue;" in core
    # one error path for the server and the demo API (afterError): 401 → sign-in screen,
    # reauth_required → password prompt and one retry, password_change_required, setup_required
    assert "if (err.status === 401 && !opts.quiet401)" in core and "KH.auth.onUnauthorized(err)" in core
    assert "data.reauth_required && !opts.retried" in core and "KH.auth.reauth(err)" in core
    assert "return retry({ ...opts, retried: true });" in core
    assert "data.password_change_required" in core and "data.setup_required" in core
    assert core.count("return afterError(") >= 3  # fetch, demo API and download all use it


# --------------------------------------------------------------------------- PWA head, service worker, manifest, icons
def test_a_sheet_never_pulls_the_cursor_out_of_a_field_being_typed_in() -> None:
    """openDialog() gives the sheet's first field focus 30 ms after opening, only if focus has not moved since:
    typing that starts sooner (a fast person, an assistive tool, a test harness) stays where it is."""
    core = (STATIC / "js" / "core.js").read_text(encoding="utf-8")
    body = core[core.index("function openDialog("):]
    body = body[:body.index("\n  }\n")]
    assert "const opened = document.activeElement;" in body
    assert "if (now === opened || now === dlg || !dlg.contains(now)) target.focus({ preventScroll: true });" in body
    assert body.index("showModal()") < body.index("const opened = document.activeElement;")


def test_head_has_the_install_tags_and_not_the_deprecated_ones() -> None:
    assert '<link rel="manifest" href="/manifest.webmanifest" crossorigin="use-credentials">' in HEAD
    assert '<link rel="icon" href="/icons/icon.svg" type="image/svg+xml">' in HEAD
    assert '<link rel="icon" href="/icons/icon-192.png" sizes="192x192" type="image/png">' in HEAD
    assert '<link rel="apple-touch-icon" href="/apple-touch-icon.png">' in HEAD
    assert '<meta name="apple-mobile-web-app-title" content="Kidney Log">' in HEAD
    assert len(re.findall(r'<meta name="theme-color"', HEAD)) == 2
    assert "viewport-fit=cover" in HEAD
    for deprecated in ("apple-mobile-web-app-capable", "mobile-web-app-capable", "apple-mobile-web-app-status-bar-style", "apple-touch-startup-image"):
        assert deprecated not in HEAD


def test_service_worker_template_caches_exactly_the_shell() -> None:
    sw = (STATIC / "sw.js").read_text(encoding="utf-8")
    assert "const VERSION = '__VERSION__';" in sw
    m = re.search(r"const SHELL_URLS = (\[.*?\]);", sw, re.S)
    assert m, "SHELL_URLS not found"
    shell = json.loads(m.group(1).replace("'", '"').replace(",\n]", "\n]"))
    expected = {"/"} | {"/" + r.lstrip("/") for r in _local_refs()}  # the page and everything it loads
    # and the drawings of Make it, which js/views/make.js names in code (design note 40)
    expected |= {f"/img/make/{p.name}" for p in (STATIC / "img" / "make").glob("*.svg")}
    assert set(shell) == expected
    assert len(shell) == len(set(shell))
    for url in shell:
        assert url == "/" or (STATIC / url.lstrip("/")).is_file(), url
    # personal data never enters Cache Storage; navigations elsewhere are not answered with the shell
    assert "url.pathname.startsWith('/api/') || url.pathname === '/healthz') return;" in sw
    assert "req.method !== 'GET'" in sw and "url.origin !== self.location.origin" in sw
    assert "if (url.pathname !== '/' && url.pathname !== '/index.html') return;" in sw
    assert "url.searchParams.has('reauth')" in sw
    # an update waits for the person's Reload: skipWaiting only on the page's SKIP_WAITING message
    assert sw.count("self.skipWaiting()") == 1 and "if (event.data === 'SKIP_WAITING') self.skipWaiting();" in sw
    # and only from this app's own pages: the message handler checks the sender's origin first
    handler = sw[sw.index("addEventListener('message'"):]
    assert handler.index("event.origin !== self.location.origin") < handler.index("self.skipWaiting()")


def test_manifest() -> None:
    m = json.loads((STATIC / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert m["id"] == m["start_url"] == m["scope"] == "/"
    assert m["display"] == "standalone"
    assert m["name"] == "Kidney Diet Log" and m["short_name"] == "Kidney Log"
    assert m["theme_color"] == m["background_color"] == "#f4f5f7"
    by_purpose: dict[str, set[int]] = {}
    for icon in m["icons"]:
        path = STATIC / icon["src"].lstrip("/")
        assert path.is_file(), icon["src"]
        if icon["type"] == "image/png":
            size = int(icon["sizes"].split("x")[0])
            assert icon["sizes"] == f"{size}x{size}"
            width, height, colour = _png(path)
            assert (width, height) == (size, size), icon["src"]
            if icon["purpose"] == "maskable":
                assert colour == 2, f"{icon['src']}: a maskable icon must be opaque RGB"
            by_purpose.setdefault(icon["purpose"], set()).add(size)
    assert by_purpose == {"any": {192, 512}, "maskable": {192, 512}}
    for shortcut in m["shortcuts"]:
        assert shortcut["url"] in ("/#add", "/#plan", "/#kitchen")


def test_apple_touch_icon_is_opaque_180() -> None:
    assert _png(STATIC / "apple-touch-icon.png") == (180, 180, 2)


def test_icon_sources_and_build_script_agree() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_icons", ROOT / "scripts" / "build_icons.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)  # importing needs no Playwright; only render() does
    assert module.check() == []
    for src in ("icon.svg", "icon-maskable.svg"):
        svg = (STATIC / "icons" / src).read_text(encoding="utf-8")
        assert svg.startswith("<svg") and "#2e7d32" in svg
    assert "playwright==" in (ROOT / "requirements-tools.txt").read_text(encoding="utf-8")
    for dev in ("requirements-dev.in", "requirements-dev.lock"):
        assert "playwright" not in (ROOT / dev).read_text(encoding="utf-8").lower()


def test_the_toast_never_blocks_a_tap() -> None:
    # The toast is a short message (role=status, text only, no buttons). Shown for up to 6 s at the bottom of the screen,
    # it must not take taps from what is under it, such as the offline conflict card's "Keep the saved one" / "Use mine".
    css = re.sub(r"/\*.*?\*/", "", (STATIC / "css" / "base.css").read_text(encoding="utf-8"), flags=re.S)
    rules = {m.group(1).strip(): m.group(2) for m in re.finditer(r"([^{}]+)\{([^}]*)\}", css)}
    assert "pointer-events: none" in rules[".toast"]
    assert all("pointer-events: auto" not in body for sel, body in rules.items() if ".toast" in sel and "update-toast" not in sel)
    assert re.search(r'<div id="toast" class="toast" role="status"', INDEX, re.IGNORECASE)

