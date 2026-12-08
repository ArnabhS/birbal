"""The phone line: settings and status. Birbal calls an allowed phone through Twilio.

Everything is read from the environment at call time, never at import time."""

from __future__ import annotations

import os
from dataclasses import dataclass

from .adapters import phone_twilio, stt_elevenlabs, tts_elevenlabs


@dataclass(frozen=True)
class Settings:
    daily_calls: int
    daily_minutes: int
    max_minutes: int
    quiet_hangup_s: int = 180
    ticket_s: int = 120


def _int_env(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, "").strip())
    except ValueError:
        return default
    return value if value > 0 else default


def settings() -> Settings:
    return Settings(daily_calls=_int_env("PHONE_DAILY_CALLS", 5),
                    daily_minutes=_int_env("PHONE_DAILY_MINUTES", 30),
                    max_minutes=_int_env("PHONE_MAX_MINUTES", 10))


def allowed_numbers() -> set[str]:
    raw = os.environ.get("PHONE_ALLOWED_NUMBERS", "")
    numbers = (phone_twilio.normalise_number(part) for part in raw.split(","))
    return {n for n in numbers if n}


def status(public_base: str) -> dict:
    """Whether the call button works, and if not, why (the first reason that applies)."""
    if os.environ.get("PHONE_CALLS", "").strip().lower() != "on":
        reason = "turned off"
    elif not phone_twilio.configured():
        reason = "key not set"
    elif not (tts_elevenlabs.configured() and stt_elevenlabs.configured()):
        reason = "voice key not set"
    elif not allowed_numbers():
        reason = "no allowed numbers"
    elif not public_base.startswith("https://"):
        reason = "needs public https address"
    else:
        return {"enabled": True, "reason": None}
    return {"enabled": False, "reason": reason}


def stream_url(public_base: str) -> str:
    return "wss://" + public_base.removeprefix("https://").rstrip("/") + "/phone/stream"
