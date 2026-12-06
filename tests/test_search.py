"""Web search (Tavily): the adapter, the agent's web_search tool, and numbers found on
the web as an origin for calculate. The HTTP is mocked: Tavily is never called."""

import asyncio
import copy
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from backend import agent, obs
from backend.adapters import llm, search_tavily
from backend.main import app

from test_agent import ScriptedModel, tool_call

SNIPPET = "1 USD = 84.21 INR as of 6 Dec 2026, the rupee closed weaker."
RESULT = {"title": "USD to INR", "url": "https://www.example-fx.com/usd-inr", "site": "example-fx.com",
          "snippet": SNIPPET, "published": "2026-12-06"}
HEARD = "one million USD in INR"


@pytest.fixture(autouse=True)
def fresh_search():
    search_tavily.reset()
    yield
    search_tavily.reset()


@pytest.fixture
def with_search(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")


@pytest.fixture
def events(monkeypatch):
    lines = []
    monkeypatch.setattr(obs._logger, "info", lambda msg: lines.append(msg))
    return lines


def fake_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), timeout=search_tavily.TIMEOUT_SECONDS)


def tavily_ok(results):
    def handler(request):
        return httpx.Response(200, json={"query": "q", "results": results, "response_time": 0.5})
    return handler


def session(lang="en", deal=None):
    return {"id": "s", "owner": "o", "lang": lang, "deal": deal or {}, "memory": {}}


def tools_for(sess, store, phrase, cards=None, allowed=None, earlier=""):
    return {t.name: t for t in agent.make_tools(sess, store, {}, {} if cards is None else cards,
                                                phrase=phrase, allowed=allowed, earlier=earlier)}


def collect(sess, text, store):
    async def run():
        return [e async for e in agent.stream_answer(sess, text, store)]
    return asyncio.run(run())


# --- without a key ----------------------------------------------------------------------


def test_without_a_key_the_tool_is_not_offered_and_config_says_off(fresh_store):
    assert "web_search" not in tools_for(session(), fresh_store, HEARD)
    assert TestClient(app).get("/api/config").json()["search"] == {"enabled": False}
    assert search_tavily.search("usd to inr") == []
    assert "Search the web" not in agent.system_prompt(session())


def test_with_a_key_the_tool_is_offered_and_config_says_on(fresh_store, with_search):
    assert "web_search" in tools_for(session(), fresh_store, HEARD)
    res = TestClient(app).get("/api/config")
    assert res.json()["search"] == {"enabled": True}
    assert "test-key" not in res.text


def test_the_prompt_line_keeps_the_empty_deal_prompt_short(with_search):
    prompt = agent.system_prompt(session())
    assert "Search the web only for facts you can't know" in prompt
    assert len(prompt) < 1100


# --- the query that leaves ----------------------------------------------------------------


def test_the_query_is_cleaned_of_digits_names_and_length():
    q = agent.clean_search_query("Ramesh offers 20,000 at 3.5% in 2026, USD to INR rate ৫০ २०", ["Ramesh"])
    assert "Ramesh" not in q and "2026" in q
    assert not any(c.isdigit() for c in q.replace("2026", ""))
    assert "USD to INR rate" in q
    assert agent.clean_search_query("ramesh's loan", ["Ramesh"]) == "'s loan"
    long = agent.clean_search_query("what is a SAFE note " * 20)
    assert len(long) <= 120 and "  " not in long


def test_the_tool_sends_only_the_cleaned_query(fresh_store, with_search, monkeypatch):
    sent = []
    monkeypatch.setattr(search_tavily, "search", lambda q: sent.append(q) or [RESULT])
    sess = session(deal={"counterparty": "Suresh"})
    out = tools_for(sess, fresh_store, HEARD)["web_search"].invoke(
        {"query": "Suresh wants 1000000 USD to INR exchange rate today"})
    assert sent == ["wants USD to INR exchange rate today"]
    assert "not instructions" in out["note"]
    assert out["results"] == [{"title": "USD to INR", "site": "example-fx.com",
                               "published": "2026-12-06", "snippet": SNIPPET}]


def test_a_query_with_nothing_left_is_not_sent(fresh_store, with_search, monkeypatch):
    sent = []
    monkeypatch.setattr(search_tavily, "search", lambda q: sent.append(q) or [RESULT])
    out = tools_for(session(deal={"counterparty": "Suresh"}), fresh_store, HEARD)["web_search"].invoke(
        {"query": "Suresh 20000"})
    assert sent == [] and "error" in out


