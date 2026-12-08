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


HELPER_SECONDS = 10.0  # a helper that reads many messages fails after this, never hangs


def _until(deadline: float) -> None:
    if time.monotonic() > deadline:
        raise AssertionError(f"the expected message didn't arrive within {HELPER_SECONDS:g} s")


def twilio_until(tw, event: str) -> list[dict]:
    seen, deadline = [], time.monotonic() + HELPER_SECONDS
    while True:
        _until(deadline)
        msg = json.loads(tw.receive_text())  # each read also times out (conftest)
        seen.append(msg)
        if msg["event"] == event:
            return seen


def drain(tw) -> list[dict]:
    """Every frame the server sent until it closed the socket."""
    out, deadline = [], time.monotonic() + HELPER_SECONDS
    while True:
        _until(deadline)
        msg = tw.receive()
        if msg["type"] == "websocket.close":
            return out
        out.append(json.loads(msg["text"]))


def screen_until(ws, pred) -> list[dict]:
    seen, deadline = [], time.monotonic() + HELPER_SECONDS
    while True:
        _until(deadline)
        msg = ws.receive_json()
        seen.append(msg)
        if pred(msg):
            return seen


def wait_for(check, what: str) -> None:
    deadline = time.monotonic() + HELPER_SECONDS
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} didn't happen within {HELPER_SECONDS:g} s")
        time.sleep(0.01)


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
    monkeypatch.setenv("PHONE_PROVIDER", "twilio")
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
    pad = b"\xff" * 800  # a commit under 0.3 s is padded with silence (Scribe refuses shorter)
    assert fake.chunks == [b"\x01" * 1600, pad, b"\x02" * 1600, pad] and fake.commits == 2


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


def test_stream_refuses_a_start_frame_for_another_call(on_env, fake_scribe):
    ticket = ticket_for(on_env)  # placed as CA1
    frame = json.loads(start_frame(ticket))
    frame["start"]["callSid"] = "CA2"
    with on_env.websocket_connect("/phone/stream") as tw:
        tw.send_text(json.dumps(frame))
        expect_closed_1008(tw)
    assert not phone.calls.live(on_env.owner)  # the slot is free again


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
            # A screen near the call never voices Birbal's figures: no speak text, no voice ticket.
            assert "speak" not in result["whisper"] and "speak_id" not in result["whisper"]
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
    assert len(fake_synth) == 1 and fake_synth[0][1] == "hi-Latn"
    assert fake_synth[0][0].startswith("Yeh saal ka 36% hai")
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
    assert not any(c.isdigit() for c in w["headline"]) and "speak" not in w
    assert fake_synth == [("Poochho: mahine ka ya saal ka?", "hi-Latn")]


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
        tw.send_text('{"event":[]}')
        tw.send_text('{"event":{}}')
        tw.send_text(json.dumps({"event": "media", "media": {"payload": base64.b64encode(LOUD).decode()}}))
        tw.send_text(start_frame(ticket_for(on_env)))
        for bad in ["x", '{"event":"media","media":{"payload":"!!"}}', '{"event":"media","media":"no"}',
                    '{"event":"mark","mark":"no"}', '{"event":"dtmf","dtmf":{"digit":"1"}}',
                    '{"event":"somethingelse"}', '{"event":[]}', '{"event":{}}', "[]", "null"]:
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
    assert all(r["whisper"]["headline"] for r in results)  # each phrase had something to say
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


# --- review fixes ----------------------------------------------------------------------------------

def mirrored_results(screen) -> list[dict]:
    """Every result the screen got until the call ended."""
    return [m for m in screen_until(screen, lambda m: m.get("type") == "call_ended") if m.get("type") == "result"]


