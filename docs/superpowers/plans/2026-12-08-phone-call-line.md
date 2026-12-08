# Birbal on a Phone Call Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A "Call my phone" button. Birbal calls an allowed phone through Twilio, hears the deal through the call, whispers into the earpiece, takes the borrower's keypad yes, and mirrors every card to the screen that pressed the button.

**Architecture:** `POST /api/call` places an outbound Twilio call whose inline TwiML opens a media stream to `/phone/stream`. On that socket a `PhoneCall` does the following:
- gates the μ-law audio by energy;
- streams phrases to ElevenLabs Scribe (server side, `ulaw_8000`, manual commit);
- feeds final text into the same conversation loop `/ws` uses, which this plan extracts into `converse(transport, session)`;
- speaks replies with ElevenLabs text to speech in `ulaw_8000`;
- mirrors messages to the owner's screens through `signing.notify`.

`PHONE_CALLS=on|off` is the master switch.

**Tech Stack:** FastAPI, httpx (Twilio REST and ElevenLabs text to speech), `websockets` 14.1 (server-side Scribe client), React + Tailwind. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-08-phone-call-line-design.md`

## Global Constraints

- `PHONE_CALLS` defaults to `off`. With `off`, `/api/call` and `/phone/stream` refuse everything, whatever else is set. `render.yaml` sets `off`.
- The feature is on only with all of these: `PHONE_CALLS=on`; `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_FROM_NUMBER`; a non-empty `PHONE_ALLOWED_NUMBERS`; `ELEVENLABS_API_KEY`, `ELEVENLABS_STT_MODEL` and `ELEVENLABS_MODEL`; and an https public base. Every value is read at call time, never at import.
- Defaults: `PHONE_DAILY_CALLS=5`, `PHONE_DAILY_MINUTES=30`, `PHONE_MAX_MINUTES=10`. The server hangs up after 3 minutes with no phrase. The ticket lives 120 s. There is one live call per owner. Limits are 3 calls per 10 minutes per owner and per address.
- Never store or log call audio or the phone number. With `LOG_TRANSCRIPTS=1` only, a number may appear as its last two digits. The number never reaches the AI, `/ws` or the database.
- Twilio recording stays off: never send `Record` or `<Record>`.
- Tests never call real services. Twilio, Scribe and text to speech are faked. Add every new env var to `tests/conftest.py` `PROVIDER_VARS`.
- Docker commands use `--env-file /dev/null`. Never touch the running container `birbal-app-1`.
- Commits are under the user's identity with no `Co-Authored-By` trailer.
- Copy follows CLAUDE.md: plain verbs, no apologies, never "legal contract".
- The existing suite passes unchanged at every task. `/ws` behaviour must not change.

## Review Focus

1. **Phone numbers typed in many shapes:** "98765 43210", "+91 98765-43210", "09876543210" and "919876543210" normalise to `+919876543210`. Letters, too short or too long give `None` (Task 1 test `test_normalise_number_shapes`).
2. **A double press of "Call my phone":** the second press gets 409 and Twilio is asked once (Task 2 test `test_second_press_while_calling_is_refused`).
3. **The user hangs up mid-answer:** no exception, the session is saved, the lock is released and the screen gets `call_ended` (Task 4 test `test_stop_mid_answer_saves_and_releases`).
4. **Bad frames:** frames before `start`, non-JSON text, bad base64 and unknown events are ignored without crashing (Task 4 test `test_bad_frames_are_ignored`).
5. **Keypad timing:** "1" pressed slowly (4 s apart) or mixed with other keys doesn't confirm (Task 5 test `test_slow_or_mixed_presses_do_not_confirm`).

---

### Task 1: The switch, the Twilio adapter and `/api/config`

**Files:**
- Create: `backend/adapters/phone_twilio.py`
- Create: `backend/phone.py` (settings and status only in this task)
- Modify: `backend/main.py` (`feature_config()` gets a `public_base`; `/api/config` takes `request`)
- Modify: `.env.example`, `docker-compose.yml`, `render.yaml`, `tests/conftest.py`
- Test: `tests/test_phone.py`

**Interfaces:**
- Produces, in `backend/adapters/phone_twilio.py`:
  - `class Unavailable(Exception)`
  - `configured() -> bool`: the three `TWILIO_*` vars are non-blank.
  - `normalise_number(raw: str) -> str | None`: E.164.
  - `twiml(stream_url: str, ticket: str) -> str`
  - `create_call(to: str, twiml_text: str, time_limit_s: int, client: httpx.Client | None = None) -> str`: returns the call SID.
  - `end_call(call_sid: str, client: httpx.Client | None = None) -> None`
  - `parse_frame(raw: str) -> dict | None`
  - `media_message(stream_sid: str, audio: bytes) -> str`
  - `mark_message(stream_sid: str, name: str) -> str`
- Produces, in `backend/phone.py`:
  - `@dataclass(frozen=True) class Settings: daily_calls: int; daily_minutes: int; max_minutes: int; quiet_hangup_s: int = 180; ticket_s: int = 120`
  - `settings() -> Settings`: reads env. A bad or blank value falls back to the default.
  - `allowed_numbers() -> set[str]`: the normalised `PHONE_ALLOWED_NUMBERS`, with bad entries dropped.
  - `status(public_base: str) -> dict`: `{"enabled": bool, "reason": str | None}`. The reasons, checked in this order, are `"turned off"`, `"key not set"`, `"voice key not set"`, `"no allowed numbers"` and `"needs public https address"`.
  - `stream_url(public_base: str) -> str`: `https://h` becomes `wss://h/phone/stream`.
