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
    monkeypatch.setenv("PHONE_PROVIDER", "twilio")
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
    monkeypatch.setenv("PHONE_PROVIDER", "twilio")
    assert phone.status() == {"enabled": False, "reason": "turned off"}
    monkeypatch.setenv("PHONE_CALLS", "on")
    assert phone.status() == {"enabled": False, "reason": "key not set"}
    set_twilio(monkeypatch)
    assert phone.status() == {"enabled": False, "reason": "voice key not set"}
    monkeypatch.setenv("ELEVENLABS_API_KEY", "el-fake")
    monkeypatch.setenv("ELEVENLABS_MODEL", "eleven_v4_turbo")
    assert phone.status() == {"enabled": False, "reason": "voice key not set"}  # STT model missing
    monkeypatch.setenv("ELEVENLABS_STT_MODEL", "scribe_v3_live")
    assert phone.status() == {"enabled": False, "reason": "no allowed numbers"}
    monkeypatch.setenv("PHONE_ALLOWED_NUMBERS", ALLOWED)
    assert phone.status() == {"enabled": False, "reason": "needs public https address"}
    monkeypatch.setenv("PUBLIC_URL", "http://localhost:3000")
    assert phone.status() == {"enabled": False, "reason": "needs public https address"}
    monkeypatch.setenv("PUBLIC_URL", "https://x.example")
    assert phone.status() == {"enabled": True, "reason": None}


def test_switch_off_wins_over_everything(monkeypatch):
    set_everything(monkeypatch, switch="off")
    monkeypatch.setenv("PUBLIC_URL", "https://x.example")
    assert phone.status() == {"enabled": False, "reason": "turned off"}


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
    assert client.get("/api/config").json()["phone"] == {"enabled": False, "reason": "turned off", "provider": "bolna"}
    set_everything(monkeypatch)
    monkeypatch.setenv("PUBLIC_URL", "https://x.example")
    res = client.get("/api/config")
    assert res.json()["phone"] == {"enabled": True, "reason": None, "provider": "twilio"}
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


def test_create_call_non_object_json_is_unavailable(monkeypatch):
    set_twilio(monkeypatch)
    client = mock_client(lambda request: httpx.Response(201, json=["not", "an", "object"]))
    with pytest.raises(phone_twilio.Unavailable):
        phone_twilio.create_call("+919876543210", "<Response/>", 600, client=client)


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


# --- POST /api/call, tickets and limits ----------------------------------------------------------

class FakeTwilio:
    def __init__(self):
        self.calls = []

    def create_call(self, to, twiml_text, time_limit_s, client=None):
        self.calls.append((to, twiml_text, time_limit_s))
        return "CA1"


@pytest.fixture
def fake_twilio(monkeypatch):
    fake = FakeTwilio()
    monkeypatch.setattr(phone_twilio, "create_call", fake.create_call)
    return fake


@pytest.fixture
def on_client(monkeypatch):
    import backend.main as main

    set_everything(monkeypatch)
    monkeypatch.setenv("PUBLIC_URL", "https://x.example")
    monkeypatch.setattr(phone, "calls", phone.CallRegistry())
    for name in ("_call_address_limiter", "_call_owner_limiter"):
        monkeypatch.setattr(main, name, main.stt_wispr.RateLimiter(
            limit=3, window=600, global_limit=None, evict_when_full=True))
    client = TestClient(app)
    client.get("/")  # gets the owner cookie
    return client


def owner_of(client):
    import backend.main as main
    return main.owner_for(client.cookies.get(main.OWNER_COOKIE))


def test_call_off_by_default():
    assert TestClient(app).post("/api/call", json={"phone": "9876543210"}).status_code == 503