def test_cough_is_committed_and_its_text_dropped(on_env, fake_scribe, fake_synth):
    fake_scribe.finals = ["khaansi", "bees hazaar teen rupaye sainkda mahina"]
    ws, screen = open_screen(on_env)
    try:
        with on_env.websocket_connect("/phone/stream") as tw:
            tw.send_text(start_frame(ticket_for(on_env)))
            for frame in [LOUD] * 5 + [QUIET] * 45:  # a cough: under 250 ms of sound
                tw.send_text(media(frame))
            say_phrase(tw)
            twilio_until(tw, "mark")
            tw.send_text(STOP)
            drain(tw)
        results = mirrored_results(screen)
    finally:
        ws.__exit__(None, None, None)
    assert fake_scribe.commits == 2  # the cough is committed on its own, not glued to the phrase
    assert [r["transcript"] for r in results] == ["bees hazaar teen rupaye sainkda mahina"]


def test_phrase_cut_by_birbal_speaking_is_committed_and_dropped(on_env, fake_scribe, monkeypatch):
    import threading

    release = threading.Event()

    def slow_synth(text, lang):
        release.wait(5)
        yield SPOKEN

    monkeypatch.setattr(phone_call, "elevenlabs_synth", slow_synth)
    fake_scribe.finals = ["bees hazaar teen rupaye sainkda mahina", "Birbal ki apni awaaz"]
    ws, screen = open_screen(on_env)
    try:
        with on_env.websocket_connect("/phone/stream") as tw:
            tw.send_text(start_frame(ticket_for(on_env)))
            say_phrase(tw)
            first = screen_until(screen, lambda m: m.get("type") == "result")[-1]
            heard = len(fake_scribe.chunks)
            for _ in range(20):  # the next phrase starts before Birbal's voice does
                tw.send_text(media(LOUD))
            wait_for(lambda: len(fake_scribe.chunks) > heard, "the second phrase reaching Scribe")
            release.set()
            twilio_until(tw, "media")  # Birbal is speaking: the phrase in progress is cut
            tw.send_text(media(LOUD))
            wait_for(lambda: fake_scribe.commits == 2, "the cut phrase's commit")
            time.sleep(0.2)
            tw.send_text(STOP)
            drain(tw)
        later = mirrored_results(screen)
    finally:
        ws.__exit__(None, None, None)
    assert first["transcript"] == "bees hazaar teen rupaye sainkda mahina"
    assert later == []  # the cut phrase ("Birbal ki apni awaaz") was committed and its text dropped


def test_conversation_crash_ends_the_call(on_env, fake_scribe, monkeypatch):
    import backend.main as main
    from backend import obs

    async def broken(transport, session, *, screen):
        raise RuntimeError("boom")

    events, ended = [], []
    monkeypatch.setattr(main, "converse", broken)
    monkeypatch.setattr(obs._logger, "info", lambda msg: events.append(msg))
    real_ended = phone.calls.ended
    monkeypatch.setattr(phone.calls, "ended", lambda owner, s: (ended.append(owner), real_ended(owner, s)))
    with on_env.websocket_connect("/phone/stream") as tw:
        tw.send_text(start_frame(ticket_for(on_env)))
        drain(tw)  # the server hangs up rather than stay on the line, deaf
    assert ended == [on_env.owner]
    assert any(e.startswith("phone.stream") and "converse failed" in e and "RuntimeError" in e for e in events)


def test_parse_frame_needs_a_string_event():
    for raw in ('{"event":[]}', '{"event":{}}', '{"event":3}'):
        assert phone_twilio.parse_frame(raw) is None


def test_mirrored_ask_sentence_carries_no_speech(monkeypatch):
    sent, said = [], []
    monkeypatch.setattr(signing, "notify", lambda owner, message: sent.append(message))

    class Speaker:
        def say(self, text, lang):
            said.append(text)

    async def go():
        t = phone_call.PhoneTransport({"owner": "o1", "lang": "hi-Latn"}, Speaker(), "hi-Latn")
        await t.send_json({"type": "ask_sentence", "speak": "Yeh 36% hai.", "speak_id": "t1", "id": 1})
        await t.send_json({"type": "ask_delta", "text": "Yeh", "id": 1})

    asyncio.run(go())
    assert said == ["Yeh 36% hai."]
    assert sent == [{"type": "ask_sentence", "id": 1, "via": "phone"}]


