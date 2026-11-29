"""Whisper on Groq (speech-to-text) and ElevenLabs (whisper voice), against fake servers."""

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.adapters import stt_elevenlabs, stt_groq, stt_wispr, tts_elevenlabs
from backend.main import app

WAV = b"RIFF" + b"\x00" * 4000  # enough to pass the size check


@pytest.fixture
def groq_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-groq")
    monkeypatch.setenv("GROQ_STT_MODEL", "whisper-large-v3")


@pytest.fixture
def eleven_env(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_" + "API_KEY", "fake-eleven")
    monkeypatch.setenv("ELEVENLABS_MODEL", "eleven_v4_turbo")
    tts_elevenlabs._voice_cache.clear()


def fake_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


# --- Groq Whisper adapter ---------------------------------------------------------


def test_transcribe_sends_audio_with_key_and_model(groq_env):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.content
        return httpx.Response(200, json={"text": " Bees hazaar le lo ", "language": "hindi",
                                         "segments": [{"no_speech_prob": 0.01}]})

    out = stt_groq.transcribe(WAV, client=fake_client(handler))
    assert out == {"text": "Bees hazaar le lo", "language": "hindi"}
    assert seen["url"] == stt_groq.TRANSCRIBE_URL
    assert seen["auth"] == "Bearer fake-groq"
    assert b"whisper-large-v3" in seen["body"] and b"verbose_json" in seen["body"]


@pytest.mark.parametrize("payload", [
    {"text": "Thank you.", "language": "english"},                              # silence hallucination
    {"text": "something", "segments": [{"no_speech_prob": 0.9}, {"no_speech_prob": 0.8}]},
])
def test_transcribe_drops_what_whisper_hears_in_silence(groq_env, payload):
    out = stt_groq.transcribe(WAV, client=fake_client(lambda r: httpx.Response(200, json=payload)))
    assert out["text"] == ""


def test_transcribe_errors(groq_env):
    with pytest.raises(stt_groq.RateLimited):
        stt_groq.transcribe(WAV, client=fake_client(lambda r: httpx.Response(429)))
    with pytest.raises(stt_groq.Unavailable):
        stt_groq.transcribe(WAV, client=fake_client(lambda r: httpx.Response(500)))


def test_transcribe_needs_key():
    with pytest.raises(stt_groq.KeyNotSet):
        stt_groq.transcribe(WAV)


# --- /api/transcribe -------------------------------------------------------------------


def test_transcribe_endpoint(groq_env, monkeypatch):
    monkeypatch.setattr(main, "_stt_limiter", stt_wispr.RateLimiter(limit=100, global_limit=100))
    monkeypatch.setattr(stt_groq, "transcribe", lambda audio: {"text": "teen percent", "language": "english"})
    client = TestClient(app)
    res = client.post("/api/transcribe", content=WAV, headers={"Content-Type": "audio/wav"})
    assert res.status_code == 200 and res.json()["text"] == "teen percent"
    wav = {"Content-Type": "audio/wav"}
    assert client.post("/api/transcribe", content=b"not audio" * 200, headers=wav).status_code == 400
    assert client.post("/api/transcribe", content=b"RIFF" + b"0" * 2_000_000, headers=wav).status_code == 413
    assert client.post("/api/transcribe", content=WAV, headers={"Content-Type": "text/plain"}).status_code == 415
    assert client.post("/api/transcribe", content=WAV,
                       headers={**wav, "Origin": "https://evil.example"}).status_code == 403


def test_transcribe_endpoint_without_key():
    assert TestClient(app).post("/api/transcribe", content=WAV,
                                headers={"Content-Type": "audio/wav"}).status_code == 503


def test_transcribe_endpoint_rate_limit_and_outage(groq_env, monkeypatch):
    monkeypatch.setattr(main, "_stt_limiter", stt_wispr.RateLimiter(limit=1, global_limit=10))
    monkeypatch.setattr(stt_groq, "transcribe", lambda audio: {"text": "x", "language": None})
    client = TestClient(app)
    wav = {"Content-Type": "audio/wav"}
    assert client.post("/api/transcribe", content=WAV, headers=wav).status_code == 200
    assert client.post("/api/transcribe", content=WAV, headers=wav).status_code == 429

    monkeypatch.setattr(main, "_stt_limiter", stt_wispr.RateLimiter(limit=10, global_limit=10))

    def down(audio):
        raise stt_groq.Unavailable("HTTP 500")

    monkeypatch.setattr(stt_groq, "transcribe", down)
    assert client.post("/api/transcribe", content=WAV, headers=wav).status_code == 502


# --- ElevenLabs voice ---------------------------------------------------------------------


def test_pick_voice_prefers_indian_or_hindi_labels():
    voices = [{"voice_id": "a", "labels": {"accent": "american"}},
              {"voice_id": "b", "labels": {"accent": "indian", "gender": "female"}}]
    assert tts_elevenlabs.pick_voice(voices) == "b"
    assert tts_elevenlabs.pick_voice([{"voice_id": "only", "labels": {}}]) == "only"
    assert tts_elevenlabs.pick_voice([]) is None


def test_tts_stream_picks_a_voice_once_and_sends_language(eleven_env, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.path == "/v1/voices":
            return httpx.Response(200, json={"voices": [{"voice_id": "v1", "labels": {"accent": "indian"}}]})
        return httpx.Response(200, content=b"mp3-bytes")

    monkeypatch.setattr(tts_elevenlabs, "_new_client", lambda: fake_client(handler))
    for _ in range(2):
        client, res = tts_elevenlabs.open_stream("Yeh saal ka 36 percent hai.", "hi-Latn")
        assert b"".join(tts_elevenlabs.audio_chunks(client, res)) == b"mp3-bytes"
    paths = [c.url.path for c in calls]
    assert paths.count("/v1/voices") == 1  # looked up once, then cached
    tts_call = calls[-1]
    assert tts_call.url.path == "/v1/text-to-speech/v1/stream"
    assert tts_call.headers["xi-api-key"] == "fake-eleven"
    body = tts_call.read().decode()
    assert '"language_code":"hi"' in body.replace(" ", "") and "eleven_v4_turbo" in body


def test_tts_uses_configured_voice(eleven_env, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "my-voice")
    paths = []

    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(200, content=b"x")

    monkeypatch.setattr(tts_elevenlabs, "_new_client", lambda: fake_client(handler))
    client, res = tts_elevenlabs.open_stream("hi", "en")
    list(tts_elevenlabs.audio_chunks(client, res))
    assert paths == ["/v1/text-to-speech/my-voice/stream"]


def test_tts_failure_raises_before_any_audio(eleven_env, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "v")
    monkeypatch.setattr(tts_elevenlabs, "_new_client",
                        lambda: fake_client(lambda r: httpx.Response(401, json={"detail": "bad"})))
    with pytest.raises(tts_elevenlabs.Unavailable):
        tts_elevenlabs.open_stream("hi", "en")


def test_tts_endpoint_speaks_only_server_whispers(eleven_env, monkeypatch):
    monkeypatch.setattr(main, "_tts_limiter", stt_wispr.RateLimiter(limit=100, global_limit=100))
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "v")
    monkeypatch.setattr(tts_elevenlabs, "_new_client",
                        lambda: fake_client(lambda r: httpx.Response(200, content=b"audio")))
    client = TestClient(app)
    ticket = main._speech_tickets.issue("Bolo 2 rupaye sainkda.", "hi-Latn")
    res = client.get("/api/tts", params={"id": ticket})
    assert res.status_code == 200 and res.content == b"audio"
    assert res.headers["content-type"] == "audio/mpeg"
    assert client.get("/api/tts", params={"id": ticket}).status_code == 404  # single use
    assert client.get("/api/tts", params={"id": "made-up"}).status_code == 404
    other = main._speech_tickets.issue("x", "en")
    assert client.get("/api/tts", params={"id": other},
                      headers={"sec-fetch-site": "cross-site"}).status_code == 403


def test_whispers_over_websocket_carry_a_ticket_only_with_a_key(eleven_env, monkeypatch):
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
        ws.send_json({"type": "utterance", "id": 1, "text": "Bees hazaar, teen rupaye sainkda mahina"})
        whisper = ws.receive_json()["whisper"]
        assert whisper["speak_id"] and main._speech_tickets.redeem(whisper["speak_id"])[0] == whisper["speak"]
    monkeypatch.delenv("ELEVENLABS_" + "API_KEY")
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello", "lang": "hi-Latn"})
        ws.receive_json()
        ws.send_json({"type": "utterance", "id": 2, "text": "Bees hazaar, teen rupaye sainkda mahina"})
        assert "speak_id" not in ws.receive_json()["whisper"]


def test_daily_character_budget(monkeypatch):
    day = ["mon"]
    budget = tts_elevenlabs.DailyBudget(clock=lambda: day[0])
    monkeypatch.setenv("ELEVENLABS_DAILY_CHARS", "100")
    assert budget.spend(60) and not budget.spend(60)
    day[0] = "tue"
    assert budget.spend(60)


def test_tickets_expire():
    now = [0.0]
    tickets = tts_elevenlabs.SpeechTickets(ttl_seconds=10, clock=lambda: now[0])
    t1 = tickets.issue("a", "en")
    now[0] = 11
    assert tickets.redeem(t1) is None


def test_tts_endpoint_without_key_and_outage(monkeypatch):
    client = TestClient(app)
    assert client.get("/api/tts", params={"id": "x"}).status_code == 503


def test_config_reports_engines_and_voice(groq_env, eleven_env):
    cfg = TestClient(app).get("/api/config").json()
    assert cfg["speech"] == {"engine": "groq", "wispr": False, "elevenlabs": False, "groq": True}
    assert cfg["voice"] == {"elevenlabs": True}


def test_config_prefers_scribe_over_groq(groq_env, scribe_env):
    cfg = TestClient(app).get("/api/config").json()
    assert cfg["speech"]["engine"] == "elevenlabs" and cfg["speech"]["groq"] is True


def test_scribe_can_be_switched_off_by_model_name(scribe_env, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_STT_MODEL", "")
    assert TestClient(app).get("/api/config").json()["speech"]["engine"] == "browser"


# --- ElevenLabs Scribe (realtime speech-to-text) -----------------------------------


@pytest.fixture
def scribe_env(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_" + "API_KEY", "fake-eleven")
    monkeypatch.setenv("ELEVENLABS_STT_MODEL", "scribe_v3_live")


def test_scribe_token_uses_the_key_server_side(scribe_env, monkeypatch):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers["xi-api-key"]
        return httpx.Response(200, json={"token": "single-use"})

    monkeypatch.setattr(stt_elevenlabs, "_new_client", lambda: fake_client(handler))
    res = TestClient(app).post("/api/scribe-token")
    assert res.status_code == 200
    assert res.json() == {"token": "single-use", "ws_url": stt_elevenlabs.REALTIME_WS,
                          "model": "scribe_v3_live"}
    assert seen == {"url": stt_elevenlabs.API + "/single-use-token/realtime_scribe", "key": "fake-eleven"}
    assert "fake-eleven" not in res.text


def test_scribe_token_without_key_cross_site_and_outage(scribe_env, monkeypatch):
    client = TestClient(app)
    assert client.post("/api/scribe-token", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    # A key without the Speech to Text permission: ElevenLabs answers 401.
    monkeypatch.setattr(stt_elevenlabs, "_new_client",
                        lambda: fake_client(lambda r: httpx.Response(401, json={"detail": "no"})))
    assert client.post("/api/scribe-token").status_code == 502
    monkeypatch.delenv("ELEVENLABS_API_KEY")
    assert client.post("/api/scribe-token").status_code == 503


def test_scribe_token_is_rate_limited(scribe_env, monkeypatch):
    monkeypatch.setattr(stt_elevenlabs, "_new_client",
                        lambda: fake_client(lambda r: httpx.Response(200, json={"token": "t"})))
    monkeypatch.setattr(main, "_scribe_limiter", stt_wispr.RateLimiter(limit=2, window=60))
    client = TestClient(app)
    codes = [client.post("/api/scribe-token").status_code for _ in range(3)]
    assert codes == [200, 200, 429]
