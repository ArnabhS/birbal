import pytest

from backend import store


PROVIDER_VARS = ["WISPR_API_KEY", "GEMINI_API_KEY", "GEMINI_MODEL", "GROQ_API_KEY", "GROQ_MODEL",
                 "OPENROUTER_API_KEY", "OPENROUTER_MODEL", "LLM_TIMEOUT_SECONDS", "MONEY_KINDS",
                 "ELEVENLABS_API_KEY", "ELEVENLABS_MODEL", "ELEVENLABS_STT_MODEL", "ELEVENLABS_VOICE_ID", "ELEVENLABS_VOICE_FEMALE", "ELEVENLABS_VOICE_MALE", "LOG_TRANSCRIPTS",
                 "KEEPALIVE_URL", "TRUSTED_PROXY_HOPS", "TAVILY_API_KEY", "TAVILY_DAILY_SEARCHES", "PUBLIC_URL"]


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
