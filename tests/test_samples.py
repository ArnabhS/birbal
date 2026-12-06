"""Each sample conversation, played line by line through the live graph, must
end in the whisper the demo promises, and ask first where the script is unsure."""

import re

import pytest
from fastapi.testclient import TestClient

from backend.graph import run_live
from backend.main import app
from backend.samples import load_scripts

EXPECTED = {
    # The last whisper, after the lender comes down to Birbal's counter-offer.
    "1-moneylender-hinglish": {"asks": ["period"], "headline": "24% saal"},
    "3-gold-loan-hinglish": {"asks": ["grams"], "headline": "15% saal"},
}


def play_turn(session, turn):
    """One script line through the live graph; a triple tap goes to the receipt, as the app does."""
    from backend import memory
    from backend.store import get_store

    if turn.get("action") == "triple_tap":
        fp = session["memory"]["flow"]["fingerprint"]
        return memory.handle("tap_user", "", session, get_store(), fingerprint=fp)
    return run_live(session, turn["text"])["whisper"]


def play(script):
    session = {"id": "t", "owner": "owner-samples-1", "lang": script["lang"], "deal": {}, "memory": {}}
    return [play_turn(session, turn) for turn in script["turns"]]


def test_the_demo_scripts_load():
    ids = [s["id"] for s in load_scripts()]
    assert set(EXPECTED) <= set(ids)


LIVE_SCRIPTS = [s for s in load_scripts() if s["id"] in EXPECTED]


@pytest.mark.parametrize("script", LIVE_SCRIPTS, ids=lambda s: s["id"])
def test_script_reaches_its_whisper(script):
    expected = EXPECTED[script["id"]]
    whispers = [w for w in play(script) if w and w["type"] in ("whisper", "question")]
    questions = [w for w in whispers if w["type"] == "question"]
    assert [q["missing"] for q in questions] == expected["asks"]
    for q in questions:
        assert not re.search(r"\d", q["headline"])  # questions carry no numbers
    final = whispers[-1]
    assert final["type"] == "whisper"
    assert final["headline"] == expected["headline"]


def test_every_script_says_who_is_a_woman_and_who_is_a_man():
    for script in load_scripts():
        voices = script.get("voices") or {}
        assert set(voices.values()) == {"female", "male"}, script["id"]


def test_user_questions_never_trigger_a_whisper_during_negotiation():
    for script in LIVE_SCRIPTS:
        session = {"id": "t", "owner": "owner-samples-2", "lang": script["lang"], "deal": {}, "memory": {}}
        for turn in script["turns"]:
            if turn.get("action"):
                continue
            out = run_live(session, turn["text"])
            if turn["speaker"] == "user" and turn["text"].endswith("?"):
                assert out["whisper"] is None, (script["id"], turn["text"])


def test_samples_endpoint():
    res = TestClient(app).get("/api/samples")
    assert res.status_code == 200
    assert {s["id"] for s in res.json()} >= set(EXPECTED)


def test_home_tailoring_business_script():
    """A woman growing a home tailoring business: weekly instalments, haggled down,
    then the spoken receipt she confirms."""
    from backend import memory  # noqa: F401  (receipt flow)

    script = next(s for s in load_scripts() if s["id"] == "6-tailoring-business-hinglish")
    session = {"id": "t", "owner": "owner-tailoring-1", "lang": script["lang"], "deal": {}, "memory": {}}
    cards = [play_turn(session, turn) for turn in script["turns"]]
    events = [c and (c.get("event") or c["type"]) for c in cards]
    assert events == [None, "whisper", None, "whisper", "receipt_readback", "receipt_user_signed"]
    assert cards[1]["headline"] == "115% saal" and "₹5,000 zyada" in cards[1]["lines"][0]
    assert cards[3]["headline"] == "61% saal" and "₹3,000 zyada" in cards[3]["lines"][0]
    assert cards[4]["headline"] == "Toh tay hua: ₹15,000, ₹450 har hafte, 40 kist."