def test_scribe_close_leaves_no_task_behind():
    fake = FakeScribe()

    async def go():
        link = phone_call.ScribeLink(lambda text: None, connect=fake.connect)
        await link.send(b"\x01" * 1600)
        for _ in range(20):
            await asyncio.sleep(0.01)
        await link.close()
        await asyncio.sleep(0)
        return [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]

    assert asyncio.run(go()) == []


def test_commit_queued_while_the_link_closes_is_sent():
    class SlowCloseSocket(FakeScribeSocket):
        async def close(self):
            await asyncio.sleep(0.05)
            self.incoming.put_nowait(None)

    class SlowScribe(FakeScribe):
        async def connect(self, url, headers):
            sock = SlowCloseSocket(self)
            self.sockets.append(sock)
            return sock

    fake = SlowScribe()
    fake.finals = ["doosra"]
    heard = []

    async def go():
        link = phone_call.ScribeLink(heard.append, connect=fake.connect)
        await link.send(b"\x01" * 2400)
        await asyncio.sleep(0.02)
        fake.sockets[0].incoming.put_nowait(None)  # ElevenLabs closes the socket
        await asyncio.sleep(0.02)                  # ...and our side is still closing it
        await link.send(b"\x02" * 2400)
        await link.commit()
        for _ in range(100):
            await asyncio.sleep(0.01)
            if heard:
                break
        await link.close()

    asyncio.run(go())
    assert heard == ["doosra"] and len(fake.sockets) == 2


def test_voice_budget_is_required():
    with pytest.raises(TypeError):
        phone_call.Hooks(lambda *a, **k: None, lambda owner: {}, lambda session: None)
    with pytest.raises(TypeError):
        phone_call.PhoneSpeaker(lambda text: None, "MZ1")


# --- the keypad yes --------------------------------------------------------------------------

DEAL = "bees hazaar do rupaye sainkda mahina das mahine"


def press(tw, *digits) -> None:
    for digit in digits:
        tw.send_text(json.dumps({"event": "dtmf", "streamSid": "MZ1", "dtmf": {"digit": digit}}))


def say_and_wait(tw, screen, event: str | None) -> None:
    """Say the next phrase and wait for its answer (a card with `event`, or any whisper)."""
    say_phrase(tw)
    screen_until(screen, lambda m: m.get("type") == "result" and (m["whisper"] or {}).get("event") == event)
    name = twilio_until(tw, "mark")[-1]["mark"]["name"]  # Birbal spoke; say the playback ended
    tw.send_text(json.dumps({"event": "mark", "streamSid": "MZ1", "mark": {"name": name}}))
    time.sleep(phone_call.QUIET_AFTER_MARK_S + 0.1)  # the call is heard again


def open_readback_on_call(tw, screen) -> None:
    say_and_wait(tw, screen, None)
    say_and_wait(tw, screen, "receipt_readback")


def start_call(client):
    ws, screen = open_screen(client)
    tw = client.websocket_connect("/phone/stream")
    call = tw.__enter__()
    call.send_text(json.dumps({"event": "connected", "protocol": "Call"}))
    call.send_text(start_frame(ticket_for(client)))
    assert screen.receive_json()["type"] == "call_started"
    return ws, screen, tw, call


def end_call(ws, tw, call) -> None:
    call.send_text(STOP)
    drain(call)
    tw.__exit__(None, None, None)
    ws.__exit__(None, None, None)


def test_three_presses_confirm_the_open_readback(on_env, fake_scribe, fake_synth):
    import backend.main as main
    fake_scribe.finals = [DEAL, "deal pakki"]
    ws, screen, tw, call = start_call(on_env)
    try:
        open_readback_on_call(call, screen)
        assert any("Sahi hai toh 1 teen baar dabaiye, phir hash." in text for text, _ in fake_synth)
        press(call, "1", "1", "1")
        card = screen_until(screen, lambda m: m.get("type") == "result"
                            and (m["whisper"] or {}).get("event") == "receipt_user_signed")[-1]["whisper"]
        assert "speak" not in card
    finally:
        end_call(ws, tw, call)
    store = main.get_store()
    receipt = store.latest_receipt(card["receipt"]["deal_id"])
    assert [(x["side"], x["method"]) for x in receipt["signatures"]] == [("user", "keypad")]
    assert "phone par 1 teen baar dabakar" in card["receipt"]["share_text"]


