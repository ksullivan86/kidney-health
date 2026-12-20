"""Feed Me says "Health coach" where Kidney Health says "Care team" (owner, 2026-12-20). The rules live in js/core.js
(KH.ui.TEAM_WORDS, empty in Kidney Health) and main.js rewords every text shown with them. No network."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "app" / "static" / "js" / "main.js").read_text(encoding="utf-8")


def test_the_wording_rules_in_both_editions() -> None:
    assert shutil.which("node"), "Node.js 22 is needed (CLAUDE.md, Parity)"
    done = subprocess.run(["node", str(ROOT / "tests" / "js" / "health_coach_words.mjs")], capture_output=True, text=True,
                          timeout=120, check=False)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-4000:]
    assert "checks passed" in done.stdout


def test_the_page_is_reworded_as_it_draws() -> None:
    assert "rewordPage(KH.ui.TEAM_WORDS);" in MAIN
    assert "deviceWords().then(rewordPage)" in MAIN
    assert "new MutationObserver(" in MAIN
