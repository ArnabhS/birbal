import re

import pytest
from fastapi.testclient import TestClient

from backend.graph import merge_terms, missing_terms, run_live
from backend.main import app
from backend.whispers import format_inr, indian_grouping, spoken_amount, TEMPLATES

ADVICE_WORDS = re.compile(r"\b(accept|reject|don'?t take|mat lo|mat lena|le lo|lena chahiye)\b", re.I)


def session(lang="hi-Latn"):
    return {"id": "test", "lang": lang, "deal": {}}


def say(s, text):
    return run_live(s, text)


# --- the core product rules ----------------------------------------------------


def test_unknown_period_asks_and_never_states_a_number():
    out = say(session(), "Bees hazaar le lo, teen rupaye sainkda.")
    w = out["whisper"]
    assert w["type"] == "question"
    assert w["missing"] == "period"
    assert w["headline"] == "Poochho: mahine ka ya saal ka?"
    assert not re.search(r"\d", w["headline"] + w["speak"])
    assert w["bars"] is None


@pytest.mark.parametrize("lang,text", [
    ("hi", "बीस हज़ार ले लो, तीन रुपये सैकड़ा"),
    ("en", "twenty thousand at three percent"),
    ("bn", "কুড়ি হাজার টাকা, শতকরা তিন টাকা"),
])
def test_unknown_period_asks_in_every_tier1_language(lang, text):
    w = say(session(lang), text)["whisper"]
    assert w["type"] == "question" and w["missing"] == "period"
    assert not re.search(r"\d", w["headline"])


def test_sample_moneylender_conversation_reaches_the_whisper():
    s = session()
    first = say(s, "Bees hazaar le lo, teen rupaye sainkda.")
    assert first["whisper"]["missing"] == "period"
    user_q = say(s, "Mahine ka?")  # the user's question is not an answer
    assert user_q["whisper"] is None
    out = say(s, "Haan mahine ka, ek saal ke liye.")
    w = out["whisper"]
    assert w["type"] == "whisper"
    assert w["headline"] == "36% saal"
    assert w["lines"][0] == "Yeh saal ka 36% hai. 12 mahine mein ₹7,200 byaaj."
    assert w["lines"][1] == "Bank ke 7% se 5 guna."
    assert w["lines"][2] == "Bank kisan loan pe lagbhag ₹1,400."
    assert w["say"] == "Bolo 2 rupaye sainkda."
    assert w["bars"] == {"their": 36.0, "bank": 7.0}
    # Far above the bank: spoken short (rate, how far, what to say); interest on screen.
    assert w["speak"] == "Yeh saal ka 36% hai. Bank ke 7% se 5 guna. Bolo 2 rupaye sainkda."
    assert len(w["speak"].split()) <= 20


def test_whisper_without_duration_says_per_year():
    s = session()
    w = say(s, "Bees hazaar, teen rupaye sainkda mahina")["whisper"]
    assert w["lines"][0] == "Yeh saal ka 36% hai. Saal mein ₹7,200 byaaj."


def test_rate_alone_gives_annual_rate():
    w = say(session(), "teen rupaye sainkda mahina")["whisper"]
    assert w["type"] == "whisper"
    assert w["headline"] == "36% saal"


def test_principal_alone_says_nothing():
    out = say(session(), "Bees hazaar le lo")
    assert out["whisper"] is None
    assert out["deal"]["principal"] == 20000


def test_repeating_the_same_terms_says_nothing_new():
    s = session()
    say(s, "Bees hazaar, teen rupaye sainkda mahina")
    assert say(s, "teen rupaye sainkda mahina")["whisper"] is None


def test_contractor_advance_instalments():
    s = session("hi")
    w = say(s, "दस हजार एडवांस, हर हफ्ते 1500, दस हफ्ते")["whisper"]
    assert w["type"] == "whisper"
    assert w["lines"][0] == "10 किस्त में ₹15,000 लौटाना। ₹5,000 ज़्यादा।"
    assert w["bars"]["their"] > 1000


def test_gold_loan_asks_grams_then_whispers():
    s = session()
    w = say(s, "per gram 5,000, dedh percent mahina")["whisper"]
    assert w["missing"] == "grams"
    w = say(s, "20 gram")["whisper"]
    assert w["type"] == "whisper" and w["headline"] == "18% saal"


