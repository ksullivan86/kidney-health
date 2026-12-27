"""Finding a recipe on the web (owner, 2026-12-24), through two services the server owner runs:

* ``RECIPE_SEARCH_URL``: a SearXNG server with its JSON answers on. Only the search words are sent to it.
* ``RECIPE_READER_URL`` (optional): a Firecrawl server. It opens a recipe page the app could not read by itself. Only the page's
  link is sent to it.

Both are env only, like every address the server may reach, and may be on the home network: the owner chose them. A link in a
result is not trusted: it is only opened later, when a person taps it, and by the same checks as a link they paste
(:func:`app.recipe_import.fetch.check_page_url` and :class:`app.egress.CheckedTransport` with private addresses refused).
Before a link goes to the reader it is looked up here too, so the reader is never sent to a home address.
Nothing here logs the words, the links or the answers.
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Callable
from urllib.parse import urlsplit

import httpx2

from .. import brand, egress
from ..textclean import clean_text
from .fetch import PageError, check_page_url

log = logging.getLogger(f"{brand.LOGGER_NAME}.recipe_search")

MAX_QUERY_CHARS = 100
MAX_RESULTS = 10
SEARCH_DEADLINE_S = 20.0
READ_DEADLINE_S = 75.0
MAX_ANSWER_BYTES = 6 * 1024 * 1024
MAX_PAGE_TEXT_CHARS = 14_000  # what the AI is given of a page with no recipe data
TITLE_CHARS, TEXT_CHARS = 160, 240
# Sites whose pages hold no recipe the app can read: videos, pictures and posts.
NOT_RECIPES = ("youtube.com", "youtu.be", "tiktok.com", "instagram.com", "facebook.com", "pinterest.com", "reddit.com", "x.com", "twitter.com")

SEARCH_FAILED = "The recipe search did not answer. Try again in a minute."


class SearchError(Exception):
    """The search service did not give a usable answer. Its message is always :data:`SEARCH_FAILED`."""


def site_of(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _words(value: Any, limit: int) -> str:
    return " ".join((clean_text(value if isinstance(value, str) else "", max_len=limit) or "").split())


def results_of(answer: Any) -> list[dict[str, str]]:
    """SearXNG's ``results[]`` as ``{title, url, site, text}``: only links the app would open, one per page, at most
    :data:`MAX_RESULTS`."""
    rows = answer.get("results") if isinstance(answer, dict) else None
    out: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        try:
            url = check_page_url(row.get("url"))  # type: ignore[arg-type]
        except PageError:
            continue
        site, title = site_of(url), _words(row.get("title"), TITLE_CHARS)
        key = (site, urlsplit(url).path.rstrip("/"))
        if not title or key in seen or any(site == s or site.endswith("." + s) for s in NOT_RECIPES):
            continue
        seen.add(key)
        out.append({"title": title, "url": url, "site": site, "text": _words(row.get("content"), TEXT_CHARS)})
        if len(out) == MAX_RESULTS:
            break
    return out


_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_BLANKS = re.compile(r"\n\s*\n+")


def page_text(markdown: str) -> str:
    """A page's words for the AI: no pictures, no link addresses, from the ingredients on when the page is long."""
    whole = (markdown or "").encode("utf-8", "ignore").decode("utf-8")  # half an emoji cannot be sent on
    text = _BLANKS.sub("\n", _LINK.sub(r"\1", _IMAGE.sub("", whole))).strip()
    if len(text) <= MAX_PAGE_TEXT_CHARS:
        return text
    title = text[:300]
    at = [m.start() for m in re.finditer(r"(?im)^\W*ingredients\b", text)]
    start = max(0, at[-1] - 200) if at else 0
    return f"{title}\n{text[start:start + MAX_PAGE_TEXT_CHARS - 301]}" if start > 300 else text[:MAX_PAGE_TEXT_CHARS]