def test_money_eval_file_is_well_formed():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    data = json.loads((root / "docs/eval/money_kinds.json").read_text(encoding="utf-8"))
    cats = [c["category"] for c in data["conversations"]]
    for cat in ["loan", "emi", "equity", "shop_credit", "profit_share", "supplier_credit", "compare", "small_talk"]:
        assert cats.count(cat) >= 2, cat
    assert len(cats) >= 24
    for c in data["conversations"]:
        assert c["turns"] and set(c["expect"]) <= {"terms", "asks", "figures", "silent_turns"}
        assert all(t["speaker"] in ("user", "other") for t in c["turns"])
        assert c.get("note") and c["lang"] in {"hi-Latn", "en", "hi", "bn"}
        assert all(0 <= i < len(c["turns"]) for i in c["expect"].get("silent_turns", []))
        assert all(isinstance(v, (int, float)) and not isinstance(v, bool)
                   for v in c["expect"].get("figures", {}).values())
        asks = c["expect"].get("asks", [])
        assert isinstance(asks, list) and all(isinstance(a, str) for a in asks)


def _eval_script():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "scripts/eval_money.py"
    spec = importlib.util.spec_from_file_location("eval_money", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_asked_when_unclear_counts_only_guessed_ask_terms():
    ev = _eval_script()
    period = {"expect": {"asks": ["period"]}, "ask_words": ["period", "month", "rate"]}
    unclear = [{"term": "rate_period", "question": "q"}]
    heard = {"principal": 50000, "rate_value": 2, "unclear": unclear}
    assert ev.asked_when_unclear(period, heard, []) is True
    assert ev.asked_when_unclear(period, {**heard, "rate_period": "month"}, []) is False
    emi = {"expect": {"asks": ["count"]}, "ask_words": ["count", "instalment"]}
    deal = {"instalment": 6000, "unclear": [{"term": "instalment_count", "question": "q"}]}
    assert ev.asked_when_unclear(emi, deal, []) is True
    assert ev.asked_when_unclear(emi, {**deal, "instalment_count": 6}, []) is False


def test_non_loan_demos_need_ai_and_have_voices():
    scripts = {s["id"]: s for s in load_scripts()}
    for sid in ["7-founder-investor-en", "8-dealer-emi-hinglish", "9-shop-udhaar-hinglish"]:
        assert scripts[sid]["needs_ai"] is True and set(scripts[sid]["voices"]) == {"user", "lender"}
        assert 4 <= len(scripts[sid]["turns"]) <= 8


def test_eval_found_figures_reads_labelled_results_and_fractions():
    ev = _eval_script()
    deal = {"kind": "equity", "results": {
        "post_money": {"value": 11000000, "label": "Post-money", "unit": "rupees", "unverified": False},
        "kept": {"value": 0.9, "label": "You keep", "unit": "fraction", "unverified": False},
        "old": 72}}
    assert sorted(ev.found_figures(deal, [])) == [72, 90, 11000000]


def test_receipt_scripts_end_with_a_triple_tap_not_a_spoken_haan():
    """The borrower's confirmation is three taps; a spoken yes no longer saves a receipt."""
    checked = 0
    for script in load_scripts():
        turns = script["turns"]
        reads_back = any("pakki" in t.get("text", "").lower() or "পাকা" in t.get("text", "") for t in turns)
        if not reads_back:
            continue
        checked += 1
        taps = [i for i, t in enumerate(turns) if t.get("action") == "triple_tap"]
        assert len(taps) == 1 and turns[taps[0]]["speaker"] == "user", script["id"]
        assert "text" not in turns[taps[0]]
        assert not turns[taps[0] - 1].get("text", "").lower().startswith(("haan, sab", "হ্যাঁ, সব"))
        assert all(t.get("action") in (None, "triple_tap") for t in turns), script["id"]
    assert checked >= 3