def results_until(screen, event: str) -> list[str]:
    seen = screen_until(screen, lambda m: m.get("type") == "result" and (m["whisper"] or {}).get("event") == event)
    return [m["whisper"]["event"] for m in seen if m.get("type") == "result"]


def test_slow_or_mixed_presses_do_not_confirm(on_env, fake_scribe, fake_synth, monkeypatch):
    import backend.main as main
    monkeypatch.setattr(phone_call, "KEYPAD_GAP_S", 0.3)
    fake_scribe.finals = [DEAL, "deal pakki", "haan"]
    ws, screen, tw, call = start_call(on_env)
    try:
        open_readback_on_call(call, screen)
        press(call, "1")
        time.sleep(0.5)  # too slow: the count starts again
        press(call, "1", "1")
        press(call, "2", "1", "1")  # another digit resets the count
        say_phrase(call)  # queued after any confirm would have been, so its answer ends the wait
        events = results_until(screen, "receipt_tap_needed")
    finally:
        end_call(ws, tw, call)
    assert "receipt_user_signed" not in events
    store = main.get_store()
    deal = store.latest_deal(on_env.owner)
    assert not any(x["method"] == "keypad" for r in store.receipts(deal["id"]) for x in r["signatures"])


def test_presses_after_terms_changed_are_stale(on_env, fake_scribe, fake_synth):
    fake_scribe.finals = [DEAL, "deal pakki", "tees hazaar rupaye ka loan hai"]
    ws, screen, tw, call = start_call(on_env)
    try:
        open_readback_on_call(call, screen)
        press(call, "1")  # the read-back they heard
        say_and_wait(call, screen, "receipt_readback")  # the amount changed: a new read-back
        press(call, "1", "1")
        events = results_until(screen, "receipt_stale")
    finally:
        end_call(ws, tw, call)
    assert "receipt_user_signed" not in events


def test_press_hook_does_not_touch_the_session_state(on_env, fake_scribe, fake_synth, monkeypatch):
    import backend.memory as memory
    def boom(*a, **k):
        raise AssertionError("the press hook must be read-only")
    fake_scribe.finals = [DEAL, "deal pakki"]
    ws, screen, tw, call = start_call(on_env)
    try:
        open_readback_on_call(call, screen)
        monkeypatch.setattr(memory, "open_readback_card", boom)
        press(call, "1", "1", "1")
        results_until(screen, "receipt_user_signed")
    finally:
        end_call(ws, tw, call)


def test_presses_with_nothing_open_say_so(on_env, fake_scribe, fake_synth):
    fake_scribe.finals = [DEAL]
    ws, screen, tw, call = start_call(on_env)
    try:
        say_and_wait(call, screen, None)
        press(call, "1", "1", "1")
        results_until(screen, "receipt_nothing_to_confirm")
    finally:
        end_call(ws, tw, call)


# --- the screen during a call ------------------------------------------------------------------

def test_screen_cannot_change_the_deal_during_a_call(on_env, fake_scribe, fake_synth):
    import backend.main as main
    from datetime import timedelta
    fake_scribe.finals = [DEAL]
    ws, screen, tw, call = start_call(on_env)
    try:
        say_and_wait(call, screen, None)
        before = main.get_store().load_live(on_env.owner, timedelta(hours=6))
        assert before
        for msg in ({"type": "reset", "id": 1}, {"type": "utterance", "id": 2, "text": "paanch hazaar char rupaye sainkda"},
                    {"type": "receipt", "id": 3}):
            screen.send_json(msg)
            reply = screen_until(screen, lambda m: m.get("type") == "result" and m.get("id") == msg["id"])[-1]
            assert reply["confidence"] == "call_on" and reply["transcript"] == ""
            assert "Phone call chal rahi hai" in reply["whisper"]["headline"]
        assert main.get_store().load_live(on_env.owner, timedelta(hours=6)) == before
    finally:
        end_call(ws, tw, call)
    ws2, screen2 = open_screen(on_env)  # after the call the screen works again
    try:
        screen2.send_json({"type": "utterance", "id": 9, "text": "das hazaar do rupaye sainkda mahina"})
        reply = screen_until(screen2, lambda m: m.get("type") == "result" and m.get("id") == 9)[-1]
        assert reply["confidence"] != "call_on"
    finally:
        ws2.__exit__(None, None, None)