- `feature_config(public_base: str = "") -> dict` gets the key `"phone": phone.status(public_base)`. `/api/config` passes `signing.public_base(request.headers, str(request.base_url))`.

- [ ] **Step 1: Write the failing tests**

```python
def test_normalise_number_shapes():
    for raw in ["9876543210", "98765 43210", "+91 98765-43210", "09876543210", "919876543210", "+919876543210"]:
        assert phone_twilio.normalise_number(raw) == "+919876543210"
    assert phone_twilio.normalise_number("+1 415 555 0100") == "+14155550100"
    for bad in ["", "abc", "12345", "+12345678901234567", "98765x43210"]:
        assert phone_twilio.normalise_number(bad) is None

def test_status_reasons_in_order(monkeypatch):
    # none set -> "turned off"; PHONE_CALLS=on -> "key not set"; + TWILIO_* -> "voice key not set";
    # + ELEVENLABS_* -> "no allowed numbers"; + PHONE_ALLOWED_NUMBERS -> with base "http://localhost:3000"
    # "needs public https address"; with "https://x.example" -> {"enabled": True, "reason": None}
    ...

def test_switch_off_wins_over_everything(monkeypatch):  # every other var set, PHONE_CALLS=off
    assert phone.status("https://x.example") == {"enabled": False, "reason": "turned off"}

def test_config_has_phone_and_no_secrets(client, monkeypatch):
    body = client.get("/api/config").json()
    assert body["phone"] == {"enabled": False, "reason": "turned off"}
    # with fake values set: no TWILIO_AUTH_TOKEN value, SID or allowed number appears in the response text

def test_twiml_has_stream_ticket_and_nothing_else():
    x = phone_twilio.twiml("wss://x.example/phone/stream", "T0k")
    assert '<Connect><Stream url="wss://x.example/phone/stream">' in x
    assert '<Parameter name="ticket" value="T0k"/>' in x and "Record" not in x
    # values are XML-escaped: a ticket containing '"<&' can't break out

def test_create_call_posts_form_with_basic_auth(monkeypatch):
    # httpx.MockTransport captures the request: POST .../2010-04-01/Accounts/{SID}/Calls.json,
    # form To, From (=TWILIO_FROM_NUMBER), Twiml, TimeLimit="600"; Basic auth SID:token; returns "CA123"
    # from {"sid": "CA123"}. HTTP 400 -> Unavailable, and the log line has the status only (no number).

def test_end_call_posts_status_completed(monkeypatch): ...  # POST Calls/CA123.json, Status=completed

def test_parse_frame_and_messages():
    assert phone_twilio.parse_frame('{"event":"media","media":{"payload":"AAA="}}')["event"] == "media"
    assert phone_twilio.parse_frame("not json") is None and phone_twilio.parse_frame('{"event":"x"}') is None
    assert json.loads(phone_twilio.media_message("MZ1", b"\xff\x7f")) == {
        "event": "media", "streamSid": "MZ1", "media": {"payload": base64.b64encode(b"\xff\x7f").decode()}}
    assert json.loads(phone_twilio.mark_message("MZ1", "w3")) == {"event": "mark", "streamSid": "MZ1", "mark": {"name": "w3"}}
```

- [ ] **Step 2: Run `docker compose --env-file /dev/null run --rm app pytest -q tests/test_phone.py` and check the tests fail on import**

- [ ] **Step 3: Implement the adapter and `phone.py` settings and status**

  `normalise_number`:
  - strip spaces, `-`, `(` and `)`;
  - 10 digits starting 6–9 get `+91` added;
  - `0` plus 10 digits becomes `+91` plus the 10 digits;
  - `91` plus 10 digits gets `+` added;
  - `+` followed by 8–15 digits is kept;
  - anything else gives `None`.

  `parse_frame` returns the parsed dict only for the events `connected`, `start`, `media`, `dtmf`, `mark` and `stop`. Twilio errors are logged as `HTTP <status>` only.

