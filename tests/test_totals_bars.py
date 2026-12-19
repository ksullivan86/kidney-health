"""All nutrient totals uses Daily status's bars for every nutrient with a target (owner, 2026-12-19)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TODAY = (ROOT / "app" / "static" / "js" / "views" / "today.js").read_text(encoding="utf-8")
INDEX = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")


def test_nutrients_with_a_target_get_the_status_bar_and_the_rest_a_line():
    part = TODAY[TODAY.index("// All totals"):TODAY.index("$('#totals-details > summary')")]
    assert "const barKeys = NUTRIENTS.map((n) => n.key).filter((k) => day.status && day.status[k]);" in part
    assert "statusBar(k, day.status[k]," in part
    assert "if (barKeys.includes(n.key)) continue;" in part and "'No target set:'" in part
    assert '<div id="totals-all" class="totals-all"></div>' in INDEX
