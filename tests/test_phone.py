"""The phone line's switch, Twilio adapter and /api/config status. Twilio is faked."""

import base64
import json
import logging
from urllib.parse import parse_qs

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import phone
from backend.adapters import phone_twilio
from backend.main import app

SID, TOKEN, FROM, ALLOWED = "ACfake123", "tok-secret-xyz", "+15550001111", "9876543210"


def set_twilio(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", SID)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("TWILIO_FROM_NUMBER", FROM)


def set_everything(monkeypatch, switch="on"):
    monkeypatch.setenv("PHONE_CALLS", switch)
    set_twilio(monkeypatch)
    monkeypatch.setenv("ELEVENLABS_API_KEY", "el-fake")
    monkeypatch.setenv("ELEVENLABS_MODEL", "eleven_v4_turbo")
    monkeypatch.setenv("ELEVENLABS_STT_MODEL", "scribe_v3_live")
    monkeypatch.setenv("PHONE_ALLOWED_NUMBERS", ALLOWED)


def test_normalise_number_shapes():
    for raw in ["9876543210", "98765 43210", "+91 98765-43210", "09876543210", "919876543210", "+919876543210"]:
        assert phone_twilio.normalise_number(raw) == "+919876543210"
    assert phone_twilio.normalise_number("+1 415 555 0100") == "+14155550100"
    for bad in ["", "abc", "12345", "+12345678901234567", "98765x43210"]:
        assert phone_twilio.normalise_number(bad) is None


def test_status_reasons_in_order(monkeypatch):
    https = "https://x.example"
    assert phone.status(https) == {"enabled": False, "reason": "turned off"}
    monkeypatch.setenv("PHONE_CALLS", "on")
    assert phone.status(https) == {"enabled": False, "reason": "key not set"}
    set_twilio(monkeypatch)
    assert phone.status(https) == {"enabled": False, "reason": "voice key not set"}
    monkeypatch.setenv("ELEVENLABS_API_KEY", "el-fake")
    monkeypatch.setenv("ELEVENLABS_MODEL", "eleven_v4_turbo")
    assert phone.status(https) == {"enabled": False, "reason": "voice key not set"}  # STT model missing
    monkeypatch.setenv("ELEVENLABS_STT_MODEL", "scribe_v3_live")
    assert phone.status(https) == {"enabled": False, "reason": "no allowed numbers"}
    monkeypatch.setenv("PHONE_ALLOWED_NUMBERS", ALLOWED)
    assert phone.status("http://localhost:3000") == {"enabled": False, "reason": "needs public https address"}
    assert phone.status("") == {"enabled": False, "reason": "needs public https address"}
    assert phone.status(https) == {"enabled": True, "reason": None}


def test_switch_off_wins_over_everything(monkeypatch):
    set_everything(monkeypatch, switch="off")
    assert phone.status("https://x.example") == {"enabled": False, "reason": "turned off"}


def test_settings_defaults_and_bad_values(monkeypatch):
    s = phone.settings()
    assert (s.daily_calls, s.daily_minutes, s.max_minutes, s.quiet_hangup_s, s.ticket_s) == (5, 30, 10, 180, 120)
    monkeypatch.setenv("PHONE_DAILY_CALLS", "3")
    monkeypatch.setenv("PHONE_DAILY_MINUTES", "abc")
    monkeypatch.setenv("PHONE_MAX_MINUTES", "")
    s = phone.settings()
    assert (s.daily_calls, s.daily_minutes, s.max_minutes) == (3, 30, 10)


def test_allowed_numbers_normalised_and_bad_dropped(monkeypatch):
    monkeypatch.setenv("PHONE_ALLOWED_NUMBERS", "98765 43210, +1 415 555 0100, nope, ,12345")
    assert phone.allowed_numbers() == {"+919876543210", "+14155550100"}


def test_stream_url():
    assert phone.stream_url("https://h") == "wss://h/phone/stream"
    assert phone.stream_url("https://h.example/") == "wss://h.example/phone/stream"


def test_config_has_phone_and_no_secrets(monkeypatch):
    client = TestClient(app)
    assert client.get("/api/config").json()["phone"] == {"enabled": False, "reason": "turned off"}
    set_everything(monkeypatch)
    monkeypatch.setenv("PUBLIC_URL", "https://x.example")
    res = client.get("/api/config")
    assert res.json()["phone"] == {"enabled": True, "reason": None}
    for secret in (TOKEN, SID, ALLOWED, FROM):
        assert secret not in res.text


def test_twiml_has_stream_ticket_and_nothing_else():
    x = phone_twilio.twiml("wss://x.example/phone/stream", "T0k")
    assert '<Connect><Stream url="wss://x.example/phone/stream">' in x
    assert '<Parameter name="ticket" value="T0k"/>' in x and "Record" not in x
    evil = phone_twilio.twiml('wss://x"<&', 'a"<&b')
    assert 'a"<&b' not in evil and "&quot;" in evil and "&lt;" in evil and "&amp;" in evil


def mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_create_call_posts_form_with_basic_auth(monkeypatch):
    set_twilio(monkeypatch)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"], seen["url"] = request.method, str(request.url)
        seen["form"] = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(201, json={"sid": "CA123"})

    sid = phone_twilio.create_call("+919876543210", "<Response/>", 600, client=mock_client(handler))
    assert sid == "CA123"
    assert seen["method"] == "POST"
    assert seen["url"] == f"https://api.twilio.com/2010-04-01/Accounts/{SID}/Calls.json"
    assert seen["form"] == {"To": "+919876543210", "From": FROM, "Twiml": "<Response/>", "TimeLimit": "600"}
    assert seen["auth"] == "Basic " + base64.b64encode(f"{SID}:{TOKEN}".encode()).decode()


def test_create_call_error_is_unavailable_and_log_has_status_only(monkeypatch, caplog):
    set_twilio(monkeypatch)
    client = mock_client(lambda request: httpx.Response(400, json={"message": "bad +919876543210"}))
    with caplog.at_level(logging.INFO), pytest.raises(phone_twilio.Unavailable):
        phone_twilio.create_call("+919876543210", "<Response/>", 600, client=client)
    assert "HTTP 400" in caplog.text
    assert "9876543210" not in caplog.text and TOKEN not in caplog.text


def test_create_call_without_keys_is_unavailable():
    with pytest.raises(phone_twilio.Unavailable):
        phone_twilio.create_call("+919876543210", "<Response/>", 600)


def test_end_call_posts_status_completed(monkeypatch):
    set_twilio(monkeypatch)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["form"] = parse_qs(request.content.decode())
        return httpx.Response(200, json={"sid": "CA123"})

    phone_twilio.end_call("CA123", client=mock_client(handler))
    assert seen["url"] == f"https://api.twilio.com/2010-04-01/Accounts/{SID}/Calls/CA123.json"
    assert seen["form"] == {"Status": ["completed"]}


def test_parse_frame_and_messages():
    assert phone_twilio.parse_frame('{"event":"media","media":{"payload":"AAA="}}')["event"] == "media"
    assert phone_twilio.parse_frame("not json") is None and phone_twilio.parse_frame('{"event":"x"}') is None
    assert json.loads(phone_twilio.media_message("MZ1", b"\xff\x7f")) == {
        "event": "media", "streamSid": "MZ1", "media": {"payload": base64.b64encode(b"\xff\x7f").decode()}}
    assert json.loads(phone_twilio.mark_message("MZ1", "w3")) == {"event": "mark", "streamSid": "MZ1", "mark": {"name": "w3"}}
