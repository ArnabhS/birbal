import io
import json
import urllib.error

import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.adapters import stt_wispr


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def recording_opener(payload: dict, calls: list):
    def opener(req, timeout):
        calls.append({"url": req.full_url, "headers": dict(req.header_items()),
                      "body": json.loads(req.data), "timeout": timeout})
        return FakeResponse(json.dumps(payload).encode())
    return opener


def test_issue_token_calls_wispr_with_org_key_and_short_duration(monkeypatch):
    monkeypatch.setenv("WISPR_API_KEY", "fl-secret")
    calls = []
    out = stt_wispr.issue_client_token(
        "birbal-abc", opener=recording_opener({"access_token": "jwt", "expires_in": 600}, calls))
    assert out == {"token": "jwt", "expires_in": 600, "ws_url": stt_wispr.CLIENT_WS_URL}
    call = calls[0]
    assert call["url"] == "https://platform-api.wisprflow.ai/api/v1/dash/generate_access_token"
    assert call["headers"]["Authorization"] == "Bearer fl-secret"
    assert call["body"] == {"client_id": "birbal-abc", "duration_secs": 600}
    assert call["timeout"] == stt_wispr.REQUEST_TIMEOUT_SECONDS


def test_issue_token_without_key_raises(monkeypatch):
    monkeypatch.delenv("WISPR_API_KEY", raising=False)
    with pytest.raises(stt_wispr.WisprKeyNotSet):
        stt_wispr.issue_client_token("x")


def test_issue_token_http_error_is_unavailable_and_hides_key(monkeypatch, caplog):
    monkeypatch.setenv("WISPR_API_KEY", "fl-secret")

    def failing(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

    with pytest.raises(stt_wispr.WisprUnavailable):
        stt_wispr.issue_client_token("x", opener=failing)
    assert "fl-secret" not in caplog.text


def test_issue_token_rejects_response_without_token(monkeypatch):
    monkeypatch.setenv("WISPR_API_KEY", "fl-secret")
    with pytest.raises(stt_wispr.WisprUnavailable):
        stt_wispr.issue_client_token("x", opener=recording_opener({"detail": "nope"}, []))


def test_endpoint_without_key_says_key_not_set(monkeypatch):
    monkeypatch.delenv("WISPR_API_KEY", raising=False)
    res = TestClient(main.app).post("/api/wispr-token")
    assert res.status_code == 503
    assert res.json() == {"enabled": False, "error": "key not set"}


def test_endpoint_returns_token_but_never_the_key(monkeypatch):
    monkeypatch.setenv("WISPR_API_KEY", "fl-secret")
    monkeypatch.setattr(main, "_token_limiter", stt_wispr.RateLimiter(limit=100))
    seen = {}

    def fake_issue(client_id):
        seen["client_id"] = client_id
        return {"token": "jwt", "expires_in": 600, "ws_url": stt_wispr.CLIENT_WS_URL}

    monkeypatch.setattr(stt_wispr, "issue_client_token", fake_issue)
    res = TestClient(main.app).post("/api/wispr-token?client_id=abcdefgh1234")
    assert res.status_code == 200
    assert res.json()["token"] == "jwt"
    assert "fl-secret" not in res.text
    assert seen["client_id"] == "birbal-abcdefgh1234"
    assert res.headers["cache-control"] == "no-store"


def test_endpoint_replaces_bad_client_ids(monkeypatch):
    monkeypatch.setenv("WISPR_API_KEY", "fl-secret")
    monkeypatch.setattr(main, "_token_limiter", stt_wispr.RateLimiter(limit=100))
    seen = {}
    monkeypatch.setattr(stt_wispr, "issue_client_token",
                        lambda cid: seen.setdefault("id", cid) and {"token": "t", "expires_in": 1, "ws_url": "w"})
    TestClient(main.app).post("/api/wispr-token?client_id=../../etc")
    assert "/" not in seen["id"] and "." not in seen["id"]


def test_endpoint_reports_wispr_outage(monkeypatch):
    monkeypatch.setenv("WISPR_API_KEY", "fl-secret")
    monkeypatch.setattr(main, "_token_limiter", stt_wispr.RateLimiter(limit=100))

    def down(cid):
        raise stt_wispr.WisprUnavailable("HTTP 500")

    monkeypatch.setattr(stt_wispr, "issue_client_token", down)
    res = TestClient(main.app).post("/api/wispr-token")
    assert res.status_code == 502 and res.json()["error"] == "wispr unavailable"


def test_rate_limiter():
    now = [0.0]
    rl = stt_wispr.RateLimiter(limit=2, window=60, clock=lambda: now[0])
    assert rl.allow("ip") and rl.allow("ip")
    assert not rl.allow("ip")
    assert rl.allow("other-ip")
    now[0] = 61
    assert rl.allow("ip")


def test_endpoint_rate_limits(monkeypatch):
    monkeypatch.setenv("WISPR_API_KEY", "fl-secret")
    monkeypatch.setattr(main, "_token_limiter", stt_wispr.RateLimiter(limit=1))
    monkeypatch.setattr(stt_wispr, "issue_client_token",
                        lambda cid: {"token": "t", "expires_in": 1, "ws_url": "w"})
    client = TestClient(main.app)
    assert client.post("/api/wispr-token").status_code == 200
    assert client.post("/api/wispr-token").status_code == 429
