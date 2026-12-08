"""The phone line: settings and status. Birbal calls an allowed phone through Twilio.

Everything is read from the environment at call time, never at import time."""

from __future__ import annotations

import datetime
import os
import secrets
import threading
import time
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


IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def _ist_today() -> datetime.date:
    return datetime.datetime.now(IST).date()


class CallRefused(Exception):
    """A call may not start now; `reason` is one of "call already on", "daily calls used",
    "daily minutes used"."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class CallTicket:
    owner: str
    lang: str
    base: str
    issued_at: float
    call_sid: str = ""


class CallRegistry:
    """Who has a call on, and today's totals. In memory: a restart forgets them, which
    only loosens the daily caps for that day; Twilio's own time limit still ends every call.
    A ticket is single use and proves a stream is for a call we placed."""

    def __init__(self, clock=time.monotonic, today=_ist_today):
        self.clock, self.today = clock, today
        self.lock = threading.Lock()
        self.tickets: dict[str, CallTicket] = {}    # issued, not yet redeemed
        self.connected: dict[str, CallTicket] = {}  # owner -> call on the line
        self.day = None
        self.calls_today = 0
        self.seconds_today = 0.0

    def _roll_day(self) -> None:
        if self.day != self.today():
            self.day, self.calls_today, self.seconds_today = self.today(), 0, 0.0

    def _expired(self, ticket: CallTicket) -> bool:
        return self.clock() - ticket.issued_at >= settings().ticket_s

    def _issued_for(self, owner: str) -> list[str]:
        return [t for t, v in self.tickets.items() if v.owner == owner]

    def _holds(self, owner: str) -> bool:
        return owner in self.connected or any(
            not self._expired(self.tickets[t]) for t in self._issued_for(owner))

    def issue(self, owner: str, lang: str, base: str) -> str:
        with self.lock:
            self._roll_day()
            if self._holds(owner):
                raise CallRefused("call already on")
            limits = settings()
            if self.calls_today >= limits.daily_calls:
                raise CallRefused("daily calls used")
            if self.seconds_today >= limits.daily_minutes * 60:
                raise CallRefused("daily minutes used")
            for old in self._issued_for(owner):  # expired and never cancelled
                del self.tickets[old]
            self.calls_today += 1
            ticket = secrets.token_urlsafe(24)
            self.tickets[ticket] = CallTicket(owner, lang, base, self.clock())
            return ticket

    def attach_sid(self, ticket: str, call_sid: str) -> None:
        with self.lock:
            held = self.tickets.get(ticket)
            if held:
                held.call_sid = call_sid

    def redeem(self, ticket: str) -> CallTicket | None:
        with self.lock:
            held = self.tickets.pop(ticket, None)
            if held is None or self._expired(held):
                return None
            self.connected[held.owner] = held
            return held

    def cancel(self, ticket: str) -> str | None:
        with self.lock:
            held = self.tickets.pop(ticket, None)
            return held.owner if held else None

    def live(self, owner: str) -> bool:
        with self.lock:
            return self._holds(owner)

    def ended(self, owner: str, seconds: float) -> None:
        with self.lock:
            self._roll_day()
            self.connected.pop(owner, None)
            self.seconds_today += max(0.0, seconds)


calls = CallRegistry()
