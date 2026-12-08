"""The call itself, on /phone/stream: Twilio streams the call's audio here.

    Twilio media frames (μ-law, 8 kHz) -> EnergyGate (phrases, as the browser's mic.js
    finds them) -> ScribeLink (ElevenLabs Scribe realtime, server side, committed on
    each pause) -> final text -> the shared conversation loop (main.converse, through a
    PhoneTransport) -> PhoneSpeaker (ElevenLabs voice in μ-law, back into the call).
    Every card is also mirrored to the owner's open screens (signing.notify).

Audio is held only in memory while it is forwarded; it is never written to disk or to
logs. This module never imports main (main imports it): main hands its pieces in `Hooks`.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import math
import os
import re
import time
from collections import deque
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from starlette.websockets import WebSocketDisconnect

from . import obs, phone, signing
from .adapters import phone_twilio, stt_elevenlabs, tts_elevenlabs

START_TIMEOUT_S = 10.0       # how long Twilio has to send its "start" frame
CONVERSE_GRACE_S = 20.0      # after a hang-up, how long the answer in progress may finish
MAX_FRAME_CHARS = 16_384     # a Twilio frame is well under 1 KB
MAX_TICKET_CHARS = 64
KEYPAD_PRESSES = 3           # 1 pressed this many times confirms the open read-back
KEYPAD_GAP_S = 3.0           # each press within this long of the one before


@dataclass(frozen=True)
class Hooks:
    """What the call needs from main (imported there, never here)."""
    converse: Callable[..., Awaitable[None]]
    new_session: Callable[[str], dict]
    save_session: Callable[[dict], None]
    budget: Any  # tts_elevenlabs.DailyBudget: whispers spoken by ElevenLabs today (required: fail closed)
    # The fingerprint of the read-back waiting for a yes in this session (None when none is open).
    readback_fingerprint: Callable[[dict], str | None] = lambda session: None


# --- phrases: an energy gate on the μ-law audio --------------------------------------------------
#
# A port of frontend/src/lib/mic.js PhraseRecorder.onChunk, for 8 kHz μ-law.

SAMPLE_RATE = 8000
CHUNK_MS = 200
CHUNK_BYTES = SAMPLE_RATE * CHUNK_MS // 1000   # ten 20 ms frames
PRE_ROLL_CHUNKS = 2
END_SILENCE_MS = 800
MIN_SPEECH_MS = 250
MAX_PHRASE_MS = 15_000


def _ulaw_linear(byte: int) -> int:
    """G.711 μ-law byte -> 16-bit sample."""
    u = ~byte & 0xFF
    sample = (((u & 0x0F) << 3) + 0x84) << ((u >> 4) & 0x07)
    sample -= 0x84
    return -sample if u & 0x80 else sample


_ULAW_SQUARED = [(_ulaw_linear(b) / 32768) ** 2 for b in range(256)]


def rms(chunk: bytes) -> float:
    return math.sqrt(sum(_ULAW_SQUARED[b] for b in chunk) / len(chunk)) if chunk else 0.0


class EnergyGate:
    """Finds phrases in the call's audio. `feed` returns events: ("start", b""), then
    ("audio", 200 ms chunk) for the phrase (with pre-roll), then ("end", b"") after 800 ms
    of silence or 15 s, or ("cancel", b"") when there was under 250 ms of speech."""

    def __init__(self) -> None:
        self.noise_floor = 0.005
        self._reset()

    def _reset(self) -> None:
        self.buffer = bytearray()
        self.pre_roll: list[bytes] = []
        self.in_phrase = False
        self.speech_ms = self.silence_ms = self.phrase_ms = 0

    def drop(self) -> bool:
        """Birbal is speaking: forget what was heard, and any half-heard phrase. True when a
        phrase was in progress (its audio already went to Scribe and must be committed)."""
        cut = self.in_phrase
        self._reset()
        return cut

    def feed(self, frame: bytes) -> list[tuple[str, bytes]]:
        self.buffer += frame
        events: list[tuple[str, bytes]] = []
        while len(self.buffer) >= CHUNK_BYTES:
            chunk = bytes(self.buffer[:CHUNK_BYTES])
            del self.buffer[:CHUNK_BYTES]
            events += self._chunk(chunk)
        return events

    def _chunk(self, chunk: bytes) -> list[tuple[str, bytes]]:
        volume = rms(chunk)
        is_speech = volume > max(0.012, self.noise_floor * 2.5)
        if not is_speech:
            self.noise_floor = 0.95 * self.noise_floor + 0.05 * volume
        if not self.in_phrase:
            self.pre_roll = (self.pre_roll + [chunk])[-PRE_ROLL_CHUNKS:]
            if not is_speech:
                return []
            events = [("start", b"")] + [("audio", c) for c in self.pre_roll]
            self.pre_roll = []
            self.in_phrase = True
            self.speech_ms, self.silence_ms, self.phrase_ms = CHUNK_MS, 0, CHUNK_MS * PRE_ROLL_CHUNKS
            return events
        events = [("audio", chunk)]
        self.phrase_ms += CHUNK_MS
        if is_speech:
            self.speech_ms += CHUNK_MS
            self.silence_ms = 0
        else:
            self.silence_ms += CHUNK_MS
        if self.silence_ms >= END_SILENCE_MS or self.phrase_ms >= MAX_PHRASE_MS:
            events.append(("end", b"") if self.speech_ms >= MIN_SPEECH_MS else ("cancel", b""))
            self.in_phrase = False
            self.speech_ms = self.silence_ms = self.phrase_ms = 0
        return events


# --- speech to text: ElevenLabs Scribe, server side ----------------------------------------------
#
# The same protocol as frontend/src/lib/scribe_stt.js, with μ-law audio and our key.

SCRIBE_CONNECT_TIMEOUT_S = 6.0
SCRIBE_MAX_FAILURES = 3
SCRIBE_MAX_QUEUED = 200   # messages waiting for a connection (a 15 s phrase is 76)
MIN_COMMIT_BYTES = SAMPLE_RATE * 3 // 10   # 0.3 s: Scribe ends the session on a shorter commit
SILENCE = b"\xff"         # one μ-law sample of silence
# What Scribe sometimes writes for breath or a cough: not a phrase.
NOISE = re.compile(r"^(h+m+|u+m+|a+h+|हम्म*|उम्म*|अं|হুম|\(.*\)|\[.*\])$", re.IGNORECASE)
# Errors that won't fix themselves by reconnecting.
SCRIBE_FATAL = {"auth_error", "quota_exceeded", "unaccepted_terms", "resource_exhausted"}
SCRIBE_ERROR = re.compile(r"error|exceeded|limited|throttled")

# The websockets library logs whole frames at DEBUG: its logger here never goes below INFO.
_scribe_ws_log = logging.getLogger("birbal.scribe.ws")
_scribe_ws_log.setLevel(logging.INFO)


def scribe_connect(url: str, headers: dict):
    """Open a Scribe realtime socket (awaitable). Tests replace this."""
    from websockets.asyncio.client import connect

    return connect(url, additional_headers=headers, open_timeout=SCRIBE_CONNECT_TIMEOUT_S,
                   logger=_scribe_ws_log)


def _scribe_url() -> str:
    params = {"model_id": os.environ.get("ELEVENLABS_STT_MODEL", "").strip(),
              "audio_format": "ulaw_8000", "commit_strategy": "manual"}
    return f"{stt_elevenlabs.REALTIME_WS}?{urlencode(params)}"


def _audio_message(audio: bytes, commit: bool) -> str:
    return json.dumps({"message_type": "input_audio_chunk", "audio_base_64": base64.b64encode(audio).decode(),
                       "commit": commit, "sample_rate": SAMPLE_RATE})


class ScribeLink:
    """One Scribe connection for the call, opened on the first audio and reopened after
    ElevenLabs closes it (it does after a quiet spell). `send` and `commit` only queue, so
    the frame loop never waits on the network. Final texts go to `on_final(text)`, except
    those of commits made with keep=False (a cough, or a phrase cut off when Birbal began
    speaking): those are committed so they aren't glued onto the next phrase, and their
    text is dropped, as the browser does."""

    def __init__(self, on_final: Callable[[str], None], connect=None, log_id: str = "-") -> None:
        self.on_final = on_final
        self.connect = connect or scribe_connect
        self.log_id = log_id
        # (message, keep): keep is None for audio, True/False for a commit
        self.outgoing: deque[tuple[str, bool | None]] = deque(maxlen=SCRIBE_MAX_QUEUED)
        self.sent_keeps: deque[bool] = deque()  # commits sent on this connection, in order
        self.wake = asyncio.Event()
        self.task: asyncio.Task | None = None
        self.ws = None
        self.since_commit = 0  # audio bytes queued since the last commit
        self.failures = 0
        self.off = False       # too many failures: nothing more is sent this call

    async def send(self, chunk: bytes) -> None:
        if self.off:
            return
        self.outgoing.append((_audio_message(chunk, False), None))
        self.since_commit += len(chunk)
        self._pump_soon()

    async def commit(self, keep: bool = True) -> None:
        if self.off or not self.since_commit:
            return
        if self.since_commit < MIN_COMMIT_BYTES:  # Scribe ends the session on a shorter commit
            self.outgoing.append((_audio_message(SILENCE * (MIN_COMMIT_BYTES - self.since_commit), False), None))
        self.outgoing.append((_audio_message(b"", True), keep))
        self.since_commit = 0
        self._pump_soon()

    async def close(self) -> None:
        self.off = True
        self.outgoing.clear()
        if self.task and not self.task.done():
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        await self._close_ws()

    def _pump_soon(self) -> None:
        self.wake.set()
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self._pump())

    async def _close_ws(self) -> None:
        ws, self.ws = self.ws, None
        if ws is not None:
            try:
                await ws.close()
            except Exception:  # noqa: BLE001 - already closed
                pass

    async def _pump(self) -> None:
        """Hold one connection open and send what is queued, until it closes."""
        try:
            self.ws = await asyncio.wait_for(self.connect(_scribe_url(), {
                "xi-api-key": os.environ.get("ELEVENLABS_API_KEY", "").strip()}), SCRIBE_CONNECT_TIMEOUT_S)
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001 - any connect failure is one failure
            self.outgoing.clear()  # this phrase is lost; the next one tries again
            self._failed(type(err).__name__)
            return
        started = asyncio.Event()
        reader = asyncio.create_task(self._read(self.ws, started))
        woken = None
        try:
            await asyncio.wait_for(started.wait(), SCRIBE_CONNECT_TIMEOUT_S)
            while not reader.done() and not self.off:
                while self.outgoing:
                    message, keep = self.outgoing.popleft()
                    if keep is not None:  # noted first: the answer may come before send returns
                        self.sent_keeps.append(keep)
                    await self.ws.send(message)
                self.wake.clear()
                woken = asyncio.ensure_future(self.wake.wait())
                await asyncio.wait({woken, reader}, return_when=asyncio.FIRST_COMPLETED)
                woken.cancel()
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001 - a broken connection; the next audio reopens
            self._failed(type(err).__name__)
        finally:
            if woken is not None:
                woken.cancel()
            reader.cancel()
            self.sent_keeps.clear()  # commits sent on this connection never come back now
            await self._close_ws()
            if self.outgoing and not self.off:  # queued while this connection was closing
                self.task = asyncio.create_task(self._pump())

    async def _read(self, ws, started: asyncio.Event) -> None:
        try:
            async for raw in ws:
                try:
                    msg = json.loads(raw)
                except (TypeError, ValueError):
                    continue
                if not isinstance(msg, dict):
                    continue
                kind = str(msg.get("message_type") or "")
                if kind == "session_started":
                    started.set()
                elif kind == "committed_transcript":
                    self.failures = 0
                    keep = self.sent_keeps.popleft() if self.sent_keeps else False
                    text = str(msg.get("text") or "").strip()
                    if keep and text and not NOISE.match(text):
                        self.on_final(text)
                elif msg.get("error") or kind in SCRIBE_FATAL or SCRIBE_ERROR.search(kind):
                    self._failed(kind or "error", fatal=kind in SCRIBE_FATAL)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - the socket closed under us
            pass

    def _failed(self, kind: str, fatal: bool = False) -> None:
        self.failures += 1
        if fatal or self.failures >= SCRIBE_MAX_FAILURES:
            self.off = True
            self.outgoing.clear()
            self.wake.set()
        obs.event("phone.scribe", s=self.log_id, ok=False, error=kind[:40], off=self.off)


# --- the voice: ElevenLabs into the call ------------------------------------------------------------

FRAME_BYTES = 160            # 20 ms of 8 kHz μ-law
QUIET_AFTER_MARK_S = 0.3     # the call is heard again this long after the last mark
MARK_GRACE_S = 3.0           # a mark Twilio never echoes doesn't leave the call deaf
VOICE_MAX_FAILURES = 2


def elevenlabs_synth(text: str, lang: str) -> Iterator[bytes]:
    """Birbal's voice as 8 kHz μ-law, streamed. Tests replace this."""
    client, res = tts_elevenlabs.open_stream(text, lang, output_format="ulaw_8000")
    yield from tts_elevenlabs.audio_chunks(client, res)


