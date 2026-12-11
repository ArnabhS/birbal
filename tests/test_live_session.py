"""Context: the deal being heard survives a reload, and the AI sees earlier turns,
so Birbal doesn't ask again for what was already answered."""

import asyncio
import json
from datetime import timedelta

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from backend import main
from backend.adapters import llm
from backend.main import app

from test_agent import ScriptedModel

OWNER = "owner-live-session-1"


def say(ws, text, msg_id=1):
    ws.send_json({"type": "utterance", "id": msg_id, "text": text})
    return ws.receive_json()


def hello(ws, lang="hi-Latn"):
    ws.send_json({"type": "hello", "lang": lang})
    return ws.receive_json()


def test_deal_survives_a_reload():
    client = TestClient(app, cookies={main.OWNER_COOKIE: OWNER})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        first = say(ws, "Bees hazaar le lo, teen rupaye sainkda")
        assert first["whisper"]["missing"] == "period"

    # The page reloads (or the server restarts): a new socket, the same browser.
    with client.websocket_connect("/ws") as ws:
        ready = hello(ws)
        assert ready["deal"]["principal"] == 20000 and ready["deal"]["rate_value"] == 3
        assert ready["heard"]
        # Answering the question it asked before the reload completes the deal.
        reply = say(ws, "mahine ka")
        assert reply["confidence"] == "sure"
        assert "36%" in reply["whisper"]["headline"]


def test_new_deal_clears_the_saved_deal():
    client = TestClient(app, cookies={main.OWNER_COOKIE: OWNER})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        say(ws, "Bees hazaar le lo, teen rupaye sainkda")
        ws.send_json({"type": "reset"})
        ws.receive_json()
    with client.websocket_connect("/ws") as ws:
        assert "deal" not in hello(ws)


def test_no_cookie_no_restore():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        say(ws, "Bees hazaar le lo, teen rupaye sainkda")
    with client.websocket_connect("/ws") as ws:
        assert "deal" not in hello(ws)


def test_saved_deal_expires_and_holds_no_words(fresh_store):
    fresh_store.save_live(OWNER, {"deal": {"principal": 20000}, "memory": {}})
    assert fresh_store.load_live(OWNER, timedelta(hours=6)) == {"deal": {"principal": 20000}, "memory": {}}
    assert fresh_store.load_live(OWNER, timedelta(seconds=-1)) is None
    assert fresh_store.load_live("someone-else", timedelta(hours=6)) is None


def test_what_was_said_is_not_saved(fresh_store):
    client = TestClient(app, cookies={main.OWNER_COOKIE: OWNER})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        say(ws, "Bees hazaar le lo, teen rupaye sainkda")
    row = fresh_store.conn.execute("SELECT state_json FROM live_sessions").fetchone()
    assert "hazaar" not in row["state_json"] and "Poochho" not in row["state_json"]


