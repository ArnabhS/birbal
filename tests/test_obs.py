"""Lifecycle logs: every step of a phrase is logged, but never what was said unless
LOG_TRANSCRIPTS=1."""

import logging

import pytest
from fastapi.testclient import TestClient

from backend import obs
from backend.main import app

PHRASE = "Bees hazaar le lo, teen rupaye sainkda"


@pytest.fixture
def events(monkeypatch):
    lines = []
    monkeypatch.setattr(obs._logger, "info", lambda msg: lines.append(msg))
    return lines


def say_one_phrase():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
        ws.send_json({"type": "utterance", "id": 7, "text": PHRASE})
        ws.receive_json()


def test_a_phrase_is_logged_from_arrival_to_reply(events):
    say_one_phrase()
    names = [line.split()[0] for line in events]
    assert names[:4] == ["ws.connect", "ws.hello", "utterance.in", "utterance.out"]
    out = next(line for line in events if line.startswith("utterance.out"))
    assert "u=7" in out and "confidence=unsure" in out and "missing=period" in out
    deal = next(part for part in out.split() if part.startswith("deal="))[5:].split(",")
    assert set(deal) == {"principal", "rate_value", "rate_basis", "rate_period"}


def test_what_was_said_is_not_logged_by_default(events):
    say_one_phrase()
    assert not any("hazaar" in line or "Poochho" in line for line in events)


def test_log_transcripts_adds_the_words(events, monkeypatch):
    monkeypatch.setenv("LOG_TRANSCRIPTS", "1")
    say_one_phrase()
    assert any("Bees hazaar" in line for line in events if line.startswith("utterance.in"))


def test_event_format():
    assert obs._value(None) == "-" and obs._value([]) == "-"
    assert obs._value(["a", "b"]) == "a,b"
    assert obs._value("two words") == '"two words"'
    assert obs._value(12.345) == "12.3"


def test_values_cannot_forge_log_lines():
    forged = 'x\r\nbirbal 00:00:00.000 ws.connect s=evil\u2028"q"'
    out = obs._value(forged)
    assert "\n" not in out and "\r" not in out and "\u2028" not in out
    assert '\\"q\\"' in out
    assert len(obs._value("a" * 1000)) <= obs.MAX_VALUE_CHARS + 2


def test_client_fields_are_validated(events):
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi\r\nforged"})
        ws.receive_json()
        ws.send_json({"type": "focus", "id": "7\nforged", "deal_id": 1})
        ws.receive_json()
    joined = "\n".join(events)
    assert "forged" not in joined
    assert "ws.hello" in joined and "lang=?" in joined and "u=?" in joined
