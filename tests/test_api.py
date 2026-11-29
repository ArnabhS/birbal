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
    assert cfg["speech"] == {"engine": "browser", "wispr": False, "elevenlabs": False}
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
    assert cfg["llm"]["provider"] == "openrouter+groq"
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


# --- reply in the language that was spoken (29 Nov: Bengali phrase, Hinglish reply) --------


import pytest  # noqa: E402

from backend.parser.text import script_language  # noqa: E402


@pytest.mark.parametrize("text,current,expected", [
    ("আ, কুড়ি হাজার টাকা নিয়ে নাও। তিন রুপে, তিন টাকা percentage এ।", "hi-Latn", "bn"),
    ("बीस हज़ार ले लो, तीन रुपये सैकड़ा", "hi-Latn", "hi-Latn"),   # Devanagari Hinglish stays
    ("बीस हज़ार ले लो", "bn", "hi"),
    ("Bees hazaar le lo, teen rupaye sainkda", "bn", "bn"),        # Latin: no switch
    ("இருபதாயிரம் ரூபாய்", "hi-Latn", "ta"),
    ("بیس ہزار لے لو", "hi-Latn", "hi-Latn"),                      # Urdu script: no switch
    ("Deal পাকা", "hi-Latn", "hi-Latn"),                            # too little to go on
])
def test_script_language(text, current, expected):
    assert script_language(text, current) == expected


def test_a_bengali_phrase_gets_a_bengali_reply():
    from fastapi.testclient import TestClient
    from backend.main import app

    with TestClient(app).websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
        ws.send_json({"type": "utterance", "id": 1, "text": "কুড়ি হাজার টাকা, মাসে তিন টাকা সুদ, এক বছরের জন্য"})
        r = ws.receive_json()
    assert r["lang"] == "bn" and r["whisper"]["lang"] == "bn"
    assert "বছরে" in r["whisper"]["headline"]