class RecordingModel(ScriptedModel):
    seen: list = []

    async def _astream(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append([(m.type, m.content) for m in messages])
        async for chunk in super()._astream(messages, stop, run_manager, **kwargs):
            yield chunk


def test_ai_sees_earlier_turns(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "test-model")
    model = RecordingModel(script=[AIMessage(content="Poochho: mahine ka ya saal ka?")], seen=[])
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        for i, text in enumerate(["Bees hazaar le lo, teen rupaye sainkda", "Mahine ka"]):
            ws.send_json({"type": "utterance", "id": i, "text": text})
            while ws.receive_json()["type"] != "ask_end":
                pass
    turns = model.seen[1]
    assert turns[0][0] == "system"
    assert [t for t, _ in turns[1:]] == ["human", "ai", "human"]
    assert "hazaar" in turns[1][1] and turns[2][1] == "Poochho: mahine ka ya saal ka?"
    assert turns[3][1] == "Mahine ka"


def test_history_is_capped():
    session = {"history": []}
    for i in range(40):
        main.remember(session, "user", f"phrase {i}")
    assert len(session["history"]) == 2 * main.HISTORY_TURNS
    assert session["history"][-1] == ("user", "phrase 39")


def test_the_read_back_survives_a_reload_and_the_tap_still_signs(fresh_store):
    """The pending read-back (with its fingerprint and salt) is kept with the live session."""
    from backend import memory

    terms = {"principal": 20000, "rate_value": 2, "rate_basis": "per_hundred",
             "rate_period": "month", "duration_months": 10}
    s = {"id": "s", "owner": "live-owner-1", "lang": "hi-Latn", "memory": {}, "deal": dict(terms)}
    fp = memory.handle("make_receipt", "", s, fresh_store)["receipt"]["fingerprint"]
    fresh_store.save_live("live-owner-1", {"deal": s["deal"], "memory": s["memory"]})
    back = fresh_store.load_live("live-owner-1", timedelta(hours=6))
    s2 = {"id": "s2", "owner": "live-owner-1", "lang": "hi-Latn", **back}
    card = memory.handle("tap_user", "", s2, fresh_store, fingerprint=fp)
    assert card["event"] == "receipt_user_signed"


def test_a_reload_mid_read_back_brings_the_tap_button_back():
    """M2: the open read-back comes back with the ready message (no salt, no speech), and
    "deal pakki" shows it again; the tap still signs."""
    client = TestClient(app, cookies={main.OWNER_COOKIE: "owner-reload-readback"})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        say(ws, "Bees hazaar, do rupaye sainkda mahina, das mahine")
        shown = say(ws, "deal pakki", 2)["whisper"]
        assert shown["event"] == "receipt_readback"
    fp = shown["receipt"]["fingerprint"]
    with client.websocket_connect("/ws") as ws:
        ready = hello(ws)
        card = ready["readback"]
        assert card["event"] == "receipt_tap_needed" and card["speak"] is None
        assert card["receipt"]["tap"] is True and card["receipt"]["fingerprint"] == fp
        assert "salt" not in str(ready)
        again = say(ws, "deal pakki", 3)["whisper"]
        assert again["event"] == "receipt_tap_needed" and again["receipt"]["fingerprint"] == fp
        ws.send_json({"type": "confirm", "id": 4, "who": "user", "method": "triple_tap", "fingerprint": fp})
        assert ws.receive_json()["whisper"]["event"] == "receipt_user_signed"
    with client.websocket_connect("/ws") as ws:
        assert "readback" not in hello(ws)


def test_a_websocket_wait_fails_fast_instead_of_hanging(monkeypatch):
    """A receive that never gets a message fails with a clear message (conftest's limit),
    so one lost push can't hang the whole suite."""
    import time

    import conftest
    import pytest

    monkeypatch.setattr(conftest, "WS_RECEIVE_SECONDS", 0.3)
    with TestClient(app).websocket_connect("/ws") as ws:
        hello(ws)
        started = time.monotonic()
        with pytest.raises(AssertionError, match="no WebSocket message within 0.3 s"):
            ws.receive_json()  # nothing is coming
        assert time.monotonic() - started < 3


class FakeTransport:
    """A transport with no socket: it plays back a list of client messages, then closes."""

    client_ip = "203.0.113.9"

    def __init__(self, messages):
        self._messages = list(messages)
        self.sent = []

    async def receive(self):
        if not self._messages:
            return None
        return json.dumps(self._messages.pop(0))

    async def send_json(self, message):
        self.sent.append(message)


def test_converse_with_a_fake_transport_answers_a_phrase():
    fake = FakeTransport([
        {"type": "hello", "lang": "hi-Latn"},
        {"type": "utterance", "text": "bees hazaar teen rupaye sainkda mahina", "id": 1},
    ])
    asyncio.run(main.converse(fake, main.new_session(None), screen=False))
    assert fake.sent[0]["type"] == "ready"
    results = [m for m in fake.sent if m.get("type") == "result" and m.get("id") == 1]
    assert results and results[0]["whisper"]


# --- the deal's recording fingerprint ------------------------------------------------------------

FP = "d" * 64


def record(ws, sha=FP, seconds=600, msg_id=9):
    ws.send_json({"type": "recording", "id": msg_id, "sha256": sha, "seconds": seconds})
    return ws.receive_json()


def sign_receipt(ws):
    """Terms, "deal pakki", then the borrower's three taps: the deal is saved."""
    say(ws, "Bees hazaar, do rupaye sainkda mahina, das mahine")
    fp = say(ws, "deal pakki", 2)["whisper"]["receipt"]["fingerprint"]
    ws.send_json({"type": "confirm", "id": 3, "who": "user", "method": "triple_tap", "fingerprint": fp})
    card = ws.receive_json()["whisper"]
    assert card["event"] == "receipt_user_signed"
    return card["receipt"]["deal_id"]


def test_recording_before_receipt_waits_then_lands_on_the_deal(fresh_store):
    owner = "owner-recording-waits"
    client = TestClient(app, cookies={main.OWNER_COOKIE: owner})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        reply = record(ws)
        assert reply == {"type": "recording", "id": 9, "status": "waiting"}
        deal_id = sign_receipt(ws)
    row = fresh_store.deal(owner, deal_id)
    assert (row["recording_sha256"], row["recording_seconds"]) == (FP, 600)
    assert "recording" not in fresh_store.load_live(owner, timedelta(hours=6))["memory"]


def test_recording_after_receipt_saved_directly(fresh_store):
    owner = "owner-recording-after"
    client = TestClient(app, cookies={main.OWNER_COOKIE: owner})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        deal_id = sign_receipt(ws)
        assert record(ws)["status"] == "saved"
    assert fresh_store.deal(owner, deal_id)["recording_sha256"] == FP


def test_second_recording_refused(fresh_store):
    owner = "owner-recording-twice"
    client = TestClient(app, cookies={main.OWNER_COOKIE: owner})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        deal_id = sign_receipt(ws)
        assert record(ws)["status"] == "saved"
        assert record(ws, sha="e" * 64)["status"] == "refused"
    assert fresh_store.deal(owner, deal_id)["recording_sha256"] == FP


def test_second_waiting_recording_refused(fresh_store):
    client = TestClient(app, cookies={main.OWNER_COOKIE: "owner-recording-wait-twice"})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        assert record(ws)["status"] == "waiting"
        assert record(ws, sha="e" * 64)["status"] == "refused"


def test_bad_recording_refused(fresh_store):
    owner = "owner-recording-bad"
    client = TestClient(app, cookies={main.OWNER_COOKIE: owner})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        for sha, seconds in (("xyz", 60), ("D" * 64, 60), ("d" * 63, 60), (FP, 0), (FP, 3601),
                             (FP, "10"), (FP, True), (None, 60), (FP, 1.5)):
            assert record(ws, sha=sha, seconds=seconds)["status"] == "refused", (sha, seconds)
    assert "recording" not in (fresh_store.load_live(owner, timedelta(hours=6)) or {}).get("memory", {})


def test_reset_drops_waiting_recording(fresh_store):
    owner = "owner-recording-reset"
    client = TestClient(app, cookies={main.OWNER_COOKIE: owner})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        assert record(ws)["status"] == "waiting"
        ws.send_json({"type": "reset"})
        assert ws.receive_json()["type"] == "reset"
        assert record(ws, sha="e" * 64)["status"] == "waiting"  # the new deal's own


def test_recording_locked_during_call(monkeypatch):
    monkeypatch.setattr(main.phone.calls, "live", lambda owner: True)
    client = TestClient(app, cookies={main.OWNER_COOKIE: "owner-recording-call"})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        # A recording message gets a recording answer, so the app stops resending it after the call.
        assert record(ws) == {"type": "recording", "id": 9, "status": "refused"}


def test_resent_fingerprint_answers_as_before(fresh_store):
    """The app resends when an answer was lost: the same hash gets the same answer, not "refused"."""
    owner = "owner-recording-resend"
    client = TestClient(app, cookies={main.OWNER_COOKIE: owner})
    with client.websocket_connect("/ws") as ws:
        hello(ws)
        assert record(ws)["status"] == "waiting"
        assert record(ws)["status"] == "waiting"
        deal_id = sign_receipt(ws)
        assert record(ws)["status"] == "saved"
        assert record(ws, seconds=601)["status"] == "saved"  # same file: its hash decides
    assert fresh_store.deal(owner, deal_id)["recording_seconds"] == 600
