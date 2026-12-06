"""Web search from Tavily, used by the agent's web_search tool when TAVILY_API_KEY is set.

Only the cleaned search query is sent (agent.clean_search_query removes the deal's
people and terms, every number and number word, and anything past 120 characters):
never audio, names or the user's
amounts. Results are cached per query for an hour, in memory, and searches are capped
per day (TAVILY_DAILY_SEARCHES, default 100) so the free plan (1,000 a month) lasts.
On any error the search returns nothing; the log has the status, never the query
(unless LOG_TRANSCRIPTS=1).

Docs: https://docs.tavily.com/documentation/api-reference/endpoint/search
"""

from __future__ import annotations

import os
import threading
import time
from urllib.parse import urlparse

import httpx

from .. import obs
from .tts_elevenlabs import DailyBudget

API_URL = "https://api.tavily.com/search"
TIMEOUT_SECONDS = 4.0
MAX_RESULTS = 5
CACHE_SECONDS = 3600.0
MAX_CACHED = 500
MAX_SNIPPET_CHARS = 600
MAX_TITLE_CHARS = 160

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


def _new_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_SECONDS)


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
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    site = parsed.hostname.lower().removeprefix("www.")
    return {"title": _cut(str(item.get("title") or ""), MAX_TITLE_CHARS), "url": url, "site": site,
            "snippet": _cut(str(item.get("content") or ""), MAX_SNIPPET_CHARS),
            "published": str(item.get("published_date") or "")[:40]}


def search(query: str) -> list[dict]:
    """Up to 5 results for `query`, each {title, url, site, snippet, published}, or []."""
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
        with _new_client() as client:
            res = client.post(API_URL, json=body, headers={"Authorization": f"Bearer {_key()}"})
    except httpx.HTTPError as err:
        obs.event("search.error", reason=type(err).__name__)
        return []
    if res.status_code >= 400:
        obs.event("search.error", status=res.status_code)
        return []
    try:
        items = res.json().get("results") or []
    except (ValueError, AttributeError):
        obs.event("search.error", status=res.status_code, reason="bad_json")
        return []
    results = [r for r in (_shape(i) for i in items if isinstance(i, dict)) if r][:MAX_RESULTS]
    with _lock:
        if len(_cache) >= MAX_CACHED:
            _cache.clear()
        _cache[key] = (now + CACHE_SECONDS, results)
    obs.event("search.done", status=res.status_code, results=len(results), text=query)
    return [dict(r) for r in results]