- [ ] **Step 4: Add the env vars**

  Add `PHONE_CALLS`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`, `PHONE_ALLOWED_NUMBERS`, `PHONE_DAILY_CALLS`, `PHONE_DAILY_MINUTES` and `PHONE_MAX_MINUTES` to:
  - `.env.example`, with placeholders and a comment that the live link keeps `PHONE_CALLS=off`;
  - `docker-compose.yml` `environment:`, as `${VAR:-}` (`PHONE_CALLS: ${PHONE_CALLS:-off}`);
  - `render.yaml`, with `PHONE_CALLS` value `off` and the others `sync: false`;
  - `PROVIDER_VARS` in `tests/conftest.py`.

- [ ] **Step 5: Run `tests/test_phone.py` and the whole suite. Expect PASS.**

- [ ] **Step 6: Commit**: `git commit -m "Phone line: PHONE_CALLS switch, Twilio adapter, /api/config phone status"`

---

### Task 2: `POST /api/call`, tickets and limits

**Files:**
- Modify: `backend/phone.py` (add `CallRegistry`, `CallRefused`, `CallTicket`)
- Modify: `backend/main.py` (route `/api/call`)
- Test: `tests/test_phone.py`

**Interfaces:**
- Consumes: Task 1's `phone.status`, `phone.settings`, `phone.allowed_numbers`, `phone.stream_url`, `phone_twilio.normalise_number`, `twiml`, `create_call` and `Unavailable`.
- Produces, in `backend/phone.py`:
  - `class CallRefused(Exception)`: `.reason` is one of `"call already on"`, `"daily calls used"` or `"daily minutes used"`.
  - `@dataclass class CallTicket: owner: str; lang: str; base: str; issued_at: float; call_sid: str = ""`
  - `class CallRegistry(clock=time.monotonic, today=<IST date fn>)`:
    - `issue(owner, lang, base) -> str`: raises `CallRefused`. Counts one daily call and holds the owner's lock.
    - `attach_sid(ticket, call_sid) -> None`
    - `redeem(ticket) -> CallTicket | None`: single use, expires after `settings().ticket_s`. After it, the call is "connected".
    - `cancel(ticket) -> str | None`: releases the lock of a ticket never redeemed and returns its owner. Used when Twilio refused the call, or by the expiry watch.
    - `live(owner) -> bool`: an issued ticket not yet expired, or a connected call not yet ended.
    - `ended(owner, seconds: float) -> None`: releases the lock and adds the seconds to today's total.
  - `calls = CallRegistry()` is the module instance that `main.py` and Task 4 use.
- `POST /api/call` with body `{"phone": str, "lang": str}`. Responses:
  - `200 {"status": "calling"}`
  - `503 {"error": <status reason>}`
  - `403 {"error": "no owner"}`, when there is no owner cookie or the request isn't same-origin
  - `400 {"error": "number not allowed"}`, for a bad or unlisted number, with the same message for both
  - `409 {"error": "call already on"}`
  - `429 {"error": "try again later" | "daily calls used" | "daily minutes used"}`
  - `502 {"error": "call failed"}`, when Twilio is unavailable. The ticket is cancelled.

  On 200 the route starts `asyncio.create_task(watch_unconnected(ticket))`. It sleeps `ticket_s`, and if `calls.cancel(ticket)` returns an owner, it calls `signing.notify(owner, {"type": "call_ended", "reason": "not_connected", "via": "phone"})`.

- [ ] **Step 1: Write the failing tests.** Twilio is faked by monkeypatching `phone_twilio.create_call`, which records its calls and returns `"CA1"`.

```python
def test_call_off_by_default(client): assert client.post("/api/call", json={"phone": "9876543210"}).status_code == 503
def test_call_needs_owner_cookie_and_same_origin(on_client): ...  # no cookie -> 403; Origin: https://evil.example -> 403
def test_unlisted_and_bad_numbers_get_same_400(on_client): ...  # "9999999999" and "abc" -> 400 "number not allowed", create_call not called
def test_call_places_twilio_call_with_stream_and_limit(on_client, fake_twilio):
    r = on_client.post("/api/call", json={"phone": "98765 43210", "lang": "hi-Latn"})
    assert r.json() == {"status": "calling"}
    to, twiml_text, limit = fake_twilio.calls[0]
    assert to == "+919876543210" and limit == 600 and "wss://x.example/phone/stream" in twiml_text
