"""A pantry write's late reply must preserve a newly opened item draft."""
import json
import subprocess
from pathlib import Path


def test_pantry_editor_late_replies():
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run(["node", str(root / "tests" / "js" / "pantry_editor_lifecycle.mjs")],
                          capture_output=True, text=True, timeout=60, cwd=root)
    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(done.stdout.strip().splitlines()[-1]) == {"ok": True, "checks": 8}