class PhoneSpeaker:
    """Speaks into the call, one item at a time (never overlapping, never cut off). After
    each item a mark `w<n>`; Twilio echoes it when it has played. `speaking` is True from
    the first frame sent until 300 ms after the last mark comes back."""

    def __init__(self, send: Callable[[str], Awaitable[None]], stream_sid: str, synth=None,
                 *, budget, clock=time.monotonic, log_id: str = "-") -> None:
        self.send, self.stream_sid = send, stream_sid
        self.synth = synth or elevenlabs_synth
        self.budget, self.clock, self.log_id = budget, clock, log_id
        self.items: deque[tuple[str, str]] = deque()
        self.task: asyncio.Task | None = None
        self.count = 0
        self.failures = 0
        self.off = False
        self.closed = False
        self._busy = False             # sending an item's frames
        self._marks: set[str] = set()  # sent, not yet echoed
        self._play_end = 0.0           # when Twilio should finish playing what was sent
        self._quiet_until = 0.0

    @property
    def speaking(self) -> bool:
        now = self.clock()
        if self._busy:
            return True
        if self._marks and now < self._play_end + MARK_GRACE_S:
            return True
        return now < self._quiet_until

    def say(self, text: str, lang: str) -> None:
        if self.off or self.closed or not (text or "").strip():
            return
        self.items.append((text, lang))
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self._work())

    def on_mark(self, name: str) -> None:
        if name in self._marks:
            self._marks.discard(name)
            if not self._marks:
                self._quiet_until = self.clock() + QUIET_AFTER_MARK_S

    def close(self) -> None:
        self.closed = True
        self.items.clear()
        if self.task and not self.task.done():
            self.task.cancel()

    async def _work(self) -> None:
        while self.items and not (self.off or self.closed):
            await self._play(*self.items.popleft())

    async def _frame(self, audio: bytes) -> None:
        self._busy = True
        self._play_end = max(self._play_end, self.clock()) + len(audio) / SAMPLE_RATE
        await self._send(phone_twilio.media_message(self.stream_sid, audio))

    async def _send(self, text: str) -> None:
        try:
            await self.send(text)
        except Exception:
            self.closed = True  # the call is gone
            raise

    async def _play(self, text: str, lang: str) -> None:
        if not self.budget.spend(len(text)):
            self._failed("budget")
            return
        sent, failed, chunks = 0, False, None
        try:
            chunks = self.synth(text, lang)
            buffer = b""
            while True:
                chunk = await asyncio.to_thread(next, chunks, None)
                if chunk is None:
                    break
                buffer += chunk
                while len(buffer) >= FRAME_BYTES:
                    await self._frame(buffer[:FRAME_BYTES])
                    buffer, sent = buffer[FRAME_BYTES:], sent + FRAME_BYTES
            if buffer:
                await self._frame(buffer)
                sent += len(buffer)
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001 - one item not spoken; the card still shows
            failed = not self.closed
            reason = type(err).__name__
        finally:
            try:
                if hasattr(chunks, "close"):
                    chunks.close()  # closes the ElevenLabs stream
            except ValueError:  # still running in its thread after a cancel: it ends there
                pass
        try:
            if sent and not self.closed:
                self.count += 1
                name = f"w{self.count}"
                self._marks.add(name)
                await self._send(phone_twilio.mark_message(self.stream_sid, name))
        except Exception:  # noqa: BLE001 - the call is gone
            pass
        finally:
            self._busy = False
        if failed:
            self._failed(reason)

    def _failed(self, reason: str) -> None:
        self.failures += 1
        if self.failures >= VOICE_MAX_FAILURES:
            self.off = True
            self.items.clear()
        obs.event("phone.voice", s=self.log_id, ok=False, reason=reason[:40], off=self.off)


