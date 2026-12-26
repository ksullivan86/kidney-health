"""Dependency policy (note 01 §5.1, note 04 F14, note 07 §4.2): httpx2 only, hash-locked requirements."""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def test_no_module_imports_httpx():
    pattern = re.compile(r"^\s*(import httpx\b(?!2)|from httpx\b(?!2))", re.M)
    offenders = [
        str(path.relative_to(REPO))
        for folder in ("app", "tests", "scripts", "tools")
        for path in (REPO / folder).rglob("*.py")
        if pattern.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def requirement_names(path: Path) -> dict[str, str]:
    pins = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)==([^\s\\]+)", line)
        if match:
            pins[match.group(1).lower()] = match.group(2)
    return pins


def test_locks_pin_every_package_with_hashes():
    for name in ("requirements.lock", "requirements-dev.lock"):
        text = (REPO / name).read_text(encoding="utf-8")
        blocks = [b for b in re.split(r"\n(?=[A-Za-z0-9])", text) if re.match(r"^[A-Za-z0-9]", b)]
        assert blocks, name
        for block in blocks:
            assert "==" in block.splitlines()[0], block.splitlines()[0]
            assert "--hash=sha256:" in block, block.splitlines()[0]


def test_runtime_lock_contents():
    pins = requirement_names(REPO / "requirements.lock")
    assert pins["cryptography"] == "50.0.2"
    for needed in ("fastapi", "starlette", "uvicorn", "pydantic", "httpx2", "h11"):
        assert needed in pins, needed
    for unwanted in ("httpx", "httpcore", "python-multipart", "argon2-cffi", "openai", "uvloop", "httptools", "watchfiles", "websockets", "pytest", "pytest-xdist", "execnet"):
        assert unwanted not in pins, unwanted
    major, minor, *_ = (int(x) for x in pins["h11"].split("."))
    assert (major, minor) >= (0, 16)
    dev = requirement_names(REPO / "requirements-dev.lock")
    assert "pytest" in dev and "pytest-xdist" in dev  # CI runs the tests on several CPUs (.github/workflows/ci.yml)
    assert all(dev[name] == version for name, version in pins.items()), "dev lock must use the runtime pins"


def test_locks_have_wheels_for_the_published_images_python():
    """The Chainguard image moved to Python 3.15 and installs wheels only (--only-binary=:all:). pydantic-core
    2.46.5 has no cp315 wheel; 2.48.0 is the first release that does, and pydantic 2.14 is the line that requires
    one. PyYAML (6.0.3, the newest) has none at all, so the dev lock marks it as not for 3.15 (the YAML-reading
    tests skip there; 3.12 and 3.14 run them). Drop the marker once PyYAML publishes a cp315 wheel."""
    pins = requirement_names(REPO / "requirements.lock")
    assert tuple(int(x) for x in pins["pydantic-core"].split(".")) >= (2, 48, 0)
    assert tuple(int(x) for x in pins["pydantic"].split(".")[:2]) >= (2, 14)
    dev = (REPO / "requirements-dev.lock").read_text(encoding="utf-8")
    assert re.search(r'^pyyaml==\S+ ; python_version < "3\.15" \\$', dev, re.M)
    assert re.search(r'^pyyaml>=6,<7; python_version < "3\.15"$', (REPO / "requirements-dev.in").read_text(encoding="utf-8"), re.M)


def test_requirements_in_has_no_uvicorn_extras():
    text = (REPO / "requirements.in").read_text(encoding="utf-8")
    assert re.search(r"^uvicorn(?!\[)", text, re.M) and "uvicorn[" not in text


def test_no_requirement_file_points_at_a_lock_file():
    """Dependabot's dependency graph reads every requirements*.txt and *.in file and follows -r/-c only
    to .txt and .in files; a line naming a *.lock file makes its pip graph job fail. Constraints
    between locks are passed to pip-compile by scripts/lock.sh instead."""
    include = re.compile(r"^\s*(?:-r|-c|--requirement|--constraint)[\s=]+(\S+)", re.M)
    files = [
        path
        for path in REPO.rglob("*")
        if path.is_file()
        and not any(part.startswith(".") and part != ".github" or part in {"node_modules", "venv"} for part in path.relative_to(REPO).parts[:-1])
        and (path.suffix == ".in" or (path.suffix == ".txt" and "requirement" in path.name))
    ]
    assert any(path.name == "requirements-dev.in" for path in files)
    offenders = [
        f"{path.relative_to(REPO)}: {target}"
        for path in files
        for target in include.findall(path.read_text(encoding="utf-8"))
        if not target.endswith((".txt", ".in"))
    ]
    assert offenders == []
    assert not (REPO / "requirements.txt").exists() and not (REPO / "requirements-dev.txt").exists()