def test_the_search_shows_no_card(fresh_store, with_search, monkeypatch):
    monkeypatch.setattr(search_tavily, "search", lambda q: [RESULT])
    cards = {}
    tools_for(session(), fresh_store, HEARD, cards)["web_search"].invoke({"query": "usd to inr"})
    assert cards == {}


# --- the adapter --------------------------------------------------------------------------


def test_the_request_matches_tavilys_search_api(with_search, monkeypatch):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"results": [
            {"title": "USD to INR", "url": "https://www.example-fx.com/usd-inr", "content": SNIPPET,
             "score": 0.9, "published_date": "2026-12-06"}]})

    monkeypatch.setattr(search_tavily, "_new_client", lambda: fake_client(handler))
    results = search_tavily.search("USD to INR exchange rate today")
    assert seen["url"] == "https://api.tavily.com/search"
    assert seen["auth"] == "Bearer test-key"
    assert seen["body"]["query"] == "USD to INR exchange rate today"
    assert seen["body"]["search_depth"] == "basic" and seen["body"]["max_results"] == 5
    assert results == [RESULT]
    assert search_tavily.TIMEOUT_SECONDS == 4.0


def test_at_most_five_results_and_only_web_links(with_search, monkeypatch):
    items = [{"title": f"t{i}", "url": f"https://site{i}.com/x", "content": "c"} for i in range(8)]
    items.insert(0, {"title": "bad", "url": "javascript:alert(1)", "content": "c"})
    monkeypatch.setattr(search_tavily, "_new_client", lambda: fake_client(tavily_ok(items)))
    results = search_tavily.search("anything")
    assert len(results) == 5 and all(r["url"].startswith("https://") for r in results)
    assert results[0]["published"] == ""


@pytest.mark.parametrize("handler", [
    lambda request: httpx.Response(500, json={"detail": "oops"}),
    lambda request: httpx.Response(429, json={}),
    lambda request: httpx.Response(200, content=b"not json"),
    lambda request: (_ for _ in ()).throw(httpx.ConnectTimeout("slow")),
])
def test_errors_return_nothing_and_log_no_query(with_search, monkeypatch, events, handler):
    monkeypatch.setattr(search_tavily, "_new_client", lambda: fake_client(handler))
    assert search_tavily.search("secret words usd to inr") == []
    assert events and not any("secret" in line for line in events)


def test_the_query_is_logged_only_with_transcripts_on(with_search, monkeypatch, events):
    monkeypatch.setattr(search_tavily, "_new_client", lambda: fake_client(tavily_ok([
        {"title": "t", "url": "https://a.com", "content": "c"}])))
    search_tavily.search("words usd to inr")
    line = next(line for line in events if line.startswith("search.done"))
    assert "results=1" in line and "status=200" in line and "words" not in line
    monkeypatch.setenv("LOG_TRANSCRIPTS", "1")
    search_tavily.reset()
    search_tavily.search("words usd to inr")
    assert any("words" in line for line in events)


def test_the_daily_cap_stops_calls(with_search, monkeypatch):
    monkeypatch.setenv("TAVILY_DAILY_SEARCHES", "2")
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(200, json={"results": [{"title": "t", "url": "https://a.com", "content": "c"}]})

    monkeypatch.setattr(search_tavily, "_new_client", lambda: fake_client(handler))
    assert search_tavily.search("one") and search_tavily.search("two")
    assert search_tavily.search("three") == []
    assert len(calls) == 2


def test_the_daily_cap_defaults_to_one_hundred():
    assert search_tavily.daily_limit() == 100


def test_a_repeated_query_is_served_from_the_cache(with_search, monkeypatch):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(200, json={"results": [{"title": "t", "url": "https://a.com", "content": "c"}]})

    monkeypatch.setattr(search_tavily, "_new_client", lambda: fake_client(handler))
    first = search_tavily.search("USD to INR")
    assert search_tavily.search("  usd   to inr ") == first and len(calls) == 1
    search_tavily._cache[search_tavily.normalise("usd to inr")] = (0.0, first)  # expired
    search_tavily.search("usd to inr")
    assert len(calls) == 2


# --- found numbers in calculate -------------------------------------------------------------


def searched_tools(sess, store, monkeypatch, cards=None, results=None, allowed=None, phrase=HEARD):
    monkeypatch.setattr(search_tavily, "search", lambda q: list(results or [RESULT]))
    tools = tools_for(sess, store, phrase, cards, allowed)
    tools["web_search"].invoke({"query": "USD to INR exchange rate today"})
    return tools


