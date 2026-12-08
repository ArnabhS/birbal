import queue

import pytest
from starlette.testclient import WebSocketTestSession

from backend import store

# How long a test waits for one WebSocket message (a reply or a push from the signing API)
# before it fails. An intermittent hang at a push wait was seen; a lost message now fails
# that test with a clear message instead of hanging the whole suite.
WS_RECEIVE_SECONDS = 10.0


PROVIDER_VARS = ["WISPR_API_KEY", "GEMINI_API_KEY", "GEMINI_MODEL", "GROQ_API_KEY", "GROQ_MODEL",
                 "OPENROUTER_API_KEY", "OPENROUTER_MODEL", "LLM_TIMEOUT_SECONDS", "MONEY_KINDS",
                 "ELEVENLABS_API_KEY", "ELEVENLABS_MODEL", "ELEVENLABS_STT_MODEL", "ELEVENLABS_VOICE_ID", "ELEVENLABS_VOICE_FEMALE", "ELEVENLABS_VOICE_MALE", "LOG_TRANSCRIPTS",
                 "KEEPALIVE_URL", "TRUSTED_PROXY_HOPS", "TAVILY_API_KEY", "TAVILY_DAILY_SEARCHES", "PUBLIC_URL",
                 "PHONE_CALLS", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER", "PHONE_ALLOWED_NUMBERS",
                 "PHONE_DAILY_CALLS", "PHONE_DAILY_MINUTES", "PHONE_MAX_MINUTES",
                 "PHONE_PROVIDER", "BOLNA_API_KEY", "BOLNA_AGENT_ID", "BOLNA_LLM_KEY", "BOLNA_WEBHOOK_KEY"]


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    """Tests never see real keys from .env, so they never call a real service.
    Tests that need a provider set fake values themselves."""
    for var in PROVIDER_VARS:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture(autouse=True)
def fresh_store(tmp_path, monkeypatch):
    """Every test gets its own empty SQLite file; nothing touches /data."""
    path = str(tmp_path / "birbal-test.db")
    monkeypatch.setenv("DB_PATH", path)
    return store.reset_store_for_tests(path)


@pytest.fixture(autouse=True)
def websocket_waits_fail_fast(monkeypatch):
    """Every `ws.receive*()` in a test waits at most WS_RECEIVE_SECONDS (read at each call)."""
    def receive(self):
        limit = WS_RECEIVE_SECONDS
        try:
            message = self._send_queue.get(timeout=limit)
        except queue.Empty:
            raise AssertionError(f"no WebSocket message within {limit:g} s: the server sent nothing "
                                 "(a lost reply or push), so the test fails instead of hanging") from None
        if isinstance(message, BaseException):
            raise message
        return message

    monkeypatch.setattr(WebSocketTestSession, "receive", receive)