def test_second_press_while_calling_is_refused(on_client, fake_twilio):  # 409, len(fake_twilio.calls) == 1
def test_daily_calls_and_minutes_caps(monkeypatch): ...  # registry level: 5 issues/day then CallRefused("daily calls used");
    # ended(owner, 30*60) -> next issue refused "daily minutes used"; a new IST day resets both
def test_rate_limit_three_per_ten_minutes(on_client, fake_twilio): ...  # 4th within 600 s -> 429 "try again later"
def test_twilio_failure_cancels_ticket(on_client, monkeypatch): ...  # create_call raises Unavailable -> 502; live(owner) is False
def test_ticket_single_use_and_expiry(): ...  # redeem twice -> second None; after 121 s (fake clock) -> None; cancel returns owner
def test_unconnected_call_tells_the_screen(on_client, fake_twilio, monkeypatch):
    # ticket_s patched to 0.05: an open /ws screen of that owner receives {"type":"call_ended","reason":"not_connected","via":"phone"}
def test_number_never_logged(on_client, fake_twilio, caplog): assert "9876543210" not in caplog.text and "43210" not in caplog.text
```

  `on_client` is a fixture: `PHONE_CALLS=on`, fake `TWILIO_*` and `ELEVENLABS_*` values, `PHONE_ALLOWED_NUMBERS=+919876543210`, `PUBLIC_URL=https://x.example`, and a client that already has an owner cookie (`client.get("/")`).

- [ ] **Step 2: Run them and check they fail**
- [ ] **Step 3: Implement `CallRegistry` and the route.** The limiters are `stt_wispr.RateLimiter(limit=3, window=600, global_limit=None, evict_when_full=True)`, checked for the address first and then the owner. Log `obs.event("phone.call", placed=bool, reason=...)` with no number.
- [ ] **Step 4: Run `tests/test_phone.py` and the whole suite. Expect PASS.**
- [ ] **Step 5: Commit**: `git commit -m "Phone line: /api/call with allowed numbers, one call per owner, daily caps"`

---

### Task 3: Extract the conversation loop from `/ws`

**Files:**
- Modify: `backend/main.py` (`live_socket`, `stream_ask`)
- Test: `tests/test_live_session.py` (one new test). Every existing test stays unchanged.

**Interfaces:**
- Produces, in `backend/main.py`:
  - `class Transport(Protocol)`: `client_ip: str`, `async def receive(self) -> str | None` (`None` means closed; a binary frame comes through as `""`), and `async def send_json(self, message: dict) -> None`.
  - `class WebSocketTransport`: wraps a `WebSocket`. `client_ip` is `client_ip(websocket)`.
  - `async def converse(transport: Transport, session: dict, *, screen: bool) -> None`: the body of today's loop, moved here. It runs the reader task over `transport.receive()`, the inbox and backlog, `plan_group`, `handle_and_save`, `stream_ask`, `remember` and saving. With `screen=True` it registers with `signing.register` and handles pushes exactly as today. With `screen=False` it neither registers nor handles pushes.
  - `stream_ask(transport, session, text, msg_id, ai_only=False)` takes a `Transport` in place of `WebSocket`.
- `live_socket` keeps the origin check, accept, owner, `public_base`, `client_key` and the connect event, then calls `await converse(WebSocketTransport(websocket), session, screen=True)`.

- [ ] **Step 1: Write the failing test** `test_converse_with_a_fake_transport_answers_a_phrase`:
  - a `FakeTransport` whose `receive` returns `{"type":"hello","lang":"hi-Latn"}`, then `{"type":"utterance","text":"bees hazaar teen rupaye sainkda mahina","id":1}`, then `None`;
  - running `asyncio.run(main.converse(fake, main.new_session(None), screen=False))` leaves `fake.sent` with a `ready` message, then a `result` with `id == 1` and a whisper.
- [ ] **Step 2: Run it and check it fails** (`converse` is not defined).
- [ ] **Step 3: Move the code.** It's a pure move: the logic is untouched except for `websocket.` becoming `transport.` and the `screen` flag.
- [ ] **Step 4: Run the whole suite. Expect PASS with the same count as before plus 1.** The hang guard in `conftest.py` stays.
- [ ] **Step 5: Commit**: `git commit -m "Conversation loop shared: converse(transport, session) used by /ws"`

---

### Task 4: The call itself: `/phone/stream`

**Files:**
- Create: `backend/phone_call.py` (`PhoneCall`, `EnergyGate`, `ScribeLink`, `PhoneSpeaker`, `PhoneTransport`)
- Modify: `backend/adapters/tts_elevenlabs.py` (`open_stream(..., output_format: str = OUTPUT_FORMAT)`)
- Modify: `backend/main.py` (websocket route `/phone/stream`)
- Test: `tests/test_phone_call.py`

