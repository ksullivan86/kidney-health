"""A disconnected or replaced phone connection cannot import a late device reply."""
import json
import subprocess
from pathlib import Path


def test_phone_device_connection_lifecycle():
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run(["node", str(root / "tests" / "js" / "phone_device_lifecycle.mjs")],
                          capture_output=True, text=True, timeout=60, cwd=root)
    assert done.returncode == 0, done.stdout + done.stderr
    result = json.loads(done.stdout.strip().splitlines()[-1])
    assert result == {"ok": True, "checks": 12}
