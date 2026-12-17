"""Arrange this page (app/static/js/layout.js): Today's cards move, hide and reset, per person; Meal ideas never hides."""
from pathlib import Path
import shutil
import subprocess


def test_layout():
    assert shutil.which("node"), "Node.js is required for the Arrange this page tests"
    runner = Path(__file__).parent / "js" / "layout.test.mjs"
    result = subprocess.run(["node", "--test", str(runner)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
