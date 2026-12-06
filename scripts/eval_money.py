"""Score the AI path on every kind of money deal (docs/eval/money_kinds.json).

Run it yourself, with your own provider keys (it calls the real model):
    docker compose run --rm app python scripts/eval_money.py [--only ID_OR_CATEGORY] [--pause SECONDS]
Without an AI key it prints one line and exits with code 2.

Each conversation is played phrase by phrase through agent.stream_answer, with
MONEY_KINDS=all, in a fresh session and a throwaway SQLite store. Words are never
logged unless LOG_TRANSCRIPTS=1.

Metrics (totals are hits / expected):
  figures_right        each expected figure is found, within 0.5% (or 1 rupee when the
                       expected value is 100+), among the deal's results, computed cost figures
                       (interest, rates, total, extra; not input echoes), or a calculation card's figure. Matched by
                       value, not name: the model picks the names of figures it works out.
  asked_when_unclear   per conversation with asks: a question card was shown or `unclear` is
                       non-empty, and no expected-unclear term got a value in the saved terms.
  asked_term_matched   stricter, per expected term: an `unclear` entry shares a word with the term
                       (split on "_") or with the conversation's optional `ask_words` synonyms.
  silent_on_small_talk each turn in silent_turns gave no answer text and no card.
  digits_dropped       digits the server stripped from the model's own text, read from the
                       ask.end event stream_answer logs (obs.event is wrapped to count them).
  terms                each expected term value is among the saved terms (generic terms or loan
                       fields), matched by value; names are only for reading the file.
"""
import argparse
import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import agent, obs  # noqa: E402
from backend.adapters import llm  # noqa: E402
from backend.store import get_store  # noqa: E402

LOAN_FIELDS = ("principal", "rate_value", "instalment", "instalment_count", "duration_months",
               "deduction", "total_repayable")


def close(got, want) -> bool:
    """Within 0.5% relative, or within 1 rupee when the expected value is 100 or more."""
    if abs(got - want) <= 0.005 * abs(want):
        return True
    return abs(want) >= 100 and abs(got - want) <= 1.0


def number_in(text) -> float | None:
    m = re.search(r"\d[\d,]*(?:\.\d+)?", str(text or ""))
    return float(m.group().replace(",", "")) if m else None


