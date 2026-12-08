"""A call through Bolna: Bolna hears the caller and speaks; we decide every word.

Bolna's agent uses our server as its "Custom LLM": each time the caller finishes a phrase,
Bolna POSTs an OpenAI-style chat request to /bolna/v1/chat/completions. The agent's
system prompt is `call:{ticket}` (Bolna fills the ticket from the call's user_data), so
the request names its call. The phrase goes into the same conversation loop as the
browser (main.converse, through a PhoneTransport), and the text that loop would speak
for that phrase streams back as the reply, word for word.

No audio reaches us: Bolna sends text. This module never imports main (main imports it).
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import AsyncIterator

from . import obs, phone, signing
from .phone_call import CONVERSE_GRACE_S, Hooks, PhoneTransport

TURN_TIMEOUT_S = 25.0        # the longest a phrase's answer may take before the reply ends
MAX_PHRASE_CHARS = 2000
TICKET = re.compile(r"call:([A-Za-z0-9_-]{16,64})")
DTMF = re.compile(r"dtmf_number\s*:\s*([0-9*#]{1,32})", re.IGNORECASE)
TERMINAL = {"completed", "call-disconnected", "no-answer", "busy", "failed", "canceled",
            "cancelled", "stopped", "error", "ended", "hangup"}


def _text(content) -> str:
    """A message's text: a string, or OpenAI's list of parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(p.get("text", "") for p in content
                        if isinstance(p, dict) and isinstance(p.get("text"), str))
    return ""


def read_request(body) -> dict:
    """What we need from Bolna's chat request: the call's ticket (from the system prompt),
    the phrase (the user messages after the last assistant message), keypad digits, and
    whether to stream. Never raises."""
    out = {"ticket": None, "text": "", "digits": None, "stream": True}
    if not isinstance(body, dict):
        return out
    out["stream"] = body.get("stream") is not False
    messages = body.get("messages") if isinstance(body.get("messages"), list) else []
    for m in messages:
        if isinstance(m, dict) and m.get("role") == "system":
            found = TICKET.search(_text(m.get("content")))
            if found:
                out["ticket"] = found.group(1)
                break
    said: list[str] = []
    for m in reversed(messages):
        if not isinstance(m, dict):
            continue
        if m.get("role") == "assistant":
            break
        if m.get("role") == "user":
            said.append(_text(m.get("content")))
    said.reverse()
    phrase = []
    for part in said:
        keys = DTMF.search(part)
        if keys:
            out["digits"] = keys.group(1)
            part = DTMF.sub(" ", part)
        phrase.append(part)
    out["text"] = " ".join(" ".join(phrase).split())[:MAX_PHRASE_CHARS]
    return out


class _NoVoice:
    """PhoneTransport speaks through a speaker; on Bolna the reply text is the voice."""

    def say(self, text: str, lang: str) -> None:
        pass


class _Turn:
    def __init__(self) -> None:
        self.pieces: asyncio.Queue = asyncio.Queue()
        self.ask_open = False

    def say(self, text) -> None:
        if isinstance(text, str) and text.strip():
            self.pieces.put_nowait(text.strip())

    def finish(self) -> None:
        self.pieces.put_nowait(None)


class BolnaTransport(PhoneTransport):
    """The loop's transport for a Bolna call: what it says for a phrase goes to that
    phrase's waiting request; every card is still mirrored to the owner's screens."""

    def __init__(self, session: dict, lang: str, turns: dict) -> None:
        super().__init__(session, _NoVoice(), lang)
        self.turns = turns

    async def send_json(self, message: dict) -> None:
        turn = self.turns.get(message.get("id"))
        if turn is not None:
            kind = message.get("type")
            if kind == "result":
                turn.say((message.get("whisper") or {}).get("speak"))
                if message.get("confidence") == "ask":
                    turn.ask_open = True
                elif not turn.ask_open:
                    turn.finish()
            elif kind == "ask_sentence":
                turn.say(message.get("speak"))
            elif kind == "ask_end":
                turn.finish()
        await super().send_json(message)


