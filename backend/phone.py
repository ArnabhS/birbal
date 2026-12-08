"""The phone line: settings and status. Birbal calls an allowed phone through Bolna (the
default) or Twilio (PHONE_PROVIDER=twilio).

Everything is read from the environment at call time, never at import time."""

from __future__ import annotations

import datetime
import os
import secrets
import threading
import time
from dataclasses import dataclass

from . import signing
from .adapters import phone_bolna, phone_twilio, stt_elevenlabs, tts_elevenlabs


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


PROVIDERS = ("bolna", "twilio")


def provider() -> str:
    """Who places the call: "bolna" (default) or "twilio". An unknown value means Bolna."""
    value = os.environ.get("PHONE_PROVIDER", "").strip().lower()
    return value if value in PROVIDERS else "bolna"


def status() -> dict:
    """Whether the call button works, and if not, why (the first reason that applies).
    Bolna hears and speaks the call itself, so it needs no ElevenLabs keys of ours."""
    bolna = provider() == "bolna"
    if os.environ.get("PHONE_CALLS", "").strip().lower() != "on":
        reason = "turned off"
    elif not (phone_bolna.configured() if bolna else phone_twilio.configured()):
        reason = "key not set"
    elif not bolna and not (tts_elevenlabs.configured() and stt_elevenlabs.configured()):
        reason = "voice key not set"
    elif not allowed_numbers():
        reason = "no allowed numbers"
    elif not signing.public_https_base():
        reason = "needs public https address"
    else:
        return {"enabled": True, "reason": None}
    return {"enabled": False, "reason": reason}


def ticket_window() -> float:
    """How long a new call's ticket waits to be redeemed. Twilio redeems it when the call's
    audio connects (about when it is answered). Bolna redeems it only with the first phrase
    after its welcome line, so a Bolna ticket waits the whole call's length too; Bolna's
    webhook releases it early when the call ends or is never answered."""
    limits = settings()
    if provider() == "bolna":
        return float(limits.ticket_s + limits.max_minutes * 60)
    return float(limits.ticket_s)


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
    token: str = ""
    reserved: float = 0.0     # seconds counted against today's total when it was issued
    connected_at: float = 0.0
    window: float = 0.0       # how long it may wait to be redeemed (0: settings().ticket_s)


class CallRegistry:
    """Who has a call on, and today's totals. In memory: a restart forgets them, which
    only loosens the daily caps for that day; Twilio's own time limit still ends every call.
    A ticket is single use and proves a stream is for a call we placed. Only one call may be
    live on the whole server (owner ids are not secret enough to be a limit alone).
    Minutes fail closed: a call reserves its full allowed length when issued and `ended`
    refunds the unused part."""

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
        return self.clock() - ticket.issued_at >= (ticket.window or settings().ticket_s)

    def _drop_stale(self) -> None:
        """A connected call older than its time limit plus a minute is over, even if the
        stream handler never said so. It keeps its full reservation (no refund)."""
        limit = settings().max_minutes * 60 + 60
        for owner in [o for o, c in self.connected.items() if self.clock() - c.connected_at > limit]:
            del self.connected[owner]

    def _issued_for(self, owner: str) -> list[str]:
        return [t for t, v in self.tickets.items() if v.owner == owner]

    def _holds(self, owner: str) -> bool:
        self._drop_stale()
        return owner in self.connected or any(
            not self._expired(self.tickets[t]) for t in self._issued_for(owner))

    def _any_live(self) -> bool:
        self._drop_stale()
        return bool(self.connected) or any(not self._expired(t) for t in self.tickets.values())

    def issue(self, owner: str, lang: str, base: str, window: float = 0.0) -> str:
        with self.lock:
            self._roll_day()
            if self._holds(owner) or self._any_live():
                raise CallRefused("call already on")
            limits = settings()
            reserve = float(limits.max_minutes * 60)
            if self.calls_today >= limits.daily_calls:
                raise CallRefused("daily calls used")
            if self.seconds_today + reserve > limits.daily_minutes * 60:
                raise CallRefused("daily minutes used")
            for old in self._issued_for(owner):  # expired and never cancelled keep their reservation
                del self.tickets[old]
            self.calls_today += 1
            self.seconds_today += reserve
            ticket = secrets.token_urlsafe(24)
            self.tickets[ticket] = CallTicket(owner, lang, base, self.clock(), token=ticket, reserved=reserve,
                                              window=window)
            return ticket

    def attach_sid(self, ticket: str, call_sid: str) -> None:
        with self.lock:
            held = self.tickets.get(ticket)
            if held is None:  # the stream may have redeemed it before we got here
                held = next((c for c in self.connected.values() if c.token == ticket), None)
            if held:
                held.call_sid = call_sid

    def sid_of(self, ticket: str) -> str:
        with self.lock:
            held = self.tickets.get(ticket)
            return held.call_sid if held else ""

    def lang_of(self, ticket: str) -> str | None:
        """The language of a ticket's call, issued or connected (for the "call over" line)."""
        with self.lock:
            held = self.tickets.get(ticket) or next((c for c in self.connected.values() if c.token == ticket), None)
            return held.lang if held else None

    def age(self, ticket: str) -> float:
        """Seconds since an unredeemed ticket was issued (0 when there is none)."""
        with self.lock:
            held = self.tickets.get(ticket)
            return self.clock() - held.issued_at if held else 0.0

    def ticket_for_sid(self, call_sid: str) -> str | None:
        """The unredeemed ticket of the call the provider knows by this id."""
        with self.lock:
            return next((t for t, v in self.tickets.items() if call_sid and v.call_sid == call_sid), None)

    def redeem(self, ticket: str) -> CallTicket | None:
        with self.lock:
            held = self.tickets.pop(ticket, None)
            if held is None or self._expired(held):
                return None
            held.connected_at = self.clock()
            self.connected[held.owner] = held
            return held

    def cancel(self, ticket: str, charge: float = 0.0) -> str | None:
        """Release a ticket never redeemed. `charge`: seconds it still counts for (a call
        Twilio refused costs nothing; one that rang out unconnected costs `charge`)."""
        with self.lock:
            held = self.tickets.pop(ticket, None)
            if held is None:
                return None
            self._roll_day()
            self.seconds_today = max(0.0, self.seconds_today - held.reserved + charge)
            return held.owner

    def live(self, owner: str) -> bool:
        with self.lock:
            return self._holds(owner)

    def ended(self, owner: str, seconds: float) -> None:
        with self.lock:
            self._roll_day()
            held = self.connected.pop(owner, None)
            reserved = held.reserved if held else 0.0
            self.seconds_today = max(0.0, self.seconds_today - reserved + max(0.0, seconds))


calls = CallRegistry()
