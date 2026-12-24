"""The app on Android and other browsers: a Bluetooth scale of the browser's own, recipes shared from other apps, and installing."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"


def _js(name: str) -> str:
    return (STATIC / "js" / name).read_text(encoding="utf-8")


def test_the_browser_scale_against_a_pretend_one():
    done = subprocess.run(["node", "--test", str(ROOT / "tests/js/web_scale.test.mjs")], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout[-3000:]


def test_the_page_loads_it_and_asks_it_first():
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    assert index.index("js/engine/scale.js") < index.index("js/web_scale.js") < index.index("js/views/scale.js")
    assert "'/js/web_scale.js'" in (STATIC / "sw.js").read_text(encoding="utf-8")
    assert "KH.webScale.handle(method, path" in _js("core.js")
    # Only a request that this browser's scale answers stays here; the rest still goes to the server.
    assert "toServer: true" in _js("core.js")


def test_a_shared_recipe_is_filled_in_but_not_read():
    """Any web page can make a link with these words in it, so the person taps before a page is fetched."""
    manifest = json.loads((STATIC / "manifest.webmanifest").read_text(encoding="utf-8"))
    target = manifest["share_target"]
    assert target["action"] == "/" and target["method"] == "GET"
    pwa = _js("pwa.js")
    for name in target["params"].values():
        assert f"'{name}'" in pwa
    assert "open({ shared })" in pwa
    view = _js("views/recipe_import.js")
    block = view[view.index("if (shared) {"):view.index("(st.info.search ? $('#ri-find')")]
    assert "readPage(" not in block and "$('#ri-url').value = shared" in block