class BolnaCall:
    """One live call. Ends after quiet_hangup_s without a phrase, after max_minutes, or
    when Bolna says the call is over (its webhook)."""

    def __init__(self, ticket: phone.CallTicket, hooks: Hooks, clock=time.monotonic) -> None:
        self.ticket, self.hooks, self.clock = ticket, hooks, clock
        self.turns: dict[str, _Turn] = {}
        self.count = 0
        self.began = self.last_request = clock()
        self.over = False
        self.s = "-"
        self.session: dict | None = None
        self.talk: asyncio.Task | None = None
        self.watch: asyncio.Task | None = None
        self.starting: asyncio.Future | None = None

    async def start(self) -> None:
        session = await asyncio.to_thread(self.hooks.new_session, self.ticket.owner)
        session["channel"] = "phone"
        session["public_base"] = self.ticket.base
        self.session, self.s = session, obs.short(session["id"])
        self.transport = BolnaTransport(session, self.ticket.lang, self.turns)
        self.talk = asyncio.create_task(self.hooks.converse(self.transport, session, screen=False))
        self.watch = asyncio.create_task(self._watch())
        obs.event("phone.stream", s=self.s, state="started", provider="bolna")
        signing.notify(self.ticket.owner, {"type": "call_started", "via": "phone"})

    @property
    def lang(self) -> str:
        return (self.session or {}).get("lang") or self.ticket.lang or "hi-Latn"

    async def turn(self, text: str, digits: str | None = None) -> AsyncIterator[str]:
        """The spoken answer to one phrase (or keypad press), piece by piece."""
        self.last_request = self.clock()
        if self.over or self.talk is None or self.talk.done():
            return
        if digits is not None:
            if digits.rstrip("#") != "111":  # only 1 pressed three times means anything
                return
            msg = {"type": "confirm", "who": "user", "method": "keypad",
                   "fingerprint": self.hooks.readback_fingerprint(self.session)}
        elif text:
            msg = {"type": "utterance", "text": text}
        else:
            return
        self.count += 1
        msg_id = f"b{self.count}"
        turn = self.turns[msg_id] = _Turn()
        self.transport.put({**msg, "id": msg_id})
        deadline = asyncio.get_running_loop().time() + TURN_TIMEOUT_S
        try:
            while True:
                left = deadline - asyncio.get_running_loop().time()
                if left <= 0:
                    break
                try:
                    piece = await asyncio.wait_for(turn.pieces.get(), left)
                except asyncio.TimeoutError:
                    obs.event("bolna.turn", s=self.s, state="timeout")
                    break
                if piece is None:
                    break
                yield piece
        finally:
            self.turns.pop(msg_id, None)
            self.last_request = self.clock()

    async def end(self, reason: str) -> None:
        """Once: the answer in progress may finish, the deal is saved, the minutes are
        counted, the screens are told."""
        if self.over:
            return
        self.over = True
        live.pop(self.ticket.token, None)
        current = asyncio.current_task()
        if self.watch and self.watch is not current:
            self.watch.cancel()
        try:
            if self.talk is not None:
                self.transport.finish()
                try:
                    await asyncio.wait_for(self.talk, CONVERSE_GRACE_S)
                except Exception:  # noqa: BLE001 - a timeout or a crash: the deal is saved anyway
                    pass
            if self.session is not None:
                await asyncio.to_thread(self.hooks.save_session, self.session)
        finally:
            seconds = self.clock() - self.began
            phone.calls.ended(self.ticket.owner, seconds)
            obs.event("phone.stream", s=self.s, state="ended", reason=reason, seconds=round(seconds),
                      phrases=self.count)
            signing.notify(self.ticket.owner, {"type": "call_ended", "reason": "ended", "via": "phone"})

    async def _watch(self) -> None:
        limits = phone.settings()
        while True:
            now = self.clock()
            quiet_left = self.last_request + limits.quiet_hangup_s - now
            time_left = self.began + limits.max_minutes * 60 - now
            if self.talk is not None and self.talk.done():
                reason = "converse stopped"
                break
            if not self.turns and quiet_left <= 0:
                reason = "quiet"
                break
            if time_left <= 0:
                reason = "time limit"
                break
            await asyncio.sleep(max(0.05, min(5.0, quiet_left if quiet_left > 0 else 5.0, time_left)))
        await self.end(reason)


live: dict[str, BolnaCall] = {}   # ticket -> the call it started


async def call_for(ticket: str | None, hooks: Hooks) -> BolnaCall | None:
    """The live call this ticket belongs to; its first request redeems the ticket and
    starts the call (a request arriving meanwhile waits for that start). None for a
    missing, unknown, expired or finished ticket."""
    if not ticket:
        return None
    call = live.get(ticket)
    if call is None:
        held = phone.calls.redeem(ticket)  # no await before this: only one request redeems
        if held is None:
            return None
        call = live[ticket] = BolnaCall(held, hooks)
        call.starting = asyncio.ensure_future(call.start())
    try:
        await asyncio.shield(call.starting)
    except Exception:
        if live.get(ticket) is call:
            live.pop(ticket, None)
            call.over = True
            phone.calls.ended(call.ticket.owner, 0.0)
        return None
    return None if call.over else call


async def on_event(body) -> str:
    """Bolna's webhook. A terminal status for one of our calls ends it (or releases its
    ticket if it never connected). Returns what happened, for the log."""
    if not isinstance(body, dict):
        return "ignored"
    data = body.get("data") if isinstance(body.get("data"), dict) else body
    execution = data.get("execution_id") or data.get("id") or body.get("execution_id") or body.get("id")
    status = data.get("status") or body.get("status")
    status = status.strip().lower() if isinstance(status, str) else ""
    if not isinstance(execution, str) or not execution or status not in TERMINAL:
        return "ignored"
    for call in list(live.values()):
        if call.ticket.call_sid and call.ticket.call_sid == execution:
            await call.end(f"bolna {status}")
            return "ended"
    token = phone.calls.ticket_for_sid(execution)
    if token:
        owner = phone.calls.cancel(token)
        if owner:
            signing.notify(owner, {"type": "call_ended", "reason": "not_connected", "via": "phone"})
            return "released"
    return "unknown"


def chunk(content: str | None, finish: str | None = None, *, role: bool = False) -> str:
    delta: dict = {}
    if role:
        delta["role"] = "assistant"
    if content is not None:
        delta["content"] = content
    body = {"id": "chatcmpl-birbal", "object": "chat.completion.chunk", "created": int(time.time()),
            "model": "birbal", "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
    return "data: " + json.dumps(body, ensure_ascii=False) + "\n\n"


def whole(text: str) -> dict:
    return {"id": "chatcmpl-birbal", "object": "chat.completion", "created": int(time.time()),
            "model": "birbal",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}
