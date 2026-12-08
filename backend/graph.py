"""The live path: a LangGraph StateGraph of plain Python nodes. No LLM, no network.

normalize -> detect_intent --(deal memory: receipt, payment, balance, claim)--> deal_memory -> END
                           --(live)--> extract_terms -> merge_into_deal_state -> confidence_gate
   confidence_gate --(sure)--------> compute -> compose_whisper -> END
   confidence_gate --(unsure)------> compose_question -> END
   confidence_gate --(nothing new)-> END
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import calculator, memory, whispers
from .parser.text import normalize
from .parser.terms import parse_terms

TERM_KEYS_FIRST = ("rate_value", "rate_basis")  # merge these before rate_period
_FLAG_KEYS = {"rate": "rate_value", "principal": "principal",
              "instalment_count": "instalment_count", "deduction": "deduction"}


class LiveState(TypedDict, total=False):
    session_id: str
    owner: str                 # anonymous browser id: whose deals
    memory: dict               # receipt flow, pending payment, active deal
    channel: str               # "screen" or "phone": how the borrower says yes
    intent: str | None         # a deal-memory intent, or None for the live path
    lang: str
    mode: str                  # "live" | "ask" | "memory"
    transcript: str
    normalized: str
    terms: dict                # parsed from this utterance
    deal: dict                 # running terms for this session
    new_keys: list[str]
    newly_confirmed: list[str] # implausible values the lender has now restated
    missing: list[str]
    confidence: str            # "sure" | "unsure" | "nothing" | "unsupported" | "memory"
    result: dict | None
    whisper: dict | None
    timings: dict[str, float]  # ms per node


# --- pure helpers (tested directly) ------------------------------------------


def merge_terms(deal: dict, terms: dict) -> tuple[dict, list[str]]:
    """Merge one utterance's terms into the running deal. Returns (deal, changed keys).

    A deal is heard over several utterances. Later values replace earlier ones,
    except that a known rate period is not wiped by a restated rate that omits it.
    Restating a value marks it as confirmed (used for implausible values).
    """
    new = {k: v for k, v in deal.items()}
    new["confirmed"] = list(deal.get("confirmed", []))
    changed: list[str] = []
    keys = [k for k in TERM_KEYS_FIRST if k in terms] + [
        k for k in terms if k not in TERM_KEYS_FIRST and k != "source_spans"
    ]
    for key in keys:
        value = terms[key]
        if key == "rate_period":
            known = new.get("rate_period") not in (None, "unknown")
            if "rate_value" not in terms:  # a lone "mahine ka": answers the period question
                if known:
                    continue
            elif value == "unknown" and known and (
                "rate_value" not in deal or deal["rate_value"] == terms["rate_value"]
            ):
                continue
        if new.get(key) == value:
            if key not in new["confirmed"]:
                new["confirmed"].append(key)
            continue
        new[key] = value
        changed.append(key)
        if key in new["confirmed"]:
            new["confirmed"].remove(key)

    if {"deduction", "deduction_percent"} & set(changed):
        new.pop("deduction_mentioned", None)
    if terms.get("source_spans"):
        spans = {**deal.get("source_spans", {}), **terms["source_spans"]}
        # "teen rupaye sainkda" then later "mahine ka": show the rate as heard in full.
        if "rate_period" in changed and "rate_value" not in terms and "rate" in spans:
            spans["rate"] = f'{spans["rate"]} {terms["source_spans"].get("rate_period", "")}'.strip()
        new["source_spans"] = spans
    return new, changed


def missing_terms(deal: dict) -> list[str]:
    """What to ask before computing, most important first."""
    confirmed = set(deal.get("confirmed", []))
    missing = [
        f"confirm_{flag}"
        for flag in calculator.implausible(deal)
        if _FLAG_KEYS[flag] not in confirmed
    ]
    if "rate_value" in deal and deal.get("rate_period", "unknown") == "unknown":
        missing.append("period")
    if deal.get("deduction_mentioned") and not {"deduction", "deduction_percent"} & deal.keys():
        missing.append("deduction")
    if "price_per_gram" in deal and "grams" not in deal and "principal" not in deal:
        missing.append("grams")
    if "instalment" in deal:
        if deal.get("instalment_period", "unknown") == "unknown":
            missing.append("instalment_period")
        elif calculator.instalment_count_of(deal) is None:
            missing.append("count")
    return missing


def whisper_for_deal(deal: dict, lang: str) -> dict | None:
    """The whisper or question for the deal as it stands (after the AI recorded terms)."""
    missing = missing_terms(deal)
    if missing:
        return whispers.compose_question(missing[0], deal, lang)
    result = compute_result(deal)
    if not result:
        return None
    card = whispers.compose_whisper(result, deal, lang)
    if "counter_annual" in card:  # the one counter-offer for this deal: keep it
        deal["counter_annual"] = card.pop("counter_annual")
    return card


def compute_result(deal: dict) -> dict | None:
    result = calculator.deal_cost(deal)
    if result is None and deal.get("rate_period") in calculator.PERIODS_PER_YEAR \
            and "rate_value" in deal:
        result = {
            "kind": "rate_only",
            "annual_rate": calculator.annual_rate(deal["rate_value"], deal["rate_period"]),
        }
    return result


# --- nodes ----------------------------------------------------------------------


def _timed(name: str, fn: Callable[[LiveState], dict]) -> Callable[[LiveState], dict]:
    def node(state: LiveState) -> dict:
        start = time.perf_counter()
        update = fn(state)
        ms = (time.perf_counter() - start) * 1000
        update["timings"] = {**state.get("timings", {}), name: round(ms, 3)}
        return update

    return node


def _normalize(state: LiveState) -> dict:
    return {"normalized": normalize(state["transcript"])}


def _detect_intent(state: LiveState) -> dict:
    live = any(k in (state.get("deal") or {}) for k in ("principal", "rate_value", "instalment"))
    return {"intent": memory.detect_intent(state["transcript"], state["lang"], state["memory"], live)}


def _memory(state: LiveState) -> dict:
    from .store import get_store

    session = {"owner": state["owner"], "lang": state["lang"],
               "deal": dict(state.get("deal") or {}), "memory": dict(state["memory"]),
               "channel": state.get("channel", "screen")}
    card = memory.handle(state["intent"], state["transcript"], session, get_store())
    return {"whisper": card, "deal": session["deal"], "memory": session["memory"],
            "confidence": "memory"}


def _route_intent(state: LiveState) -> str:
    return "memory" if state.get("intent") else "live"


def _extract_terms(state: LiveState) -> dict:
    terms = parse_terms(state["transcript"], state["lang"])
    if terms is None:  # Tier 2/3 language: only the AI path (with a key) understands it
        return {"terms": {}, "confidence": "unsupported"}
    return {"terms": terms}


def _merge(state: LiveState) -> dict:
    old = state.get("deal") or {}
    terms = dict(state.get("terms", {}))
    if memory.is_refusal(state["transcript"], state["lang"]) and memory.refused_counter(terms.get("rate_value"), old):
        # "2% pe nahi maan raha": Birbal's counter-offer was refused; the deal keeps its rate.
        for key in ("rate_value", "rate_basis", "rate_period"):
            terms.pop(key, None)
    deal, changed = merge_terms(old, terms)
    flagged = {_FLAG_KEYS[f] for f in calculator.implausible(old)}
    newly = [k for k in deal["confirmed"] if k not in old.get("confirmed", []) and k in flagged]
    return {"deal": deal, "new_keys": changed, "newly_confirmed": newly}


def _gate(state: LiveState) -> dict:
    if state.get("confidence") == "unsupported":
        return {"confidence": "unsupported", "missing": ["language"]}
    if not state.get("new_keys") and not state.get("newly_confirmed"):
        return {"confidence": "nothing", "missing": []}
    deal = state["deal"]
    missing = missing_terms(deal)
    if missing:
        return {"confidence": "unsure", "missing": missing}
    if compute_result(deal) is None:
        return {"confidence": "nothing", "missing": []}
    return {"confidence": "sure", "missing": []}


def _compute(state: LiveState) -> dict:
    return {"result": compute_result(state["deal"])}


def _compose_whisper(state: LiveState) -> dict:
    card = whispers.compose_whisper(state["result"], state["deal"], state["lang"])
    deal = state["deal"]
    if "counter_annual" in card:  # the one counter-offer for this deal: keep it
        deal = {**deal, "counter_annual": card.pop("counter_annual")}
    return {"whisper": card, "deal": deal}


def _compose_question(state: LiveState) -> dict:
    return {"whisper": whispers.compose_question(state["missing"][0], state["deal"], state["lang"])}


def _route(state: LiveState) -> str:
    return state["confidence"]


def build_live_graph():
    g = StateGraph(LiveState)
    for name, fn in [
        ("normalize", _normalize),
        ("detect_intent", _detect_intent),
        ("deal_memory", _memory),
        ("extract_terms", _extract_terms),
        ("merge_into_deal_state", _merge),
        ("confidence_gate", _gate),
        ("compute", _compute),
        ("compose_whisper", _compose_whisper),
        ("compose_question", _compose_question),
    ]:
        g.add_node(name, _timed(name, fn))
    g.add_edge(START, "normalize")
    g.add_edge("normalize", "detect_intent")
    g.add_conditional_edges("detect_intent", _route_intent,
                            {"memory": "deal_memory", "live": "extract_terms"})
    g.add_edge("deal_memory", END)
    g.add_edge("extract_terms", "merge_into_deal_state")
    g.add_edge("merge_into_deal_state", "confidence_gate")
    g.add_conditional_edges(
        "confidence_gate",
        _route,
        {"sure": "compute", "unsure": "compose_question",
         "unsupported": "compose_question", "nothing": END},
    )
    g.add_edge("compute", "compose_whisper")
    g.add_edge("compose_whisper", END)
    g.add_edge("compose_question", END)
    return g.compile()


LIVE_GRAPH = build_live_graph()


def run_live(session: dict, text: str) -> dict:
    """Run one final utterance through the live graph and update the session's deal."""
    start = time.perf_counter()
    session.setdefault("memory", {})
    session.setdefault("owner", session["id"])
    state = LIVE_GRAPH.invoke({
        "session_id": session["id"],
        "owner": session["owner"],
        "memory": session["memory"],
        "channel": session.get("channel", "screen"),
        "lang": session["lang"],
        "mode": "live",
        "transcript": text,
        "intent": None,
        "deal": session.get("deal", {}),
        "whisper": None,
        "result": None,
        "timings": {},
    })
    session["deal"] = state.get("deal", session.get("deal", {}))
    if state.get("intent"):
        session["memory"] = state.get("memory", session["memory"])
    else:
        session["memory"].pop("pending_payment", None)  # the lender's reply didn't come
    terms = state.get("terms", {})
    whisper, confidence = state.get("whisper"), state.get("confidence")
    if whisper is None and not state.get("intent"):
        card = caution_for(session["deal"], text, session["lang"])
        if card:
            whisper, confidence = card, "sure"
    return {
        "type": "result",
        "transcript": text,
        "highlights": highlight_words(terms),
        "deal": public_deal(session["deal"]),
        "heard": whispers.heard_summary(session["deal"], session["lang"]),
        "confidence": confidence,
        "whisper": whisper,
        "timings": state.get("timings", {}),
        "server_ms": round((time.perf_counter() - start) * 1000, 2),
    }


def caution_for(deal: dict, text: str, lang: str) -> dict | None:
    """At 15% a month or more, when the lender won't come down ("kam nahi karega"),
    the card that says plainly to avoid the loan if possible. None otherwise."""
    if not memory.is_refusal(text, lang) or missing_terms(deal):
        return None
    result = compute_result(deal)
    annual = result and (result.get("effective_annual_rate") or result.get("annual_rate"))
    if not annual or annual < calculator.CAUTION_ANNUAL_RATE:
        return None
    return whispers.compose_caution(result, deal, lang)


def highlight_words(terms: dict) -> list[str]:
    """Normalised words that produced terms, for underlining in the transcript."""
    words: list[str] = []
    for span in terms.get("source_spans", {}).values():
        words.extend(span.replace("per_hundred", "").split())
    return sorted(set(w for w in words if w))


def interim_highlights(text: str, lang: str) -> list[str]:
    terms = parse_terms(text, lang)
    return highlight_words(terms) if terms else []


def public_deal(deal: dict) -> dict:
    return {k: v for k, v in deal.items() if k not in ("confirmed",)}
