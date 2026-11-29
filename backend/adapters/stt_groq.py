"""Speech-to-text with Whisper on Groq (free plan), used when GROQ_API_KEY is set.

The browser sends one short phrase at a time as WAV; this module passes it to
Groq and returns the text. Whisper detects the language itself. Audio is held in
memory only for the request: Birbal never saves or logs it.

Docs: https://console.groq.com/docs/speech-to-text
"""

from __future__ import annotations

import logging
import os

import httpx

log = logging.getLogger("birbal.stt")

TRANSCRIBE_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MAX_AUDIO_BYTES = 1_000_000   # ~30 s of 16 kHz mono PCM; phrases are capped at 15 s
MIN_AUDIO_BYTES = 1_000
REQUEST_TIMEOUT_SECONDS = 10.0

# Whisper sometimes "hears" these in silence or noise.
_HALLUCINATIONS = {"", ".", "you", "thank you.", "thank you", "thanks for watching!",
                   "thanks for watching.", "bye.", "धन्यवाद", "धन्यवाद।", "शुक्रिया"}


class KeyNotSet(Exception):
    pass


class RateLimited(Exception):
    pass


class Unavailable(Exception):
    pass


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def configured() -> bool:
    return bool(_env("GROQ_API_KEY") and _env("GROQ_STT_MODEL"))


def transcribe(wav: bytes, *, client: httpx.Client | None = None) -> dict:
    """{"text": "...", "language": "hindi"} for one phrase of WAV audio."""
    if not configured():
        raise KeyNotSet()
    own = client is None
    client = client or httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)
    try:
        res = client.post(
            TRANSCRIBE_URL,
            headers={"Authorization": f"Bearer {_env('GROQ_API_KEY')}"},
            files={"file": ("phrase.wav", wav, "audio/wav")},
            data={"model": _env("GROQ_STT_MODEL"), "response_format": "verbose_json",
                  "temperature": "0"},
        )
    except httpx.HTTPError as err:
        log.warning("groq stt request failed: %s", type(err).__name__)
        raise Unavailable(type(err).__name__) from None
    finally:
        if own:
            client.close()
    if res.status_code == 429:
        raise RateLimited()
    if res.status_code >= 400:
        log.warning("groq stt failed: HTTP %s", res.status_code)  # status only, never content
        raise Unavailable(f"HTTP {res.status_code}")
    data = res.json()
    text = (data.get("text") or "").strip()
    segments = data.get("segments") or []
    if segments and all(float(s.get("no_speech_prob", 0)) > 0.6 for s in segments):
        text = ""  # Whisper itself thinks there was no speech
    if text.lower() in _HALLUCINATIONS:
        text = ""
    return {"text": text, "language": data.get("language")}
