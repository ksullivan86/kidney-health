#!/usr/bin/env python3
"""Which TestFlight uploads this month still lacks (.github/workflows/testflight.yml, the monthly build).

A TestFlight build stops opening after 90 days, so the workflow makes a fresh one each month. It tries on each of the first seven
days, because a Mac may not be free. This says what is left to do: a job counts as done when it succeeded since the 1st (UTC), in
any run and any attempt, started by the schedule or by hand.

    python testflight_due.py 'iOS=iOS, build, sign, upload to TestFlight' ['tvOS=...']

It prints ``platforms=["iOS"]`` for ``$GITHUB_OUTPUT``, or ``platforms=[]``. It reads ``GITHUB_REPOSITORY`` and ``GH_TOKEN``, which needs
``actions: read``, and changes nothing. Standard library only.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

PER_PAGE = 100
Get = Callable[[str], dict[str, Any]]


def pages(get: Get, path: str, key: str) -> Iterator[dict[str, Any]]:
    page = 1
    while True:
        rows = get(f"{path}{'&' if '?' in path else '?'}per_page={PER_PAGE}&page={page}")[key]
        yield from rows
        if len(rows) < PER_PAGE:
            return
        page += 1


def due(get: Get, now: datetime, jobs: dict[str, str]) -> list[str]:
    """The platforms of ``jobs`` (platform: job name) with no successful upload since the 1st of the month."""
    left = dict(jobs)
    since = now.astimezone(UTC).strftime("%Y-%m-01T00:00:00Z")
    for run in pages(get, f"actions/workflows/testflight.yml/runs?branch=main&created=%3E%3D{since}", "workflow_runs"):
        if not left:
            break
        done = {job["name"] for job in pages(get, f"actions/runs/{run['id']}/jobs?filter=all", "jobs") if job["conclusion"] == "success"}
        left = {platform: name for platform, name in left.items() if name not in done}
    return list(left)


def github(path: str) -> dict[str, Any]:
    request = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{path}", headers={
        "Accept": "application/vnd.github+json", "Authorization": f"Bearer {os.environ['GH_TOKEN']}"})
    with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310 (a fixed https address)
        return json.load(answer)


if __name__ == "__main__":
    print("platforms=" + json.dumps(due(github, datetime.now(UTC), dict(arg.split("=", 1) for arg in sys.argv[1:]))))
