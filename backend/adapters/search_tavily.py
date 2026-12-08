"""Web search from Tavily, used by the agent's web_search tool when TAVILY_API_KEY is set.

Async, so a search never holds up the conversation: the agent starts it in the
background and answers when it is back (agent.start_search). Only the AI's search query
is sent, never audio. agent.clean_search_query removes
numbers, amounts in words, emails, phone numbers and the names Birbal has recorded, and
the AI is told never to search for people or the user's details. Results are cached per query for an hour, in memory, and searches are capped
per day (TAVILY_DAILY_SEARCHES, default 100) so the free plan (1,000 a month) lasts.
On any error the search returns nothing; the log has the status, never the query
(unless LOG_TRANSCRIPTS=1). A search counts towards the daily cap before it is made, so
a failed one counts too.

Docs: https://docs.tavily.com/documentation/api-reference/endpoint/search
"""

from __future__ import annotations

import asyncio
import os
import threading
import time
from urllib.parse import urlparse

import httpx

from .. import obs
from .tts_elevenlabs import DailyBudget

API_URL = "https://api.tavily.com/search"
TIMEOUT_SECONDS = 60.0  # one search, start to finish; it runs in the background
MAX_RESULTS = 5
CACHE_SECONDS = 3600.0
MAX_CACHED = 500
MAX_SNIPPET_CHARS = 600
MAX_TITLE_CHARS = 160
MAX_URL_CHARS = 300

_lock = threading.Lock()
_cache: dict[str, tuple[float, list[dict]]] = {}  # query -> (expires at, results)
_budget = DailyBudget(env="TAVILY_DAILY_SEARCHES", default=100)


def _key() -> str:
    return os.environ.get("TAVILY_API_KEY", "").strip()


def configured() -> bool:
    return bool(_key())


def daily_limit() -> int:
    return _budget.limit()


def reset() -> None:
    """Empty the cache and today's count (tests)."""
    global _budget
    with _lock:
        _cache.clear()
    _budget = DailyBudget(env="TAVILY_DAILY_SEARCHES", default=100)


def normalise(query: str) -> str:
    return " ".join((query or "").lower().split())


def _new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT_SECONDS)


def _cut(text: str, limit: int) -> str:
    """At most `limit` characters, cut at a space so no number is split ("84.2|1")."""
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    return cut[:cut.rfind(" ")] if " " in cut else ""


def _shape(item: dict) -> dict | None:
    """One Tavily result as {title, url, site, snippet, published}; None without a web link."""
    url = str(item.get("url") or "")
    parsed = urlparse(url)  # raises ValueError on a broken link; the caller returns []
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    site = parsed.hostname.lower().removeprefix("www.")
    if len(url) > MAX_URL_CHARS:  # a long query string is not kept
        url = parsed._replace(query="", fragment="").geturl()[:MAX_URL_CHARS]
    return {"title": _cut(str(item.get("title") or ""), MAX_TITLE_CHARS), "url": url, "site": site,
            "snippet": _cut(str(item.get("content") or ""), MAX_SNIPPET_CHARS),
            "published": " ".join(str(item.get("published_date") or "").split())[:40]}


async def search(query: str) -> list[dict]:
    """Up to 5 results for `query`, each {title, url, site, snippet, published}, or [].
    Never raises; gives up after TIMEOUT_SECONDS."""
    if not configured():
        return []
    key = normalise(query)
    if not key:
        return []
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] > now:
            obs.event("search.cached", results=len(hit[1]))
            return [dict(r) for r in hit[1]]
    if not _budget.spend(1):
        obs.event("search.capped", limit=_budget.limit())
        return []
    body = {"query": query, "search_depth": "basic", "max_results": MAX_RESULTS, "topic": "general",
            "include_answer": False, "include_raw_content": False, "include_images": False,
            "include_published_date": True}
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS), _new_client() as client:
            res = await client.post(API_URL, json=body, headers={"Authorization": f"Bearer {_key()}"})
    except (httpx.HTTPError, TimeoutError) as err:
        obs.event("search.error", reason=type(err).__name__)
        return []
    if res.status_code >= 400:
        obs.event("search.error", status=res.status_code)
        return []
    try:  # any shape error returns nothing
        data = res.json()
        items = data.get("results", []) if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise TypeError("results is not a list")
        results = [r for r in (_shape(i) for i in items if isinstance(i, dict)) if r][:MAX_RESULTS]
    except (ValueError, TypeError, AttributeError):
        obs.event("search.error", status=res.status_code, reason="bad_shape")
        return []
    with _lock:
        if len(_cache) >= MAX_CACHED:
            _cache.clear()
        _cache[key] = (now + CACHE_SECONDS, results)
    obs.event("search.done", status=res.status_code, results=len(results), text=query)
    return [dict(r) for r in results]
