"""The monthly TestFlight build: what is still due (scripts/testflight_due.py). No network."""
from __future__ import annotations

import importlib.util
from datetime import UTC, datetime
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "testflight_due.py"
spec = importlib.util.spec_from_file_location("testflight_due", SCRIPT)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

NOW = datetime(2027, 3, 3, 17, 23, tzinfo=UTC)
JOBS = {"iOS": "iOS upload", "tvOS": "tvOS upload"}


def api(runs: dict[int, list[tuple[str, str | None]]], asked: list[str] | None = None):
    def get(path: str):
        if asked is not None:
            asked.append(path)
        page = int(path.rsplit("&page=", 1)[1])
        if path.startswith("actions/workflows/"):
            rows = [{"id": i} for i in runs]
            key = "workflow_runs"
        else:
            rows = [{"name": n, "conclusion": c} for n, c in runs[int(path.split("/")[2])]]
            key = "jobs"
        return {key: rows[(page - 1) * tool.PER_PAGE:page * tool.PER_PAGE]}
    return get


def test_everything_is_due_when_nothing_ran_this_month():
    asked: list[str] = []
    assert tool.due(api({}, asked), NOW, JOBS) == ["iOS", "tvOS"]
    assert "created=%3E%3D2027-03-01T00:00:00Z" in asked[0] and "branch=main" in asked[0]


def test_a_try_with_no_free_mac_does_not_count():
    assert tool.due(api({1: [("iOS upload", "cancelled"), ("tvOS upload", "failure")], 2: [("iOS upload", None)]}), NOW, JOBS) == ["iOS", "tvOS"]


def test_only_the_platform_that_failed_is_tried_again():
    assert tool.due(api({1: [("iOS upload", "success"), ("tvOS upload", "failure")]}), NOW, JOBS) == ["tvOS"]


def test_nothing_is_due_after_a_build_by_hand_or_a_later_attempt():
    assert tool.due(api({1: [("iOS upload", "failure"), ("iOS upload", "success")], 2: [("tvOS upload", "success")]}), NOW, JOBS) == []


def test_it_reads_every_page():
    runs = {i: [("due", "success")] for i in range(1, 121)} | {121: [("iOS upload", "success"), ("tvOS upload", "success")]}
    assert tool.due(api(runs), NOW, JOBS) == []


def test_the_workflow_asks_with_the_names_its_jobs_really_have():
    text = (SCRIPT.parents[1] / ".github" / "workflows" / "testflight.yml").read_text(encoding="utf-8")
    name = next(ln.strip().removeprefix("name: ") for ln in text.splitlines() if "upload to TestFlight" in ln and ln.strip().startswith("name:"))
    names = [name.replace("${{ matrix.platform }}", p) for p in ("iOS", "tvOS")] if "matrix" in name else [name]
    for n in names:
        assert f"={n}'" in text, n
