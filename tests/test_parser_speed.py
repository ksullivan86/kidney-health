"""Readers of outside text in the browser (a recipe page, a lab spreadsheet) stay fast on hostile input (tests/js/parser_speed.test.mjs)."""
from pathlib import Path
import shutil
import subprocess


def test_browser_readers_stay_fast_on_hostile_text():
    assert shutil.which("node"), "Node.js is required for the browser reader speed checks"
    runner = Path(__file__).parent / "js" / "parser_speed.test.mjs"
    result = subprocess.run(["node", str(runner)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