**Interfaces:**
- Consumes: `phone.calls` (`redeem`, `ended`), `phone.status`, `phone_twilio.parse_frame`, `media_message`, `mark_message` and `end_call`; `signing.notify`; `tts_elevenlabs.open_stream` and `audio_chunks`.
  - `phone_call.py` never imports `main`, which would be circular. The route hands it `main`'s pieces in a `Hooks` dataclass: `Hooks(converse, new_session, save_session, budget=_tts_budget)`.
- Produces, in `backend/phone_call.py`:
  - `class EnergyGate`:
    - `feed(frame: bytes) -> list[tuple[str, bytes]]`: events `("start", b"")`, `("audio", chunk)`, `("end", b"")` and `("cancel", b"")`.
    - `drop() -> None`: cancels a phrase in progress.
    - It's a port of `frontend/src/lib/mic.js` `onChunk`: 200 ms chunks (ten 20 ms μ-law frames), RMS on μ-law decoded to float (a 256-entry table, no `audioop`), speech when `rms > max(0.012, noise_floor * 2.5)`, `noise_floor` starting at 0.005 and updated `0.95 * f + 0.05 * v` on silence, 2 pre-roll chunks, end after 800 ms of silence or 15 s, and `cancel` when there was under 250 ms of speech.
  - `class ScribeLink(connect=<factory>)`: `async send(chunk: bytes)`, `async commit()` and `async close()`. Final texts arrive through the `on_final(text)` callback.
    - The connection is `wss://api.elevenlabs.io/v1/speech-to-text/realtime?model_id=<ELEVENLABS_STT_MODEL>&audio_format=ulaw_8000&commit_strategy=manual`, with the header `xi-api-key`.
    - Messages follow `frontend/src/lib/scribe_stt.js`: `{"message_type":"input_audio_chunk","audio_base_64":…,"commit":false,"sample_rate":8000}`, and the commit message has empty audio and `commit: true`. `committed_transcript` gives the final text.
    - It opens lazily on the first chunk, and reopens after the socket closes.
    - `connect` is injectable for tests.
  - `class PhoneSpeaker(send: Callable[[str], Awaitable[None]], stream_sid: str, synth=<factory>)`:
    - `say(text: str, lang: str) -> None` queues the text. A worker plays items one at a time: it spends `_tts_budget`, calls `synth(text, lang)` (default: `open_stream(..., output_format="ulaw_8000")` iterated in a thread), sends 160-byte `media_message`s, then a `mark_message` named `w<n>`.
    - `on_mark(name)` clears `speaking` 300 ms after the last mark.
    - `speaking: bool` is True from the first frame queued until then.
    - After two failures the voice is off for the rest of the call.
  - `class PhoneTransport(Transport)`:
    - `receive()` yields what the call queued: first `{"type":"hello","lang":<ticket lang>}`, then utterances `{"type":"utterance","text":…,"id":n}` and keypad confirms (Task 5), then `None` at the end.
    - `send_json(message)` speaks `message["whisper"]["speak"]` of a `result` and the `speak` of each `ask_sentence`.
    - It mirrors `result`, `ask_start`, `ask_sentence`, `ask_end` and `reset` to `signing.notify(owner, {**message, "via": "phone"})`. It never mirrors `ask_delta`, `ready` or `highlight`.
    - `client_ip` is `"phone"`.
  - `class PhoneCall(socket, ticket: CallTicket, stream_sid: str, call_sid: str, hooks: Hooks, clock=time.monotonic)`, with `async run()`:
    - a session from `new_session(owner)`, with `session["channel"] = "phone"` and `session["public_base"] = ticket.base`;
    - it runs `converse(transport, session, screen=False)` alongside the frame loop;
    - while `speaker.speaking`, frames go to `gate.drop()` and are not fed;
    - a quiet watch: no final phrase for `quiet_hangup_s` calls `end_call(call_sid)` in a thread;
    - it notifies screens `{"type":"call_started","via":"phone"}` at start;
    - on `stop` or close it saves the session, closes Scribe, calls `calls.ended(owner, seconds)` and notifies `{"type":"call_ended","reason":"ended","via":"phone"}`.
- `/phone/stream`:
  - accepts the socket; if `phone.status` isn't enabled, it closes with 1008;
  - waits up to 10 s for a `start` frame, then `calls.redeem(start.customParameters.ticket)`, and closes with 1008 if that gives `None`;
  - otherwise runs `PhoneCall(...).run()`.
  - Audio bytes exist only in memory and are never logged.

