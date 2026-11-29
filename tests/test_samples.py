"""Each sample conversation, played line by line through the live graph, must
end in the whisper the demo promises, and ask first where the script is unsure."""

import re

import pytest
from fastapi.testclient import TestClient

from backend.graph import run_live
from backend.main import app
from backend.samples import load_scripts

EXPECTED = {
    "1-moneylender-hinglish": {"asks": ["period"], "headline": "36% saal"},
    "2-contractor-hindi": {"asks": [], "headline": "5,764% सालाना"},
    "3-gold-loan-hinglish": {"asks": ["grams"], "headline": "18% saal"},
    "4-moneylender-bangla": {"asks": ["period"], "headline": "বছরে 36%"},
}


def play(script):
    session = {"id": "t", "lang": script["lang"], "deal": {}}
    return [run_live(session, turn["text"])["whisper"] for turn in script["turns"]]


def test_at_least_four_scripts_load():
    ids = [s["id"] for s in load_scripts()]
    assert set(EXPECTED) <= set(ids)


LIVE_SCRIPTS = [s for s in load_scripts() if s["id"] in EXPECTED]


@pytest.mark.parametrize("script", LIVE_SCRIPTS, ids=lambda s: s["id"])
def test_script_reaches_its_whisper(script):
    expected = EXPECTED[script["id"]]
    whispers = [w for w in play(script) if w]
    asked = [w["missing"] for w in whispers if w["type"] == "question"]
    assert asked == expected["asks"]
    for q in whispers[:-1]:
        assert not re.search(r"\d", q["headline"])  # questions carry no numbers
    final = whispers[-1]
    assert final["type"] == "whisper"
    assert final["headline"] == expected["headline"]


def test_user_questions_never_trigger_a_whisper_during_negotiation():
    for script in LIVE_SCRIPTS:
        session = {"id": "t", "lang": script["lang"], "deal": {}}
        for turn in script["turns"]:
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
    cards = [run_live(session, turn["text"])["whisper"] for turn in script["turns"]]
    events = [c and (c.get("event") or c["type"]) for c in cards]
    assert events == [None, "whisper", None, "whisper", "receipt_readback", "receipt_saved"]
    assert cards[1]["headline"] == "115% saal" and "₹5,000 zyada" in cards[1]["lines"][0]
    assert cards[3]["headline"] == "61% saal" and "₹3,000 zyada" in cards[3]["lines"][0]
    assert cards[4]["headline"] == "Toh tay hua: ₹15,000, ₹450 har hafte, 40 kist."