class RecipeSearch:
    """``app.state.recipe_search``. ``resolver`` and ``direct`` exist for tests (fake services behind the real checked transport)."""

    def __init__(self, search_url: str = "", reader_url: str = "", *, resolver: Callable[[str, int], list[str]] | None = None,
                 direct: httpx2.BaseTransport | None = None, use_env_proxy: bool = True) -> None:
        self.search_url = search_url.rstrip("/")
        self.reader_url = reader_url.rstrip("/")
        self.resolver = resolver
        self.direct = direct
        self.use_env_proxy = use_env_proxy

    @property
    def can_search(self) -> bool:
        return bool(self.search_url)

    @property
    def can_read(self) -> bool:
        return bool(self.reader_url)

    def _send(self, method: str, url: str, deadline_s: float, **kwargs: Any) -> Any:
        def call() -> Any:
            transport = egress.CheckedTransport(allow_private=True, resolver=self.resolver, use_env_proxy=self.use_env_proxy, direct=self.direct)
            started = time.monotonic()
            with httpx2.Client(transport=transport, timeout=httpx2.Timeout(deadline_s), follow_redirects=False, trust_env=False,
                               headers={"User-Agent": brand.USER_AGENT_RECIPES, "Accept": "application/json"}) as client:
                with client.stream(method, url, **kwargs) as response:
                    if response.status_code != 200:
                        raise SearchError(f"status {response.status_code}")
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        raw += chunk
                        if len(raw) > MAX_ANSWER_BYTES or time.monotonic() - started > deadline_s:
                            raise SearchError("too large or too slow")
            return json.loads(bytes(raw))

        try:
            return egress.run_with_deadline("recipe-search", call, deadline_s)
        except SearchError:
            raise
        except (httpx2.HTTPError, httpx2.InvalidURL, egress.DeadlineExceeded, ValueError, RecursionError) as exc:
            log.warning("recipe search: no usable answer (%s)", type(exc).__name__)
            raise SearchError(type(exc).__name__) from None

    def search(self, query: str) -> list[dict[str, str]]:
        """Recipe pages for the words. Raises :class:`SearchError`."""
        words = _words(query, MAX_QUERY_CHARS)
        if not words or not self.can_search:
            return []
        if "recipe" not in words.lower():
            words += " recipe"
        return results_of(self._send("GET", self.search_url + "/search", SEARCH_DEADLINE_S, params={"q": words, "format": "json"}))

    def _public(self, url: str) -> None:
        """The link's name points at public addresses only (:class:`PageError` ``blocked`` otherwise)."""
        parts = urlsplit(check_page_url(url))
        checker = egress.CheckedTransport(allow_private=False, resolver=self.resolver)
        try:
            checker.checked_addresses((parts.hostname or "").lower(), parts.port or egress.DEFAULT_PORTS[parts.scheme])
        except egress.BlockedAddress:
            raise PageError("blocked") from None

    def read(self, url: str) -> tuple[str, str]:
        """``(html, words)`` of a page through the reader service. Raises :class:`PageError`."""
        if not self.can_read:
            raise PageError("unreachable")
        self._public(url)
        try:
            answer = self._send("POST", self.reader_url + "/v2/scrape", READ_DEADLINE_S, json={"url": url, "formats": ["rawHtml", "markdown"]})
        except SearchError:
            raise PageError("unreachable") from None
        data = answer.get("data") if isinstance(answer, dict) else None
        if not isinstance(data, dict):
            raise PageError("unreachable")
        # The reader follows redirects itself. When it says it ended somewhere else, that address must be public too.
        about = data.get("metadata")
        ended = about.get("url") if isinstance(about, dict) else None
        if isinstance(ended, str) and ended != url:
            self._public(ended)
        html, markdown = data.get("rawHtml"), data.get("markdown")
        return html if isinstance(html, str) else "", page_text(markdown if isinstance(markdown, str) else "")