- [ ] **Step 1: Write the failing tests.** They use the FastAPI test client acting as Twilio on `/phone/stream`, a `FakeScribe` (records chunks and commits, and returns a scripted final text on each commit), and a `fake_synth` that yields `b"\x7f" * 480` for any text.

```python
def test_energy_gate_phrase_and_cough():  # 1 s of loud μ-law then 1 s of 0xFF silence -> start, audio…, end;
    # 100 ms loud then silence -> start, …, cancel
def test_stream_refuses_without_valid_ticket(on_env): ...  # no start in time / bad ticket / used ticket -> closed 1008
def test_stream_refused_when_switched_off(on_env, monkeypatch): ...  # PHONE_CALLS=off -> 1008 before reading frames
def test_phrase_is_answered_spoken_and_mirrored(on_env, fake_scribe, fake_synth):
    # screen /ws open for the owner; call sends start + loud frames + silence (FakeScribe final:
    # "bees hazaar teen rupaye sainkda mahina"); Twilio side receives media frames then a mark;
    # screen receives call_started, then a result with via == "phone" and a whisper with a headline
def test_unknown_period_asks_on_the_call(on_env, fake_scribe, fake_synth):
    # final "bees hazaar teen rupaye sainkda" -> the mirrored whisper is the ask_period question, no figure
def test_audio_while_speaking_is_dropped(on_env, fake_scribe, fake_synth): ...  # frames sent before the mark echo reach Scribe: none
def test_stop_mid_answer_saves_and_releases(on_env, fake_scribe, fake_synth):
    # stop right after the phrase: no exception; calls.live(owner) False; load_live(owner) has the deal; screen gets call_ended "ended"
def test_bad_frames_are_ignored(on_env): ...  # "x", '{"event":"media","media":{"payload":"!!"}}', unknown event -> socket stays open
def test_quiet_call_is_hung_up(on_env, monkeypatch): ...  # quiet_hangup_s=0.1 -> end_call called once with "CA1"
def test_voice_off_after_two_failures(on_env, fake_scribe): ...  # synth raises twice -> third phrase sends no media; screen still gets the result
def test_call_works_with_no_screen_open(on_env, fake_scribe, fake_synth): ...  # no /ws: answered and spoken, no error
def test_no_audio_or_number_in_logs(on_env, fake_scribe, fake_synth, caplog): ...  # no base64 payload text, no "9876543210"
```

- [ ] **Step 2: Run them and check they fail**
- [ ] **Step 3: Add `output_format` to `open_stream`.** The default stays `OUTPUT_FORMAT`, so the browser path is unchanged.
- [ ] **Step 4: Implement `phone_call.py` and the route**
- [ ] **Step 5: Run `tests/test_phone_call.py` and the whole suite. Expect PASS.**
- [ ] **Step 6: Commit**: `git commit -m "Phone line: /phone/stream hears the call, whispers back, mirrors to the screen"`

---

### Task 5: The keypad yes

**Files:**
- Modify: `backend/phone_call.py` (DTMF), `backend/main.py` (`handle_message` confirm)
- Modify: `backend/memory.py` (`handle(..., method="triple_tap")`, `_sign_by_tap`, the tap lines, share text)
- Modify: `backend/store.py` (`save_user_signed(..., method="triple_tap")`)
- Modify: `backend/whispers.py` (phone lines in 4 languages)
- Modify: `frontend/src/agreement.jsx`, `frontend/src/lib/i18n.js` (`agrByKeypad`)
- Test: `tests/test_phone_call.py`, `tests/test_signing_store.py`, `tests/test_memory.py`

**Interfaces:**
- `store.save_user_signed(deal_id, terms, readback, lang, kind="loan", *, salt, method="triple_tap")`: `method` is in `{"triple_tap", "keypad"}`, else `ValueError`.
- `memory.handle(..., method: str = "triple_tap")` passes it to `_sign_by_tap` and on to the store.
- `whispers.tap_line(key: str, lang: str, channel: str) -> tuple[str, str]`: for `key` in `{"ask_user", "tap_needed", "stale_version"}`, with `channel == "phone"`, it returns the `<key>_phone` template. Every use of those three keys in `memory.py` goes through it, with `session.get("channel", "screen")`.
- The share text uses `share_confirmed_keypad` when the receipt's user signature has `method == "keypad"`.
- `handle_message` `confirm` accepts `method == "keypad"` only when `session.get("channel") == "phone"`, and `triple_tap` only when it isn't. The note event says "…by pressing 1 three times on the call" for keypad.
- `PhoneCall` tracks DTMF: three `"1"` presses, each within 3 s of the previous, with any other digit resetting the count. It then queues `{"type":"confirm","who":"user","method":"keypad","fingerprint": <open read-back fingerprint or None>}`. The fingerprint comes from `memory.open_readback_card(session, get_store())["receipt"]["fingerprint"]` when there is a card.
- Exact copy for the new templates:

