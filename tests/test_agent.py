"""The AI ask path, tested offline with scripted fake chat models."""

import asyncio
import json
import re

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

from backend import agent
from backend.adapters import llm
from backend.graph import run_live
from backend.main import app

LLM_VARS = ["GROQ_API_KEY", "GROQ_MODEL", "OPENROUTER_API_KEY", "OPENROUTER_MODEL"]


@pytest.fixture
def no_llm(monkeypatch):
    for var in LLM_VARS:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def with_llm(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "test-model")


class ScriptedModel(BaseChatModel):
    """Replies with the next scripted message each call, streaming word by word."""

    script: list = []
    calls: int = 0
    fail: bool = False
    delay: float = 0.0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _next(self) -> AIMessage:
        msg = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        return msg

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if self.fail:
            raise RuntimeError("provider error")
        return ChatResult(generations=[ChatGeneration(message=self._next())])

    async def _astream(self, messages, stop=None, run_manager=None, **kwargs):
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("429 rate limited")
        msg = self._next()
        if msg.tool_calls:
            yield ChatGenerationChunk(message=AIMessageChunk(content="", tool_call_chunks=[
                {"name": tc["name"], "args": json.dumps(tc["args"]), "id": tc["id"], "index": i}
                for i, tc in enumerate(msg.tool_calls)]))
            return
        for piece in re.findall(r"\S+|\s+", msg.content):
            yield ChatGenerationChunk(message=AIMessageChunk(content=piece))


