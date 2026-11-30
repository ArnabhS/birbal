"""ElevenLabs Scribe (speech-to-text) and the ElevenLabs whisper voice, against fake servers."""

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.adapters import stt_elevenlabs, stt_wispr, tts_elevenlabs
from backend.main import app



@pytest.fixture
def eleven_env(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_" + "API_KEY", "fake-eleven")
    monkeypatch.setenv("ELEVENLABS_MODEL", "eleven_v4_turbo")
    tts_elevenlabs._voice_cache.clear()
    tts_elevenlabs._voices_cache.clear()


def fake_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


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


def test_demo_lines_have_their_own_daily_budget(eleven_env, monkeypatch):
    """Playing demos all day must not use up the budget for Birbal's whispers."""
    monkeypatch.setattr(main, "_tts_limiter", stt_wispr.RateLimiter(limit=100, global_limit=100))
    monkeypatch.setattr(main, "_tts_budget", tts_elevenlabs.DailyBudget())
    monkeypatch.setattr(main, "_demo_budget",
                        tts_elevenlabs.DailyBudget(env="ELEVENLABS_DEMO_DAILY_CHARS", default=1000))
    monkeypatch.setenv("ELEVENLABS_DAILY_CHARS", "30")
    monkeypatch.setenv("ELEVENLABS_DEMO_DAILY_CHARS", "30")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "v")
    monkeypatch.setattr(tts_elevenlabs, "_new_client",
                        lambda: fake_client(lambda r: httpx.Response(200, content=b"audio")))
    client = TestClient(app)
    speak = lambda store, text: client.get("/api/tts", params={"id": store.issue(text, "en")}).status_code
    assert speak(main._demo_tickets, "a demo line of 25 letters") == 200
    assert speak(main._demo_tickets, "another demo line") == 429      # the demo budget is used up
    assert speak(main._speech_tickets, "Bolo 2 rupaye sainkda.") == 200  # Birbal still speaks
    assert speak(main._speech_tickets, "Bolo 2 rupaye sainkda.") == 429  # until its own runs out


def test_tickets_expire():
    now = [0.0]
    tickets = tts_elevenlabs.SpeechTickets(ttl_seconds=10, clock=lambda: now[0])
    t1 = tickets.issue("a", "en")
    now[0] = 11
    assert tickets.redeem(t1) is None


def test_tts_endpoint_without_key_and_outage(monkeypatch):
    client = TestClient(app)
    assert client.get("/api/tts", params={"id": "x"}).status_code == 503


def test_config_reports_engines_and_voice(eleven_env):
    cfg = TestClient(app).get("/api/config").json()
    assert cfg["speech"] == {"engine": "browser", "wispr": False, "elevenlabs": False}
    assert cfg["voice"] == {"elevenlabs": True}


def test_config_with_scribe(scribe_env, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-groq")  # Groq is only for the AI, never speech
    cfg = TestClient(app).get("/api/config").json()
    assert cfg["speech"] == {"engine": "elevenlabs", "wispr": False, "elevenlabs": True}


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



# --- demo people speak in their own voices (29 Nov: a woman tailor, a man lender) ------------


VOICES = [
    {"voice_id": "birbal", "labels": {"accent": "indian", "gender": "male"}},
    {"voice_id": "woman", "labels": {"accent": "indian", "gender": "female"}},
    {"voice_id": "man2", "labels": {"accent": "american", "gender": "male"}},
]


def test_person_voice_by_gender_never_birbals():
    assert tts_elevenlabs.pick_person_voice(VOICES, "female", avoid="birbal") == "woman"
    assert tts_elevenlabs.pick_person_voice(VOICES, "male", avoid="birbal") == "man2"


def test_gender_wins_over_avoiding_birbals_voice():
    # 29 Nov: the only woman's voice was Birbal's, so the woman tailor got a man's voice.
    voices = [{"voice_id": "birbal-woman", "labels": {"accent": "indian", "gender": "female"}},
              {"voice_id": "man", "labels": {"accent": "american", "gender": "male"}}]
    assert tts_elevenlabs.pick_person_voice(voices, "female", avoid="birbal-woman") == "birbal-woman"
    # No woman's voice at all: none, so the browser's woman's voice is used instead.
    assert tts_elevenlabs.pick_person_voice(voices[1:], "female", avoid=None) is None


def test_demo_line_is_spoken_in_the_womans_voice(eleven_env, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "birbal")
    seen = []

    def handler(request):
        seen.append(request.url.path)
        if request.url.path == "/v1/voices":
            return httpx.Response(200, json={"voices": VOICES})
        return httpx.Response(200, content=b"mp3")

    monkeypatch.setattr(tts_elevenlabs, "_new_client", lambda: fake_client(handler))
    client = TestClient(app)
    res = client.post("/api/demo-speech", json={"script": "6-tailoring-business-hinglish", "turn": 0})
    assert res.status_code == 200 and res.json()["gender"] == "female"
    audio = client.get("/api/tts", params={"id": res.json()["speak_id"]})
    assert audio.status_code == 200 and seen[-1] == "/v1/text-to-speech/woman/stream"
    lender = client.post("/api/demo-speech", json={"script": "6-tailoring-business-hinglish", "turn": 1})
    assert lender.json()["gender"] == "male"


def test_demo_speech_only_speaks_script_lines(eleven_env):
    client = TestClient(app)
    assert client.post("/api/demo-speech", json={"script": "nope", "turn": 0}).status_code == 404
    assert client.post("/api/demo-speech", json={"script": "6-tailoring-business-hinglish",
                                                  "turn": 99}).status_code == 404
    assert client.post("/api/demo-speech", json={"text": "say anything"}).status_code == 404
    assert client.post("/api/demo-speech", json={"script": "6-tailoring-business-hinglish", "turn": 0},
                       headers={"sec-fetch-site": "cross-site"}).status_code == 403


def test_demo_speech_needs_the_key():
    assert TestClient(app).post("/api/demo-speech", json={"script": "x", "turn": 0}).status_code == 503



def test_demo_speech_is_rate_limited_and_cannot_evict_whisper_tickets(eleven_env, monkeypatch):
    monkeypatch.setattr(main, "_demo_limiter", stt_wispr.RateLimiter(limit=3, window=60))
    monkeypatch.setattr(main, "_demo_tickets", tts_elevenlabs.SpeechTickets(max_tickets=2))
    whisper = main._speech_tickets.issue("Bolo 2 rupaye sainkda.", "hi-Latn")
    client = TestClient(app)
    codes = [client.post("/api/demo-speech", json={"script": "6-tailoring-business-hinglish",
                                                   "turn": 0}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert main._speech_tickets.redeem(whisper)[0] == "Bolo 2 rupaye sainkda."



def test_demo_voices_can_be_chosen(eleven_env, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_VOICE_FEMALE", "chosen-woman")
    monkeypatch.setattr(tts_elevenlabs, "_new_client", lambda: fake_client(lambda r: httpx.Response(200)))
    assert tts_elevenlabs.voice_for(tts_elevenlabs._new_client(), "female") == "chosen-woman"