| key | hi-Latn | hi | en | bn |
|---|---|---|---|---|
| `ask_user_phone`, `tap_needed_phone` | Sahi hai toh 1 teen baar dabaiye. | सही है तो 1 तीन बार दबाइए। | If this is right, press 1 three times. | সব ঠিক থাকলে ১ তিন বার টিপুন। |
| `stale_version_phone` | Naya version: phir 1 teen baar dabaiye. | नया वर्ज़न: फिर 1 तीन बार दबाइए। | New version: press 1 three times again. | নতুন ভার্সন: আবার ১ তিন বার টিপুন। |
| `share_confirmed_keypad` | Udhaar lene wale ne phone par 1 teen baar dabakar pakka kiya. | उधार लेने वाले ने फ़ोन पर 1 तीन बार दबाकर पक्का किया। | The borrower confirmed by pressing 1 three times on a phone call. | ঋণ নেওয়া মানুষটি ফোনে ১ তিন বার টিপে পাকা করেছেন। |
| `agrByKeypad` (i18n.js) | Phone par 1 teen baar dabakar | फ़ोन पर 1 तीन बार दबाकर | By pressing 1 three times on a call | ফোনে ১ তিন বার টিপে |

- [ ] **Step 1: Write the failing tests**

```python
def test_save_user_signed_records_keypad_method(fresh_store): ...  # signatures(rid)[0]["method"] == "keypad"; method="voice" -> ValueError
def test_phone_readback_says_press_1(): ...  # session channel "phone": read-back card lines include "Sahi hai toh 1 teen baar dabaiye."
def test_keypad_confirm_refused_from_a_screen(): ...  # handle_message on a screen session with method "keypad" -> None, nothing saved
def test_three_presses_confirm_the_open_readback(on_env, fake_scribe, fake_synth):
    # phrases build a full deal + "deal pakki"; dtmf "1","1","1" within 3 s -> mirrored card event "receipt_user_signed";
    # store signature method "keypad"; share text contains "phone par 1 teen baar dabakar"
def test_slow_or_mixed_presses_do_not_confirm(on_env, fake_scribe, fake_synth): ...  # 1, (4 s), 1, 1 -> no confirm; 1,2,1,1 -> no confirm
def test_presses_after_terms_changed_are_stale(on_env, fake_scribe, fake_synth): ...  # change the amount after the read-back, then 1,1,1 -> "receipt_stale"
def test_presses_with_nothing_open_say_so(on_env, fake_scribe, fake_synth): ...  # -> "receipt_nothing_to_confirm"
```

  The DTMF timing uses an injectable clock on `PhoneCall`.

- [ ] **Step 2: Run them and check they fail**
- [ ] **Step 3: Implement the changes.** The agreement page shows `agrByKeypad` when `s.method === "keypad"`.
- [ ] **Step 4: Run the new tests and the whole suite. Expect PASS.**
- [ ] **Step 5: Commit**: `git commit -m "Phone line: the borrower's yes is 1 pressed three times, saved as keypad"`

---

### Task 6: The screen during a call, and the docs

**Files:**
- Modify: `backend/main.py` (`handle_and_save` guard)
- Modify: `backend/whispers.py` (`call_on` notice in 4 languages)
- Create: `frontend/src/components/CallPhone.jsx`
- Modify: `frontend/src/App.jsx`, `frontend/src/components/DemoPanel.jsx`, `frontend/src/components/Live.jsx` (`DetailsSheet`, `ListenDock`), `frontend/src/components/Cards.jsx`, `frontend/src/components/Deals.jsx`, `frontend/src/lib/i18n.js`
- Modify: `README.md`, `CLAUDE.md`
- Test: `tests/test_phone_call.py`

**Interfaces:**
- Server guard: in `handle_and_save`, when `phone.calls.live(session["owner"])` and `session.get("channel") != "phone"` and the type is in `{"utterance", "receipt", "confirm", "sign_qr", "ask", "reset", "lang"}`, it returns `{"type": "result", "id": msg.get("id"), "transcript": "", "highlights": [], "deal": public_deal(session["deal"]), "confidence": "call_on", "whisper": whispers.compose_notice("call_on", session["lang"]), "timings": {}, "server_ms": 0}` and saves nothing.
- `call_on` copy:
  - hi-Latn: "Phone call chal rahi hai. Call khatam hone par yahan se boliye."
  - hi: "फ़ोन कॉल चल रही है। कॉल ख़त्म होने पर यहाँ से बोलिए।"
  - en: "A phone call is on. Use this screen again when the call ends."
  - bn: "ফোন কল চলছে। কল শেষ হলে আবার এখান থেকে বলুন।"
