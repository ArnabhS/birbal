"""The phone line through Bolna. Bolna is faked: the test client plays Bolna's agent
calling our Custom LLM endpoint, and placing a call never reaches api.bolna.ai."""

import json
import logging
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import phone, phone_bolna_call
from backend.adapters import phone_bolna
from backend.main import app

KEY = "k" * 24  # a fake key for tests
NUMBER = "9876543210"
DEAL = "bees hazaar do rupaye sainkda mahina das mahine"


def set_bolna(monkeypatch):
    monkeypatch.setenv("BOLNA_API_KEY", "bn-fake")
    monkeypatch.setenv("BOLNA_AGENT_ID", "agent-1")
    monkeypatch.setenv("BOLNA_LLM_KEY", KEY)


# --- adapter and status ----------------------------------------------------------------------

def test_bolna_is_the_default_and_needs_no_voice_keys(monkeypatch):
    assert phone.provider() == "bolna"
    monkeypatch.setenv("PHONE_PROVIDER", "nonsense")
    assert phone.provider() == "bolna"
    monkeypatch.setenv("PHONE_PROVIDER", "twilio")
    assert phone.provider() == "twilio"
    monkeypatch.delenv("PHONE_PROVIDER")
    monkeypatch.setenv("PHONE_CALLS", "on")
    assert phone.status() == {"enabled": False, "reason": "key not set"}
    monkeypatch.setenv("BOLNA_API_KEY", "bn-fake")
    monkeypatch.setenv("BOLNA_AGENT_ID", "agent-1")
    assert phone.status() == {"enabled": False, "reason": "key not set"}  # LLM key missing
    monkeypatch.setenv("BOLNA_LLM_KEY", KEY)
    assert phone.status() == {"enabled": False, "reason": "no allowed numbers"}
    monkeypatch.setenv("PHONE_ALLOWED_NUMBERS", NUMBER)
    assert phone.status() == {"enabled": False, "reason": "needs public https address"}
    monkeypatch.setenv("PUBLIC_URL", "https://x.example")
    assert phone.status() == {"enabled": True, "reason": None}  # no ElevenLabs key needed


def test_create_call_request_shape(monkeypatch):
    set_bolna(monkeypatch)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": "done", "status": "queued", "execution_id": "ex-1"})

    sid = phone_bolna.create_call("+919876543210", "T" * 32, httpx.Client(transport=httpx.MockTransport(handler)))
    assert sid == "ex-1"
    assert seen["url"] == "https://api.bolna.ai/call"
    assert seen["auth"] == "Bearer bn-fake"
    assert seen["body"] == {"agent_id": "agent-1", "recipient_phone_number": "+919876543210",
                            "user_data": {"ticket": "T" * 32}}


def test_create_call_error_is_logged_masked(monkeypatch, caplog):
    set_bolna(monkeypatch)
    reply = httpx.Response(400, json={"message": "Number +91 98765 43210 is not allowed"})
    client = httpx.Client(transport=httpx.MockTransport(lambda r: reply))
    with caplog.at_level(logging.WARNING), pytest.raises(phone_bolna.Unavailable):
        phone_bolna.create_call("+919876543210", "T" * 32, client)
    assert "HTTP 400" in caplog.text and "not allowed" in caplog.text
    assert "98765" not in caplog.text


def test_llm_key_check(monkeypatch):
    assert not phone_bolna.llm_key_ok(KEY)  # no key set: nothing passes
    monkeypatch.setenv("BOLNA_LLM_KEY", KEY)
    assert phone_bolna.llm_key_ok(KEY)
    for bad in [None, "", "wrong", KEY + "x"]:
        assert not phone_bolna.llm_key_ok(bad)
    assert phone_bolna.bearer("Bearer abc") == "abc" and phone_bolna.bearer("abc") == ""


