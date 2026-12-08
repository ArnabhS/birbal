"""The whisper voice from ElevenLabs, used when ELEVENLABS_API_KEY is set.

The server holds the key and streams the audio to the browser, which starts
playing as the first bytes arrive. Only the whisper's text is sent (numbers
already written the way people say them). Nothing is saved.

Docs: https://elevenlabs.io/docs/api-reference/text-to-speech/stream
Free plan: 10,000 credits a month shared across ElevenLabs products; Turbo-class
models cost 0.5 credits per character. Non-commercial use only on Free.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Iterator

import httpx

log = logging.getLogger("birbal.tts")

API = "https://api.elevenlabs.io/v1"
MAX_TEXT_CHARS = 400           # whispers are ~60-120 characters
OUTPUT_FORMAT = "mp3_44100_128"
REQUEST_TIMEOUT_SECONDS = 10.0

# ElevenLabs language codes for the picker's languages (Hinglish is Hindi speech).
LANGUAGE_CODES = {"hi-Latn": "hi", "hi": "hi", "en": "en", "bn": "bn", "ta": "ta", "te": "te",
                  "mr": "mr", "gu": "gu", "kn": "kn", "ml": "ml", "pa": "pa", "ur": "ur"}

_voice_lock = threading.Lock()
_voice_cache: dict[str, str] = {}


class KeyNotSet(Exception):
    pass


class Unavailable(Exception):
    pass


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def configured() -> bool:
    return bool(_env("ELEVENLABS_API_KEY") and _env("ELEVENLABS_MODEL"))


def _new_client() -> httpx.Client:
    return httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)


def _headers() -> dict:
    return {"xi-api-key": _env("ELEVENLABS_API_KEY")}


def pick_voice(voices: list[dict]) -> str | None:
    """Prefer a voice labelled Indian or Hindi; otherwise the first one available."""
    def score(v: dict) -> int:
        labels = " ".join(str(x) for x in (v.get("labels") or {}).values()).lower()
        return 2 if "indian" in labels or "hindi" in labels else 0
    ranked = sorted(voices, key=score, reverse=True)
    return ranked[0]["voice_id"] if ranked else None


_voices_cache: dict[str, list[dict]] = {}


def _account_voices(client: httpx.Client) -> list[dict]:
    """The account's own voices, looked up once per key (Voice Library voices aren't
    usable through the API on the free plan)."""
    key = _env("ELEVENLABS_API_KEY")
    with _voice_lock:
        if key not in _voices_cache:
            res = client.get(f"{API}/voices", headers=_headers())
            if res.status_code >= 400:
                log.warning("elevenlabs voices failed: HTTP %s", res.status_code)
                raise Unavailable(f"HTTP {res.status_code}")
            _voices_cache.clear()
            _voices_cache[key] = res.json().get("voices") or []
        return _voices_cache[key]


def voice_id(client: httpx.Client) -> str:
    """Birbal's voice: ELEVENLABS_VOICE_ID if set, otherwise one of the account's."""
    chosen = _env("ELEVENLABS_VOICE_ID")
    if chosen:
        return chosen
    key = _env("ELEVENLABS_API_KEY")
    if key in _voice_cache:
        return _voice_cache[key]
    picked = pick_voice(_account_voices(client))
    if not picked:
        raise Unavailable("no voices on this account")
    _voice_cache.clear()
    _voice_cache[key] = picked
    return picked


def pick_person_voice(voices: list[dict], gender: str, avoid: str | None) -> str | None:
    """A voice for a person in the demo. The gender is a must (a woman tailor never
    speaks in a man's voice); among those, one that isn't Birbal's (Birbal's only if it's
    the one voice of that gender), Indian or Hindi first. None if the account has none."""
    def labels(v: dict) -> dict:
        return {k: str(x).lower() for k, x in (v.get("labels") or {}).items()}

    matching = [v for v in voices if labels(v).get("gender") == gender]

    def score(v: dict) -> int:
        indian = any(w in " ".join(labels(v).values()) for w in ("indian", "hindi"))
        # Not sounding like Birbal comes before an Indian accent; the gender is already fixed.
        return (0 if v.get("voice_id") == avoid else 4) + (2 if indian else 0)
    ranked = sorted(matching, key=score, reverse=True)
    return ranked[0]["voice_id"] if ranked else None


def voice_for(client: httpx.Client, gender: str | None = None) -> str:
    """Birbal's voice, or (for a demo line) a woman's or a man's voice."""
    if gender not in ("female", "male"):
        return voice_id(client)
    chosen = _env(f"ELEVENLABS_VOICE_{gender.upper()}")  # a voice picked from the account
    if chosen:
        return chosen
    picked = pick_person_voice(_account_voices(client), gender, voice_id(client))
    if not picked:  # better the browser's voice of the right gender than the wrong one here
        log.warning("elevenlabs: no %s voice on this account", gender)
        raise Unavailable(f"no {gender} voice")
    return picked


