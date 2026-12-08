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
HOOK = "h" * 24  # a fake webhook key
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


def test_read_request_takes_ticket_and_user_messages():
    body = {"model": "x", "stream": True, "messages": [
        {"role": "system", "content": "call:" + "A" * 32},
        {"role": "assistant", "content": "Namaste"},
        {"role": "user", "content": "bees hazaar"},
        {"role": "assistant", "content": "Kitne mahine?"},
        {"role": "user", "content": "das mahine"},
        {"role": "user", "content": [{"type": "text", "text": "do rupaye"}]},
    ]}
    req = phone_bolna_call.read_request(body)
    assert req == {"ticket": "A" * 32, "users": ["bees hazaar", "das mahine", "do rupaye"],
                   "trailing": ["das mahine", "do rupaye"], "stream": True}
    assert phone_bolna_call.read_request({"stream": False})["stream"] is False
    assert phone_bolna_call.read_request("junk")["ticket"] is None
    assert phone_bolna_call.split_keys(["deal pakki", "dtmf_number: 2", "dtmf_number: 111#"]) == ("deal pakki", "111#")
    assert phone_bolna_call.split_keys(["haan"]) == ("haan", None)


def test_webhook_key_is_its_own_and_redacted_in_logs(monkeypatch):
    from backend import signing
    monkeypatch.setenv("BOLNA_LLM_KEY", KEY)
    assert not phone_bolna.webhook_key_ok(KEY)  # the LLM key never opens the webhook
    monkeypatch.setenv("BOLNA_WEBHOOK_KEY", HOOK)
    assert phone_bolna.webhook_key_ok(HOOK) and not phone_bolna.webhook_key_ok(KEY)
    line = signing.redact(f'"POST /bolna/events?key={HOOK} HTTP/1.1" 200')
    assert HOOK not in line and "key=<key>" in line
    assert signing.redact("/bolna/events?a=1&key=zz&b=2") == "/bolna/events?a=1&key=<key>&b=2"


# --- the call --------------------------------------------------------------------------------

@pytest.fixture
def bolna_env(monkeypatch):
    import backend.main as main

    monkeypatch.setenv("PHONE_CALLS", "on")
    set_bolna(monkeypatch)
    monkeypatch.setenv("BOLNA_WEBHOOK_KEY", HOOK)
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


def post(client, ticket, messages, stream=True, key=KEY, path="/bolna/v1/chat/completions"):
    body = {"model": "birbal", "stream": stream,
            "messages": [{"role": "system", "content": f"call:{ticket}"}, *messages]}
    return client.post(path, json=body, headers={"Authorization": f"Bearer {key}"})


def spoken(response) -> str:
    """The text of an SSE reply; checks it is well formed."""
    assert response.status_code == 200, response.text
    lines = [x for x in response.text.split("\n\n") if x]
    assert lines[-1] == "data: [DONE]"
    out = []
    for line in lines[:-1]:
        chunk = json.loads(line.removeprefix("data: "))
        assert chunk["object"] == "chat.completion.chunk"
        out.append(chunk["choices"][0]["delta"].get("content") or "")
    return "".join(out).strip()


class Convo:
    """Bolna's side of a call: the whole conversation is sent each time, Birbal's replies
    included, as Bolna does."""

    def __init__(self, client, ticket):
        self.client, self.ticket = client, ticket
        self.messages = [{"role": "assistant", "content": "Namaste, main Birbal hoon."}]

    def say(self, *said, stream=True) -> str:
        self.messages += [{"role": "user", "content": s} for s in said]
        r = post(self.client, self.ticket, self.messages, stream=stream)
        text = r.json()["choices"][0]["message"]["content"] if not stream else spoken(r)
        if text:
            self.messages.append({"role": "assistant", "content": text})
        return text

    def resend(self) -> str:
        """The same request again (Bolna retried it)."""
        last = self.messages[-1]
        messages = self.messages[:-1] if last["role"] == "assistant" else self.messages
        return spoken(post(self.client, self.ticket, messages))


def test_place_call_goes_to_bolna(bolna_env):
    ticket = place(bolna_env)
    assert bolna_env.placed == [("+919876543210", ticket)]
    assert phone.calls.sid_of(ticket) == "ex-1"