def test_read_request_takes_ticket_phrase_and_digits():
    body = {"model": "x", "stream": True, "messages": [
        {"role": "system", "content": "call:" + "A" * 32},
        {"role": "assistant", "content": "Namaste"},
        {"role": "user", "content": "bees hazaar"},
        {"role": "assistant", "content": "Kitne mahine?"},
        {"role": "user", "content": "das mahine"},
        {"role": "user", "content": [{"type": "text", "text": "do rupaye"}]},
    ]}
    req = phone_bolna_call.read_request(body)
    assert req == {"ticket": "A" * 32, "text": "das mahine do rupaye", "digits": None, "stream": True}
    keys = phone_bolna_call.read_request({"stream": False, "messages": [{"role": "user", "content": "dtmf_number: 111#"}]})
    assert keys == {"ticket": None, "text": "", "digits": "111#", "stream": False}
    assert phone_bolna_call.read_request("junk")["ticket"] is None


# --- the call --------------------------------------------------------------------------------

@pytest.fixture
def bolna_env(monkeypatch):
    import backend.main as main

    monkeypatch.setenv("PHONE_CALLS", "on")
    set_bolna(monkeypatch)
    monkeypatch.setenv("PHONE_ALLOWED_NUMBERS", NUMBER)
    monkeypatch.setenv("PUBLIC_URL", "https://x.example")
    monkeypatch.setattr(phone, "calls", phone.CallRegistry())
    monkeypatch.setattr(phone_bolna_call, "live", {})
    for name in ("_call_address_limiter", "_call_owner_limiter"):
        monkeypatch.setattr(main, name, main.stt_wispr.RateLimiter(
            limit=3, window=600, global_limit=None, evict_when_full=True))
    placed = []

    def fake_create(to, ticket, client=None):
        placed.append((to, ticket))
        return "ex-1"

    monkeypatch.setattr(phone_bolna, "create_call", fake_create)
    with TestClient(app) as client:  # one event loop for every request, as on a real server
        client.get("/")
        client.owner = main.owner_for(client.cookies.get(main.OWNER_COOKIE))
        client.placed = placed
        yield client


def place(client) -> str:
    r = client.post("/api/call", json={"phone": NUMBER, "lang": "hi-Latn"},
                    headers={"Origin": "http://testserver"})
    assert r.status_code == 200, r.text
    return client.placed[-1][1]


def ask(client, ticket, *said, stream=True, key=KEY):
    messages = [{"role": "system", "content": f"call:{ticket}"}, {"role": "assistant", "content": "Namaste"}]
    messages += [{"role": "user", "content": s} for s in said]
    return client.post("/bolna/v1/chat/completions", json={"model": "birbal", "stream": stream, "messages": messages},
                       headers={"Authorization": f"Bearer {key}"})


def spoken(response) -> str:
    """The text of an SSE reply; checks it is well formed."""
    lines = [x for x in response.text.split("\n\n") if x]
    assert lines[-1] == "data: [DONE]"
    out = []
    for line in lines[:-1]:
        chunk = json.loads(line.removeprefix("data: "))
        assert chunk["object"] == "chat.completion.chunk"
        out.append(chunk["choices"][0]["delta"].get("content") or "")
    return "".join(out).strip()


def test_place_call_goes_to_bolna(bolna_env):
    ticket = place(bolna_env)
    assert bolna_env.placed == [("+919876543210", ticket)]
    assert phone.calls.sid_of(ticket) == "ex-1"


def test_a_phrase_is_answered_in_birbals_words(bolna_env):
    ticket = place(bolna_env)
    with bolna_env.websocket_connect("/ws") as screen:
        screen.send_json({"type": "hello", "lang": "hi-Latn"})
        assert screen.receive_json()["type"] == "ready"
        r = ask(bolna_env, ticket, DEAL)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        text = spoken(r)
        assert text and "24" in text  # 2 rupaye sainkda a month is 24% a year, from our code
        assert screen.receive_json()["type"] == "call_started"
        mirrored = screen.receive_json()
        assert mirrored["type"] == "result" and mirrored["via"] == "phone" and "speak" not in (mirrored["whisper"] or {})
        # The screen only watches while the call is on.
        screen.send_json({"type": "utterance", "text": "tees hazaar", "id": 1})
        assert screen.receive_json()["confidence"] == "call_on"
    assert phone.calls.live(bolna_env.owner)