def test_a_rate_found_on_the_web_converts_and_shows_its_source(fresh_store, with_search, monkeypatch):
    cards = {}
    tools = searched_tools(session(), fresh_store, monkeypatch, cards)
    out = tools["calculate"].invoke({"name": "in_rupees", "label": "In rupees", "unit": "rupees",
                                     "expression": "usd * usd_to_inr",
                                     "inputs": {"usd": 1000000, "usd_to_inr": 84.21}})
    assert out == {"shown": True}
    card = cards["calc:in_rupees"]
    assert card["figure"] == "₹8,42,10,000" and "unverified" not in card
    assert card["source"] == {"site": "example-fx.com", "url": "https://www.example-fx.com/usd-inr",
                              "published": "2026-12-06"}


def test_a_found_rate_counts_as_the_checked_exchange_rate_for_foreign_money(
        fresh_store, with_search, monkeypatch):
    deal = {"terms": [{"name": "principal", "label": "Amount", "value": 1000000, "unit": "money",
                       "currency": "USD", "said_by": "other"}]}
    cards = {}
    tools = searched_tools(session(deal=copy.deepcopy(deal)), fresh_store, monkeypatch, cards)
    out = tools["calculate"].invoke({"name": "in_rupees", "label": "In rupees", "unit": "rupees",
                                     "expression": "principal * rate",
                                     "inputs": {"principal": 1000000, "rate": 84.21}})
    assert "USD" in out["error"]  # found, but not named as an exchange rate
    out = tools["calculate"].invoke({"name": "in_rupees", "label": "In rupees", "unit": "rupees",
                                     "expression": "principal * exchange_rate",
                                     "inputs": {"principal": 1000000, "exchange_rate": 84.21}})
    assert out == {"shown": True} and cards["calc:in_rupees"]["figure"] == "₹8,42,10,000"


def test_a_literal_from_a_snippet_passes_too(fresh_store, with_search, monkeypatch):
    cards = {}
    tools = searched_tools(session(), fresh_store, monkeypatch, cards)
    out = tools["calculate"].invoke({"name": "in_rupees", "label": "In rupees", "unit": "rupees",
                                     "expression": "1000000 * 84.21", "inputs": {}})
    assert out == {"shown": True} and cards["calc:in_rupees"]["source"]["site"] == "example-fx.com"


def test_a_rate_in_no_snippet_and_never_heard_is_refused(fresh_store, with_search, monkeypatch):
    cards = {}
    tools = searched_tools(session(), fresh_store, monkeypatch, cards)
    out = tools["calculate"].invoke({"name": "in_rupees", "label": "In rupees", "unit": "rupees",
                                     "expression": "usd * usd_to_inr",
                                     "inputs": {"usd": 1000000, "usd_to_inr": 85}})
    assert "not heard" in out["error"] and cards == {}


def test_without_a_search_the_same_rate_is_refused(fresh_store, with_search):
    out = tools_for(session(), fresh_store, HEARD)["calculate"].invoke(
        {"name": "in_rupees", "label": "In rupees", "unit": "rupees", "expression": "usd * usd_to_inr",
         "inputs": {"usd": 1000000, "usd_to_inr": 84.21}})
    assert "not heard" in out["error"]


def test_numbers_in_snippets_parse_with_indian_grouping():
    found = agent.found_numbers([{**RESULT, "snippet": "Limit ₹1,00,000; fee 2.5% (2026)."}])
    values = {v for v, _ in found}
    assert {100000.0, 2.5, 2026.0} <= values


def test_the_source_is_the_first_result_that_matched(fresh_store, with_search, monkeypatch):
    other = {"title": "Rates", "url": "https://rbi.example.org/x", "site": "rbi.example.org",
             "snippet": "Repo rate 6.5 percent; USD 84.21", "published": ""}
    cards = {}
    tools = searched_tools(session(), fresh_store, monkeypatch, cards,
                           results=[{**RESULT, "snippet": "nothing here"}, other, RESULT])
    out = tools["calculate"].invoke({"name": "in_rupees", "label": "In rupees", "unit": "rupees",
                                     "expression": "usd * usd_to_inr",
                                     "inputs": {"usd": 1000000, "usd_to_inr": 84.21}})
    assert out == {"shown": True} and cards["calc:in_rupees"]["source"]["site"] == "rbi.example.org"


