"""Open a GitHub issue for an accepted report (design note 51).

Off unless the operator set ``GITHUB_ISSUES_TOKEN[_FILE]`` and ``GITHUB_ISSUES_REPO`` (:class:`app.config.GithubIssuesEnv`).
Only an admin starts it, from Server administration → Feedback, after reading and editing the exact text.

What leaves the server: the item's title, its text, whether it is a problem or an idea, the app version, and the label
``from-app``. Never the person's name, username, email, log or health data. The repository may be public.

The request goes through :class:`app.egress.CheckedTransport` (private addresses refused), to ``api.github.com`` only, never
follows a redirect, reads at most 64 KiB, and has 20 seconds in all. The token is used only in the ``Authorization`` header and is
registered with the log redaction. Log lines carry only an error code.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable

import httpx2

from . import brand, egress
from .security import register_secret

log = logging.getLogger(f"{brand.LOGGER_NAME}.github_issues")

BASE_URL = "https://api.github.com"
LABEL = "from-app"
MAX_TITLE = 120
MAX_BODY = 6000
MAX_RESPONSE_BYTES = 64 * 1024
HTTP_TIMEOUT_S = 15.0
DEADLINE_S = 20.0
ISSUE_URL_RE = re.compile(r"^https://github\.com/[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}/issues/[0-9]{1,10}$")
KIND_WORDS = {"bug": "Problem", "idea": "Idea"}


class IssueError(Exception):
    """``code``: ``off``, ``blocked``, ``timeout``, ``unreachable``, ``auth``, ``busy``, ``rejected`` or ``bad_answer``."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


MESSAGES = {
    "off": "GitHub issues are not set up on this server (GITHUB_ISSUES_TOKEN and GITHUB_ISSUES_REPO).",
    "blocked": "The server refused the address GitHub resolves to.",
    "timeout": "GitHub did not answer in time. Try again.",
    "unreachable": "GitHub could not be reached. Try again later.",
    "auth": "GitHub refused the token. It needs Issues read and write on the repository.",
    "busy": "GitHub is busy. Try again in a few minutes.",
    "rejected": "GitHub refused the issue. Check the repository name and that issues are turned on.",
    "bad_answer": "GitHub's answer could not be read.",
}


def request_body(kind: str, title: str, text: str, app_version: str) -> dict[str, Any]:
    body = f"{text.strip()}\n\n---\n{KIND_WORDS.get(kind, 'Problem')} sent from the app, version {app_version}."
    return {"title": title.strip()[:MAX_TITLE], "body": body[:MAX_BODY], "labels": [LABEL]}


class GithubIssues:
    """``app.state.github_issues``. ``resolver``, ``direct``, ``use_env_proxy`` and ``base_url`` exist for tests."""

    def __init__(self, token: str | None, repo: str | None, *, base_url: str = BASE_URL,
                 resolver: Callable[[str, int], list[str]] | None = None, direct: httpx2.BaseTransport | None = None,
                 use_env_proxy: bool = True, deadline_s: float = DEADLINE_S) -> None:
        self.token = token or None
        self.repo = repo or None
        if self.token:
            register_secret(self.token)
        self.base_url = base_url.rstrip("/")
        self.resolver = resolver
        self.direct = direct
        self.use_env_proxy = use_env_proxy
        self.deadline_s = deadline_s

    @property
    def enabled(self) -> bool:
        return bool(self.token and self.repo)

    def open_issue(self, kind: str, title: str, text: str, app_version: str) -> str:
        """The new issue's web address. Raises :class:`IssueError`."""
        if not self.enabled:
            raise IssueError("off")
        body = request_body(kind, title, text, app_version)
        try:
            return egress.run_with_deadline("github-issues", lambda: self._post(body), self.deadline_s)
        except egress.DeadlineExceeded:
            log.warning("github issues: the call took too long")
            raise IssueError("timeout") from None

    def _post(self, body: dict[str, Any]) -> str:
        transport = egress.CheckedTransport(allow_private=False, resolver=self.resolver, use_env_proxy=self.use_env_proxy,
                                            direct=self.direct)
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "User-Agent": brand.USER_AGENT_GITHUB}
        try:
            with httpx2.Client(transport=transport, timeout=HTTP_TIMEOUT_S, follow_redirects=False, trust_env=False) as client, \
                    client.stream("POST", f"{self.base_url}/repos/{self.repo}/issues", json=body, headers=headers) as response:
                status = response.status_code
                raw = egress.read_capped(response, MAX_RESPONSE_BYTES) if 200 <= status < 300 else b""
        except egress.BlockedAddress:
            log.warning("github issues: blocked address")
            raise IssueError("blocked") from None
        except egress.ResponseTooLarge:
            raise IssueError("bad_answer") from None
        except httpx2.TimeoutException:
            log.warning("github issues: no answer in time")
            raise IssueError("timeout") from None
        except httpx2.HTTPError:
            log.warning("github issues: no answer")
            raise IssueError("unreachable") from None
        if not 200 <= status < 300:
            code = "auth" if status in (401, 403) else "busy" if status == 429 or status >= 500 else \
                "rejected" if status in (404, 410, 422) else "bad_answer"
            log.warning("github issues: the answer was %s (HTTP %d)", code, status)
            raise IssueError(code)
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            raise IssueError("bad_answer") from None
        url = data.get("html_url") if isinstance(data, dict) else None
        if not isinstance(url, str) or not ISSUE_URL_RE.fullmatch(url):
            raise IssueError("bad_answer")
        return url
