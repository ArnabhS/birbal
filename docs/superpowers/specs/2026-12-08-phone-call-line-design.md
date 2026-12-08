# Birbal on a phone call: design

Status: draft for review, 8 Dec 2026.

## Intent

Many people in villages still use keypad phones, and data connections there are weak. Birbal today needs a smartphone with a browser and a working data connection. A phone call works on any phone with voice signal.

For now this is for the demo. A button in the web app makes Birbal call a phone. Whoever answers holds the phone during the deal: Birbal hears the conversation through the call and whispers into the earpiece. The screen that pressed the button shows the same cards as they happen, so the demo video shows both the call and the screen.

## Goals

- A "Call my phone" button. Birbal calls the number typed next to it from a Twilio number, and the call is a live Birbal session. That covers the whisper, the ask card, the counter-offer, the receipt read-back, balance and claims, the AI path with a key and the rules without one.
- It works on a keypad phone. On the Twilio trial, the person answering hears Twilio's trial notice and must press a key before Birbal starts. After the account is upgraded, answering is all it takes.
- The borrower's final yes on a receipt is a key pressed three times on the keypad, the phone version of the triple tap.
- The screen that started the call shows the call's cards live, and doesn't speak them (the phone does).
- With the keys unset, the button shows "key not set" and nothing breaks (hackathon rule 3).

## Non-goals (this round)

- An Indian number, Exotel, or missed-call callback. That is the production route later. The code keeps the call provider behind a thin layer so it can be swapped.
- Calls the user places to Birbal (inbound).
- The lender signing by SMS. The lender still signs with the QR on the screen when one is open.
- Demo scripts played over the call.
- Barge-in. Birbal never cuts its own audio when it hears speech.

## Anti-goals (would make this a failure even if it works)

- Calling any number a visitor types. On the live link that is toll fraud and a harassment tool. Only allowed numbers are called.
- Storing or logging call audio or the phone number.
- Spending the Twilio trial credit or the ElevenLabs credits through repeated presses or long forgotten calls.
- Changing how `/ws` behaves for the browser (its tests must still pass unchanged).

## Constraints

