"""The demo's and the iPhone app's pantry in their export and import (tests/js/pantry_export_demo.test.mjs)."""
from pathlib import Path
import shutil
import subprocess


def test_the_demo_exports_and_imports_its_pantry():
    assert shutil.which("node"), "Node.js is required for the demo's pantry export test"
    runner = Path(__file__).parent / "js" / "pantry_export_demo.test.mjs"
    result = subprocess.run(["node", str(runner)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
