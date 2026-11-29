"""The AI path: a LangGraph ReAct agent that hears every phrase when an AI key is set
(OpenRouter first, Groq as backup). Without a key, graph.py's rules do the job.

The agent decides what each phrase needs: record the terms someone stated, work
out a cost, keep the receipt and payments, answer a question, or say nothing at all
(small talk, a repeat, something a card already shows), which also saves tokens.

Numbers never come from the model. Its tools wrap calculator.py, memory.py and the
deal store, and each tool shows its own card (the same cards the rules path shows).
The model refers to tool results with placeholders like {interest}, which the
server fills in as the answer streams; any digit it writes itself is removed.
Tokens stream to the browser over the WebSocket as they arrive, and each finished
sentence is sent for speaking straight away.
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

log = logging.getLogger("birbal.agent")

MAX_ANSWER_SECONDS = 20.0  # hard cap on one streamed answer
RECURSION_LIMIT = 8        # agent steps per phrase: at most a few model calls

LANGUAGE_NAMES = {
    "hi-Latn": "Hinglish (Hindi in Latin letters)", "hi": "Hindi (Devanagari)",
    "en": "Indian English", "bn": "Bengali (Bengali script)", "ta": "Tamil", "te": "Telugu",
    "mr": "Marathi", "gu": "Gujarati", "kn": "Kannada", "ml": "Malayalam", "pa": "Punjabi",
    "ur": "Urdu",
}

# How each placeholder is shown and spoken.
MONEY_KEYS = {"principal", "received", "interest", "total", "bank_interest", "balance", "paid",
              "extra", "instalment", "total_repayable"}
RATE_KEYS = {"annual_rate", "effective_rate", "bank_rate", "rate_value"}
COUNT_KEYS = {"months", "count"}
TEXT_KEYS = {"receipt_date"}

_MODEL_DIGITS = re.compile(r"[0-9०-९০-৯]+(?:[.,:/][0-9०-९০-৯]+)*")
# A money placeholder already says "rupaye"; drop a currency word the model adds after it.
_CURRENCY_AFTER = re.compile(r"^\s*(?:rupees?|rupaye|rupay|rs\.?|inr|₹|रुपये|रुपए|টাকা)(?=\W|$)", re.I)
_SENTENCE_END = re.compile(r"[.!?।]")
_CURRENCY_WORDS = ("rupees", "rupee", "rupaye", "rupay", "rs.", "inr", "₹", "रुपये", "रुपए", "টাকা")


def available() -> bool:
    """With an AI provider set up, every phrase goes to the agent."""
    return llm.llm_available()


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
        self.money_tail = ""
        self.digits_dropped = 0  # numbers the model wrote itself (removed)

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
        tail = _CURRENCY_AFTER.sub("", self.money_tail)
        leftover = tail + self.pending.replace("{", "").replace("}", "")
        self.pending = self.money_tail = ""
        self.after_money = False
        display, sentences = self._model_text(leftover)
        self.display += display
        rest = self.spoken_sentence.strip()
        self.spoken_sentence = ""
        return display, sentences + ([rest] if rest else [])

    def _model_text(self, text: str) -> tuple[str, list[str]]:
        if self.after_money:
            # Hold the text after a money placeholder until it's clear whether it is a
            # currency word, even when it arrives split across tokens (" rup", "ees").
            self.money_tail += text
            word = self.money_tail.lstrip().lower()
            if not word or any(c.startswith(word) and c != word for c in _CURRENCY_WORDS):
                return "", []
            text = _CURRENCY_AFTER.sub("", self.money_tail)
            self.money_tail = ""
            self.after_money = False
        cleaned, dropped = _MODEL_DIGITS.subn("", text)
        self.digits_dropped += dropped
        return self._split(cleaned)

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

SHOWN = {"shown": True}  # the tool put a card on screen; the model needn't repeat it

BOOK_ACTIONS = {
    "make_receipt": "make_receipt", "balance": "get_balance", "log_payment": "log_payment",
    "check_claim": "check_claim", "play_receipt": "play_receipt", "show_record": "show_record",
}


# What a missing term means, in words the model can turn into a question.
NEEDED_WORDS = {
    "period": "is the rate per month or per year", "deduction": "how much is cut upfront",
    "grams": "how many grams", "instalment_period": "how often the instalment is paid",
    "count": "how many instalments", "amount": "how much is lent",
    "rate": "the interest rate or the instalment",
}


def still_needed(deal: dict) -> list[str]:
    """What the cost still needs, in plain words (empty when the deal is complete)."""
    from .graph import compute_result, missing_terms

    keys = [k for k in missing_terms(deal) if not k.startswith("confirm_")]
    keys += [k for k in missing_terms(deal) if k.startswith("confirm_")][:1]
    if not keys and compute_result(deal) is None:
        if not calculator.principal_of(deal):
            keys.append("amount")
        if "rate_value" not in deal and "instalment" not in deal:
            keys.append("rate")
    return [NEEDED_WORDS.get(k, "confirm this figure") for k in keys]


# deal_cost keys the model may quote, under their placeholder names.
FIGURE_KEYS = {"principal": "principal", "received": "received", "annual_rate": "annual_rate",
               "effective_annual_rate": "effective_rate", "months": "months",
               "interest": "interest", "total": "total", "extra": "extra",
               "bank_interest": "bank_interest", "instalment": "instalment", "count": "count"}


def cost_figures(deal: dict) -> dict:
    """The deal's cost from calculator.py, keyed by placeholder name."""
    cost = calculator.deal_cost(deal) or {}
    return {name: cost[key] for key, name in FIGURE_KEYS.items()
            if isinstance(cost.get(key), (int, float))}