def test_the_call_keeps_its_deal_and_json_replies_work(bolna_env):
    ticket = place(bolna_env)
    first = ask(bolna_env, ticket, "bees hazaar ka loan")
    assert first.status_code == 200
    r = ask(bolna_env, ticket, "bees hazaar ka loan", "do rupaye sainkda mahina das mahine", stream=False)
    reply = r.json()
    assert reply["object"] == "chat.completion"
    assert "24" in reply["choices"][0]["message"]["content"]  # the amount was kept from the first phrase


def test_wrong_key_and_unknown_ticket(bolna_env):
    ticket = place(bolna_env)
    assert ask(bolna_env, ticket, DEAL, key="nope").status_code == 401
    assert phone.calls.sid_of(ticket) == "ex-1"  # still an unredeemed ticket: a bad key starts nothing
    r = ask(bolna_env, "Z" * 32, DEAL)
    assert "call khatam ho chuki hai" in spoken(r).lower()


def test_keypad_111_confirms_the_readback(bolna_env):
    import backend.main as main
    ticket = place(bolna_env)
    ask(bolna_env, ticket, DEAL)
    readback = spoken(ask(bolna_env, ticket, "deal pakki"))
    assert "phir hash" in readback
    assert spoken(ask(bolna_env, ticket, "dtmf_number: 2")) == ""  # another key: nothing
    signed = spoken(ask(bolna_env, ticket, "dtmf_number: 111#"))
    assert signed
    store = main.get_store()
    deal = store.latest_deal(bolna_env.owner)
    receipt = store.latest_receipt(deal["id"])
    assert [(x["side"], x["method"]) for x in receipt["signatures"]] == [("user", "keypad")]


def test_webhook_ends_the_call(bolna_env):
    ticket = place(bolna_env)
    ask(bolna_env, ticket, DEAL)
    assert phone.calls.live(bolna_env.owner)
    assert bolna_env.post("/bolna/events?key=nope", json={"id": "ex-1", "status": "completed"}).status_code == 401
    r = bolna_env.post(f"/bolna/events?key={KEY}", json={"id": "ex-1", "status": "completed"})
    assert r.status_code == 200
    assert not phone.calls.live(bolna_env.owner)
    assert "call khatam" in spoken(ask(bolna_env, ticket, "aur kuch")).lower()


def test_webhook_releases_a_call_that_never_connected(bolna_env):
    place(bolna_env)
    assert phone.calls.live(bolna_env.owner)  # the ticket holds the line while it rings
    bolna_env.post(f"/bolna/events?key={KEY}", json={"execution_id": "ex-1", "status": "no-answer"})
    assert not phone.calls.live(bolna_env.owner)


def test_quiet_call_ends_by_itself(bolna_env, monkeypatch):
    monkeypatch.setattr(phone, "settings", lambda: phone.Settings(5, 30, 10, quiet_hangup_s=1))
    ticket = place(bolna_env)
    ask(bolna_env, ticket, DEAL)
    deadline = time.monotonic() + 5
    while phone.calls.live(bolna_env.owner) and time.monotonic() < deadline:
        bolna_env.get("/api/health")  # lets the server's loop run
        time.sleep(0.1)
    assert not phone.calls.live(bolna_env.owner)


def test_twilio_stream_refused_when_bolna_is_the_provider(bolna_env):
    with bolna_env.websocket_connect("/phone/stream") as tw:
        with pytest.raises(Exception):
            tw.receive_text()