def open_stream(text: str, lang: str, gender: str | None = None,
                output_format: str = OUTPUT_FORMAT) -> tuple[httpx.Client, httpx.Response]:
    """Start the ElevenLabs stream; raises before any audio if it can't. The caller
    reads response.iter_bytes() and must close both. `output_format`: mp3 for the
    browser; "ulaw_8000" for a phone call."""
    if not configured():
        raise KeyNotSet()
    client = _new_client()
    try:
        body = {"text": text[:MAX_TEXT_CHARS], "model_id": _env("ELEVENLABS_MODEL")}
        code = LANGUAGE_CODES.get(lang)
        if code:
            body["language_code"] = code
        req = client.build_request(
            "POST", f"{API}/text-to-speech/{voice_for(client, gender)}/stream",
            params={"output_format": output_format}, headers=_headers(), json=body,
        )
        res = client.send(req, stream=True)
    except httpx.HTTPError as err:
        client.close()
        log.warning("elevenlabs request failed: %s", type(err).__name__)
        raise Unavailable(type(err).__name__) from None
    except Unavailable:
        client.close()
        raise
    if res.status_code >= 400:
        res.read()
        res.close()
        client.close()
        log.warning("elevenlabs tts failed: HTTP %s", res.status_code)  # status only
        raise Unavailable(f"HTTP {res.status_code}")
    return client, res


def audio_chunks(client: httpx.Client, res: httpx.Response) -> Iterator[bytes]:
    try:
        yield from res.iter_bytes()
    finally:
        res.close()
        client.close()


class SpeechTickets:
    """Single-use, short-lived ids for whispers the server itself wrote, so /api/tts
    only ever speaks Birbal's own whispers, never arbitrary text from a caller."""

    def __init__(self, ttl_seconds: float = 120.0, max_tickets: int = 2000, clock=None):
        import time

        self.ttl, self.max = ttl_seconds, max_tickets
        self.clock = clock or time.monotonic
        self.tickets: dict[str, tuple[str, str, float, str | None]] = {}
        self.lock = threading.Lock()

    def issue(self, text: str, lang: str, gender: str | None = None) -> str:
        import secrets

        ticket = secrets.token_urlsafe(16)
        now = self.clock()
        with self.lock:
            if len(self.tickets) >= self.max:  # drop expired, then the oldest
                self.tickets = {k: v for k, v in self.tickets.items() if v[2] > now}
                while len(self.tickets) >= self.max:
                    self.tickets.pop(next(iter(self.tickets)))
            self.tickets[ticket] = (text[:MAX_TEXT_CHARS], lang, now + self.ttl, gender)
        return ticket

    def redeem(self, ticket: str) -> tuple[str, str, str | None] | None:
        """(text, lang, gender): gender is set for a demo person's line, else None."""
        with self.lock:
            found = self.tickets.pop(ticket, None)
        if not found or found[2] < self.clock():
            return None
        return found[0], found[1], found[3]


class DailyBudget:
    """Characters ElevenLabs may speak per day, so the free monthly credits last.
    Birbal's whispers use ELEVENLABS_DAILY_CHARS; demo lines have their own budget
    (ELEVENLABS_DEMO_DAILY_CHARS), so playing demos never silences the whisper voice."""

    def __init__(self, clock=None, env: str = "ELEVENLABS_DAILY_CHARS", default: int = 2000):
        import datetime

        self.env, self.default = env, default
        self.today = clock or (lambda: datetime.date.today())
        self.day = None
        self.used = 0
        self.lock = threading.Lock()

    def limit(self) -> int:
        try:
            return max(0, int(_env(self.env) or self.default))
        except ValueError:
            return self.default

    def spend(self, chars: int) -> bool:
        with self.lock:
            if self.day != self.today():
                self.day, self.used = self.today(), 0
            if self.used + chars > self.limit():
                return False
            self.used += chars
            return True