def test_a_phrase_is_answered_in_birbals_words(bolna_env):
    ticket = place(bolna_env)
    with bolna_env.websocket_connect("/ws") as screen:
        screen.send_json({"type": "hello", "lang": "hi-Latn"})
        assert screen.receive_json()["type"] == "ready"
        r = post(bolna_env, ticket, [{"role": "user", "content": DEAL}])
        assert r.headers["content-type"].startswith("text/event-stream")
        text = spoken(r)
        assert "24" in text  # 2 rupaye sainkda a month is 24% a year, from our code
        assert screen.receive_json()["type"] == "call_started"
        assert screen.receive_json()["type"] == "reset"  # each call starts a new deal
        mirrored = screen.receive_json()
        assert mirrored["type"] == "result" and mirrored["via"] == "phone" and "speak" not in (mirrored["whisper"] or {})
        # The screen only watches while the call is on.
        screen.send_json({"type": "utterance", "text": "tees hazaar", "id": 1})
        assert screen.receive_json()["confidence"] == "call_on"
    assert phone.calls.live(bolna_env.owner)


def test_the_call_keeps_its_deal_and_json_replies_work(bolna_env):
    call = Convo(bolna_env, place(bolna_env))
    first = call.say("bees hazaar ka loan")
    assert "24" not in first
    second = call.say("do rupaye sainkda mahina das mahine", stream=False)
    assert "24" in second  # the amount came from the first phrase


def test_a_retried_request_is_not_handled_twice(bolna_env):
    import backend.main as main
    call = Convo(bolna_env, place(bolna_env))
    call.say(DEAL)
    call.say("deal pakki")
    call.say("dtmf_number: 111#")
    said = call.say("aaj do hazaar diye")
    assert said and call.resend() == said  # the same words again
    store = main.get_store()
    deal = store.latest_deal(bolna_env.owner)
    assert len(store.payments(deal["id"])) == 1


def test_a_cut_off_reply_missing_from_history_does_not_repeat_the_phrase(bolna_env):
    import backend.main as main
    call = Convo(bolna_env, place(bolna_env))
    call.say(DEAL)
    call.say("deal pakki")
    call.say("dtmf_number: 111#")
    call.say("aaj do hazaar diye")
    call.messages.pop()  # Bolna leaves out the reply the caller talked over
    call.say("haan mila")
    store = main.get_store()
    deal = store.latest_deal(bolna_env.owner)
    assert len(store.payments(deal["id"])) == 1


def test_the_bare_v1_path_works_too(bolna_env):
    """Bolna may keep only the host of the Endpoint URL and call /v1/chat/completions."""
    ticket = place(bolna_env)
    path = "/v1/chat/completions"
    assert post(bolna_env, ticket, [{"role": "user", "content": DEAL}], key="nope", path=path).status_code == 401
    assert "24" in spoken(post(bolna_env, ticket, [{"role": "user", "content": DEAL}], path=path))


def test_wrong_key_and_unknown_ticket(bolna_env):
    ticket = place(bolna_env)
    assert post(bolna_env, ticket, [{"role": "user", "content": DEAL}], key="nope").status_code == 401
    assert phone.calls.sid_of(ticket) == "ex-1"  # still an unredeemed ticket: a bad key starts nothing
    r = post(bolna_env, "Z" * 32, [{"role": "user", "content": DEAL}])
    assert "call khatam ho chuki hai" in spoken(r).lower()


def test_keypad_111_confirms_the_readback(bolna_env):
    import backend.main as main
    call = Convo(bolna_env, place(bolna_env))
    call.say(DEAL)
    assert "phir hash" in call.say("deal pakki")
    assert call.say("dtmf_number: 2") == ""  # another key: nothing
    assert call.say("dtmf_number: 111#")
    store = main.get_store()
    receipt = store.latest_receipt(store.latest_deal(bolna_env.owner)["id"])
    assert [(x["side"], x["method"]) for x in receipt["signatures"]] == [("user", "keypad")]


def keypad_signed(owner) -> bool:
    import backend.main as main
    store = main.get_store()
    return any(x["method"] == "keypad" for d in store.deals(owner) for r in store.receipts(d["id"])
               for x in r["signatures"])


def test_keys_never_sign_a_readback_the_borrower_has_not_heard(bolna_env):
    call = Convo(bolna_env, place(bolna_env))
    call.say(DEAL)
    said = call.say("deal pakki", "dtmf_number: 111#")  # the read-back opens in this same request
    assert "phir hash" in said and said.count("Toh tay hua") == 1  # it is spoken once...
    assert not keypad_signed(bolna_env.owner)
    assert "pakka kiya" in call.say("dtmf_number: 111#")  # ...and a yes after hearing it signs
    assert keypad_signed(bolna_env.owner)