def test_mirrored_receipt_event_adds_no_note_to_the_screen(on_env, monkeypatch):
    import backend.main as main
    notes_added = []
    monkeypatch.setattr(main, "note_event", lambda session, text: notes_added.append(text))
    ws, screen = open_screen(on_env)
    try:
        card = {"type": "result", "via": "phone", "whisper": {"event": "receipt_signed_both", "receipt": {"version": 1}}}
        signing.notify(on_env.owner, card)
        got = screen_until(screen, lambda m: m.get("via") == "phone")[-1]
        assert got == card
    finally:
        ws.__exit__(None, None, None)
    assert notes_added == []


def test_every_deal_changing_message_is_refused_during_a_call(on_env, fake_scribe, fake_synth, monkeypatch):
    import backend.main as main
    from datetime import timedelta
    sessions = []
    real = main.handle_and_save
    monkeypatch.setattr(main, "handle_and_save", lambda s, m: (sessions.append(s), real(s, m))[1])
    fake_scribe.finals = [DEAL]
    ws, screen, tw, call = start_call(on_env)
    try:
        say_and_wait(call, screen, None)
        before = main.get_store().load_live(on_env.owner, timedelta(hours=6))
        n = 100
        for msg in ({"type": "confirm", "who": "user", "method": "triple_tap", "fingerprint": "a" * 64},
                    {"type": "sign_qr"}, {"type": "ask", "intent": "get_balance"},
                    {"type": "lang", "lang": "en"}, {"type": "focus", "deal_id": 1},
                    {"type": "utterance", "text": "paanch hazaar char rupaye sainkda"}):
            n += 1
            screen.send_json({**msg, "id": n})
            reply = screen_until(screen, lambda m: m.get("type") == "result" and m.get("id") == n)[-1]
            assert reply["confidence"] == "call_on", msg
        screen.send_json({"type": "hello", "lang": "hi-Latn"})  # hello still passes
        assert screen_until(screen, lambda m: m.get("type") == "ready")[-1]["call"] is True
        assert main.get_store().load_live(on_env.owner, timedelta(hours=6)) == before
        screen_session = [s for s in sessions if s.get("channel") != "phone"][-1]
        assert screen_session.get("history", []) == []
    finally:
        end_call(ws, tw, call)
    ws3 = on_env.websocket_connect("/ws")  # after the call, a screen is told there is none
    s3 = ws3.__enter__()
    try:
        s3.send_json({"type": "hello", "lang": "hi-Latn"})
        assert s3.receive_json()["call"] is False
    finally:
        ws3.__exit__(None, None, None)


def test_screen_session_takes_the_calls_deal_when_the_call_ends(on_env, fake_scribe, fake_synth, monkeypatch):
    import backend.main as main
    sessions = []
    real = main.new_session
    monkeypatch.setattr(main, "new_session", lambda owner: sessions.append(real(owner)) or sessions[-1])
    fake_scribe.finals = [DEAL]
    ws, screen = open_screen(on_env)  # opened before the call: its copy of the deal is empty
    screen_session = sessions[-1]
    assert not screen_session["deal"]
    try:
        tw = on_env.websocket_connect("/phone/stream")
        call = tw.__enter__()
        call.send_text(json.dumps({"event": "connected", "protocol": "Call"}))
        call.send_text(start_frame(ticket_for(on_env)))
        say_and_wait(call, screen, None)
        call.send_text(STOP)
        drain(call)
        tw.__exit__(None, None, None)
        screen_until(screen, lambda m: m.get("type") == "call_ended")
        assert screen_session["deal"].get("principal")  # reloaded before the message went out
    finally:
        ws.__exit__(None, None, None)
