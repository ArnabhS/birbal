"""Phone calls through Bolna (bolna.ai): Bolna rings the phone from its own number, turns
the caller's speech into text and speaks our replies. Our server is the agent's "Custom
LLM" (/bolna/v1/chat/completions), so Birbal writes every reply; Bolna adds no words of its
own except the welcome line set on the agent.

Keys stay on the server. Logs carry status codes and masked error text, never numbers.

Docs: https://www.bolna.ai/docs/quickstarts/api.md (placing a call)
      https://www.bolna.ai/docs/custom-llm-inference.md (our server as the agent's LLM)
"""

from __future__ import annotations

import hmac
import logging
import os
import re

import httpx

log = logging.getLogger("birbal.phone")

API = "https://api.bolna.ai"
REQUEST_TIMEOUT_SECONDS = 10.0


class Unavailable(Exception):
    pass


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def configured() -> bool:
    return bool(_env("BOLNA_API_KEY") and _env("BOLNA_AGENT_ID") and _env("BOLNA_LLM_KEY"))


def _key_ok(given: str | None, name: str) -> bool:
    expected = _env(name)
    if not expected or not isinstance(given, str) or not given:
        return False
    return hmac.compare_digest(given.encode(), expected.encode())


def llm_key_ok(given: str | None) -> bool:
    """The Bearer key Bolna sends to our Custom LLM endpoint, compared in constant time."""
    return _key_ok(given, "BOLNA_LLM_KEY")


def webhook_key_ok(given: str | None) -> bool:
    """The webhook's own ?key= (BOLNA_WEBHOOK_KEY): a URL can leak, so it is never the
    LLM key. Unset: the webhook is off."""
    return _key_ok(given, "BOLNA_WEBHOOK_KEY")


def bearer(header: str | None) -> str:
    if isinstance(header, str) and header[:7].lower() == "bearer ":
        return header[7:].strip()
    return ""


def _masked(text: str) -> str:
    return re.sub(r"\+?\d[\d\s-]{2,}\d", "#", text)[:200]


def create_call(to: str, ticket: str, client: httpx.Client | None = None) -> str:
    """Ask Bolna to ring `to` (E.164) with our agent; the ticket goes into the agent's
    prompt as {ticket}. Returns Bolna's execution id ("" when it sends none)."""
    if not configured():
        raise Unavailable("not configured")
    body = {"agent_id": _env("BOLNA_AGENT_ID"), "recipient_phone_number": to, "user_data": {"ticket": ticket}}
    headers = {"Authorization": f"Bearer {_env('BOLNA_API_KEY')}"}
    try:
        if client is not None:
            res = client.post(f"{API}/call", json=body, headers=headers)
        else:
            with httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS) as c:
                res = c.post(f"{API}/call", json=body, headers=headers)
    except httpx.HTTPError as err:
        log.warning("bolna request failed: %s", type(err).__name__)
        raise Unavailable(type(err).__name__) from None
    try:
        data = res.json()
    except ValueError:
        data = None
    data = data if isinstance(data, dict) else {}
    if res.status_code >= 400:
        msg = data.get("message") or data.get("detail") or data.get("error") or ""
        log.warning("bolna request failed: HTTP %s message=%r", res.status_code,
                    _masked(msg if isinstance(msg, str) else str(msg)))
        raise Unavailable(f"HTTP {res.status_code}")
    execution = data.get("execution_id") or data.get("id") or ""
    return execution[:96] if isinstance(execution, str) else ""