def test_keys_with_changed_terms_are_stale(bolna_env):
    call = Convo(bolna_env, place(bolna_env))
    call.say(DEAL)
    call.say("deal pakki")
    said = call.say("tees hazaar rupaye ka loan hai", "dtmf_number: 111#")  # terms change with the yes
    assert not keypad_signed(bolna_env.owner)
    assert "Naya version" in said  # the changed read-back is spoken for a fresh yes


def test_webhook_ends_the_call(bolna_env):
    ticket = place(bolna_env)
    call = Convo(bolna_env, ticket)
    call.say(DEAL)
    assert phone.calls.live(bolna_env.owner)
    assert bolna_env.post("/bolna/events?key=nope", json={"id": "ex-1", "status": "completed"}).status_code == 401
    assert bolna_env.post(f"/bolna/events?key={KEY}", json={"id": "ex-1", "status": "completed"}).status_code == 401
    r = bolna_env.post(f"/bolna/events?key={HOOK}", json={"id": "ex-1", "status": "completed"})
    assert r.status_code == 200
    deadline = time.monotonic() + 5  # it ends in the background
    while phone.calls.live(bolna_env.owner) and time.monotonic() < deadline:
        bolna_env.get("/api/health")
        time.sleep(0.05)
    assert not phone.calls.live(bolna_env.owner)
    assert "call khatam" in call.say("aur kuch").lower()


def test_webhook_releases_a_call_that_never_connected(bolna_env):
    place(bolna_env)
    assert phone.calls.live(bolna_env.owner)  # the ticket holds the line while it rings
    bolna_env.post(f"/bolna/events?key={HOOK}", json={"execution_id": "ex-1", "status": "no-answer"})
    assert not phone.calls.live(bolna_env.owner)


def test_a_late_first_phrase_still_finds_its_call(bolna_env, monkeypatch):
    monkeypatch.setattr(phone, "settings", lambda: phone.Settings(5, 30, 10, ticket_s=1))
    ticket = place(bolna_env)
    time.sleep(1.3)  # ringing and the welcome line took longer than ticket_s
    assert "24" in Convo(bolna_env, ticket).say(DEAL)


def test_quiet_call_ends_by_itself(bolna_env, monkeypatch):
    monkeypatch.setattr(phone, "settings", lambda: phone.Settings(5, 30, 10, quiet_hangup_s=1))
    Convo(bolna_env, place(bolna_env)).say(DEAL)
    deadline = time.monotonic() + 5
    while phone.calls.live(bolna_env.owner) and time.monotonic() < deadline:
        bolna_env.get("/api/health")  # lets the server's loop run
        time.sleep(0.1)
    assert not phone.calls.live(bolna_env.owner)


def test_twilio_stream_refused_when_bolna_is_the_provider(bolna_env):
    with bolna_env.websocket_connect("/phone/stream") as tw:
        with pytest.raises(Exception):
            tw.receive_text()


# --- on a call the rules answer first ------------------------------------------------------------

def test_with_an_ai_key_a_call_is_answered_by_the_rules_when_they_can(bolna_env, monkeypatch):
    from langchain_core.messages import AIMessage
    from backend.adapters import llm
    from test_agent import ScriptedModel

    model = ScriptedModel(script=[AIMessage(content="Aakhri faisla aapka hai.")])
    monkeypatch.setattr(llm, "llm_available", lambda: True)
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    convo = Convo(bolna_env, place(bolna_env))
    assert "24" in convo.say(DEAL)  # the rules' cost card, at once
    assert model.calls == 0
    # Nothing for the rules to read: the AI answers.
    assert convo.say("kya mujhe yeh lena chahiye?") == "Aakhri faisla aapka hai."
    assert model.calls == 1


def test_a_phrase_the_rules_cannot_read_leaves_the_deal_as_it_was_for_the_ai(bolna_env, monkeypatch):
    from langchain_core.messages import AIMessage
    from backend import graph
    from backend.adapters import llm
    from test_agent import ScriptedModel

    seen = []
    real = graph.run_live

    def run_live(session, text):
        reply = real(session, text)
        session["deal"]["counterparty"] = "Changed"  # something the rules touched, no card
        seen.append(text)
        return {**reply, "whisper": None, "confidence": "nothing"}

    model = ScriptedModel(script=[AIMessage(content="Theek hai.")])
    monkeypatch.setattr(llm, "llm_available", lambda: True)
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    import backend.main as main
    monkeypatch.setattr(main, "run_live", run_live)
    convo = Convo(bolna_env, place(bolna_env))
    assert convo.say("namaste ji") == "Theek hai."
    assert seen == ["namaste ji"] and model.calls == 1
    call, = phone_bolna_call.live.values()
    assert "counterparty" not in (call.session.get("deal") or {})