- Twilio free trial: calls go only to numbers verified in the Twilio account (up to 5), each call starts with Twilio's trial notice, and there is about $15 of credit. India outbound is about $0.05 a minute, plus $0.0044 a minute for the media stream.
- Twilio must reach our server over `wss://`, so the server needs a public https address. On the live link that is the Render URL. Locally the team runs a tunnel (for example cloudflared or ngrok) and sets `PUBLIC_URL`. Without a usable public https base the button says why it can't call.
- Speech on the call: ElevenLabs Scribe realtime with `audio_format=ulaw_8000` (Twilio's own format, no conversion). Birbal's voice: ElevenLabs text to speech with `output_format=ulaw_8000`. Both use the existing `ELEVENLABS_API_KEY`, so the call line needs that key too. Credits are shared with the browser, so call speech counts against `ELEVENLABS_DAILY_CHARS`.
- No real keys in automated tests or checks. Twilio, Scribe and the voice are all mocked. The user tests live.
- Rules from CLAUDE.md all apply: numbers only from what was heard or our code, ask when unsure, facts not advice, no audio stored, plain statements of where speech goes.

## Approaches considered

1. **Birbal calls the phone, through our own connection to Twilio's media stream (picked).** The browser button asks the server to place the call through Twilio's REST API. Twilio streams the call audio to a new WebSocket on our server. We send it to Scribe, feed finished phrases into the same conversation code `/ws` uses, and stream Birbal's voice back into the call. Receiving a call is free in India and needs nothing on the SIM, so it works on any keypad phone.
2. **The user dials a Twilio US number.** It's the same connection, but every caller pays international rates and needs international calling switched on. That's no good for the people we target.
3. **Pipecat framework, or Twilio ConversationRelay.** Pipecat has ready Twilio and Exotel connectors but brings its own speech-and-reply pipeline that duplicates our agent and rules. ConversationRelay ($0.07 a minute) does speech both ways and sends us text, which fits our text protocol, but Hindi support is unconfirmed and we lose control of the voice and timing.

The user picked 1 with a button to start the call, and an Indian number out of scope (8 Dec 2026).

## Design

### Flow

```
Browser "Call my phone" --POST /api/call {phone}--> server
  server checks: feature on, number allowed, limits --> Twilio REST: create call
     (TwiML: <Connect><Stream url="wss://<base>/phone/stream"> + a one-time ticket)
Phone rings, user answers (Twilio trial notice plays first)
Twilio --wss /phone/stream--> server: start {ticket, callSid, streamSid}, media (μ-law, 20 ms), dtmf, stop
  server --wss--> ElevenLabs Scribe (ulaw_8000, VAD commit) --> final phrase text
  phrase --> the same conversation code as /ws (rules or AI, receipt flow, deal memory)
  every message it would send to a browser:
     - spoken parts (whisper `speak`, AI `ask_sentence`) --> ElevenLabs TTS ulaw_8000 --> media frames back to Twilio
     - the whole message --> the starting owner's open screens (marked `via: "phone"`)
Call ends (hang-up, time limit, stop) --> session saved, screens told `call_ended`
```

### Starting the call: `POST /api/call`

- Same-origin only, owner cookie required. Body: `{phone, lang}`. `lang` is the picker's value, `auto` allowed.
- The number is normalised to E.164 (+91 assumed for a 10-digit Indian mobile). It is called only if it is in `PHONE_ALLOWED_NUMBERS` (a comma list of E.164 numbers). Empty means no number is allowed, and the button says so. On the trial these are the numbers verified in Twilio.
- Limits:
  - 3 calls per 10 minutes per owner and per address.
  - `PHONE_DAILY_CALLS` per day for the whole server (default 5).
  - `PHONE_DAILY_MINUTES` of call time per day for the whole server (default 30), counted from the media stream's start to its end.
  - One live call per owner at a time.
  - Each call is capped at `PHONE_MAX_MINUTES` (default 10) through Twilio's `TimeLimit`.
  - The server hangs up after 3 minutes with no phrase heard. It ends the call through Twilio's REST API, so a forgotten call doesn't run on.
  - At the defaults, the worst case is about 30 minutes a day: roughly $1.60 of trial credit, and 30 minutes of speech-to-text.
- The server creates a one-time ticket (random, 2 minutes, in memory). It is bound to the owner, the language and the screen's public base. The ticket goes in the TwiML as a `<Parameter>`, so the media WebSocket can prove it belongs to that press.
- Twilio is called with `httpx` and Basic auth (account SID and auth token): no Twilio SDK. The TwiML is passed inline (`Twiml` parameter), so Twilio needs no webhook of ours to start the call.
- Response: `{status: "calling"}`, or a calm reason: key not set, number not allowed, limit reached, no public address, call already on.
- The number is never stored or logged. Logs show only the last two digits, and only with `LOG_TRANSCRIPTS=1`. It never reaches the AI or `/ws`. The browser may remember it in its own storage for the next press. That's my call, so the demo doesn't need retyping.

### The media WebSocket: `/phone/stream`

- Twilio's first messages are `connected`, then `start` with `customParameters.ticket`, `streamSid` and `callSid`. A missing, expired or used ticket closes the socket. The ticket is used up on first use.
- The session is `new_session(owner)`, which restores the live deal (`live_sessions`, 6 hours), so a deal started on screen continues on the call. The session's `lang` and `public_base` come from the ticket.
- Audio is gated before Scribe:
  - A simple energy gate on the μ-law frames, like the browser's phrase detection in `mic.js`, forwards speech plus a short tail. Long silence isn't streamed, so it doesn't spend speech-to-text time.
  - While Birbal is speaking, and for 300 ms after the last `mark`, call audio is dropped, as the browser does. Birbal's own voice coming back through the phone's mic can't become a "heard" phrase with Birbal's numbers in it. The lender's words during a whisper are lost, the same trade-off as in the browser. This is my call.
- `media` frames that pass the gate (base64 μ-law) are forwarded to one server-side Scribe realtime connection (`model_id` from `ELEVENLABS_STT_MODEL`, `audio_format=ulaw_8000`, `commit_strategy=vad`). Partial text isn't used. Each final text becomes an utterance message, exactly as the browser would send it. If Scribe closes after a quiet spell, the next audio reopens it.
- `dtmf` frames: three presses of `1` within 3 seconds of each other, while a receipt read-back is open, is the borrower's final yes. It goes through the same path as the browser's triple tap (`tap_user`, with the open read-back's fingerprint, so a changed deal is still refused as stale). Any other key does nothing. On the phone, the read-back says "Sahi hai toh 1 teen baar dabaiye" instead of "teen baar tap kariye". It's a phone variant of the same strings in each Tier 1 language.
- The borrower's keypad yes is saved with signature method `keypad`, a new value next to `triple_tap` and `qr_link`. The share text and agreement page say it plainly: "phone par 1 teen baar dabakar pakka kiya", with an English line underneath. This is my call: recording it as a screen tap would be inaccurate.
- A call that never connects (no answer, busy, declined, or the trial key never pressed) is detected by its ticket expiring unused after 2 minutes. That releases the one-call lock and tells the screen `{type: "call_ended", reason: "not_connected"}`. No status webhook, so no new public endpoint to secure. This is my call.
- `stop` or socket close ends the call: the session is saved, Scribe is closed, and the screens get `{type: "call_ended"}`.
- Audio is only held in memory while it is forwarded. It is never written to disk or logs. Twilio recording stays off.

### Sharing the conversation code with `/ws`

- The body of `live_socket` (the reader, inbox, grouping, `handle_and_save`, `stream_ask`, pushes) moves into one function that takes a small transport: receive the next client message, send a JSON message. `/ws` passes the browser socket, unchanged in behaviour. The phone passes a transport whose receive gives Scribe's final phrases and DTMF taps, and whose send speaks and mirrors.
- `/ws` tests must pass untouched. They're the check that the move changed nothing.
- The phone transport's send:
  - Speaks the `speak` text of a `result` whisper, and each `ask_sentence`, in order. Speech goes into a queue played one after another. It never overlaps and is never cut off. A `mark` after each item tells us when Twilio finished playing it.
  - Mirrors every message to the owner's open screens through the existing per-owner push (`signing.register` / `notify`, generalised or a sibling channel), with `via: "phone"` added.
- Voice failure (ElevenLabs error, daily budget spent): that item isn't spoken, the screen still shows the card, and the failure is logged (event only). After two failures in a call, the voice is off for the rest of that call, as in the browser.

### The screen during a call

- The Demo panel and the Live screen's details sheet get a phone field (`+91` prefilled) and a "Call my phone" / "Mujhe call karo" button. While a call is on, the listen dock shows "Phone par sun raha hoon" (listening on the phone). The browser mic is off and its start button disabled, so two inputs never feed one deal.
- Messages with `via: "phone"` are shown like the screen's own (transcript, cards, deal sheet, receipt with its QR) but never spoken by the browser.
- During a call, the screen is a viewer of the call's session. This is my call: the call must work with no screen open, so it owns the deal.
  - Every control that changes or saves the deal is disabled until `call_ended`: the mic, typed text, "Make receipt", the triple tap, "Naya QR", New deal, the language picker and the My deals actions.
  - The server enforces the same rule. While an owner has a live call, that owner's `/ws` sessions answer any deal-changing message with a calm "call is on" notice and save nothing. So a stale screen copy can never overwrite what the call saved.
  - The QR mirrored from the call stays scannable, because signing is checked on the server by token and fingerprint.
- On `call_ended` the screen reconnects `/ws`, so it picks up the deal as the call left it.
- The receipt's QR on the screen still works for the lender during the call.

### Config and environment

`/api/config` gets `phone: {enabled, reason}`. The reason is one of `turned off`, `key not set`, `no allowed numbers`, `needs public https address`, or `voice key not set`. New variables, added to `.env.example`, `docker-compose.yml` (empty defaults) and `render.yaml`:

- `PHONE_CALLS`: `on` or `off` (default `off`). The master switch. With `off`, the button shows "Phone calls are off on this server", and `/api/call` and `/phone/stream` refuse everything, whatever else is set. `render.yaml` sets `off`, so the live link never rings anyone. The team sets `on` locally (or on Render only while recording) (decided by the user, 8 Dec 2026).
- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`
- `PHONE_ALLOWED_NUMBERS` (comma list, E.164)
- `PHONE_DAILY_CALLS` (default 5), `PHONE_DAILY_MINUTES` (default 30), `PHONE_MAX_MINUTES` (default 10)

The feature is on only when `PHONE_CALLS=on`, the three Twilio values, at least one allowed number, `ELEVENLABS_API_KEY` with `ELEVENLABS_STT_MODEL` and `ELEVENLABS_MODEL`, and a usable public https base are all present. Everything is read at call time, never at import.

### Privacy statements to add

README, CLAUDE.md and the in-app details sheet:
- On a call, the call audio goes through Twilio, the phone carrier, and on to ElevenLabs to be turned into text.
- Birbal's whispers are spoken by ElevenLabs.
- Birbal saves no audio, and Twilio recording is off.
- Twilio keeps call records (numbers, times, duration) under its own policy.
- Birbal doesn't store the phone number.

### Testing (all mocked)

- `/api/call`: key not set, number not allowed, limits, one call per owner, TwiML contents (stream URL, ticket, time limit), the Twilio request made through an `httpx.MockTransport`.
- `/phone/stream` driven by the FastAPI test client acting as Twilio, with a fake Scribe:
  - The ticket checks.
  - A phrase gives a whisper that is spoken (fake TTS bytes come back as media frames) and mirrored to an open screen.
  - Unknown period gives the ask, never a number.
  - Three `1` presses confirm an open read-back. A stale one is refused.
  - `stop` saves and tells the screen.
  - No audio or number appears in logs.
- The existing suite passes unchanged.
- A manual check for the user with real keys: the steps to run a tunnel, set `PUBLIC_URL`, verify a number in Twilio, call, and talk from across a table. This is also the test of whether a phone's microphone picks up the other person well enough (the main risk below).

## Risks

- **The other person may not come through.** Phones suppress voices other than the holder's. If the lender across the table is too faint, Scribe hears only the borrower. The user's first live test answers this. If it fails, the options are speaker mode at low volume (the lender then hears Birbal), or a cheap wired earphone with an in-line mic placed between the two people.
- Phone audio is 8 kHz, so Scribe accuracy on Hindi and Bengali will be lower than in the browser.
- The trial notice adds a few seconds at the start of every call, and the person answering must press a key before Birbal starts.
- Latency target stays under 2 seconds from end of phrase to start of whisper. Scribe's VAD commit and the voice's first audio are the main costs.

## Left to the builder

- Module layout: for example `backend/adapters/phone_twilio.py` for the REST call, TwiML and frame format; `backend/phone.py` for the call session, Scribe link, speech queue and DTMF; and the transport refactor in `main.py`.
- Whether the server-side Scribe connection uses `websockets` (already pinned) or `httpx` plus another client. No new dependency unless needed.
- Frame sizes and pacing for audio sent to Twilio.
- How the per-owner push is generalised for call messages.
