from fastapi.testclient import TestClient

from backend.main import app

KEY_VARS = ["WISPR_API_KEY", "GROQ_API_KEY", "GROQ_MODEL", "OPENROUTER_API_KEY", "OPENROUTER_MODEL"]


def client_without_keys(monkeypatch) -> TestClient:
    for var in KEY_VARS:
        monkeypatch.delenv(var, raising=False)
    return TestClient(app)


def test_health(monkeypatch):
    res = client_without_keys(monkeypatch).get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_index_serves_main_screen(monkeypatch):
    res = client_without_keys(monkeypatch).get("/")
    assert res.status_code == 200
    assert "<title>Birbal" in res.text


def test_config_with_no_keys(monkeypatch):
    cfg = client_without_keys(monkeypatch).get("/api/config").json()
    assert cfg["speech"] == {"engine": "browser", "wispr": False, "elevenlabs": False, "groq": False}
    assert cfg["voice"] == {"elevenlabs": False}
    assert cfg["llm"] == {"provider": None, "groq": False, "openrouter": False}


def test_config_reads_keys_at_request_time_and_never_returns_them(monkeypatch):
    client = client_without_keys(monkeypatch)
    monkeypatch.setenv("WISPR_API_KEY", "secret-wispr")
    monkeypatch.setenv("GROQ_API_KEY", "secret-groq")
    monkeypatch.setenv("GROQ_MODEL", "groq-model")
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret-or")
    monkeypatch.setenv("OPENROUTER_MODEL", "or-model")
    res = client.get("/api/config")
    cfg = res.json()
    assert cfg["speech"]["engine"] == "wispr" and cfg["speech"]["wispr"] is True
    assert cfg["llm"]["provider"] == "groq+openrouter"
    assert "secret" not in res.text


def test_config_single_llm_provider(monkeypatch):
    client = client_without_keys(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setenv("OPENROUTER_MODEL", "m")
    assert client.get("/api/config").json()["llm"]["provider"] == "openrouter"


def test_blank_key_counts_as_not_set(monkeypatch):
    client = client_without_keys(monkeypatch)
    monkeypatch.setenv("WISPR_API_KEY", "   ")
    assert client.get("/api/config").json()["speech"]["wispr"] is False
