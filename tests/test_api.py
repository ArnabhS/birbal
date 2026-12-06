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
    assert cfg["llm"] == {"provider": None, "gemini": False, "groq": False, "openrouter": False,
                      "all_kinds": False}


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


# --- Auto: reply in the language that was spoken (29 Nov: Bengali phrase, Hinglish reply) ---


import pytest  # noqa: E402

from backend.parser.text import detect_language  # noqa: E402


@pytest.mark.parametrize("text,current,expected", [
    ("আ, কুড়ি হাজার টাকা নিয়ে নাও। তিন রুপে, তিন টাকা percentage এ।", "hi-Latn", "bn"),
    ("২০,০০০ টাকা loan নিচ্ছি, 3% rate.", "hi-Latn", "bn"),
    ("बीस हज़ार ले लो, तीन रुपये सैकड़ा", "hi-Latn", "hi"),
    ("Bees hazaar le lo, teen rupaye sainkda", "bn", "hi-Latn"),
    ("I will give you twenty thousand at three percent", "hi-Latn", "en"),
    ("ok", "bn", "bn"),                                            # too little to go on
    ("இருபதாயிரம் ரூபாய்", "hi-Latn", "ta"),
    ("بیس ہزار لے لو", "hi-Latn", "hi-Latn"),                      # Urdu script: no switch
])
def test_detect_language(text, current, expected):
    assert detect_language(text, current) == expected


def _first_reply(hello_lang, text):
    from fastapi.testclient import TestClient
    from backend.main import app

    with TestClient(app).websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": hello_lang})
        ready = ws.receive_json()
        ws.send_json({"type": "utterance", "id": 1, "text": text})
        return ready, ws.receive_json()


BENGALI_DEAL = "কুড়ি হাজার টাকা, মাসে তিন টাকা সুদ, এক বছরের জন্য"


def test_auto_replies_in_the_language_spoken():
    ready, r = _first_reply("auto", BENGALI_DEAL)
    assert ready["auto"] is True
    assert r["lang"] == "bn" and r["whisper"]["lang"] == "bn" and "বছরে" in r["whisper"]["headline"]


def test_a_picked_language_is_kept():
    ready, r = _first_reply("hi-Latn", BENGALI_DEAL)
    assert ready["auto"] is False and "lang" not in r
    assert r["whisper"]["lang"] == "hi-Latn"


# --- hosting: pingers send HEAD; the app can keep a free host awake ---------------------------


def test_health_answers_head_for_uptime_pingers():
    from fastapi.testclient import TestClient
    from backend.main import app

    client = TestClient(app)
    assert client.head("/api/health").status_code == 200
    assert client.get("/api/health").json() == {"status": "ok"}


def test_keepalive_pings_and_survives_errors(monkeypatch):
    import asyncio

    import httpx

    from backend import main

    calls = []

    def handler(request):
        calls.append(str(request.url))
        if len(calls) == 2:
            raise httpx.ConnectError("down")
        return httpx.Response(200, json={"status": "ok"})

    make = lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))  # noqa: E731
    asyncio.run(main.keepalive("https://birbal.example/api/health", 0, make, rounds=3))
    assert calls == ["https://birbal.example/api/health"] * 3


def test_keepalive_is_off_unless_an_https_url_is_set(monkeypatch):
    import asyncio

    from backend import main

    monkeypatch.delenv("KEEPALIVE_URL", raising=False)
    main.app.state.keepalive = None
    asyncio.run(main.start_keepalive())
    assert main.app.state.keepalive is None
    monkeypatch.setenv("KEEPALIVE_URL", "http://not-https.example")
    asyncio.run(main.start_keepalive())
    assert main.app.state.keepalive is None



def test_client_address_cannot_be_spoofed_behind_a_proxy(monkeypatch):
    from types import SimpleNamespace

    from backend.main import client_ip

    def conn(xff, peer="10.0.0.9"):
        return SimpleNamespace(client=SimpleNamespace(host=peer), headers={"x-forwarded-for": xff})

    # Locally (no proxy), headers are ignored: a visitor can't pick their address.
    assert client_ip(conn("6.6.6.6")) == "10.0.0.9"
    # Behind Render (one proxy), the entry Render appended (rightmost) is used; whatever the
    # visitor wrote on the left is ignored, so a new fake address per request doesn't help.
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    assert client_ip(conn("6.6.6.6, 203.0.113.7")) == "203.0.113.7"
    assert client_ip(conn("1.1.1.1, 2.2.2.2, 203.0.113.7")) == "203.0.113.7"
    assert client_ip(conn("")) == "10.0.0.9"