def test_deduction_mentioned_without_amount_asks():
    s = session()
    say(s, "Bees hazaar, teen rupaye sainkda mahina")
    w = say(s, "advance kaat ke dunga")["whisper"]
    assert w["missing"] == "deduction"
    w = say(s, "2000 kaat ke")["whisper"]
    assert w["type"] == "whisper"
    assert "₹18,000" in " ".join(w["lines"])


def test_implausible_rate_is_confirmed_before_computing():
    s = session()
    w = say(s, "Bees hazaar, 15 rupaye sainkda mahina")["whisper"]
    assert w["missing"] == "confirm_rate"
    assert w["headline"] == "Poochho: sach mein 15 sainkda?"
    w = say(s, "haan 15 rupaye sainkda mahina")["whisper"]
    assert w["type"] == "whisper"


def test_unsupported_language_asks_for_ai_key():
    w = say(session("ta"), "irupathu aayiram")["whisper"]
    assert w["type"] == "question" and w["missing"] == "language"


def test_timings_cover_every_node_that_ran():
    out = say(session(), "Bees hazaar, teen rupaye sainkda mahina")
    assert {"normalize", "extract_terms", "merge_into_deal_state", "confidence_gate",
            "compute", "compose_whisper"} <= out["timings"].keys()
    assert out["server_ms"] < 200


# The one exception to "facts, not advice" (decided by the team, 29 Nov 2026): at 15% a
# month or more, when the lender won't come down, Birbal says to avoid the loan if possible.
ADVICE_ALLOWED = {"too_high"}


def test_no_whisper_template_gives_advice():
    for lang, templates in TEMPLATES.items():
        for key, text in templates.items():
            if key in ADVICE_ALLOWED:
                continue
            assert not ADVICE_WORDS.search(text), (lang, key, text)


# --- 29 Nov: very high rates, refused counter-offers, "bol raha hai" mid-deal ------------------


def test_too_high_and_they_wont_come_down_says_avoid_it():
    s = session()
    w = say(s, "Bees hazaar le lo, bees rupaye sainkda mahina, ek saal")["whisper"]   # 240% a year
    assert w["type"] == "question"  # that high, Birbal first asks to confirm the rate
    w = say(s, "haan, bees rupaye sainkda mahina")["whisper"]
    assert w["say"].startswith("Bolo")
    w = say(s, "woh kam nahi kar raha, nahi maan raha")["whisper"]
    assert w["caution"] is True and "loan mat lo" in w["say"] and "240%" in w["say"]
    assert "loan mat lo" in w["speak"]


def test_no_caution_below_fifteen_a_month():
    s = session()
    say(s, "Bees hazaar le lo, teen rupaye sainkda mahina, ek saal")              # 36% a year
    assert say(s, "woh kam nahi kar raha, nahi maan raha")["whisper"] is None


def test_refused_counter_offer_does_not_become_the_rate():
    s = session()
    w = say(s, "Bees hazaar le lo, teen rupaye sainkda mahina, ek saal")["whisper"]
    assert w["say"] == "Bolo 2 rupaye sainkda."
    say(s, "do rupaye sainkda pe nahi maan raha")
    assert s["deal"]["rate_value"] == 3


def test_bol_raha_hai_mid_deal_is_the_lenders_offer_not_a_claim():
    s = session()
    say(s, "Tees hazaar chahiye, do saal ke liye")
    out = say(s, "Woh bol raha hai teen rupaye sainkda mahina")
    assert out["confidence"] != "memory" and s["deal"]["rate_value"] == 3


# --- merging ------------------------------------------------------------------


def test_merge_lone_period_fills_unknown_and_is_reported_as_new():
    deal, changed = merge_terms({"rate_value": 3, "rate_period": "unknown"}, {"rate_period": "month"})
    assert deal["rate_period"] == "month" and changed == ["rate_period"]


def test_merge_keeps_known_period_when_rate_is_restated_without_it():
    deal, changed = merge_terms(
        {"rate_value": 3, "rate_basis": "per_hundred", "rate_period": "month"},
        {"rate_value": 3, "rate_basis": "per_hundred", "rate_period": "unknown"},
    )
    assert deal["rate_period"] == "month" and changed == []