def test_a_call_starts_a_new_deal(bolna_env):
    """The call opens with "Deal shuru kariye": a deal left from before would make a
    repeated amount "nothing new", and Birbal silent."""
    from backend.graph import run_live
    from backend.main import get_store

    old = {"id": "s", "lang": "hi-Latn", "deal": {}, "memory": {}}
    run_live(old, DEAL)
    get_store().save_live(bolna_env.owner, {"deal": old["deal"], "memory": {}})
    convo = Convo(bolna_env, place(bolna_env))
    assert "24" in convo.say(DEAL)  # the same deal again is new on this call: its cost, not silence


def test_on_a_call_the_ai_hears_a_reply_to_the_readback(bolna_env, monkeypatch):
    from langchain_core.messages import AIMessage
    from backend.adapters import llm
    from test_agent import ScriptedModel, tool_call

    model = ScriptedModel(script=[tool_call("deal_book", {"action": "cancel_receipt"}),
                                  AIMessage(content="never reached")])
    monkeypatch.setattr(llm, "llm_available", lambda: True)
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    convo = Convo(bolna_env, place(bolna_env))
    convo.say(DEAL)
    assert "teen baar dabaiye" in convo.say("deal pakki")
    assert model.calls == 0  # the rules read back the terms
    assert convo.say("rehne do, theek hai") == "Theek hai, rasid rehne dete hain."
    call, = phone_bolna_call.live.values()
    assert "flow" not in call.session["memory"]


# --- the AI path's message order, through the transport -------------------------------------------

def test_ai_answer_and_its_cards_reach_the_waiting_request(monkeypatch):
    import asyncio
    from backend import signing
    monkeypatch.setattr(signing, "notify", lambda owner, message: None)

    async def run():
        turns = {"b1": phone_bolna_call._Turn(), "b2": phone_bolna_call._Turn()}
        transport = phone_bolna_call.BolnaTransport({"owner": "o1", "lang": "hi-Latn"}, "hi-Latn", turns)
        for message in [
            {"type": "result", "id": "b1", "confidence": "ask", "whisper": None},
            {"type": "ask_start", "id": "b1"},
            {"type": "ask_sentence", "id": "b1", "speak": "Pehla vakya."},
            {"type": "result", "id": "b2", "confidence": "merged", "whisper": None},
            {"type": "result", "id": "b1", "confidence": "sure", "whisper": {"speak": "Card ki baat."}},
            {"type": "ask_end", "id": "b1"},
        ]:
            await transport.send_json(message)
        out = {}
        for key, turn in turns.items():
            pieces = []
            while (piece := turn.pieces.get_nowait()) is not None:
                pieces.append(piece)
            out[key] = pieces
        return out

    assert asyncio.run(run()) == {"b1": ["Pehla vakya.", "Card ki baat."], "b2": []}


def test_the_answer_to_a_web_search_reaches_the_call(bolna_env, monkeypatch):
    # The search runs in the background: the reply says the wait line, stays open while the
    # search runs, and carries its answer (8 Dec 2026).
    from langchain_core.messages import AIMessage
    from backend.adapters import llm, search_tavily
    from test_agent import ScriptedModel, tool_call

    async def search(query):
        return [{"title": "Rates", "url": "https://bank.example/rates", "site": "bank.example",
                 "snippet": "Personal loans from banks.", "published": ""}]

    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setattr(search_tavily, "search", search)
    model = ScriptedModel(script=[
        tool_call("web_search", {"query": "personal loan interest rate today"}),
        AIMessage(content="Bank mein sasta milta hai. Faisla aapka hai."),
    ])
    monkeypatch.setattr(llm, "llm_available", lambda: True)
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    convo = Convo(bolna_env, place(bolna_env))
    said = convo.say("kya isse sasta kahin milega?")
    assert said.startswith("Zara rukiye") and said.endswith("Bank mein sasta milta hai. Faisla aapka hai.")