- `send_pushed` in `converse` forwards a message with `via == "phone"` as is, with no `note_event`.
- `CallPhone({ lang, phone: config.phone, callState, onCall })`:
  - a `type="tel"` input prefilled `+91`, remembered in `localStorage["birbal.phone"]`;
  - a button "Mujhe call karo" / "Call my phone", 48 px tall;
  - a status line: calling, on call, not connected, or the server's error;
  - when `!phone.enabled`, it is disabled with the reason: "Phone calls are off on this server", "Twilio key not set", "Voice key not set", "No allowed numbers", or "Needs a public https address (PUBLIC_URL)".

  It's shown in `DemoPanel` and `DetailsSheet`.
- `App.jsx`:
  - `callState` is `"idle" | "calling" | "on"`;
  - a message with `via === "phone"` goes through `onResult` / `onAsk` with speaking skipped;
  - `call_started` sets `"on"`;
  - `call_ended` sets `"idle"` and reconnects `/ws` at once without the offline notice, showing "Call not connected" for `reason == "not_connected"`;
  - while `"on"`, the controls are disabled: the listen button, typed text, "Make receipt", the `TripleTap`, "Naya QR", New deal, the language picker and the My deals actions;
  - `ListenDock` shows "Phone par sun raha hoon" / "Listening on the phone".
- i18n keys in all 4 languages: `callMe`, `callPhoneLabel`, `callCalling`, `callOn`, `callNotConnected`, `callOff`, `callKeyNotSet`, `callVoiceKeyNotSet`, `callNoNumbers`, `callNeedsHttps`, `callPrivacy`.
  - `callPrivacy` (en): "On a call, the call audio goes through Twilio and the phone network to ElevenLabs to be turned into text, and ElevenLabs speaks Birbal's whispers. Birbal saves no audio and doesn't store your number. Twilio keeps call records (numbers, times, duration)."

- [ ] **Step 1: Write the failing tests**

```python
def test_screen_cannot_change_the_deal_during_a_call(on_env, fake_scribe, fake_synth):
    # while a call is live: screen /ws "reset" and an utterance get confidence "call_on"; load_live unchanged; after stop the screen works again
def test_mirrored_receipt_event_adds_no_note_to_the_screen(on_env, ...): ...  # screen session history unchanged
```

- [ ] **Step 2: Run them and check they fail. Then implement the server guard and run them again. Expect PASS.**
- [ ] **Step 3: Build the frontend pieces**, then run `docker compose --env-file /dev/null run --rm app sh -c "cd frontend && npm run build"`, or the Dockerfile build. Expect it to build with no errors.
- [ ] **Step 4: Take screenshots** at 390 px and 1440 px of the Demo panel with the call button (enabled and disabled) and of the Live screen during a call. Do this with a stubbed `/api/config` and fake `call_started` messages; no real call. Check them against CLAUDE.md "Quality floor".
- [ ] **Step 5: Update the docs.**
  - README: a section "Birbal on a phone call" after "Speech recognition and the whisper voice". It covers what it does, the trial limits (verified numbers, the trial notice and the key press), the env vars, running a tunnel and setting `PUBLIC_URL`, that the live link keeps it off, and the privacy statement above.
  - CLAUDE.md: the architecture line, the env vars, the privacy rule "Say plainly where speech goes" (add the call path), and the directory layout (`phone.py`, `phone_call.py`, `adapters/phone_twilio.py`).
- [ ] **Step 6: Run the whole suite. Expect PASS.**
- [ ] **Step 7: Commit**: `git commit -m "Phone line: call button, screen mirrors the call, docs"`

---

## Manual check for the user (real keys; not automated)

1. Verify your phone number in the Twilio console. Set `PHONE_CALLS=on`, the `TWILIO_*` values, `PHONE_ALLOWED_NUMBERS` and the ElevenLabs keys in `.env`.
2. Run a tunnel to port 3000 (for example `cloudflared tunnel --url http://localhost:3000`). Set `PUBLIC_URL` to its https address and run `docker compose up --build`.
3. Open the tunnel address and press "Call my phone". Answer, then press a key after the trial notice.
4. Have someone across a table say the moneylender lines. Check that the whisper comes through the earpiece and the cards appear on the screen. **This also answers whether the phone's microphone picks up the other person.**
5. Say "deal pakki" and press 1 three times. Check that the receipt shows "phone par 1 teen baar dabakar".
