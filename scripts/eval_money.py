"""Score the AI path on every kind of money deal (docs/eval/money_kinds.json).

Run it yourself, with your own provider keys (it calls the real model):
    docker compose run --rm app python scripts/eval_money.py [--only ID_OR_CATEGORY] [--pause SECONDS]
Without an AI key it prints one line and exits with code 2.

Each conversation is played phrase by phrase through agent.stream_answer, with
MONEY_KINDS=all, in a fresh session and a throwaway SQLite store. Words are never
logged unless LOG_TRANSCRIPTS=1.

Metrics (totals are hits / expected):
  figures_right        each expected figure is found, within 0.5% or 1 rupee, among the deal's
                       results, the loan cost figures, or a calculation card's figure. Matched by
                       value, not name: the model picks the names of figures it works out.
  asked_when_unclear   each expected term is in the deal's `unclear` list (names equal or one
                       contains the other), or a question card was shown in that conversation.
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
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["MONEY_KINDS"] = "all"
TMP = tempfile.mkdtemp(prefix="birbal-eval-")
os.environ["DB_PATH"] = os.path.join(TMP, "eval.db")

from backend import agent, obs  # noqa: E402
from backend.adapters import llm  # noqa: E402
from backend.store import get_store  # noqa: E402

LOAN_FIELDS = ("principal", "rate_value", "instalment", "instalment_count", "duration_months",
               "deduction", "total_repayable")


def close(a, b) -> bool:
    return abs(a - b) <= max(1.0, 0.005 * abs(b))


def number_in(text) -> float | None:
    m = re.search(r"\d[\d,]*(?:\.\d+)?", str(text or ""))
    return float(m.group().replace(",", "")) if m else None


def numeric(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return number_in(v)


def found_figures(deal: dict, cards: list[dict]) -> list[float]:
    values = [numeric(v) for v in (deal.get("results") or {}).values()]
    values += [numeric(v) for v in agent.cost_figures(deal).values()]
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


def asked(term: str, deal: dict, cards: list[dict]) -> bool:
    if any(c.get("type") == "question" for c in cards):
        return True
    return any(term in (u.get("term") or "") or (u.get("term") or "") in term
               for u in deal.get("unclear") or [] if u.get("term"))


async def play(conv: dict, dropped: list[int]) -> dict:
    session = {"id": "eval-" + conv["id"], "owner": "eval-" + conv["id"], "lang": conv["lang"],
               "deal": {}, "memory": {}, "history": []}
    store = get_store()
    turns, all_cards, errors = [], [], 0
    for i, turn in enumerate(conv["turns"]):
        text, answer, cards, error = turn["text"], "", [], None
        async for ev in agent.stream_answer(session, text, store, log_id=(session["id"], i)):
            if ev["type"] == "ask_end":
                answer, cards, error = ev.get("text") or "", ev.get("cards") or [], ev.get("error")
        errors += bool(error)
        all_cards += cards
        turns.append({"answer": bool(answer.strip()), "cards": len(cards)})
        session["history"].append(("user", text))
        said = " ".join([answer] + [c.get("speak") or "" for c in cards]).strip()
        if said:
            session["history"].append(("assistant", said))
    return {"deal": session["deal"], "cards": all_cards, "turns": turns, "errors": errors}


def score(conv: dict, run: dict) -> dict:
    expect, deal, cards = conv["expect"], run["deal"], run["cards"]
    have = found_figures(deal, cards)
    figures = [any(close(v, float(want)) for v in have) for want in (expect.get("figures") or {}).values()]
    asks = [asked(t, deal, cards) for t in expect.get("asks") or []]
    values = saved_values(deal)
    terms = [term_matches(v, values) for v in (expect.get("terms") or {}).values()]
    silent = [not (run["turns"][i]["answer"] or run["turns"][i]["cards"])
              for i in expect.get("silent_turns") or []]
    return {"figures": figures, "asks": asks, "terms": terms, "silent": silent}


def main() -> int:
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

    totals = {k: [0, 0] for k in ("figures_right", "asked_when_unclear", "silent_on_small_talk", "terms")}
    failures = 0
    for n, conv in enumerate(convs):
        if n and args.pause:
            time.sleep(args.pause)
        before = dropped[0]
        started = time.perf_counter()
        run = asyncio.run(play(conv, dropped))
        s = score(conv, run)
        for key, vals in (("figures_right", s["figures"]), ("asked_when_unclear", s["asks"]),
                          ("silent_on_small_talk", s["silent"]), ("terms", s["terms"])):
            totals[key][0] += sum(vals)
            totals[key][1] += len(vals)
        failures += run["errors"]
        part = lambda hits: f"{sum(hits)}/{len(hits)}"  # noqa: E731
        print(f"{conv['id']:<38} {conv['category']:<16} figures {part(s['figures'])} "
              f"asked {part(s['asks'])} silent {part(s['silent'])} terms {part(s['terms'])} "
              f"dropped {dropped[0] - before} errors {run['errors']} "
              f"{round(time.perf_counter() - started)}s")
    print("-" * 60)
    for key, (hit, want) in totals.items():
        print(f"{key:<22} {hit}/{want}")
    print(f"{'digits_dropped':<22} {dropped[0]}")
    print(f"{'turns_with_ai_error':<22} {failures}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