def test_call_needs_owner_cookie_and_same_origin(on_client, fake_twilio):
    body = {"phone": ALLOWED}
    assert TestClient(app).post("/api/call", json=body).status_code == 403  # no cookie
    r = on_client.post("/api/call", json=body, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json() == {"error": "no owner"}
    assert fake_twilio.calls == []


def test_unlisted_and_bad_numbers_get_same_400(on_client, fake_twilio):
    seen = [on_client.post("/api/call", json={"phone": n}) for n in ("9999999999", "abc")]
    assert [r.status_code for r in seen] == [400, 400]
    assert all(r.json() == {"error": "number not allowed"} for r in seen)
    assert fake_twilio.calls == []


def test_call_places_twilio_call_with_stream_and_limit(on_client, fake_twilio):
    r = on_client.post("/api/call", json={"phone": "98765 43210", "lang": "hi-Latn"})
    assert r.json() == {"status": "calling"}
    to, twiml_text, limit = fake_twilio.calls[0]
    assert to == "+919876543210" and limit == 600 and "wss://x.example/phone/stream" in twiml_text
    assert phone.calls.live(owner_of(on_client))


def test_second_press_while_calling_is_refused(on_client, fake_twilio):
    assert on_client.post("/api/call", json={"phone": ALLOWED}).status_code == 200
    r = on_client.post("/api/call", json={"phone": ALLOWED})
    assert r.status_code == 409 and r.json() == {"error": "call already on"}
    assert len(fake_twilio.calls) == 1


def test_daily_calls_and_minutes_caps():
    days = [1]
    reg = phone.CallRegistry(today=lambda: days[0])
    for i in range(5):
        reg.cancel(reg.issue(f"o{i}", "en", "https://h"))
    with pytest.raises(phone.CallRefused) as err:
        reg.issue("o9", "en", "https://h")
    assert err.value.reason == "daily calls used"
    days[0] = 2  # a new IST day resets both
    reg.redeem(reg.issue("o9", "en", "https://h"))
    reg.ended("o9", 30 * 60)
    with pytest.raises(phone.CallRefused) as err:
        reg.issue("o9", "en", "https://h")
    assert err.value.reason == "daily minutes used"
    days[0] = 3
    reg.issue("o9", "en", "https://h")


def test_rate_limit_three_per_ten_minutes(on_client, fake_twilio):
    codes = []
    for _ in range(4):
        codes.append(on_client.post("/api/call", json={"phone": ALLOWED}))
        for t in list(phone.calls.tickets):  # free the lock so only the limiter says no
            phone.calls.cancel(t)
    assert [r.status_code for r in codes] == [200, 200, 200, 429]
    assert codes[3].json() == {"error": "try again later"}


def test_twilio_failure_cancels_ticket(on_client, monkeypatch):
    def boom(*args, **kwargs):
        raise phone_twilio.Unavailable("down")
    monkeypatch.setattr(phone_twilio, "create_call", boom)
    r = on_client.post("/api/call", json={"phone": ALLOWED})
    assert r.status_code == 502 and r.json() == {"error": "call failed"}
    assert not phone.calls.live(owner_of(on_client))


def test_ticket_single_use_and_expiry():
    now = [1000.0]
    reg = phone.CallRegistry(clock=lambda: now[0])
    t = reg.issue("o1", "en", "https://h")
    assert reg.live("o1")
    got = reg.redeem(t)
    assert got is not None and got.owner == "o1" and reg.redeem(t) is None
    assert reg.live("o1")  # connected until it ends
    reg.ended("o1", 5)
    assert not reg.live("o1")
    t2 = reg.issue("o1", "en", "https://h")
    now[0] += 121
    assert not reg.live("o1") and reg.redeem(t2) is None
    t3 = reg.issue("o1", "en", "https://h")
    assert reg.cancel(t3) == "o1" and reg.cancel(t3) is None and not reg.live("o1")
    t4 = reg.issue("o1", "en", "https://h")
    now[0] += 121
    assert reg.cancel(t4) == "o1"  # the expiry watch still frees an expired ticket


def test_unconnected_call_tells_the_screen(on_client, fake_twilio, monkeypatch):
    monkeypatch.setattr(phone, "settings", lambda: phone.Settings(5, 30, 10, 180, 0.05))
    with on_client, on_client.websocket_connect("/ws") as ws:  # one event loop for the watch task too
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
        assert on_client.post("/api/call", json={"phone": ALLOWED}).status_code == 200
        assert ws.receive_json() == {"type": "call_ended", "reason": "not_connected", "via": "phone"}
    assert not phone.calls.live(owner_of(on_client))


def test_number_never_logged(on_client, fake_twilio, caplog, monkeypatch):
    from backend import obs
    events = []
    monkeypatch.setattr(obs._logger, "info", lambda msg: events.append(msg))
    with caplog.at_level(logging.DEBUG):
        on_client.post("/api/call", json={"phone": "98765 43210"})
        on_client.post("/api/call", json={"phone": "9999943210"})
    logged = "\n".join(events) + caplog.text
    assert any("phone.call" in e and "placed=True" in e for e in events)
    assert any("phone.call" in e and "placed=False" in e for e in events)
    assert "9876543210" not in logged and "43210" not in logged


def test_attach_sid_after_redeem_keeps_the_sid():
    reg = phone.CallRegistry()
    t = reg.issue("o1", "en", "https://h")
    assert reg.redeem(t) is not None  # the stream got there first
    reg.attach_sid(t, "CA9")
    assert reg.connected["o1"].call_sid == "CA9"


def test_stale_connected_call_frees_the_owner_but_keeps_its_reservation():
    now = [0.0]
    reg = phone.CallRegistry(clock=lambda: now[0])
    reg.redeem(reg.issue("o1", "en", "https://h"))
    now[0] += 10 * 60 + 59
    assert reg.live("o1")
    now[0] += 2
    assert not reg.live("o1")
    assert reg.seconds_today == 600  # not refunded
    reg.issue("o1", "en", "https://h")


def test_one_live_call_on_the_whole_server():
    reg = phone.CallRegistry()
    reg.issue("o1", "en", "https://h")
    with pytest.raises(phone.CallRefused) as err:
        reg.issue("o2", "en", "https://h")
    assert err.value.reason == "call already on"


def test_forged_second_owner_gets_409(on_client, fake_twilio):
    assert on_client.post("/api/call", json={"phone": ALLOWED}).status_code == 200
    other = TestClient(app)
    other.cookies.set("birbal_owner", "forged-owner-id-0123456789abcdef")
    r = other.post("/api/call", json={"phone": ALLOWED})
    assert r.status_code == 409 and r.json() == {"error": "call already on"}


def test_forged_host_never_chooses_the_stream_url(monkeypatch, fake_twilio):
    import backend.main as main
    set_everything(monkeypatch)
    monkeypatch.setattr(phone, "calls", phone.CallRegistry())
    client = TestClient(app)
    client.get("/")
    r = client.post("/api/call", json={"phone": ALLOWED}, headers={"Host": "evil.example"})
    assert r.status_code == 503 and r.json() == {"error": "needs public https address"}
    monkeypatch.setenv("PUBLIC_URL", "https://x.example")
    r = client.post("/api/call", json={"phone": ALLOWED}, headers={"Host": "evil.example"})
    assert r.status_code == 200
    twiml_text = fake_twilio.calls[0][1]
    assert "wss://x.example/phone/stream" in twiml_text and "evil" not in twiml_text


def test_minutes_are_reserved_up_front_and_refunded():
    reg = phone.CallRegistry()
    t = reg.issue("o1", "en", "https://h")
    assert reg.seconds_today == 600
    reg.redeem(t)
    reg.ended("o1", 100)
    assert reg.seconds_today == 100
    reg.redeem(reg.issue("o1", "en", "https://h"))
    reg.ended("o1", 900)  # never below what was really used
    assert reg.seconds_today == 1000
    # 30 minutes a day: another 10 reserved would pass 1800 only after 1000+600 > 1800? no: fits
    reg.cancel(reg.issue("o1", "en", "https://h"))
    assert reg.seconds_today == 1000
    reg.issue("o1", "en", "https://h")  # 1600 reserved
    with pytest.raises(phone.CallRefused) as err:
        reg.issue("o2", "en", "https://h")
    assert err.value.reason in ("call already on", "daily minutes used")


def test_reservation_refuses_when_a_full_call_would_pass_the_cap():
    reg = phone.CallRegistry()
    reg.ended("o0", 25 * 60)  # 25 minutes used; 10 more could pass 30
    with pytest.raises(phone.CallRefused) as err:
        reg.issue("o1", "en", "https://h")
    assert err.value.reason == "daily minutes used"


def test_unconnected_ticket_is_hung_up_and_charged_ticket_s(on_client, monkeypatch):
    ended = []

    class T:
        def create_call(self, *a, **k): return "CA7"
    monkeypatch.setattr(phone_twilio, "create_call", T().create_call)
    monkeypatch.setattr(phone_twilio, "end_call", lambda sid, client=None: ended.append(sid))
    monkeypatch.setattr(phone, "settings", lambda: phone.Settings(5, 30, 10, 180, 0.05))
    with on_client, on_client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
        assert on_client.post("/api/call", json={"phone": ALLOWED}).status_code == 200
        ws.receive_json()
    assert ended == ["CA7"]
    assert phone.calls.seconds_today == pytest.approx(0.05)


def test_bad_lang_falls_back(on_client, fake_twilio):
    on_client.post("/api/call", json={"phone": ALLOWED, "lang": "x<script>"})
    (t,) = phone.calls.tickets.values()
    assert t.lang == "hi-Latn"
