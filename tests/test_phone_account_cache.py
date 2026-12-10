"""A completed capability cache must not bypass the phone's account-change question."""
import json
import subprocess
from pathlib import Path


def test_phone_account_check_ignores_completed_capability_cache():
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run(["node", str(root / "tests" / "js" / "phone_account_cache.mjs")],
                          capture_output=True, text=True, timeout=60, cwd=root)
    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(done.stdout.strip().splitlines()[-1]) == {"ok": True, "checks": 12}