def make_tools(session: dict, store, values: dict, cards: dict, log=lambda tool, **args: None):
    """The agent's tools. `values` collects placeholder values; `cards` collects the
    cards the tools put on screen (sent after the answer, before it ends). `log`
    records each call's arguments (numbers and choices only, never words)."""
    from langchain_core.tools import tool

    from . import memory
    from .graph import merge_terms, whisper_for_deal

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
        """Save loan terms stated in this phrase (not a what-if); pass only what this phrase
        says. Amounts in rupees. rate_basis: per_hundred for "rupaye sainkda", else percent.
        rate_period: unknown unless per month or per year was said. deduction: rupees cut
        from the loan before it is handed over (advance, fee), 0 to clear a wrong one; never
        the rate. Shows the cost, or the question to ask, on screen. When the deal is
        complete, returns the cost as {placeholders}."""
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
        log("record_terms", **terms)
        current = dict(deal())
        cleared = []
        if terms.get("deduction") == 0:  # "nothing is cut": undo a wrong deduction
            terms.pop("deduction")
            if current.pop("deduction", None) is not None:
                cleared.append("deduction")
        merged, changed = merge_terms(current, terms)
        changed = cleared + changed
        session["deal"] = merged
        if changed:  # a repeat of known terms shows nothing again
            card = whisper_for_deal(merged, session["lang"])
            if card:
                cards["terms"] = card
        needed = still_needed(merged)
        result = {"shown": "terms" in cards, "saved": changed,
                  "complete": not needed, "still_needed": needed}
        if not needed:
            result["figures"] = sorted(f"{{{k}}}" for k in publish(cost_figures(merged)))
        return result

    @tool
    def loan_cost(principal: float | None = None, rate_value: float | None = None,
                  rate_period: Literal["month", "year"] | None = None,
                  months: float | None = None) -> dict:
        """Cost at a simple interest rate; missing values come from the deal. For what-if
        questions. Results: {principal} {annual_rate} {months} {interest} {total}
        {bank_interest}."""
        log("loan_cost", principal=principal, rate_value=rate_value, rate_period=rate_period,
            months=months)
        d = deal()
        principal = principal or calculator.principal_of(d)
        rate_value = rate_value or d.get("rate_value")
        rate_period = rate_period or d.get("rate_period")
        months = months or d.get("duration_months") or 12
        if not principal:
            return {"unknown": "amount"}
        if not rate_value or rate_period not in ("month", "year"):
            return {"unknown": "per month or per year"}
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
        """Real cost of a fixed instalment paid `count` times for money received now.
        Results: {total} {extra} {effective_rate} {count}."""
        log("repayment_plan", principal_received=principal_received, instalment=instalment,
            instalment_period=instalment_period, count=count)
        if principal_received <= 0 or instalment <= 0 or count <= 0:
            return {"error": "amounts and count must be positive"}
        cost = calculator.flat_instalment_cost(principal_received, instalment, count)
        return publish({
            "count": count, "total": cost["total_repaid"], "extra": cost["extra_paid"],
            "effective_rate": calculator.effective_annual_rate(
                principal_received, instalment, count, instalment_period),
        })

    @tool
    def deal_book(
        action: Literal["make_receipt", "yes", "no", "log_payment", "balance", "check_claim",
                        "play_receipt", "show_record"],
        amount: float | None = None,
        rate: float | None = None,
    ) -> dict:
        """The user's saved deals. make_receipt: when both sides agree ("deal pakki", "final",
        "done", "save karo"), read back the terms for the lender to confirm. yes / no: an answer to what Birbal is waiting for. log_payment: the user
        paid `amount`. balance: what is still owed. check_claim: compare a figure the lender
        claims (`amount` owed, or `rate`) with the receipt. play_receipt, show_record.
        Shows the result on screen."""
        log("deal_book", action=action, amount=amount, rate=rate)
        mem = session.setdefault("memory", {})
        if action in ("yes", "no"):
            if mem.get("flow"):
                intent = "receipt_answer"
            elif mem.get("pending_payment"):
                intent = "payment_reply"
            else:
                return {"note": "nothing is waiting for an answer"}
        else:
            intent = BOOK_ACTIONS[action]
        card = memory.handle(intent, "", session, store, amount=amount, rate=rate,
                             yes=action == "yes" if action in ("yes", "no") else None)
        if card is None:
            return {"note": "nothing to show; check what was asked"}
        cards[f"book:{action}"] = card
        return dict(SHOWN)

    return [record_terms, loan_cost, repayment_plan, deal_book]