def tool_call(name, args, call_id="call_1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


def collect(session, text, store):
    async def run():
        return [e async for e in agent.stream_answer(session, text, store)]
    return asyncio.run(run())


# --- the formatter: placeholders, digits, sentences ---------------------------------


def test_placeholders_fill_even_when_split_across_tokens():
    values = {"interest": ("₹3,600", "3 hazaar 600 rupaye"), "months": ("6", "6")}
    out = agent.AnswerStream(values)
    display = ""
    sentences = []
    for piece in ["{mon", "ths} mahine mein {inte", "rest} byaaj. ", "Poochho bhi."]:
        d, s = out.feed(piece)
        display += d
        sentences += s
    d, s = out.finish()
    display += d
    sentences += s
    assert display == "6 mahine mein ₹3,600 byaaj. Poochho bhi."
    assert sentences == ["6 mahine mein 3 hazaar 600 rupaye byaaj.", "Poochho bhi."]


def test_digits_written_by_the_model_are_removed():
    out = agent.AnswerStream({})
    d, _ = out.feed("Rate 36% hai, ₹7,200 byaaj, २० हज़ार.")
    assert not re.search(r"[0-9०-९]", d)


def test_currency_word_after_a_money_placeholder_is_dropped():
    out = agent.AnswerStream({"interest": ("₹3,600", "3 hazaar 600 rupaye")})
    display = ""
    sentences = []
    for piece in ["Byaaj {interest}", " ", "rupee", " hoga."]:
        d, s = out.feed(piece)
        display += d
        sentences += s
    assert display == "Byaaj ₹3,600  hoga."
    assert sentences == ["Byaaj 3 hazaar 600 rupaye  hoga."]


def test_unknown_placeholder_is_dropped():
    out = agent.AnswerStream({})
    d, _ = out.feed("Byaaj {made_up} hai.")
    assert d == "Byaaj  hai."


# --- when the AI is asked ------------------------------------------------------------


@pytest.mark.parametrize("text,expected", [
    ("Agar chhe mahine mein lautaun to?", True),
    ("अगर छह महीने में लौटाऊँ तो कितना?", True),
    ("what if I repay early", True),
    ("woh bol raha tha pachas", True),           # a number the rules couldn't place
    ("Mahine ka?", False),                        # short reply: rules path
    ("theek hai bhai chalo", False),             # no question, no number
])
def test_needs_ask(text, expected):
    assert agent.needs_ask(text, "hi-Latn", {}) is expected


def test_needs_ask_never_when_rules_found_terms():
    assert agent.needs_ask("agar bees hazaar mile to?", "hi-Latn", {"principal": 20000}) is False


def test_graph_routes_to_ask_only_with_a_key(no_llm, monkeypatch):
    s = {"id": "s", "owner": "o", "lang": "hi-Latn", "deal": {}, "memory": {}}
    assert run_live(s, "Agar chhe mahine mein lautaun to kitna?")["confidence"] == "nothing"
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setenv("GROQ_MODEL", "m")
    assert run_live(s, "Agar chhe mahine mein lautaun to kitna?")["confidence"] == "ask"
    # Rules still come first: a phrase they understand never goes to the AI.
    assert run_live(s, "Bees hazaar, teen rupaye sainkda mahina")["confidence"] == "sure"


def test_what_if_question_does_not_change_the_deal(with_llm):
    s = {"id": "s", "owner": "o", "lang": "hi-Latn", "memory": {},
         "deal": {"principal": 20000, "rate_value": 3, "rate_period": "month", "duration_months": 12}}
    out = run_live(s, "Agar chhe mahine mein lautaun to?")
    assert out["confidence"] == "ask"
    assert s["deal"]["duration_months"] == 12


def test_unsupported_language_goes_to_ask_with_a_key(with_llm):
    s = {"id": "s", "owner": "o", "lang": "ta", "deal": {}, "memory": {}}
    assert run_live(s, "இருபதாயிரம் ரூபாய்")["confidence"] == "ask"


def test_provider_needs_key_and_model(no_llm, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    assert llm.provider_name() is None  # no model name: not configured
    monkeypatch.setenv("GROQ_MODEL", "m")
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    monkeypatch.setenv("OPENROUTER_MODEL", "m")
    assert llm.provider_name() == "groq+openrouter"
    assert [name for name, _ in llm.chat_models()] == ["groq", "openrouter"]


def test_config_never_returns_llm_keys(no_llm, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "secret-groq")
    monkeypatch.setenv("GROQ_MODEL", "some-model")
    res = TestClient(app).get("/api/config")
    assert res.json()["llm"]["provider"] == "groq"
    assert "secret" not in res.text


# --- streaming answers ------------------------------------------------------------------


def session_with_deal():
    return {"id": "s", "owner": "owner-agent-1", "lang": "hi-Latn", "memory": {},
            "deal": {"principal": 20000, "rate_value": 3, "rate_basis": "per_hundred",
                     "rate_period": "month", "duration_months": 12}}


def test_streams_answer_with_numbers_from_the_calculator(monkeypatch, fresh_store):
    model = ScriptedModel(script=[
        tool_call("loan_cost", {"months": 6}),
        AIMessage(content="{months} mahine mein {interest} byaaj. Bank pe {bank_interest}."),
    ])
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    events = collect(session_with_deal(), "Agar chhe mahine mein lautaun to?", fresh_store)

    kinds = [e["type"] for e in events]
    assert kinds[0] == "ask_start" and kinds[-1] == "ask_end"
    assert kinds.count("ask_delta") > 2  # token by token, not all at once
    end = events[-1]
    assert end["provider"] == "groq"
    assert end["text"] == "6 mahine mein ₹3,600 byaaj. Bank pe ₹700."
    spoken = [e["speak"] for e in events if e["type"] == "ask_sentence"]
    assert spoken == ["6 mahine mein 3 hazaar 600 rupaye byaaj.", "Bank pe 700 rupaye."]
    # The first sentence is released before the answer ends.
    assert kinds.index("ask_sentence") < len(kinds) - 2


def test_falls_back_to_openrouter_when_groq_fails(monkeypatch, fresh_store):
    groq = ScriptedModel(script=[AIMessage(content="x")], fail=True)
    openrouter = ScriptedModel(script=[
        tool_call("loan_cost", {}),
        AIMessage(content="Saal ka {annual_rate} hai."),
    ])
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", groq), ("openrouter", openrouter)])
    events = collect(session_with_deal(), "kitna padega saal ka?", fresh_store)
    assert events[-1]["provider"] == "openrouter"
    assert events[-1]["text"] == "Saal ka 36% hai."


def test_falls_back_on_first_token_timeout(monkeypatch, fresh_store):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "0.2")
    slow = ScriptedModel(script=[AIMessage(content="late")], delay=2.0)
    fast = ScriptedModel(script=[AIMessage(content="Poochho: mahine ka ya saal ka?")])
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", slow), ("openrouter", fast)])
    events = collect(session_with_deal(), "kya yeh sahi hai bhai?", fresh_store)
    assert events[-1]["provider"] == "openrouter"


def test_record_terms_then_the_rules_whisper(monkeypatch, fresh_store):
    model = ScriptedModel(script=[
        tool_call("record_terms", {"principal": 20000, "rate_value": 3,
                                   "rate_basis": "per_hundred", "rate_period": "month"}),
        AIMessage(content=""),
    ])
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    session = {"id": "s", "owner": "o", "lang": "ta", "deal": {}, "memory": {}}
    events = collect(session, "இருபதாயிரம், மாதம் மூன்று சதவீதம்", fresh_store)
    assert events[-1]["recorded"] and session["deal"]["principal"] == 20000

    from backend.graph import whisper_for_deal
    card = whisper_for_deal(session["deal"], session["lang"])
    assert card["type"] == "whisper" and card["headline"] == "36% a year"


def test_all_providers_failing_ends_cleanly(monkeypatch, fresh_store):
    broken = ScriptedModel(script=[AIMessage(content="x")], fail=True)
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", broken)])
    session = session_with_deal()
    before = dict(session["deal"])
    events = collect(session, "kya hoga agar late hua?", fresh_store)
    assert events[-1] == {"type": "ask_end", "text": "", "provider": None,
                          "error": "ai unavailable", "recorded": []}
    assert session["deal"] == before


def test_no_key_says_so(no_llm, fresh_store):
    events = collect(session_with_deal(), "kya hoga?", fresh_store)
    assert events == [{"type": "ask_end", "text": "", "provider": None,
                       "error": "key not set", "recorded": []}]


def test_websocket_streams_the_answer(with_llm, monkeypatch):
    model = ScriptedModel(script=[
        tool_call("loan_cost", {"principal": 20000, "rate_value": 3, "rate_period": "month",
                                "months": 6}),
        AIMessage(content="{months} mahine mein {interest} byaaj."),
    ])
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
        ws.send_json({"type": "utterance", "id": 9, "text": "Agar chhe mahine mein lautaun to kitna?"})
        first = ws.receive_json()
        assert first["type"] == "result" and first["confidence"] == "ask"
        events = []
        while True:
            e = ws.receive_json()
            events.append(e)
            if e["type"] == "ask_end":
                break
        assert all(e["id"] == 9 for e in events)
        assert events[-1]["text"] == "6 mahine mein ₹3,600 byaaj."


def test_ask_path_is_rate_limited(with_llm, monkeypatch):
    from backend import main
    from backend.adapters import stt_wispr

    model = ScriptedModel(script=[AIMessage(content="Poochho: mahine ka ya saal ka?")])
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    monkeypatch.setattr(main, "_ask_limiter", stt_wispr.RateLimiter(limit=1, global_limit=10))
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
        ends = []
        for i in (1, 2):
            ws.send_json({"type": "utterance", "id": i, "text": "kya yeh rate sahi hai bhai?"})
            while True:
                e = ws.receive_json()
                if e["type"] == "ask_end":
                    ends.append(e)
                    break
        assert ends[0]["provider"] == "groq"
        assert ends[1]["error"] == "rate limited" and model.calls == 1