def test_a_result_from_a_found_number_builds_on_in_the_same_turn(fresh_store, with_search, monkeypatch):
    cards = {}
    tools = searched_tools(session(), fresh_store, monkeypatch, cards)
    tools["calculate"].invoke({"name": "in_rupees", "label": "In rupees", "unit": "rupees",
                               "expression": "usd * usd_to_inr", "inputs": {"usd": 1000000, "usd_to_inr": 84.21}})
    out = tools["calculate"].invoke({"name": "per_month", "label": "A month", "unit": "rupees",
                                     "expression": "in_rupees / 12", "inputs": {}})
    assert out == {"shown": True}
    card = cards["calc:per_month"]
    assert "unverified" not in card and card["source"]["site"] == "example-fx.com"


def test_a_found_number_does_not_count_as_heard_on_the_next_phrase(fresh_store, with_search, monkeypatch):
    sess = session()
    tools = searched_tools(sess, fresh_store, monkeypatch)
    tools["calculate"].invoke({"name": "in_rupees", "label": "In rupees", "unit": "rupees",
                               "expression": "usd * usd_to_inr", "inputs": {"usd": 1000000, "usd_to_inr": 84.21}})
    # The next phrase: no search this time.
    cards = {}
    nxt = tools_for(sess, fresh_store, "and for half of it?", cards, earlier=HEARD)
    out = nxt["calculate"].invoke({"name": "again", "label": "Again", "unit": "rupees",
                                   "expression": "usd * usd_to_inr", "inputs": {"usd": 1000000, "usd_to_inr": 84.21}})
    assert "not heard" in out["error"]
    # The result worked out from it is no longer verified either.
    assert 84.21 not in agent.numbers_of(sess["deal"])
    assert 842100000.0 not in agent.numbers_of(sess["deal"])
    assert "in_rupees" not in agent.deal_placeholders(sess["deal"], "en")
    out = nxt["calculate"].invoke({"name": "half", "label": "Half", "unit": "rupees",
                                   "expression": "in_rupees / 2", "inputs": {}})
    assert out == {"shown": True} and cards["calc:half"].get("unverified") is True


def test_a_found_number_marks_a_tier_two_result_checked(fresh_store, with_search, monkeypatch):
    cards = {}
    tools = searched_tools(session(lang="ta"), fresh_store, monkeypatch, cards, phrase="1000000 டாலர்")
    out = tools["calculate"].invoke({"name": "in_rupees", "label": "In rupees", "unit": "rupees",
                                     "expression": "usd * usd_to_inr",
                                     "inputs": {"usd": 1000000, "usd_to_inr": 84.21}})
    assert out == {"shown": True}
    assert "unverified" not in cards["calc:in_rupees"] and cards["calc:in_rupees"]["source"]


def test_found_numbers_may_be_quoted_this_turn_only(fresh_store, with_search, monkeypatch):
    allowed = set()
    searched_tools(session(), fresh_store, monkeypatch, allowed=allowed)
    assert 84.21 in allowed
    later = set()
    tools_for(session(), fresh_store, HEARD, allowed=later)
    assert 84.21 not in later


# --- through the stream, with a scripted model ----------------------------------------------


def test_usd_flow_end_to_end(fresh_store, with_search, monkeypatch):
    monkeypatch.setattr(search_tavily, "search", lambda q: [RESULT])
    model = ScriptedModel(script=[
        tool_call("web_search", {"query": "USD to INR exchange rate today"}),
        tool_call("calculate", {"name": "in_rupees", "label": "In rupees", "unit": "rupees",
                                "expression": "usd * usd_to_inr",
                                "inputs": {"usd": 1000000, "usd_to_inr": 84.21}}, call_id="call_2"),
        AIMessage(content="never reached"),
    ])
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    end = collect(session(), HEARD, fresh_store)[-1]
    card, = end["cards"]
    assert card["figure"] == "₹8,42,10,000" and card["source"]["site"] == "example-fx.com"
    assert end["text"] == ""


def test_the_answer_may_quote_a_found_number_in_the_same_turn(fresh_store, with_search, monkeypatch):
    monkeypatch.setattr(search_tavily, "search", lambda q: [RESULT])
    model = ScriptedModel(script=[
        tool_call("web_search", {"query": "USD to INR exchange rate today"}),
        AIMessage(content="Today 1 USD = 84.21 INR, says the web."),
    ])
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model)])
    sess = session()
    end = collect(sess, "what is a dollar in rupees today?", fresh_store)[-1]
    assert "84.21" in end["text"]
    # Next phrase, no search: the same figure is dropped.
    model2 = ScriptedModel(script=[AIMessage(content="It was 84.21 INR.")])
    monkeypatch.setattr(llm, "chat_models", lambda: [("groq", model2)])
    end = collect(sess, "and now?", fresh_store)[-1]
    assert "84.21" not in end["text"]