def waiting_for(session: dict) -> str:
    mem = session.get("memory") or {}
    if mem.get("flow"):
        return "Waiting for: the lender to say yes to the receipt read back.\n"
    if mem.get("pending_payment"):
        return "Waiting for: the lender to confirm the payment was received.\n"
    return ""


def system_prompt(session: dict) -> str:
    """Kept short and generic: the tools carry the specifics."""
    deal = {k: v for k, v in (session.get("deal") or {}).items()
            if k not in ("source_spans", "confirmed", "counterparty")}
    language = LANGUAGE_NAMES.get(session["lang"], "the language the user speaks")
    return (
        "You are Birbal, a quiet coach in a borrower's ear during a spoken loan deal in India. "
        "You hear both sides, one phrase at a time.\n"
        "Use tools for anything about the deal; they show results on screen.\n"
        "Speak only when the borrower needs it and the screen doesn't show it: one short "
        f"sentence in {language}, in plain words, a fact or a question for the borrower to ask "
        "the lender. Ask only for what record_terms says is still needed. Once the deal is "
        "complete, stay quiet unless the borrower asks you something; then always answer.\n"
        "Never advise taking or refusing the loan. Never write numbers; use {placeholders} "
        "from tool results.\n"
        "Otherwise reply with nothing.\n"
        f"{waiting_for(session)}"
        f"Deal so far: {json.dumps(deal, ensure_ascii=False)}"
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
        {"type": "ask_end", "text", "provider", "ms", "cards": [...]}   cards the tools showed
    Tries OpenRouter, then Groq, moving on if a provider fails before any output
    (timeout on the first token, rate limit, server error)."""
    from langchain_core.messages import AIMessageChunk
    from langgraph.prebuilt import create_react_agent

    started = time.perf_counter()
    s, u = log_id
    models = llm.chat_models()
    obs.event("ask.start", s=s, u=u, providers=[name for name, _ in models], lang=session["lang"])
    if not models:
        yield {"type": "ask_end", "text": "", "provider": None, "error": "key not set", "cards": []}
        return
    yield {"type": "ask_start"}

    first_token_timeout = llm.timeout_seconds()
    deal_before = dict(session.get("deal") or {})
    for provider, model in models:
        values: dict[str, tuple[str, str]] = {}
        cards: dict[str, dict] = {}
        session["deal"] = dict(deal_before)
        out = AnswerStream(values)
        got_output = False
        try:
            def log_args(tool_name, **args):
                obs.event("ask.args", s=s, u=u, tool=tool_name,
                          **{k: v for k, v in args.items() if v is not None})

            agent = create_react_agent(model, make_tools(session, store, values, cards, log_args),
                                       state_modifier=system_prompt(session))
            muted = False  # one block of speech per phrase, and none after a card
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
                        # The model already spoke, or a card is on screen: anything it
                        # writes after this tool would repeat it.
                        muted = muted or bool(out.display.strip()) or bool(cards)
                    if meta.get("langgraph_node") != "agent" or not isinstance(chunk, AIMessageChunk):
                        continue
                    piece = _chunk_text(chunk)
                    if not piece or muted:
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
        obs.event("ask.end", s=s, u=u, provider=provider, ms=ms, cards=list(cards),
                  chars=len(out.display.strip()), muted=muted, digits_dropped=out.digits_dropped,
                  text=out.display.strip())
        yield {"type": "ask_end", "text": out.display.strip(), "provider": provider, "ms": ms,
               "cards": list(cards.values())}
        return

    session["deal"] = deal_before
    obs.event("ask.failed", s=s, u=u, reason="every provider failed")
    yield {"type": "ask_end", "text": "", "provider": None, "error": "ai unavailable", "cards": []}
