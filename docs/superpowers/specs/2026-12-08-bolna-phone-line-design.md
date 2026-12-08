# Phone line through Bolna: design

Draft, 8 Dec 2026. Approved in conversation the same day.

## Why

Twilio's free trial blocks both live audio streams (`<Stream>`) and our own call instructions, and every free telephony trial we checked (Twilio, Telnyx, SignalWire, Vapi) blocks calls to India. A free Bolna account placed a real call to the user's Indian mobile from Bolna's own +91 number. Bolna becomes the default phone provider; the Twilio path stays, selectable with `PHONE_PROVIDER=twilio`.

## Goals

- "Call my phone" rings the user's Indian mobile through Bolna. No number is bought, and there is no KYC.
- Bolna is only the ears and the mouth. It turns speech into text, sends each phrase to our server, and speaks our reply word for word. Its "Custom LLM" points at our server, so no outside model writes a reply or a number.
- The call runs the same conversation loop as the browser and the Twilio call: rules or the AI, cards, receipts, the screen mirroring the call, the screen locked while the call is on, and the limits on calls and minutes.

## Non-goals

- Removing or changing the Twilio path.
- Indian numbers of our own, KYC, Exotel.
- Turning off Bolna's recording. The user decided recordings are fine; the privacy copy says Bolna may record.

## Approaches considered

1. **Bolna with our server as its Custom LLM (chosen).** It is free, reaches India, and our server writes every reply.
2. **Telnyx or Twilio paid.** Calls to India need a paid account; Twilio needs $20 or more.
3. **Other agent platforms (Retell, Vapi, Smallest.ai, Exotel).** Free numbers are US-only, or the platform needs KYC.

## How it works

1. `POST /api/call` (unchanged checks: switch, owner, same origin, rate limits, allowed number, one live call, daily limits) issues a ticket. It then calls Bolna `POST https://api.bolna.ai/call` with `{agent_id, recipient_phone_number, user_data: {ticket}}` and Bearer `BOLNA_API_KEY`. `from_phone_number` is left out, so Bolna uses its default number. The `execution_id` from the response, if present, is kept as the call's id.
2. The Bolna agent's system prompt is `call:{ticket}`, which Bolna fills from `user_data`. Its Custom LLM base URL is `https://<PUBLIC_URL>/bolna/v1`, and its key is `BOLNA_LLM_KEY`.
3. `POST /bolna/v1/chat/completions` (OpenAI chat-completions shape):
   - The request needs `Authorization: Bearer <BOLNA_LLM_KEY>`, compared in constant time; anything else gets 401.
   - Our server finds the ticket in the system message (`call:<ticket>`). The first request redeems it, starts a `BolnaCall` and tells the screens `call_started`. Later requests find the live call by the same ticket. A missing, expired or unknown ticket gets one fixed spoken line, the `call_over` notice in the call's language, and nothing else.
   - The phrase is the user messages after the last assistant message, joined with spaces. A message `dtmf_number: <digits>` is the keypad: exactly `111` sends the borrower's yes (`confirm`, method `keypad`, carrying the fingerprint of the open read-back); any other digits are ignored.
   - The phrase goes into the call's transport with a new id. The reply streams back as OpenAI chunks (`text/event-stream`, ending with `data: [DONE]`), or as one JSON reply when `stream` is false. The reply is the spoken text of what the loop answered for that id: the `speak` of each `result` and each `ask_sentence`, in order. The turn ends at the result for that id, or at its `ask_end` when the AI answered. If nothing is said within 25 s, the reply ends with whatever was said so far; an empty reply means Birbal stays quiet.
4. A call ends on whichever comes first:
   - no request for `quiet_hangup_s` (180 s);
   - its length passes `max_minutes`;
   - Bolna's webhook reports a terminal status.

   On ending, the loop's answer in progress may finish, the deal is saved, the minutes are counted (`phone.calls.ended`), and the screens get `call_ended`. Bolna's own agent settings (maximum duration, hang-up after silence) end the phone call itself.
5. `POST /bolna/events?key=<BOLNA_LLM_KEY>` is the agent's webhook. It needs the key; the payload is read leniently. A terminal status (`completed`, `call-disconnected`, `no-answer`, `busy`, `failed`, `canceled`, `stopped`, `error`) for our execution id ends that call or releases its unredeemed ticket. Only field names and a known status are logged.
6. A ticket not redeemed within `ticket_s` (120 s) is released, and the screens get `call_ended` with `not_connected`, as on Twilio. Bolna has no documented hang-up API, so nothing is hung up.

## Settings

- `PHONE_PROVIDER`: `bolna` (default) or `twilio`.
- `BOLNA_API_KEY`, `BOLNA_AGENT_ID`, `BOLNA_LLM_KEY`.
- With Bolna, `phone.status()` needs the three Bolna settings ("key not set"), allowed numbers and a public https address. It does not need ElevenLabs keys; Bolna speaks.
- `.env.example`, `docker-compose.yml`, README and CLAUDE.md list the new settings.

## Copy

- The keypad lines on a call (`*_phone`, all four languages) say to press 1 three times, then `#`. On Twilio the `#` is harmless: the third 1 has already confirmed.
- The call privacy text names Bolna. Call audio goes through Bolna and the phone network to be turned into text, Bolna speaks Birbal's replies, and Bolna may keep recordings and call records under its own policy. Birbal itself saves no audio. "Twilio key not set" becomes "Phone key not set".

## Left to the builder

The shape of Bolna's requests is known only from its docs. On the first real call, the log shows only field names (`bolna.request`), never words, so the parser can be adjusted.