def numeric(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return number_in(v)


# Computed cost figures only: input echoes (principal, months, count, instalment) are left out.
COMPUTED = ("interest", "annual_rate", "effective_rate", "total", "extra", "bank_interest")


def found_figures(deal: dict, cards: list[dict]) -> list[float]:
    # A fraction (0.9) is shown and spoken as a percent (90%): score it as shown.
    values = [r["value"] * 100 if r["unit"] == "fraction" else r["value"]
              for r in agent.results_of(deal).values()]
    costs = agent.cost_figures(deal)
    values += [numeric(costs[k]) for k in COMPUTED if k in costs]
    values += [number_in(c.get("figure")) for c in cards if c.get("type") == "calc"]
    return [v for v in values if v is not None]


def saved_values(deal: dict) -> list:
    out = [t.get("value") for t in deal.get("terms") or []]
    out += [deal.get(k) for k in LOAN_FIELDS if deal.get(k) is not None]
    return out


def term_matches(expected, values: list) -> bool:
    want = numeric(expected)
    for v in values:
        if want is not None and numeric(v) is not None and close(numeric(v), want):
            return True
        if want is None and str(v).strip().lower() == str(expected).strip().lower():
            return True
    return False


def words(name: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", (name or "").lower()) if w}


def asked_when_unclear(conv: dict, deal: dict, cards: list[dict]) -> bool:
    """A question card or an unclear entry exists, and no expected-unclear term was guessed.
    A saved name guesses ask term T when its words include all of T's words ("rate_period"
    guesses "period"; "rate_value" guesses nothing). ask_words are not used here."""
    shown = any(c.get("type") == "question" for c in cards) or bool(deal.get("unclear"))
    asks = [words(t) for t in conv["expect"].get("asks") or []]

    def guessed(name, value) -> bool:
        return value not in (None, "", "unknown") and any(a and words(name) >= a for a in asks)

    if any(guessed(t.get("name"), t.get("value")) for t in deal.get("terms") or []):
        return False
    if any(guessed(k, deal.get(k)) for k in LOAN_FIELDS + ("rate_period",)):
        return False
    return shown


def asked_term(term: str, conv: dict, deal: dict) -> bool:
    vocab = words(term) | set(w.lower() for w in conv.get("ask_words") or [])
    return any(words(u.get("term")) & vocab for u in deal.get("unclear") or [])


async def play(conv: dict) -> dict:
    session = {"id": "eval-" + conv["id"], "owner": "eval-" + conv["id"], "lang": conv["lang"],
               "deal": {}, "memory": {}, "history": []}
    store = get_store()
    turns, all_cards = [], []
    for i, turn in enumerate(conv["turns"]):
        text, answer, cards, error = turn["text"], "", [], None
        async for ev in agent.stream_answer(session, text, store, log_id=(session["id"], i)):
            if ev["type"] == "ask_end":
                answer, cards, error = ev.get("text") or "", ev.get("cards") or [], ev.get("error")
        all_cards += cards
        turns.append({"answer": bool(answer.strip()), "cards": len(cards), "error": bool(error)})
        session["history"].append(("user", text))
        said = " ".join([answer] + [c.get("speak") or "" for c in cards]).strip()
        if said:
            session["history"].append(("assistant", said))
    return {"deal": session["deal"], "cards": all_cards, "turns": turns,
            "errors": sum(t["error"] for t in turns)}


def score(conv: dict, run: dict) -> dict:
    """An errored conversation (a provider failure, or an exception) misses every metric it touches."""
    expect, deal, cards = conv["expect"], run["deal"], run["cards"]
    bad = bool(run["errors"])
    have = found_figures(deal, cards)
    figures = [not bad and any(close(v, float(want)) for v in have)
               for want in (expect.get("figures") or {}).values()]
    asks = [not bad and asked_when_unclear(conv, deal, cards)] if expect.get("asks") else []
    matched = [not bad and asked_term(t, conv, deal) for t in expect.get("asks") or []]
    values = saved_values(deal)
    terms = [not bad and term_matches(v, values) for v in (expect.get("terms") or {}).values()]
    silent = [not run["turns"][i]["error"] and not (run["turns"][i]["answer"] or run["turns"][i]["cards"])
              for i in expect.get("silent_turns") or []]
    return {"figures": figures, "asks": asks, "matched": matched, "terms": terms, "silent": silent}


def main() -> int:
    # Set up here, not at import, so tests can import the scoring helpers without side effects.
    os.environ["MONEY_KINDS"] = "all"
    tmp = tempfile.mkdtemp(prefix="birbal-eval-")
    os.environ["DB_PATH"] = os.path.join(tmp, "eval.db")
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="a conversation id or a category")
    parser.add_argument("--pause", type=float, default=0.0, help="seconds between conversations (rate limits)")
    args = parser.parse_args()

    if not llm.llm_available():
        print("No AI key set (GEMINI_API_KEY, GROQ_API_KEY or OPENROUTER_API_KEY with its model): "
              "nothing to score. Set one and run again.")
        return 2

    data = json.loads((ROOT / "docs/eval/money_kinds.json").read_text(encoding="utf-8"))
    convs = [c for c in data["conversations"] if not args.only or args.only in (c["id"], c["category"])]

    dropped = [0]
    original = obs.event

    def counting(name, **fields):
        if name == "ask.end":
            dropped[0] += int(fields.get("digits_dropped") or 0)
        original(name, **fields)

    obs.event = counting

    keys = ("figures_right", "asked_when_unclear", "asked_term_matched", "silent_on_small_talk", "terms")
    totals = {k: [0, 0] for k in keys}
    failures = 0
    try:
        for n, conv in enumerate(convs):
            if n and args.pause:
                time.sleep(args.pause)
            before = dropped[0]
            started = time.perf_counter()
            try:
                run = asyncio.run(play(conv))
            except Exception as err:  # one bad conversation never stops the run
                run = {"deal": {}, "cards": [], "errors": 1,
                       "turns": [{"answer": False, "cards": 0, "error": True}] * len(conv["turns"])}
                print(f"  {conv['id']}: {type(err).__name__}")
            s = score(conv, run)
            for key, vals in zip(keys, (s["figures"], s["asks"], s["matched"], s["silent"], s["terms"])):
                totals[key][0] += sum(vals)
                totals[key][1] += len(vals)
            failures += run["errors"]
            part = lambda hits: f"{sum(hits)}/{len(hits)}"  # noqa: E731
            print(f"{conv['id']:<38} {conv['category']:<16} figures {part(s['figures'])} "
                  f"asked {part(s['asks'])} term {part(s['matched'])} silent {part(s['silent'])} "
                  f"terms {part(s['terms'])} dropped {dropped[0] - before} "
                  f"{'ERR ' if run['errors'] else ''}{round(time.perf_counter() - started)}s")
    finally:
        obs.event = original
        shutil.rmtree(tmp, ignore_errors=True)
    print("-" * 60)
    for key, (hit, want) in totals.items():
        pct = f"{round(100 * hit / want)}%" if want else "n/a"
        print(f"{key:<22} {hit}/{want}  {pct}")
    print(f"{'digits_dropped':<22} {dropped[0]}")
    print(f"{'errors':<22} {failures}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
