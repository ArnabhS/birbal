"""Wispr Flow client-token issuer (primary speech-to-text when WISPR_API_KEY is set).

The org API key never reaches the browser. The browser asks /api/wispr-token for a
short-lived client JWT and streams mic audio straight to Wispr Flow with it.

Docs: https://api-docs.wisprflow.ai/generate_access_token
      https://api-docs.wisprflow.ai/client_side_auth_basics
"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request

log = logging.getLogger("birbal.wispr")

TOKEN_URL = "https://platform-api.wisprflow.ai/api/v1/dash/generate_access_token"
CLIENT_WS_URL = "wss://platform-api.wisprflow.ai/api/v1/dash/client_ws"
TOKEN_SECONDS = 600            # short-lived: a stolen token is useless after 10 minutes
REQUEST_TIMEOUT_SECONDS = 5
_CLIENT_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class WisprKeyNotSet(Exception):
    pass


class WisprUnavailable(Exception):
    pass


def api_key() -> str:
    return os.environ.get("WISPR_API_KEY", "").strip()


def valid_client_id(client_id: str) -> bool:
    return bool(_CLIENT_ID.match(client_id or ""))


def issue_client_token(client_id: str, *, opener=urllib.request.urlopen) -> dict:
    """Mint a client JWT for one anonymous browser. Raises WisprKeyNotSet or WisprUnavailable."""
    key = api_key()
    if not key:
        raise WisprKeyNotSet()
    body = json.dumps({"client_id": client_id, "duration_secs": TOKEN_SECONDS}).encode()
    auth = key if key.lower().startswith("bearer ") else f"Bearer {key}"
    req = urllib.request.Request(
        TOKEN_URL,
        data=body,
        method="POST",
        headers={"Authorization": auth, "Content-Type": "application/json"},
    )
    try:
        with opener(req, timeout=REQUEST_TIMEOUT_SECONDS) as res:
            data = json.loads(res.read().decode())
    except urllib.error.HTTPError as err:
        # Log the status only: never the key, never the response body.
        log.warning("wispr token request failed: HTTP %s", err.code)
        raise WisprUnavailable(f"HTTP {err.code}") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as err:
        log.warning("wispr token request failed: %s", type(err).__name__)
        raise WisprUnavailable(type(err).__name__) from None

    token = data.get("access_token")
    if not isinstance(token, str) or not token:
        raise WisprUnavailable("no token in response")
    return {
        "token": token,
        "expires_in": int(data.get("expires_in", TOKEN_SECONDS)),
        "ws_url": CLIENT_WS_URL,
    }


def client_key(ip: str, v6_prefix: int = 64) -> str:
    """Rate-limit key for an address: IPv6 grouped by /64 (one host often controls
    a whole /64), or by `v6_prefix` (48: one site's allocation, so rotating addresses
    within it doesn't make new keys); IPv4-mapped IPv6 treated as the IPv4 address."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if addr.version == 6:
        if addr.ipv4_mapped:
            return str(addr.ipv4_mapped)
        return str(ipaddress.ip_network(f"{addr}/{v6_prefix}", strict=False))
    return str(addr)


class RateLimiter:
    """At most `limit` calls per `window` seconds per key (client address), and at
    most `global_limit` in total, so a public live link can't be used to mint
    unlimited Wispr tokens. In memory and bounded: when the table is full it
    drops only expired entries, and refuses new keys rather than resetting.
    If the global cap is used up, browsers fall back to browser speech: that is
    preferred over letting anyone drain the Wispr quota. `global_limit=None`: no shared
    cap (for keys anyone can make up, where a shared cap would let one visitor block all).
    `evict_when_full`: a full table drops the least recently seen key instead of refusing
    new ones, so one visitor making many keys can't lock everyone new out (for limits with
    no paid quota behind them)."""

    def __init__(self, limit: int = 10, window: float = 60.0, global_limit: int | None = 60,
                 max_keys: int = 10_000, clock=time.monotonic, evict_when_full: bool = False):
        self.limit, self.window, self.clock = limit, window, clock
        self.global_limit, self.max_keys = global_limit, max_keys
        self.evict_when_full = evict_when_full
        self.calls: dict[str, list[float]] = {}
        self.all_calls: list[float] = []
        self.lock = threading.Lock()  # the endpoint runs in a threadpool

    def _prune(self, now: float) -> None:
        self.calls = {k: v for k, v in self.calls.items() if v and now - v[-1] < self.window}

    def allow(self, key: str) -> bool:
        with self.lock:
            return self._allow(key)

    def _allow(self, key: str) -> bool:
        now = self.clock()
        if self.global_limit is not None:
            self.all_calls = [t for t in self.all_calls if now - t < self.window]
            if len(self.all_calls) >= self.global_limit:
                return False
        if key not in self.calls and len(self.calls) >= self.max_keys:
            self._prune(now)
            if len(self.calls) >= self.max_keys:
                if not self.evict_when_full:
                    return False  # fail closed for new keys
                while len(self.calls) >= self.max_keys:  # dicts keep order: the first was seen longest ago
                    del self.calls[next(iter(self.calls))]
        # Popped and put back, so the table's order is from least to most recently seen.
        recent = [t for t in self.calls.pop(key, []) if now - t < self.window]
        if len(recent) >= self.limit:
            self.calls[key] = recent
            return False
        recent.append(now)
        self.calls[key] = recent
        if self.global_limit is not None:
            self.all_calls.append(now)
        return True
