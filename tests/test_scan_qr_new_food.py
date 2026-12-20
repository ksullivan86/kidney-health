"""The scanner reads QR codes that carry a product number, looks a read code up at once, has a clear way out of the
camera, and "Quick add" is called "New food" with the kitchen scale (owner, 2026-12-19)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
SCAN = (STATIC / "js" / "scan.js").read_text(encoding="utf-8")
SCALE = (STATIC / "js" / "views" / "scale.js").read_text(encoding="utf-8")
SWIFT = (ROOT / "ios" / "KidneyHealth" / "Phone" / "BarcodeScanner.swift").read_text(encoding="utf-8")

CASES = {
    "0123456789012": "0123456789012",
    " 96385074 ": "96385074",
    "https://id.gs1.org/01/09506000134352/10/ABC?linkType=all": "09506000134352",
    "HTTPS://example.com/products/01/9506000134352": "9506000134352",
    "https://example.com/01/09506000134352#x": "09506000134352",
    "(01)09506000134352(17)251231": "09506000134352",
    "0109506000134352172512311": "09506000134352",
    "]d20109506000134352": "09506000134352",
    "https://example.com/a": None,
    "https://example.com/?next=/01/09506000134352": None,  # only the path counts
    "https://example.com/001/12345678": None,
    "https://example.com/01/1234567": None,
    "javascript:alert(1)//01/09506000134352": None,
    "hello": None,
    "": None,
    "123": None,
}


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_product_number_is_taken_out_of_what_was_scanned():
    script = (
        "globalThis.window = globalThis; require(process.argv[1]);"
        "const cases = JSON.parse(process.argv[2]);"
        "console.log(JSON.stringify(cases.map((k) => KH.gtin.fromScan(k))));"
    )
    out = subprocess.run(["node", "-e", script, str(STATIC / "js" / "engine" / "gtin.js"), json.dumps(list(CASES))],
                         capture_output=True, text=True, check=True, timeout=60)
    assert json.loads(out.stdout) == list(CASES.values())


def test_the_scanner_reads_qr_codes_and_never_opens_a_link():
    assert "const CARRIER_FORMATS = ['qr_code', 'data_matrix'];" in SCAN
    assert "KH.gtin.fromScan(b && b.rawValue)" in SCAN and "KH.gtin.fromScan(answer.code)" in SCAN
    for opener in ("window.open(", "location.href =", "location.assign(", "fetch(raw", "fetch(answer"):
        assert opener not in SCAN, opener
    assert ".qr, .dataMatrix" in SWIFT and 'case .qr: "qr_code"' in SWIFT
    for word in ("URLSession", "UIApplication.shared.open", "openURL"):
        assert word not in SWIFT, word


def test_a_code_read_by_the_iphone_scanner_is_looked_up_at_once_and_says_so():
    native = SCAN[SCAN.index("async function scanNatively()"):SCAN.index("$('#scan-camera').addEventListener")]
    assert "say(`Read ${code}. Looking it up…`);" in native and "await lookup(code," in native
    assert "has no product number in it" in native


def test_the_camera_has_a_clear_way_out_and_looks_like_a_scanner():
    view = INDEX[INDEX.index('id="scan-viewfinder"'):INDEX.index('id="scan-camera-row"')]
    assert 'id="scan-camera-x" aria-label="Close the camera and use a saved photo"' in view and 'class="scan-line"' in view
    assert "$('#scan-camera-x').addEventListener('click'" in SCAN
    assert 'id="scan-photo-h">Use a saved photo<' in INDEX
    assert "systemItem: .close" in SWIFT and "overlayContainerView.addSubview" in SWIFT
    assert "isUserInteractionEnabled = false" in SWIFT, "the overlay must not swallow taps"
    css = (STATIC / "css" / "device.css").read_text(encoding="utf-8")
    assert "prefers-reduced-motion: reduce) { .scan-line { animation: none; } }" in css


def test_quick_add_is_called_new_food_and_can_use_the_kitchen_scale():
    assert "Quick add" not in INDEX
    assert '<h2 id="sheet-quick-title" class="sheet-title">New food</h2>' in INDEX
    assert "Not in the list? Add it from its label." in INDEX
    assert 'id="q-scale-open" hidden>Use the kitchen scale<' in INDEX
    for id_ in ("q-scale", "q-scale-weight", "q-scale-status", "q-scale-tare", "q-scale-take", "q-scale-done"):
        assert f'id="{id_}"' in INDEX, id_
    assert 'id="q-scale-status" role="status" aria-live="polite"' in INDEX
    assert "prefix: 'q'" in SCALE and "prefix: 'entry'" in SCALE
    add = (STATIC / "js" / "views" / "add.js").read_text(encoding="utf-8")
    assert "KH.scale.quickOpened()" in add
