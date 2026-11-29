"""Speech-to-text with ElevenLabs Scribe Live (realtime), used when ELEVENLABS_API_KEY
is set and the key has the Speech to Text permission.

The server holds the key and hands the browser a single-use token; the browser
streams 16 kHz PCM straight to ElevenLabs over a WebSocket and gets partial and
final transcripts back. Audio never touches our server and is never saved.

Docs: https://elevenlabs.io/docs/api-reference/speech-to-text/v-1-speech-to-text-realtime
      https://elevenlabs.io/docs/api-reference/tokens/create
"""

from __future__ import annotations

import logging
import os

import httpx

log = logging.getLogger("birbal.scribe")

API = "https://api.elevenlabs.io/v1"
REALTIME_WS = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
REQUEST_TIMEOUT_SECONDS = 8.0

# Scribe language codes for the picker's languages (Hinglish is Hindi speech).
LANGUAGE_CODES = {"hi-Latn": "hi", "hi": "hi", "en": "en", "bn": "bn", "ta": "ta", "te": "te",
                  "mr": "mr", "gu": "gu", "kn": "kn", "ml": "ml", "pa": "pa", "ur": "ur"}


class KeyNotSet(Exception):
    pass


class Unavailable(Exception):
    pass


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def configured() -> bool:
    return bool(_env("ELEVENLABS_API_KEY") and _env("ELEVENLABS_STT_MODEL"))


def _new_client() -> httpx.Client:
    return httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)


def issue_token() -> dict:
    """A single-use token for one realtime Scribe connection (valid ~15 minutes)."""
    if not configured():
        raise KeyNotSet()
    try:
        with _new_client() as client:
            res = client.post(f"{API}/single-use-token/realtime_scribe",
                              headers={"xi-api-key": _env("ELEVENLABS_API_KEY")})
    except httpx.HTTPError as err:
        log.warning("scribe token request failed: %s", type(err).__name__)
        raise Unavailable(type(err).__name__) from None
    if res.status_code >= 400:
        # 401/403 usually means the key lacks the Speech to Text permission.
        log.warning("scribe token failed: HTTP %s", res.status_code)  # status only
        raise Unavailable(f"HTTP {res.status_code}")
    token = res.json().get("token")
    if not isinstance(token, str) or not token:
        raise Unavailable("no token in response")
    return {"token": token, "ws_url": REALTIME_WS, "model": _env("ELEVENLABS_STT_MODEL")}