# --- the transport the conversation loop talks through ---------------------------------------------

MIRRORED = {"result", "ask_start", "ask_sentence", "ask_end", "reset"}


SPEECH_FIELDS = {"speak", "speak_id"}


def _without_speech(message: dict) -> dict:
    """The screen shows the call's cards but never speaks them (a screen near the call
    must not voice Birbal's figures): no speak text, no voice ticket."""
    out = {k: v for k, v in message.items() if k not in SPEECH_FIELDS}
    if isinstance(out.get("whisper"), dict):
        out["whisper"] = {k: v for k, v in out["whisper"].items() if k not in SPEECH_FIELDS}
    return out


class PhoneTransport:
    """main.Transport for a call: `receive` gives what the call heard; `send_json` speaks
    and mirrors to the owner's screens."""

    client_ip = "phone"

    def __init__(self, session: dict, speaker: PhoneSpeaker, lang: str) -> None:
        self.session, self.speaker = session, speaker
        self.owner = session["owner"]
        self.inbox: asyncio.Queue = asyncio.Queue()
        self.put({"type": "hello", "lang": lang})
        # Each call starts a new deal ("Deal shuru kariye"): one left from before would make a
        # repeated amount "nothing new", and Birbal silent. Mirrored, so the screens clear too.
        self.put({"type": "reset"})

    def put(self, message: dict) -> None:
        self.inbox.put_nowait(json.dumps(message, ensure_ascii=False))

    def finish(self) -> None:
        self.inbox.put_nowait(None)

    async def receive(self) -> str | None:
        return await self.inbox.get()

    async def send_json(self, message: dict) -> None:
        kind = message.get("type")
        speak = None
        if kind == "result":
            speak = (message.get("whisper") or {}).get("speak")
        elif kind == "ask_sentence":
            speak = message.get("speak")
        if isinstance(speak, str) and speak:
            self.speaker.say(speak, self.session.get("lang") or "hi-Latn")
        if kind in MIRRORED:
            signing.notify(self.owner, {**_without_speech(message), "via": "phone"})