def test_merge_new_rate_without_period_resets_to_unknown():
    deal, _ = merge_terms({"rate_value": 3, "rate_period": "month"},
                          {"rate_value": 2, "rate_period": "unknown"})
    assert deal["rate_period"] == "unknown"
    assert missing_terms(deal) == ["period"]


# --- formatting -----------------------------------------------------------------


def test_indian_grouping_and_spoken_amounts():
    assert indian_grouping(120000) == "1,20,000"
    assert indian_grouping(999) == "999"
    assert indian_grouping(10000000) == "1,00,00,000"
    assert format_inr(7199.6) == "₹7,200"
    assert spoken_amount(120000, "hi-Latn") == "1 lakh 20 hazaar rupaye"
    assert spoken_amount(7200, "hi-Latn") == "7 hazaar 200 rupaye"
    assert spoken_amount(500, "en") == "500 rupees"
    assert spoken_amount(150000, "bn") == "1 লাখ 50 হাজার টাকা"


# --- websocket -------------------------------------------------------------------


def test_websocket_round_trip():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type": "interim", "text": "bees hazaar"})
        assert "hazaar" in ws.receive_json()["highlights"]
        ws.send_json({"type": "utterance", "id": 1, "text": "Bees hazaar, teen rupaye sainkda"})
        reply = ws.receive_json()
        assert reply["id"] == 1 and reply["whisper"]["missing"] == "period"
        ws.send_text("not json")
        assert ws.receive_json()["type"] == "error"
        ws.send_json({"type": "reset"})
        assert ws.receive_json()["type"] == "reset"


def test_websocket_rejects_bad_language_codes():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "<script>"})
        assert ws.receive_json()["lang"] == "hi-Latn"


def test_heard_phrase_includes_period_said_later():
    s = session()
    say(s, "Bees hazaar le lo, teen rupaye sainkda.")
    w = say(s, "Haan mahine ka, ek saal ke liye.")["whisper"]
    assert w["heard"] == "teen rupaye sainkda mahine"


def test_heard_so_far_line():
    s = session()
    out = say(s, "Bees hazaar le lo")
    assert out["whisper"] is None
    assert out["heard"] == "Suna: ₹20,000. Byaaj abhi nahi suna."
    out = say(s, "teen rupaye sainkda")
    assert out["heard"] == "Suna: ₹20,000, 3 rupaye sainkda."
    assert say(session("hi"), "तीन रुपये सैकड़ा")["heard"] == "सुना: 3 रुपये सैकड़ा। रकम अभी नहीं सुनी।"
    assert say(session(), "theek hai")["heard"] is None


def test_no_counter_offer_when_already_below_the_bank_rate():
    from backend import calculator, whispers

    deal = {"principal": 20000, "rate_value": 3, "rate_basis": "percent", "rate_period": "year"}
    w = whispers.compose_whisper(calculator.deal_cost(deal), deal, "hi-Latn")
    assert w["say"] == "Yeh bank ke 7% se kam hai. Theek lage to boliye: deal pakki."
    assert "Bolo" not in w["speak"]
    deal = {**deal, "rate_value": 3, "rate_basis": "per_hundred", "rate_period": "month"}
    assert whispers.compose_whisper(calculator.deal_cost(deal), deal, "hi-Latn")["say"].startswith("Bolo")



# --- one counter-offer to bargain over, not a step down every time ----------------------------


def test_one_counter_offer_then_offer_to_close():
    s = session()
    w = say(s, "Bees hazaar le lo, teen rupaye sainkda mahina, ek saal")["whisper"]
    assert w["say"] == "Bolo 2 rupaye sainkda." and s["deal"]["counter_annual"] == 24
    assert "5 guna" in w["speak"]  # far above the bank: said aloud
    # The lender comes down a little: still above the ask, so the same number again.
    w = say(s, "chalo dhai rupaye sainkda mahina")["whisper"]
    assert w["say"] == "Bolo 2 rupaye sainkda."
    # The lender agrees to it: no further haggling, offer to close.
    w = say(s, "theek hai, do rupaye sainkda mahina")["whisper"]
    assert w["say"] == "Theek lage to boliye: deal pakki."


def test_below_the_bank_says_so_and_above_it_says_how_far():
    s = session()
    w = say(s, "Bees hazaar le lo, teen percent saal ka")["whisper"]
    assert w["say"].startswith("Yeh bank ke 7% se kam hai")
    assert not any("guna" in line for line in w["lines"])
