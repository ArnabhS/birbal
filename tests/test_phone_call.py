"""The call itself on /phone/stream: the test client acts as Twilio. Scribe and the voice
are faked, so nothing reaches ElevenLabs or Twilio."""

import asyncio
import base64
import json
import logging
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend import phone, phone_call, signing
from backend.adapters import phone_twilio, tts_elevenlabs
from backend.main import app

LOUD = b"\x00\x80" * 80   # one 20 ms μ-law frame near full scale
QUIET = b"\xff" * 160     # one 20 ms frame of silence
SPOKEN = b"\x7f" * 480    # what the fake voice says for any text
NUMBER = "9876543210"


def media(frame: bytes) -> str:
    return json.dumps({"event": "media", "streamSid": "MZ1",
                       "media": {"track": "inbound", "payload": base64.b64encode(frame).decode()}})


def start_frame(ticket: str) -> str:
    return json.dumps({"event": "start", "sequenceNumber": "1", "streamSid": "MZ1",
                       "start": {"streamSid": "MZ1", "callSid": "CA1", "accountSid": "ACfake",
                                 "customParameters": {"ticket": ticket},
                                 "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1}}})


STOP = json.dumps({"event": "stop", "streamSid": "MZ1", "stop": {"callSid": "CA1"}})


def say_phrase(tw) -> None:
    for _ in range(50):
        tw.send_text(media(LOUD))
    for _ in range(50):
        tw.send_text(media(QUIET))


def twilio_until(tw, event: str) -> list[dict]:
    seen = []
    while True:
        msg = json.loads(tw.receive_text())
        seen.append(msg)
        if msg["event"] == event:
            return seen


def drain(tw) -> list[dict]:
    """Every frame the server sent until it closed the socket."""
    out = []
    while True:
        msg = tw.receive()
        if msg["type"] == "websocket.close":
            return out
        out.append(json.loads(msg["text"]))


def screen_until(ws, pred) -> list[dict]:
    seen = []
    while True:
        msg = ws.receive_json()
        seen.append(msg)
        if pred(msg):
            return seen


class FakeScribeSocket:
    def __init__(self, scribe):
        self.scribe = scribe
        self.incoming = asyncio.Queue()
        self.incoming.put_nowait(json.dumps({"message_type": "session_started"}))

    async def send(self, text):
        msg = json.loads(text)
        if msg["commit"]:
            self.scribe.commits += 1
            final = self.scribe.finals.pop(0) if self.scribe.finals else ""
            self.incoming.put_nowait(json.dumps({"message_type": "committed_transcript", "text": final}))
        else:
            self.scribe.chunks.append(base64.b64decode(msg["audio_base_64"]))

    def __aiter__(self):
        return self

    async def __anext__(self):
        item = await self.incoming.get()
        if item is None:
            raise StopAsyncIteration
        return item

    async def close(self):
        self.incoming.put_nowait(None)


class FakeScribe:
    def __init__(self):
        self.chunks, self.commits, self.finals, self.opened, self.sockets = [], 0, [], [], []

    async def connect(self, url, headers):
        self.opened.append((url, headers))
        sock = FakeScribeSocket(self)
        self.sockets.append(sock)
        return sock


@pytest.fixture
def on_env(monkeypatch):
    import backend.main as main

    monkeypatch.setenv("PHONE_CALLS", "on")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACfake123")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "tok-secret-xyz")
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15550001111")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "el-fake")
    monkeypatch.setenv("ELEVENLABS_MODEL", "eleven_v4_turbo")
    monkeypatch.setenv("ELEVENLABS_STT_MODEL", "scribe_v3_live")
    monkeypatch.setenv("PHONE_ALLOWED_NUMBERS", NUMBER)
    monkeypatch.setenv("PUBLIC_URL", "https://x.example")
    monkeypatch.setattr(phone, "calls", phone.CallRegistry())
    monkeypatch.setattr(main, "_tts_budget", tts_elevenlabs.DailyBudget())
    ended = []
    monkeypatch.setattr(phone_twilio, "end_call", lambda sid, client=None: ended.append(sid))
    client = TestClient(app)
    client.get("/")  # the owner cookie
    client.owner = main.owner_for(client.cookies.get(main.OWNER_COOKIE))
    client.hung_up = ended
    return client


@pytest.fixture
def fake_scribe(monkeypatch):
    fake = FakeScribe()
    monkeypatch.setattr(phone_call, "scribe_connect", fake.connect)
    return fake


@pytest.fixture
def fake_synth(monkeypatch):
    said = []

    def synth(text, lang):
        said.append((text, lang))
        yield SPOKEN

    monkeypatch.setattr(phone_call, "elevenlabs_synth", synth)
    return said


def ticket_for(client) -> str:
    ticket = phone.calls.issue(client.owner, "hi-Latn", "https://x.example")
    phone.calls.attach_sid(ticket, "CA1")
    return ticket


def open_screen(client):
    ws = client.websocket_connect("/ws")
    screen = ws.__enter__()
    screen.send_json({"type": "hello", "lang": "hi-Latn"})
    assert screen.receive_json()["type"] == "ready"
    return ws, screen


def expect_closed_1008(tw):
    with pytest.raises(WebSocketDisconnect) as closed:
        tw.receive_text()
    assert closed.value.code == 1008


# --- the energy gate ----------------------------------------------------------------------------

def test_energy_gate_phrase_and_cough():
    gate = phone_call.EnergyGate()
    events = []
    for frame in [LOUD] * 50 + [QUIET] * 50:
        events += gate.feed(frame)
    kinds = [k for k, _ in events]
    assert kinds[0] == "start" and kinds.count("start") == 1
    assert kinds.index("end") > kinds.index("audio") and "cancel" not in kinds
    audio = [c for k, c in events if k == "audio"]
    assert all(len(c) == 1600 for c in audio)
    # 5 loud chunks (the first with its pre-roll) and the 4 quiet ones that ended it
    assert len(audio) == 9 and kinds[-1] == "end"

    cough = phone_call.EnergyGate()
    events = []
    for frame in [LOUD] * 5 + [QUIET] * 95:
        events += cough.feed(frame)
    kinds = [k for k, _ in events]
    assert kinds[0] == "start" and "cancel" in kinds and "end" not in kinds


def test_energy_gate_drop_cancels_a_phrase_in_progress():
    gate = phone_call.EnergyGate()
    for frame in [LOUD] * 20:
        gate.feed(frame)
    gate.drop()
    events = []
    for frame in [QUIET] * 50:
        events += gate.feed(frame)
    assert events == []


def test_energy_gate_ends_a_long_phrase_at_15_s():
    gate = phone_call.EnergyGate()
    events = []
    for frame in [LOUD] * 800:  # 16 s of talking
        events += gate.feed(frame)
    assert [k for k, _ in events].count("end") == 1


# --- the Scribe link and the voice adapter -------------------------------------------------------

def test_scribe_link_url_messages_and_reopen():
    fake = FakeScribe()
    fake.finals = ["pehla", "doosra"]
    heard = []

    async def go():
        link = phone_call.ScribeLink(heard.append, connect=fake.connect)
        await link.send(b"\x01" * 1600)
        await link.commit()
        for _ in range(50):
            await asyncio.sleep(0.01)
            if heard:
                break
        await fake.sockets[0].close()  # ElevenLabs closes after a quiet spell
        await asyncio.sleep(0.05)
        await link.send(b"\x02" * 1600)
        await link.commit()
        for _ in range(50):
            await asyncio.sleep(0.01)
            if len(heard) == 2:
                break
        await link.close()

    asyncio.run(go())
    assert heard == ["pehla", "doosra"]
    assert len(fake.opened) == 2  # reopened after the close
    url, _ = fake.opened[0]
    assert url.startswith("wss://api.elevenlabs.io/v1/speech-to-text/realtime?")
    assert "audio_format=ulaw_8000" in url and "commit_strategy=manual" in url
    assert fake.chunks == [b"\x01" * 1600, b"\x02" * 1600] and fake.commits == 2


def test_tts_open_stream_takes_an_output_format(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "el-fake")
    monkeypatch.setenv("ELEVENLABS_MODEL", "eleven_v4_turbo")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "v1")
    formats = []

    def handler(request):
        formats.append(request.url.params.get("output_format"))
        return httpx.Response(200, content=b"x")

    monkeypatch.setattr(tts_elevenlabs, "_new_client",
                        lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    for kwargs in ({}, {"output_format": "ulaw_8000"}):
        client, res = tts_elevenlabs.open_stream("hi", "en", **kwargs)
        list(tts_elevenlabs.audio_chunks(client, res))
    assert formats == ["mp3_44100_128", "ulaw_8000"]


# --- the stream: tickets and the switch --------------------------------------------------------------

def test_stream_refuses_without_valid_ticket(on_env, monkeypatch):
    monkeypatch.setattr(phone_call, "START_TIMEOUT_S", 0.2)
    with on_env.websocket_connect("/phone/stream") as tw:  # no start in time
        tw.send_text(json.dumps({"event": "connected", "protocol": "Call"}))
        expect_closed_1008(tw)
    with on_env.websocket_connect("/phone/stream") as tw:  # a made-up ticket
        tw.send_text(start_frame("nope"))
        expect_closed_1008(tw)
    used = ticket_for(on_env)
    assert phone.calls.redeem(used) is not None
    with on_env.websocket_connect("/phone/stream") as tw:  # used once already
        tw.send_text(start_frame(used))
        expect_closed_1008(tw)


def test_stream_refused_when_switched_off(on_env, monkeypatch):
    ticket = ticket_for(on_env)
    monkeypatch.setenv("PHONE_CALLS", "off")
    with on_env.websocket_connect("/phone/stream") as tw:
        expect_closed_1008(tw)
    monkeypatch.setenv("PHONE_CALLS", "on")
    assert phone.calls.redeem(ticket) is not None  # the switch refused before reading the ticket


# --- the call ----------------------------------------------------------------------------------

def test_phrase_is_answered_spoken_and_mirrored(on_env, fake_scribe, fake_synth):
    fake_scribe.finals = ["bees hazaar teen rupaye sainkda mahina"]
    ws, screen = open_screen(on_env)
    try:
        with on_env.websocket_connect("/phone/stream") as tw:
            tw.send_text(json.dumps({"event": "connected", "protocol": "Call"}))
            tw.send_text(start_frame(ticket_for(on_env)))
            assert screen.receive_json() == {"type": "call_started", "via": "phone"}
            say_phrase(tw)
            result = screen_until(screen, lambda m: m.get("type") == "result")[-1]
            assert result["via"] == "phone" and result["whisper"]["headline"]
            assert "speak_id" not in result["whisper"]  # the screen never speaks the call's whispers
            sent = twilio_until(tw, "mark")
            assert [m["event"] for m in sent] == ["media"] * 3 + ["mark"]
            assert base64.b64decode(sent[0]["media"]["payload"]) == b"\x7f" * 160
            assert sent[0]["streamSid"] == "MZ1" and sent[-1]["mark"] == {"name": "w1"}
            tw.send_text(STOP)
            drain(tw)
        assert screen_until(screen, lambda m: m.get("type") == "call_ended")[-1] == {
            "type": "call_ended", "reason": "ended", "via": "phone"}
    finally:
        ws.__exit__(None, None, None)
    assert fake_synth == [(result["whisper"]["speak"], "hi-Latn")]
    url, headers = fake_scribe.opened[0]
    assert "model_id=scribe_v3_live" in url and "audio_format=ulaw_8000" in url
    assert "commit_strategy=manual" in url and headers == {"xi-api-key": "el-fake"}
    assert fake_scribe.commits == 1 and len(fake_scribe.chunks) == 9


def test_unknown_period_asks_on_the_call(on_env, fake_scribe, fake_synth):
    fake_scribe.finals = ["bees hazaar teen rupaye sainkda"]
    ws, screen = open_screen(on_env)
    try:
        with on_env.websocket_connect("/phone/stream") as tw:
            tw.send_text(start_frame(ticket_for(on_env)))
            say_phrase(tw)
            result = screen_until(screen, lambda m: m.get("type") == "result")[-1]
            twilio_until(tw, "mark")  # the question was spoken into the call
            tw.send_text(STOP)
            drain(tw)
    finally:
        ws.__exit__(None, None, None)
    w = result["whisper"]
    assert w["type"] == "question" and w["missing"] == "period"
    assert not any(c.isdigit() for c in w["headline"] + w["speak"])
    assert fake_synth == [(w["speak"], "hi-Latn")]


def test_audio_while_speaking_is_dropped(on_env, fake_scribe, fake_synth):
    fake_scribe.finals = ["bees hazaar teen rupaye sainkda mahina"]
    with on_env.websocket_connect("/phone/stream") as tw:
        tw.send_text(start_frame(ticket_for(on_env)))
        say_phrase(tw)
        twilio_until(tw, "media")  # Birbal is speaking now
        heard = len(fake_scribe.chunks)
        say_phrase(tw)  # Birbal's own voice coming back: never reaches Scribe
        twilio_until(tw, "mark")
        tw.send_text(json.dumps({"event": "mark", "streamSid": "MZ1", "mark": {"name": "w1"}}))
        time.sleep(0.5)  # 300 ms after the last mark, the call is heard again
        say_phrase(tw)
        tw.send_text(STOP)
        drain(tw)
    assert fake_scribe.commits == 2
    assert len(fake_scribe.chunks) == heard + 9


def test_stop_mid_answer_saves_and_releases(on_env, fake_scribe, fake_synth):
    from backend.main import LIVE_DEAL_KEPT
    from backend.store import get_store

    fake_scribe.finals = ["bees hazaar teen rupaye sainkda mahina"]
    ws, screen = open_screen(on_env)
    try:
        with on_env.websocket_connect("/phone/stream") as tw:
            tw.send_text(start_frame(ticket_for(on_env)))
            assert phone.calls.live(on_env.owner)
            say_phrase(tw)
            screen_until(screen, lambda m: m.get("type") == "result")
            tw.send_text(STOP)  # hung up while the answer is still going out
            drain(tw)
        ended = screen_until(screen, lambda m: m.get("type") == "call_ended")[-1]
    finally:
        ws.__exit__(None, None, None)
    assert ended == {"type": "call_ended", "reason": "ended", "via": "phone"}
    assert not phone.calls.live(on_env.owner)
    saved = get_store().load_live(on_env.owner, LIVE_DEAL_KEPT)
    assert saved["deal"]["principal"] == 20000


def test_bad_frames_are_ignored(on_env, fake_scribe, fake_synth):
    fake_scribe.finals = ["bees hazaar teen rupaye sainkda mahina"]
    with on_env.websocket_connect("/phone/stream") as tw:
        tw.send_text("x")  # before start
        tw.send_text(json.dumps({"event": "media", "media": {"payload": base64.b64encode(LOUD).decode()}}))
        tw.send_text(start_frame(ticket_for(on_env)))
        for bad in ["x", '{"event":"media","media":{"payload":"!!"}}', '{"event":"media","media":"no"}',
                    '{"event":"mark","mark":"no"}', '{"event":"dtmf","dtmf":{"digit":"1"}}',
                    '{"event":"somethingelse"}', "[]", "null"]:
            tw.send_text(bad)
        tw.send_bytes(b"\x00\x01")
        say_phrase(tw)
        assert twilio_until(tw, "mark")[-1]["mark"]["name"] == "w1"  # still open and answering
        tw.send_text(STOP)
        drain(tw)


def test_quiet_call_is_hung_up(on_env, fake_scribe, monkeypatch):
    monkeypatch.setattr(phone, "settings", lambda: phone.Settings(5, 30, 10, quiet_hangup_s=0.1))
    with on_env.websocket_connect("/phone/stream") as tw:
        tw.send_text(start_frame(ticket_for(on_env)))
        time.sleep(0.6)
        tw.send_text(STOP)
        drain(tw)
    assert on_env.hung_up == ["CA1"]


def test_voice_off_after_two_failures(on_env, fake_scribe, monkeypatch):
    tries = []

    def broken(text, lang):
        tries.append(text)
        raise tts_elevenlabs.Unavailable("HTTP 500")

    monkeypatch.setattr(phone_call, "elevenlabs_synth", broken)
    fake_scribe.finals = ["bees hazaar teen rupaye sainkda", "mahine ka", "ek saal ke liye"]
    ws, screen = open_screen(on_env)
    try:
        with on_env.websocket_connect("/phone/stream") as tw:
            tw.send_text(start_frame(ticket_for(on_env)))
            results = []
            for _ in range(3):
                say_phrase(tw)
                results.append(screen_until(screen, lambda m: m.get("type") == "result")[-1])
            for _ in range(100):  # the second failure may land just after its card
                if len(tries) >= 2:
                    break
                time.sleep(0.02)
            time.sleep(0.2)  # time enough for a third try, were the voice still on
            tw.send_text(STOP)
            sent = drain(tw)
    finally:
        ws.__exit__(None, None, None)
    assert all(r["whisper"]["speak"] for r in results)  # each phrase had something to say
    assert len(tries) == 2  # the third was never tried: the voice is off for this call
    assert not [m for m in sent if m["event"] in ("media", "mark")]


def test_call_works_with_no_screen_open(on_env, fake_scribe, fake_synth):
    fake_scribe.finals = ["bees hazaar teen rupaye sainkda mahina"]
    assert signing.notify(on_env.owner, {"type": "x"}) == 0
    with on_env.websocket_connect("/phone/stream") as tw:
        tw.send_text(start_frame(ticket_for(on_env)))
        say_phrase(tw)
        assert [m["event"] for m in twilio_until(tw, "mark")] == ["media"] * 3 + ["mark"]
        tw.send_text(STOP)
        drain(tw)
    assert len(fake_synth) == 1 and not phone.calls.live(on_env.owner)


def test_no_audio_or_number_in_logs(on_env, fake_scribe, fake_synth, caplog, monkeypatch):
    from backend import obs

    events = []
    monkeypatch.setattr(obs._logger, "info", lambda msg: events.append(msg))
    fake_scribe.finals = ["bees hazaar teen rupaye sainkda mahina"]
    with caplog.at_level(logging.DEBUG):
        with on_env.websocket_connect("/phone/stream") as tw:
            tw.send_text(start_frame(ticket_for(on_env)))
            say_phrase(tw)
            twilio_until(tw, "mark")
            tw.send_text(STOP)
            drain(tw)
    logged = "\n".join(events) + caplog.text
    assert any(e.startswith("phone.stream") for e in events)
    for secret in (base64.b64encode(LOUD).decode(), base64.b64encode(b"\x7f" * 160).decode(),
                   base64.b64encode(LOUD * 10).decode()[:40], NUMBER, "bees hazaar"):
        assert secret not in logged
