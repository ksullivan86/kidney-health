"""The general edition's screens (design note 46): calories, carbs, protein and sodium lead; potassium and phosphorus stay as
numbers and goals without kidney words; kidney notes and the "Avoid with CKD" flag are not shown."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app" / "static" / "js"
CORE = (STATIC / "core.js").read_text(encoding="utf-8")
ADD = (STATIC / "views" / "add.js").read_text(encoding="utf-8")
TODAY = (STATIC / "views" / "today.js").read_text(encoding="utf-8")
GUIDANCE = (STATIC / "views" / "guidance.js").read_text(encoding="utf-8")


def test_the_orders_follow_the_edition() -> None:
    assert "const GENERAL = !!(KH.brand && KH.brand.edition === 'general');" in CORE
    assert "const ROW_NUMBERS = GENERAL ? ['calories_kcal', 'carbs_g', 'protein_g', 'fat_g', 'sodium_mg']" in CORE
    assert "const KEY_NUMBERS = GENERAL ? ['calories_kcal', 'carbs_g', 'protein_g', 'fat_g', 'sodium_mg', 'potassium_mg']" in CORE
    assert "green: 'Green: nothing to watch'," in CORE and "green: 'Green: generally kidney-friendly'," in CORE
    assert "GENERAL, KIDNEY_FLAGS, KEY_NUMBERS" in CORE
    assert "const KEY_NUMBERS = (KH.ui && KH.ui.GENERAL) ?" in GUIDANCE


def test_no_kidney_words_on_a_food_in_the_general_edition() -> None:
    assert "const KIDNEY_FLAGS = new Set(['avoid_ckd', 'low_potassium_fruit', 'phosphate_additive', 'potassium_additive']);" in CORE
    assert "scan.flags.filter((fl) => !(KH.ui.GENERAL && KH.ui.KIDNEY_FLAGS.has(fl)))" in ADD
    assert "if ((KH.ui && KH.ui.GENERAL) && KH.ui.KIDNEY_FLAGS.has(fl)) continue;" in ADD
    assert "const kidneyNotes = !(KH.ui && KH.ui.GENERAL) && f && f.kidney_notes ? f.kidney_notes : '';" in ADD
    assert "(KH.ui && KH.ui.GENERAL) ? [part('calories_kcal', 'kcal', ''), protein, part('carbs_g', 'Carbs', ' g'), part('fat_g', 'Fat', ' g'), part('sodium_mg', 'Na', ' mg')]" in TODAY


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_scripts_parse() -> None:
    for name in ("core.js", "views/add.js", "views/today.js", "views/guidance.js"):
        subprocess.run(["node", "--check", str(STATIC / name)], check=True)