# --- the call ----------------------------------------------------------------------------------

async def wait_for_start(socket, timeout: float | None = None) -> dict | None:
    """Twilio's "start" frame: {ticket, stream_sid, call_sid}, or None if it doesn't come
    in time, the socket closes, or it carries no ticket."""
    async def first_start() -> dict | None:
        while True:
            event = await socket.receive()
            if event["type"] == "websocket.disconnect":
                return None
            raw = event.get("text")
            if not isinstance(raw, str) or len(raw) > MAX_FRAME_CHARS:
                continue
            frame = phone_twilio.parse_frame(raw)
            if frame and frame["event"] == "start":
                return frame

    try:
        frame = await asyncio.wait_for(first_start(), START_TIMEOUT_S if timeout is None else timeout)
    except (asyncio.TimeoutError, WebSocketDisconnect, RuntimeError):
        return None
    if frame is None:
        return None
    start = frame.get("start") if isinstance(frame.get("start"), dict) else {}
    params = start.get("customParameters") if isinstance(start.get("customParameters"), dict) else {}
    ticket = params.get("ticket")
    if not isinstance(ticket, str) or not ticket or len(ticket) > MAX_TICKET_CHARS:
        return None

    def text(value) -> str:
        return value[:64] if isinstance(value, str) else ""

    return {"ticket": ticket, "stream_sid": text(start.get("streamSid") or frame.get("streamSid")),
            "call_sid": text(start.get("callSid"))}


