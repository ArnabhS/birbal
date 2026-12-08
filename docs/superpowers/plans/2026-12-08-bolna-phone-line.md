# Bolna Phone Line Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** "Call my phone" rings the user's Indian mobile through Bolna, with our server as Bolna's Custom LLM, so Birbal writes every reply. Twilio stays selectable.

**Architecture:**
- A Bolna REST adapter places the call.
- A `BolnaCall` per live call runs the shared `converse` loop through a `PhoneTransport` subclass that routes each phrase's spoken text back to the HTTP request that asked.
- `/bolna/v1/chat/completions` speaks OpenAI's streaming chat format.

**Tech Stack:** FastAPI, httpx, asyncio; pytest with fakes only (never real Bolna or Twilio).

**Spec:** `docs/superpowers/specs/2026-12-08-bolna-phone-line-design.md`

## Global Constraints

- `PHONE_PROVIDER` is `bolna` by default, or `twilio`; the Twilio path keeps working unchanged.
- Bolna API: `POST https://api.bolna.ai/call`, Bearer `BOLNA_API_KEY`, JSON `{agent_id, recipient_phone_number, user_data: {ticket}}`, no `from_phone_number`.
- Our endpoint needs `Authorization: Bearer <BOLNA_LLM_KEY>`, compared with `hmac.compare_digest`; the webhook needs `?key=<BOLNA_LLM_KEY>`.
- Ticket in the system prompt: `call:<ticket>`. Keypad: `dtmf_number: 111` is the yes.
- Turn timeout: 25 s. The call ends after 180 s quiet, after `max_minutes`, or on a terminal webhook status.
- No words in logs unless `LOG_TRANSCRIPTS=1`, and never numbers or keys. Never a real network call in tests.
- Commits under the user's identity, with no Co-Authored-By trailer (user instruction).

## Review Focus

- Bolna retries a request, or sends one while the last is still streaming (the caller interrupts): each request gets only its own phrase's text, never another's.
- A request whose ticket is unknown or used up: a calm spoken line, no crash, no new call.
- The call never "ends" (no webhook, Bolna silent): the quiet timer frees the screen and counts the minutes.
- `stream: false`: one JSON reply with the whole text.
- A wrong or missing key: 401, and nothing is created.

---

### Task 1: Provider switch, Bolna adapter, status

**Files:**
- Create: `backend/adapters/phone_bolna.py`
- Modify: `backend/phone.py`
- Tests: `tests/test_phone_bolna.py`, `tests/test_phone.py`, `tests/conftest.py`

**Produces:**
- `phone.provider() -> "bolna" | "twilio"`
- `phone_bolna.configured() -> bool`
- `phone_bolna.create_call(to, ticket, client=None) -> str`: the execution id, or "".
- `phone_bolna.llm_key_ok(header) -> bool`
- `phone_bolna.Unavailable`
- Errors logged as status code plus Bolna's message with digits masked.

**Tests:**
- Status reasons in order for Bolna. Without ElevenLabs keys it is enabled.
- The request shape is checked with `httpx.MockTransport`: URL, Bearer, JSON body, no `from_phone_number`.
- A 4xx raises `Unavailable` and the log masks numbers.
- `llm_key_ok` refuses empty, wrong and missing values.

### Task 2: The call bridge and endpoints

**Files:**
- Create: `backend/phone_bolna_call.py`
- Modify: `backend/main.py`
- Test: `tests/test_phone_bolna.py`

**Produces:**
- `BolnaCall` (start, turn(text|None, digits) → async iterator of text pieces, end)
- `calls_by_ticket`
- Routes: `POST /bolna/v1/chat/completions`, `POST /bolna/events`
- `/api/call` dispatches by provider.
- `watch_unconnected` skips the hang-up for Bolna.

**Tests:**
- These run through the real `converse` loop with rules only (no AI key):
  - First request: `call_started` pushed, the spoken whisper for "bees hazaar teen rupaye sainkda" streamed in SSE chunks, ending in `[DONE]`.
  - `stream: false` returns JSON.
  - A second request on the same ticket uses the same session: the deal is kept.
- Key and ticket handling:
  - Wrong key: 401.
  - Unknown ticket: the call_over line.
- Keypad:
  - `dtmf_number: 111` with an open read-back saves a keypad signature.
  - Other digits say nothing.
- Ending:
  - The webhook's terminal status ends the call: `call_ended` pushed, minutes counted, screen unlocked.
  - The quiet timer ends the call (with a fake clock or a short setting).
  - The screen is locked while the call is live.

### Task 3: Copy, config, docs

**Files:**
- Modify:
  - `backend/whispers.py` (`*_phone` lines add "then #", plus a new `call_over` notice in 4 languages)
  - `frontend/src/lib/i18n.js` (privacy text names Bolna; "Phone key not set")
  - `.env.example`, `docker-compose.yml`, `README.md`, `CLAUDE.md`

**Steps:**
- Tests for the copy keys.
- Build the frontend.
- Full suite in a container with `--env-file /dev/null`.
