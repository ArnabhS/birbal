"""The ask path: a LangGraph ReAct agent, used only when the rules don't understand.

When it runs: the live graph found no terms in a phrase that looks like a question
or carries numbers ("agar chhe mahine mein lautaun?"), or the language has no
offline rules (Tamil, Telugu, ...). Built only if a Groq or OpenRouter key and
model are set.

Numbers never come from the model. Its tools wrap calculator.py and the deal
store; it refers to their results with placeholders like {interest}, which the
server fills in as the answer streams. Any digit the model writes itself is
removed. Tokens stream to the browser over the WebSocket as they arrive, and each
finished sentence is sent for speaking straight away.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncIterator
from typing import Literal

from . import calculator, obs, whispers
from .adapters import llm
from .parser.text import normalize, tokenize

log = logging.getLogger("birbal.agent")

MAX_ANSWER_SECONDS = 20.0  # hard cap on one streamed answer
RECURSION_LIMIT = 8        # agent steps per question: at most a few model calls

LANGUAGE_NAMES = {
    "hi-Latn": "Hinglish (Hindi written in Latin letters, mixed with English)",
    "hi": "Hindi in Devanagari script", "en": "Indian English", "bn": "Bengali in Bengali script",
    "ta": "Tamil", "te": "Telugu", "mr": "Marathi", "gu": "Gujarati", "kn": "Kannada",
    "ml": "Malayalam", "pa": "Punjabi", "ur": "Urdu",
}

# How each placeholder is shown and spoken.
MONEY_KEYS = {"principal", "received", "interest", "total", "bank_interest", "balance", "paid",
              "extra", "instalment", "total_repayable"}
RATE_KEYS = {"annual_rate", "effective_rate", "bank_rate", "rate_value"}
COUNT_KEYS = {"months", "count"}
TEXT_KEYS = {"receipt_date"}

QUESTION_CUES = {
    "agar", "kya", "kitna", "kitni", "kitne", "kab", "kaise", "kyun", "kyon", "kaun", "kahan",
    "what", "how", "if", "when", "which", "why", "can", "should",
    "अगर", "क्या", "कितना", "कितनी", "कितने", "कब", "कैसे", "क्यों", "कौन",
    "যদি", "কত", "কী", "কি", "কবে", "কেমন", "কেন", "jodi", "koto", "kobe", "keno",
}

# "What if" words: the terms in such a phrase are hypothetical, not the deal.
HYPOTHETICAL_CUES = {"agar", "if", "अगर", "যদি", "jodi", "suppose"}

_MODEL_DIGITS = re.compile(r"[0-9०-९০-৯]+(?:[.,:/][0-9०-९০-৯]+)*")
# A money placeholder already says "rupaye"; drop a currency word the model adds after it.
_CURRENCY_AFTER = re.compile(r"^(\s*)(?:rupees?|rupaye|rupay|rs\.?|inr|₹|रुपये|रुपए|টাকা)(?=\W|$)", re.I)
_SENTENCE_END = re.compile(r"[.!?।]")


def needs_ask(text: str, lang: str, terms: dict) -> bool:
    """Should a phrase the rules couldn't use go to the AI? Only if the rules found
    no terms at all, and it looks like a question or carries a number. Short
    replies ("Mahine ka?", "Theek hai") stay on the rules path."""
    if any(k for k in terms if k != "source_spans"):
        return False
    words = [t for t in tokenize(normalize(text)) if t != ","]
    if len(words) < 3:
        return False
    has_cue = "?" in text or any(w in QUESTION_CUES for w in words)
    has_number = any(w[:1].isdigit() for w in words) or _has_number_word(text, lang)
    return has_cue or has_number


def is_hypothetical(text: str) -> bool:
    """'Agar chhe mahine mein lautaun?' asks about a different deal; it must not
    overwrite the one being negotiated."""
    return any(w in HYPOTHETICAL_CUES for w in tokenize(normalize(text)))


def _has_number_word(text: str, lang: str) -> bool:
    from .memory import amounts

    return bool(amounts(text, lang))


# --- placeholders ---------------------------------------------------------------------


def placeholder_forms(key: str, value, lang: str) -> tuple[str, str]:
    """(display, spoken) for one tool result value."""
    if key in TEXT_KEYS or isinstance(value, str):
        return str(value), str(value)
    if key in MONEY_KEYS:
        return whispers.format_inr(value), whispers.spoken_amount(value, lang)
    if key in RATE_KEYS:
        pct = f"{whispers.fmt_pct(value)}%"
        return pct, pct
    text = whispers.fmt_months(value)
    return text, text


class AnswerStream:
    """Turns raw model tokens into display text and spoken sentences.

    - "{name}" is replaced with a tool result, even when split across tokens.
    - Digits the model writes itself are dropped: numbers come only from tools.
    - A sentence is released for speaking as soon as it ends.
    """

    def __init__(self, values: dict[str, tuple[str, str]]):
        self.values = values  # filled by the tools while the answer streams
        self.pending = ""
        self.display = ""
        self.spoken_sentence = ""
        self.after_money = False

    def feed(self, chunk: str) -> tuple[str, list[str]]:
        self.pending += chunk
        display, sentences = "", []
        while self.pending:
            brace = self.pending.find("{")
            if brace == -1 or brace > 0:
                text = self.pending if brace == -1 else self.pending[:brace]
                self.pending = "" if brace == -1 else self.pending[brace:]
                d, done = self._model_text(text)
                display += d
                sentences += done
                continue
            close = self.pending.find("}")
            if close == -1:
                if len(self.pending) > 40:  # not a placeholder after all
                    self.pending = self.pending[1:]
                    continue
                break  # wait for the rest of the placeholder
            name = self.pending[1:close].strip()
            self.pending = self.pending[close + 1:]
            d, s = self.values.get(name, ("", ""))
            display += d
            self.spoken_sentence += s
            self.after_money = name in MONEY_KEYS
        self.display += display
        return display, sentences

    def finish(self) -> tuple[str, list[str]]:
        leftover = self.pending.replace("{", "").replace("}", "")
        self.pending = ""
        display, sentences = self._model_text(leftover)
        self.display += display
        rest = self.spoken_sentence.strip()
        self.spoken_sentence = ""
        return display, sentences + ([rest] if rest else [])

    def _model_text(self, text: str) -> tuple[str, list[str]]:
        if self.after_money:
            if not text.strip():  # only whitespace so far: keep watching
                return self._split(text)
            text = _CURRENCY_AFTER.sub(r"\1", text)
            self.after_money = False
        return self._split(_MODEL_DIGITS.sub("", text))

    def _split(self, text: str) -> tuple[str, list[str]]:
        sentences = []
        start = 0
        for m in _SENTENCE_END.finditer(text):
            self.spoken_sentence += text[start:m.end()]
            if self.spoken_sentence.strip():
                sentences.append(self.spoken_sentence.strip())
            self.spoken_sentence = ""
            start = m.end()
        self.spoken_sentence += text[start:]
        return text, sentences


# --- tools: thin wrappers over our own code ---------------------------------------------


def make_tools(session: dict, store, values: dict, recorded: list):
    from langchain_core.tools import tool

    from .graph import merge_terms, missing_terms

    lang = whispers.template_lang(session["lang"])

    def publish(result: dict) -> dict:
        for key, value in result.items():
            if isinstance(value, (int, float)) or key in TEXT_KEYS:
                values[key] = placeholder_forms(key, value, lang)
        return result

    def deal() -> dict:
        return session.get("deal") or {}

    @tool
    def record_terms(
        principal: float | None = None,
        rate_value: float | None = None,
        rate_basis: Literal["per_hundred", "percent"] | None = None,
        rate_period: Literal["month", "year", "week", "day", "unknown"] | None = None,
        instalment: float | None = None,
        instalment_period: Literal["day", "week", "month"] | None = None,
        instalment_count: int | None = None,
        duration_months: float | None = None,
        deduction: float | None = None,
        total_repayable: float | None = None,
    ) -> dict:
        """Record loan terms someone just stated: the amount lent (principal, rupees), the
        interest rate as spoken (rate_value; per_hundred for "rupaye sainkda", percent for
        "percent") and whether it is per month or per year (unknown if not said), an
        instalment and how often, the number of instalments, the duration in months, any
        amount cut upfront, or the total to repay. Pass only what was actually said."""
        terms = {k: v for k, v in {
            "principal": principal, "rate_value": rate_value, "rate_basis": rate_basis,
            "rate_period": rate_period, "instalment": instalment,
            "instalment_period": instalment_period, "instalment_count": instalment_count,
            "duration_months": duration_months, "deduction": deduction,
            "total_repayable": total_repayable,
        }.items() if v is not None}
        if "rate_value" in terms:
            terms.setdefault("rate_basis", "percent")
            terms.setdefault("rate_period", "unknown")
        merged, changed = merge_terms(deal(), terms)
        session["deal"] = merged
        recorded.extend(changed)
        return {"recorded": changed, "still_unknown": missing_terms(merged),
                "note": "Birbal will whisper the cost itself. Reply with nothing."}

    @tool
    def loan_cost(principal: float | None = None, rate_value: float | None = None,
                  rate_period: Literal["month", "year"] | None = None,
                  months: float | None = None) -> dict:
        """Cost of a loan at a simple interest rate. Missing values come from the deal
        being discussed. Use it for what-if questions (repay in 6 months, a lower rate).
        Refer to results as {principal} {annual_rate} {months} {interest} {total}
        {bank_interest}."""
        d = deal()
        principal = principal or calculator.principal_of(d)
        rate_value = rate_value or d.get("rate_value")
        rate_period = rate_period or d.get("rate_period")
        months = months or d.get("duration_months") or 12
        if not principal:
            return {"error": "The amount is not known. Ask the lender how much."}
        if not rate_value or rate_period not in ("month", "year"):
            return {"error": "Per month or per year is not known. Ask the lender."}
        annual = calculator.annual_rate(rate_value, rate_period)
        interest = calculator.simple_interest(principal, annual, months)
        return publish({
            "principal": principal, "annual_rate": annual, "months": months,
            "interest": interest, "total": principal + interest,
            "bank_interest": calculator.bank_comparison(principal, months),
        })

    @tool
    def repayment_plan(principal_received: float, instalment: float,
                       instalment_period: Literal["day", "week", "month"], count: int) -> dict:
        """Real cost of repaying a fixed instalment a number of times for money received
        now. Refer to results as {total} {extra} {effective_rate} {count}."""
        if principal_received <= 0 or instalment <= 0 or count <= 0:
            return {"error": "Amounts and count must be positive."}
        cost = calculator.flat_instalment_cost(principal_received, instalment, count)
        return publish({
            "count": count, "total": cost["total_repaid"], "extra": cost["extra_paid"],
            "effective_rate": calculator.effective_annual_rate(
                principal_received, instalment, count, instalment_period),
        })

    @tool
    def my_balance() -> dict:
        """What is still owed on the user's saved deal, and the date of its receipt.
        Refer to results as {balance} {paid} {receipt_date}."""
        from .memory import _active_deal, deal_view, today_ist

        found = _active_deal(store, session)
        if found is None:
            return {"error": "No saved deal yet."}
        view = deal_view(store, found, today_ist())
        receipt = view["receipt"]
        return publish({"balance": view["balance"] or 0, "paid": view["paid"],
                        "receipt_date": receipt["date_text"] if receipt else ""})

    return [record_terms, loan_cost, repayment_plan, my_balance]


def system_prompt(session: dict) -> str:
    lang = session["lang"]
    deal = {k: v for k, v in (session.get("deal") or {}).items()
            if k not in ("source_spans", "confirmed", "counterparty")}
    return (
        "You are Birbal, a voice coach whispering to a borrower in India while a loan is "
        "being negotiated out loud.\n"
        f"Reply in {LANGUAGE_NAMES.get(lang, 'the language the user spoke')}, the way the "
        "user speaks. At most two short sentences, under 25 words in all.\n"
        "Facts and questions only. Never tell the user to accept, reject, take or refuse a loan.\n"
        "Never write a digit or a number word yourself. For every amount, rate, count or "
        "date, call a tool and refer to its result with a {placeholder} named exactly like a "
        "key in the tool's result, for example {interest} or {annual_rate}. Money "
        "placeholders already include the currency: never write rupee, rupaye or ₹ after them.\n"
        "If the user just stated loan terms, call record_terms with what was said and then "
        "reply with nothing at all.\n"
        "If a tool says something is not known, reply with one short question for the user "
        "to ask the lender.\n"
        "If the phrase is not about the loan or money, reply with nothing at all.\n"
        "Earlier turns of this conversation come before the latest phrase. Never ask again "
        "for something the user or the lender already answered there.\n"
        f"The deal so far (terms already heard): {json.dumps(deal, ensure_ascii=False)}"
    )


# --- streaming with provider fallback --------------------------------------------------------


def conversation(session: dict, text: str) -> list[tuple[str, str]]:
    """Recent turns (kept in memory for this connection only), then the new phrase."""
    history = [(role, t) for role, t in session.get("history") or []
               if role in ("user", "assistant") and t]
    return history + [("user", text)]



def _chunk_text(chunk) -> str:
    content = getattr(chunk, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):  # some providers send content parts
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


async def stream_answer(session: dict, text: str, store, log_id=("-", None)) -> AsyncIterator[dict]:
    """Stream an answer as events:
        {"type": "ask_start"}
        {"type": "ask_delta", "text": "..."}        display text, numbers filled in
        {"type": "ask_sentence", "speak": "..."}     a finished sentence to speak
        {"type": "ask_end", "text", "provider", "ms", "recorded": [...]}
    Tries Groq, then OpenRouter, moving on if a provider fails before any output
    (timeout on the first token, rate limit, server error)."""
    from langchain_core.messages import AIMessageChunk
    from langgraph.prebuilt import create_react_agent

    started = time.perf_counter()
    s, u = log_id
    models = llm.chat_models()
    obs.event("ask.start", s=s, u=u, providers=[name for name, _ in models], lang=session["lang"])
    if not models:
        yield {"type": "ask_end", "text": "", "provider": None, "error": "key not set", "recorded": []}
        return
    yield {"type": "ask_start"}

    first_token_timeout = llm.timeout_seconds()
    deal_before = dict(session.get("deal") or {})
    for provider, model in models:
        values: dict[str, tuple[str, str]] = {}
        recorded: list[str] = []
        session["deal"] = dict(deal_before)
        out = AnswerStream(values)
        got_output = False
        try:
            agent = create_react_agent(model, make_tools(session, store, values, recorded),
                                       state_modifier=system_prompt(session))
            events = agent.astream({"messages": conversation(session, text)}, stream_mode="messages",
                                   config={"recursion_limit": RECURSION_LIMIT}).__aiter__()
            deadline = started + MAX_ANSWER_SECONDS
            try:
                while True:
                    wait = first_token_timeout if not got_output else max(0.1, deadline - time.perf_counter())
                    try:
                        chunk, meta = await asyncio.wait_for(events.__anext__(), timeout=wait)
                    except StopAsyncIteration:
                        break
                    if not got_output:
                        obs.event("ask.first_out", s=s, u=u, provider=provider,
                                  ms=round((time.perf_counter() - started) * 1000))
                    got_output = True
                    if meta.get("langgraph_node") == "tools":
                        obs.event("ask.tool", s=s, u=u, provider=provider, tool=getattr(chunk, "name", "?"))
                    if meta.get("langgraph_node") != "agent" or not isinstance(chunk, AIMessageChunk):
                        continue
                    piece = _chunk_text(chunk)
                    if not piece:
                        continue
                    delta, sentences = out.feed(piece)
                    if delta:
                        yield {"type": "ask_delta", "text": delta}
                    for sentence in sentences:
                        yield {"type": "ask_sentence", "speak": sentence}
            finally:
                try:
                    await events.aclose()
                except Exception:
                    pass
        except Exception as err:  # timeout, 429, 5xx, bad key...
            if got_output:
                log.warning("ask stream from %s stopped: %s", provider, type(err).__name__)
            else:
                log.warning("ask provider %s failed before output: %s; trying next",
                            provider, type(err).__name__)
                obs.event("ask.fallback", s=s, u=u, provider=provider, reason=type(err).__name__)
                continue
        delta, sentences = out.finish()
        if delta:
            yield {"type": "ask_delta", "text": delta}
        for sentence in sentences:
            yield {"type": "ask_sentence", "speak": sentence}
        ms = round((time.perf_counter() - started) * 1000)
        obs.event("ask.end", s=s, u=u, provider=provider, ms=ms, recorded=recorded,
                  chars=len(out.display), text=out.display.strip())
        yield {"type": "ask_end", "text": out.display.strip(), "provider": provider, "ms": ms,
               "recorded": recorded}
        return

    session["deal"] = deal_before
    obs.event("ask.failed", s=s, u=u, reason="every provider failed")
    yield {"type": "ask_end", "text": "", "provider": None, "error": "ai unavailable", "recorded": []}