_CALL_SID = re.compile(r"^CA[0-9A-Za-z]{1,64}$")


class PhoneCall:
    def __init__(self, socket, ticket: phone.CallTicket, stream_sid: str, call_sid: str, hooks: Hooks,
                 clock=time.monotonic) -> None:
        self.socket, self.ticket, self.stream_sid, self.hooks, self.clock = socket, ticket, stream_sid, hooks, clock
        # The SID from our own Twilio request first; the one in the frame only if it looks like one.
        self.call_sid = ticket.call_sid or (call_sid if _CALL_SID.match(call_sid or "") else "")
        # A start frame naming another call than the one we placed isn't our call's stream.
        self.wrong_call = bool(ticket.call_sid and call_sid and call_sid != ticket.call_sid)
        self.close_code = 1000
        self.heard = 0
        self.last_heard = clock()
        self.presses, self.last_press, self.press_fingerprint = 0, 0.0, None

    async def run(self) -> None:
        owner = self.ticket.owner
        began = self.clock()
        self.s = "-"
        session = None
        try:
            if self.wrong_call:
                obs.event("phone.stream", state="refused", reason="call mismatch")
                self.close_code = 1008
                return
            session = await asyncio.to_thread(self.hooks.new_session, owner)
            session["channel"] = "phone"
            self.session = session
            session["public_base"] = self.ticket.base
            self.s = obs.short(session["id"])
            await self._talk(session)
        finally:
            try:
                if session is not None:
                    await asyncio.to_thread(self.hooks.save_session, session)
            finally:
                seconds = self.clock() - began
                phone.calls.ended(owner, seconds)  # once per call, after the deal is saved
                obs.event("phone.stream", s=self.s, state="ended", seconds=round(seconds), phrases=self.heard)
                signing.notify(owner, {"type": "call_ended", "reason": "ended", "via": "phone"})
                await self._close_socket()

    async def _talk(self, session: dict) -> None:
        """The call's life: frames in, phrases to the conversation, answers spoken."""
        self.gate = EnergyGate()
        self.speaker = PhoneSpeaker(self.socket.send_text, self.stream_sid, budget=self.hooks.budget,
                                    clock=self.clock, log_id=self.s)
        self.transport = PhoneTransport(session, self.speaker, self.ticket.lang)
        self.scribe = ScribeLink(self._heard, log_id=self.s)
        self.last_heard = self.clock()
        obs.event("phone.stream", s=self.s, state="started")
        signing.notify(session["owner"], {"type": "call_started", "via": "phone"})
        talk = asyncio.create_task(self.hooks.converse(self.transport, session, screen=False))
        quiet = asyncio.create_task(self._quiet_watch())
        frames = asyncio.create_task(self._frames())
        try:
            await asyncio.wait({frames, talk}, return_when=asyncio.FIRST_COMPLETED)
            if talk.done():  # the conversation stopped while the call was on: hang up, never stay deaf
                error = talk.exception() if not talk.cancelled() else None
                obs.event("phone.stream", s=self.s, state="converse failed",
                          error=type(error).__name__ if error else "ended early")
        finally:
            frames.cancel()
            quiet.cancel()
            self.speaker.close()
            self.transport.finish()
            try:
                # The answer in progress finishes (its cards still reach the screen) before
                # the deal is saved.
                await asyncio.wait_for(talk, CONVERSE_GRACE_S)
            except Exception:  # noqa: BLE001 - a timeout (TimeoutError) or a crash: the deal is saved anyway
                pass
            await self.scribe.close()

    def _heard(self, text: str) -> None:
        """A final phrase from Scribe: into the conversation, as the browser would send it."""
        self.last_heard = self.clock()
        self.heard += 1
        self.transport.put({"type": "utterance", "text": text, "id": self.heard})

    async def _frames(self) -> None:
        while True:
            try:
                event = await self.socket.receive()
            except (WebSocketDisconnect, RuntimeError):
                return
            if event["type"] == "websocket.disconnect":
                return
            raw = event.get("text")
            if not isinstance(raw, str) or len(raw) > MAX_FRAME_CHARS:
                continue
            frame = phone_twilio.parse_frame(raw)
            if frame is None:
                continue
            kind = frame["event"]
            if kind == "stop":
                return
            if kind == "media":
                await self._media(frame.get("media"))
            elif kind == "mark":
                mark = frame.get("mark")
                if isinstance(mark, dict) and isinstance(mark.get("name"), str):
                    self.speaker.on_mark(mark["name"])
            elif kind == "dtmf":
                dtmf = frame.get("dtmf")
                digit = dtmf.get("digit") if isinstance(dtmf, dict) else None
                if isinstance(digit, str):
                    self._pressed(digit)

    def _pressed(self, digit: str) -> None:
        """Keypad: 1 pressed three times (each within KEYPAD_GAP_S of the last) is the
        borrower's yes to the read-back they heard; any other digit starts the count over.
        The confirm carries the fingerprint of the read-back open at the first press, so a
        deal that changed in between is refused as stale, like an older card on a screen."""
        now = self.clock()
        if digit != "1":
            self.presses = 0
            return
        if self.presses and now - self.last_press > KEYPAD_GAP_S:
            self.presses = 0
        if self.presses == 0:
            self.press_fingerprint = self.hooks.readback_fingerprint(self.session)
        self.presses += 1
        self.last_press = now
        if self.presses >= KEYPAD_PRESSES:
            self.presses = 0
            self.transport.put({"type": "confirm", "who": "user", "method": "keypad",
                                "fingerprint": self.press_fingerprint})

    async def _media(self, media) -> None:
        if not isinstance(media, dict) or media.get("track", "inbound") != "inbound":
            return
        payload = media.get("payload")
        if not isinstance(payload, str):
            return
        try:
            audio = base64.b64decode(payload, validate=True)
        except (binascii.Error, ValueError):
            return
        if self.speaker.speaking:  # Birbal's own voice coming back is never "heard"
            if self.gate.drop():
                await self.scribe.commit(keep=False)
            return
        for kind, chunk in self.gate.feed(audio):
            if kind == "audio":
                await self.scribe.send(chunk)
            elif kind in ("end", "cancel"):  # a cough is committed too, and its text dropped
                await self.scribe.commit(keep=kind == "end")

    async def _quiet_watch(self) -> None:
        """No phrase for quiet_hangup_s: hang up, so a forgotten call doesn't run on."""
        limit = phone.settings().quiet_hangup_s
        while (wait := self.last_heard + limit - self.clock()) > 0:
            await asyncio.sleep(wait)
        obs.event("phone.stream", s=self.s, state="quiet hangup")
        if self.call_sid:
            try:
                await asyncio.to_thread(phone_twilio.end_call, self.call_sid)
                return
            except phone_twilio.Unavailable:
                pass
        await self._close_socket()  # Twilio ends the call when its stream closes

    async def _close_socket(self) -> None:
        try:
            await self.socket.close(code=self.close_code)
        except Exception:  # noqa: BLE001 - already closed
            pass
