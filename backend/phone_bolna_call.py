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

from . import agent, obs, phone, signing, whispers
from .adapters import search_tavily
from .phone_call import CONVERSE_GRACE_S, Hooks, PhoneTransport

TURN_TIMEOUT_S = 25.0        # the longest a phrase's answer may take before the reply ends
# A reply stays open this long for a web search's answer still to come (the search's own
# limit and the answer's time): Bolna lets us speak only in reply to a request.
SEARCH_WAIT_S = search_tavily.TIMEOUT_SECONDS + 30.0
SEARCH_POLL_S = 0.25
MAX_PHRASE_CHARS = 2000
TICKET = re.compile(r"call:([A-Za-z0-9_-]{16,64})")
DTMF = re.compile(r"dtmf_number\s*:\s*([0-9*#]{1,32})", re.IGNORECASE)
ANSWERED = {"completed", "call-disconnected", "stopped", "ended", "hangup"}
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
    every user message's text in order (`users`), the user messages after the last
    assistant message (`trailing`), and whether to stream. Never raises."""
    out = {"ticket": None, "users": [], "trailing": [], "stream": True}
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
    for m in messages:
        if not isinstance(m, dict):
            continue
        if m.get("role") == "assistant":
            out["trailing"] = []
        elif m.get("role") == "user":
            text = _text(m.get("content"))[:MAX_PHRASE_CHARS]
            out["users"].append(text)
            out["trailing"].append(text)
    return out


def split_keys(parts: list[str]) -> tuple[str, str | None]:
    """The spoken words, and the keypad digits (the last `dtmf_number:` seen), in some user messages."""
    digits, words = None, []
    for part in parts:
        for keys in DTMF.finditer(part):
            digits = keys.group(1)
        words.append(DTMF.sub(" ", part))
    return " ".join(" ".join(words).split())[:MAX_PHRASE_CHARS], digits


def over_line(lang: str) -> str:
    return whispers.compose_notice("call_over", lang)["speak"]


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


class _Reply:
    """What Birbal said in answer to one request, kept so a retried request gets the same
    words instead of handling the phrase twice (a payment logged twice)."""

    def __init__(self, phrase: str) -> None:
        self.phrase = phrase
        self.said: list[str] = []
        self.done = asyncio.Event()


class BolnaTransport(PhoneTransport):
    """The loop's transport for a Bolna call: what it says for a phrase goes to that
    phrase's waiting request; the answer to a web search that came back (ids "w1"...)
    goes to `later`, spoken on the next reply that is open; every card is still mirrored
    to the owner's screens."""

    def __init__(self, session: dict, lang: str, turns: dict, later: asyncio.Queue | None = None) -> None:
        super().__init__(session, _NoVoice(), lang)
        self.turns = turns
        self.later = later if later is not None else asyncio.Queue()

    async def send_json(self, message: dict) -> None:
        turn = self.turns.get(message.get("id"))
        if turn is None and str(message.get("id") or "").startswith("w"):
            kind = message.get("type")
            if kind == "result":
                speak = (message.get("whisper") or {}).get("speak")
                if isinstance(speak, str) and speak.strip():
                    self.later.put_nowait(speak.strip())
            elif kind == "ask_sentence" and isinstance(message.get("speak"), str) and message["speak"].strip():
                self.later.put_nowait(message["speak"].strip())
        elif turn is not None:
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
        self.seen = 0                      # user messages handled, counted over Bolna's whole list
        self.last: _Reply | None = None    # the last request's answer, for a retry
        # Minutes count from when the call was placed (it rang and was answered before the
        # first phrase): counting high fails closed.
        self.began = ticket.issued_at if ticket.issued_at else clock()
        self.last_request = clock()
        self.over = False
        self.s = "-"
        self.session: dict | None = None
        self.talk: asyncio.Task | None = None
        self.watch: asyncio.Task | None = None
        self.starting: asyncio.Future | None = None
        self.later: asyncio.Queue = asyncio.Queue()  # a web search's answer, waiting for a reply

    async def start(self) -> None:
        session = await asyncio.to_thread(self.hooks.new_session, self.ticket.owner)
        if self.over:  # Bolna said the call ended while the session was loading
            return
        session["channel"] = "phone"
        session["public_base"] = self.ticket.base
        self.session, self.s = session, obs.short(session["id"])
        self.transport = BolnaTransport(session, self.ticket.lang, self.turns, self.later)
        self.talk = asyncio.create_task(self.hooks.converse(self.transport, session, screen=False))
        self.watch = asyncio.create_task(self._watch())
        obs.event("phone.stream", s=self.s, state="started", provider="bolna")
        signing.notify(self.ticket.owner, {"type": "call_started", "via": "phone"})

    @property
    def lang(self) -> str:
        return (self.session or {}).get("lang") or self.ticket.lang or "hi-Latn"

    def _new_parts(self, users: list[str], trailing: list[str]) -> list[str] | None:
        """The user messages not handled yet, or None when this request repeats the last one
        (Bolna retried it). Bolna sends the whole conversation each time, so the count of
        user messages says what is new, even when a cut-off reply is missing from it."""
        if len(users) > self.seen:
            parts, self.seen = users[self.seen:], len(users)
            return parts
        if len(users) == self.seen and users:
            return None
        # Fewer than we handled: Bolna trimmed its history. What follows its last reply is
        # new unless it is the phrase just answered.
        self.seen = len(users)
        phrase = " ".join(" ".join(trailing).split())
        return None if self.last is not None and phrase == self.last.phrase else trailing

    async def reply(self, users: list[str], trailing: list[str]) -> AsyncIterator[str]:
        """The spoken answer to one request, piece by piece: its new phrase first, then
        1 1 1 on the keypad (the borrower's yes to the read-back open by then)."""
        self.last_request = self.clock()
        if self.over or self.talk is None or self.talk.done():
            yield over_line(self.lang)
            return
        parts = self._new_parts(users, trailing)
        if parts is None:  # a retry: the same words again, never the phrase handled twice
            last = self.last
            if last is not None:
                try:
                    await asyncio.wait_for(last.done.wait(), TURN_TIMEOUT_S)
                except asyncio.TimeoutError:
                    pass
                for piece in last.said:
                    yield piece
            return
        speech, digits = split_keys(parts)
        record = self.last = _Reply(" ".join(" ".join(parts).split()))
        # The yes is to the read-back the borrower heard: the one open before this request's
        # words are handled. If those words open or change a read-back, the yes is refused as
        # stale and the new read-back is spoken, never signed unheard.
        heard_readback = self.hooks.readback_fingerprint(self.session)
        try:
            # A search's answer that came back while no reply was open: said first.
            async for piece in self._search_answers(wait=False):
                record.said.append(piece)
                yield piece
            if speech:
                async for piece in self._one({"type": "utterance", "text": speech}):
                    record.said.append(piece)
                    yield piece
            # Any other keys mean nothing; nor does 1 1 1 with no read-back heard before it.
            if digits is not None and digits.rstrip("#") == "111" and heard_readback:
                confirm = {"type": "confirm", "who": "user", "method": "keypad",
                           "fingerprint": heard_readback}
                async for piece in self._one(confirm):
                    record.said.append(piece)
                    yield piece
            # A search still running: this reply stays open for its answer. If the caller
            # speaks first, Bolna drops this reply and the answer goes with the next one.
            async for piece in self._search_answers(wait=True):
                record.said.append(piece)
                yield piece
        finally:
            record.done.set()
            self.last_request = self.clock()

    async def _search_answers(self, wait: bool) -> AsyncIterator[str]:
        """What Birbal says with a web search's results: what is already here, and with
        `wait`, what comes while a search is still open (at most SEARCH_WAIT_S)."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + SEARCH_WAIT_S
        while True:
            try:
                piece = self.later.get_nowait()
            except asyncio.QueueEmpty:
                if (not wait or self.over or self.session is None or loop.time() >= deadline
                        or agent.searches_open(self.session) == 0):
                    return
                try:  # polled: the count drops just after the answer's last words
                    piece = await asyncio.wait_for(self.later.get(), SEARCH_POLL_S)
                except asyncio.TimeoutError:
                    continue
            yield piece

    async def _one(self, msg: dict) -> AsyncIterator[str]:
        """One message through the conversation loop; what it says for it, piece by piece."""
        if self.over:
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

    async def end(self, reason: str) -> None:
        """Once: the answer in progress may finish, the deal is saved, the minutes are
        counted, the screens are told."""
        if self.over:
            return
        self.over = True
        live.pop(self.ticket.token, None)
        for waiting in list(self.turns.values()):  # requests still waiting end now, not in 25 s
            waiting.finish()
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
_ending: set[asyncio.Task] = set()  # calls ending in the background (the loop keeps weak references)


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
            # In the background: Bolna gets its 200 at once, while the answer in progress
            # finishes and the deal is saved.
            task = asyncio.create_task(call.end(f"bolna {status}"))
            _ending.add(task)
            task.add_done_callback(_ending.discard)
            return "ended"
    pending = phone.calls.ticket_for_sid(execution)
    if pending:
        # Answered but never spoken in: it still counts the time it was on.
        charge = phone.calls.age(pending) if status in ANSWERED else 0.0
        owner = phone.calls.cancel(pending, charge=charge)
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
