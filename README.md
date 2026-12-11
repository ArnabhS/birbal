# Birbal

> *Akbar had Birbal. Now you have one in your ear.*

Many people in India borrow on a spoken promise, and nobody tells them what it really costs. Birbal is a voice coach for spoken loan deals. While a deal is being talked through, it listens, whispers the real cost ("36% saal"), suggests what to say back, and asks a question when it isn't sure. Afterwards it keeps a spoken receipt of the deal and a record of the repayments. ("In your ear" is the plan: today it runs in a browser; see *Private whisper* below.)

Built for **India Runs on Voice**, the Scaler x Wispr Flow voice AI hackathon.

## Why Birbal

Nobody tells the borrower the real cost while the deal is being spoken. Birbal does, in a whisper, at that moment.

- **Whispers the real yearly cost** and the line to say back ("Bolo 2 rupaye sainkda").
- **Asks when unsure** ("mahine ka ya saal ka?"). It never guesses a rate.
- **The maths is fixed code, not AI.** Every number comes from `backend/calculator.py`.
- **A spoken receipt** both people hear: the borrower confirms with three taps, and the lender signs on their own phone by scanning a QR code. It carries a SHA-256 fingerprint, and Birbal checks a claim like "3 rupaye bola tha" against what was agreed.

**Private whisper.** The whisper is meant for one earbud, so only the borrower hears it. Today it starts with a tap on the page. *Next:* start it with an earbud double-tap (needs a native app, not built yet).

## The hidden cost

"Teen rupaye sainkda" sounds small. It is **36% a year**.

On the same ₹20,000 loan, for one year:

| Lender | Interest |
|---|---|
| Moneylender, 3 rupaye sainkda a month (36% a year) | ₹7,200 |
| Bank (Kisan Credit Card), 7% a year | ₹1,400 |

That is ₹5,800 a year more than the bank rate. One counter-offer, from 3 to 2 rupees per 100 a month, saves ₹2,400 a year. And with no receipt and no record, a later "you owe more" can't be checked.

*Simple annual interest, the same maths the app uses. The 7% is the Kisan Credit Card rate (see "Assumptions in the maths").*

## Who it's for

**The user:** a small farmer or street vendor who takes a loan on a spoken term, in Hindi, Bengali or Hinglish. It costs them ₹0 and needs no account.

**Who might pay:** self-help group federations, debt-focused NGOs, CSR programmes and banks' financial-literacy budgets. This is unproven; a pilot would test it.

**First niche:** street vendors and small farmers around Kolkata, reached through one self-help group or vendor union.

## Run it

```sh
docker compose up
```

Then open **http://localhost:3000** in Chrome. No keys and no `.env` file are needed; the first build takes a minute or two.

**The lender signs on their own phone** by scanning the QR on the receipt. A phone can't open your laptop's `localhost`, so for that step set `PUBLIC_URL` to the laptop's address on your Wi-Fi (for example `PUBLIC_URL=http://192.168.1.20:3000` in `.env`), or use the live link. To try the lender's side on one computer, open the link in a private window or a second browser profile: the browser that made the receipt can't sign as the lender.

**Try it in 60 seconds:** open the app, press *Moneylender loan* in the demo panel and watch Birbal ask, then show **36% saal**. No key or mic needed.
<!-- TODO: add the live Render link here once it is final -->

## Speech recognition and the whisper voice

Birbal picks the best speech engine it has a key for, and always falls back to the next:

1. **ElevenLabs Scribe** (set `ELEVENLABS_API_KEY`, free plan, non-commercial use; the key needs *Speech to Text* access). Streams your speech to ElevenLabs as you talk, shows the words as they come, and gives the final text about a tenth of a second after you pause. Detects Hindi, Bengali, English and more by itself.
2. **The browser's own speech recognition** (no key, Chrome or Edge). The language picker sets what it listens for.

**Wispr Flow:** a direct Wispr API path is built (`WISPR_API_KEY`, first in line when set), but it is written against Wispr's documentation and a mock and has **not been tested with a live key**, because its API needs an approved account. Birbal has not been tested with the Wispr Flow desktop app either.

The whisper is spoken by **ElevenLabs** when `ELEVENLABS_API_KEY` is set (free plan, non-commercial use; it shares the monthly credits with Scribe, so spoken characters are capped per day: Birbal's whispers by `ELEVENLABS_DAILY_CHARS`, the demo people's lines separately by `ELEVENLABS_DEMO_DAILY_CHARS`, so playing demos never uses up Birbal's voice), otherwise by the browser's own voice. If ElevenLabs fails twice (for example when the month's free credits run out), Birbal switches to the browser voice. Without `ELEVENLABS_VOICE_ID`, it picks one of your account's voices, preferring one labelled Indian or Hindi.

The status line shows what's live: *ElevenLabs Scribe* or *browser*, and the voice. Without keys: *Browser speech: add an ElevenLabs key for better Hindi, Hinglish and Bengali accuracy*. Keys stay on the server; the browser never sees them.

## Birbal on a phone call

Press **Call my phone** (in the Demo panel or in Details) and Birbal rings your phone. You answer, put the phone between you and the other person, and talk as you would. Birbal hears the conversation through the phone's microphone, whispers into the phone's earpiece, and mirrors the cards (the real cost, the question to ask, the receipt with its QR) on the screen, which stays quiet and only watches. Saying "deal pakki" starts the receipt as usual; on a call the borrower's yes is the key **1 pressed three times** (the receipt records it as "phone par 1 teen baar dabakar"), because a spoken "haan" saves nothing. While a call is on, the screen's controls that change the deal are disabled, and the server refuses them too, so the call alone owns the deal. When the call ends, the screen reconnects and shows the deal as the call left it.

Birbal places the call through **Bolna** (bolna.ai) by default. Bolna rings your phone from its own Indian number, turns what is said into text, and speaks Birbal's replies; our server is the Bolna agent's "Custom LLM", so every word Birbal says, and every number, comes from Birbal's own code. On a call through Bolna the borrower's yes is **1 1 1 then #** (Bolna collects keys until #). Twilio is still available with `PHONE_PROVIDER=twilio` (a paid Twilio account: its free trial blocks the call audio stream Birbal needs).

**Set it up with Bolna** (never needed for `docker compose up`; with none of this set the button says why it is off):

1. Bolna must reach your server over https, so run a tunnel to port 3000 (for example `cloudflared tunnel --url http://localhost:3000`) and set `PUBLIC_URL` to its https address.
2. In Bolna's dashboard, create one agent:
   - LLM: **Custom LLM** (OpenAI-compatible), base URL `https://<PUBLIC_URL>/bolna/v1`, API key: any long random string (the same value goes in `BOLNA_LLM_KEY`).
   - System prompt: `call:{ticket}`. Nothing else: no AI reads it, our server only reads the ticket.
   - A short welcome line (Bolna says it when you answer), a Hindi or Hinglish transcriber and voice, keypad (DTMF) on, filler words off, post-call summary off, maximum call length 10 minutes, hang up after about 3 minutes of silence.
   - Webhook (optional, ends the call on our side at once): `https://<PUBLIC_URL>/bolna/events?key=<BOLNA_WEBHOOK_KEY>`, a second random string of its own (never the LLM key: a webhook address can leak; the server log shows it as `key=<key>`).
3. In `.env`: `PHONE_CALLS=on`, `BOLNA_API_KEY` (Bolna dashboard, API keys), `BOLNA_AGENT_ID`, `BOLNA_LLM_KEY`, optionally `BOLNA_WEBHOOK_KEY`, `PHONE_ALLOWED_NUMBERS` (comma list, with country code, for example `+919876543210`). Optional limits: `PHONE_DAILY_CALLS` (5), `PHONE_DAILY_MINUTES` (30), `PHONE_MAX_MINUTES` (10). Then `docker compose up --build`.
4. Open the tunnel address and press **Call my phone**.

**With Twilio instead** (`PHONE_PROVIDER=twilio`): `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`, the ElevenLabs keys and models (`ELEVENLABS_API_KEY`, `ELEVENLABS_STT_MODEL`, `ELEVENLABS_MODEL`), allow the destination country in Twilio's geo permissions, and the same `PUBLIC_URL` tunnel. Birbal then hears the call itself through ElevenLabs Scribe and speaks with the ElevenLabs voice; the yes is 1 pressed three times.

**The live link keeps phone calls off** (`PHONE_CALLS=off` in `render.yaml`), so it never rings anyone. Turn it on only on your own machine, or on Render only while recording.

**Where the call goes.** Through Bolna, the call audio goes through Bolna and the phone network; Bolna turns it into text and speaks Birbal's replies, and may keep call recordings and call records (numbers, times, duration) under its own policy. Through Twilio, the call audio goes through Twilio and the phone network to ElevenLabs to be turned into text, ElevenLabs speaks Birbal's whispers, Twilio recording is off, and Twilio keeps call records. Either way Birbal itself saves no audio. The number you type is not stored on our server; this browser remembers it on this device (`localStorage`) so you don't retype it. With an AI key set, the words heard on the call go to the AI like any other phrase (never audio).

## Earbuds (optional, Android Chrome)

With Bluetooth earbuds connected, open **Details** (or tap the chip on the main screen) and press **Turn on** once. Then:

- **Double-tap** your earbud to start listening; double-tap again to stop.
- **Triple-tap** to say "haan" when Birbal reads the receipt back (the same as the three taps on screen; a changed read-back is refused).
- A single tap does nothing.

Every action is answered with a short tone. If your earbuds use different gestures, press **Learn double-tap** and **Learn triple-tap** in Details. Keep the screen on: Birbal holds it awake while earbud control is on. To work, Birbal plays a silent sound that it makes itself, so Android sends your earbud taps to the page. Nothing is recorded, and the mic opens only when you double-tap or press the ear button. Design notes: [docs/EARBUD_CONTROL.md](docs/EARBUD_CONTROL.md).

## Android app (optional)

`android/` holds a native Android app (Kotlin + Jetpack Compose) that talks to the same backend, with real earbud media buttons. It is separate from `docker compose up`; see [android/README.md](android/README.md).

## AI (optional)

With an AI key in `.env`, an AI agent hears every phrase and decides what it needs: save the terms, work out a cost, keep the receipt and payments, answer a question, or stay quiet. Without a key, Birbal uses fast offline rules instead, and it falls back to them whenever the AI is unavailable.

```sh
GROQ_API_KEY=...         # free tier at console.groq.com
GEMINI_API_KEY=...       # tried first; free tier at aistudio.google.com
OPENROUTER_API_KEY=...   # last backup; free models at openrouter.ai
```

The models default to free-tier models that support tool calling: `gemini-3.5-flash-lite` on Gemini, `openai/gpt-oss-120b` on Groq and `google/gemma-4-31b-it:free` on OpenRouter. Avoid `openrouter/free`: it picks a different free model per request, and in testing some took 6–20 s per phrase. Change them with `GEMINI_MODEL`, `GROQ_MODEL` and `OPENROUTER_MODEL`. Free tiers have low rate limits: OpenRouter's free models allow 20 requests a minute and 50 a day (1,000 a day after a one-time credit purchase of about $10); Groq's free plan about 30 requests and 8,000 tokens a minute. Each phrase is usually one model call. When Gemini fails or is slow, Groq answers instead, then OpenRouter, then the rules.

The AI never computes a number: its tools call Birbal's calculator and show the same cards as the rules (the real cost, the question to ask, the receipt). For a what-if, or a deal that is not a loan, its `calculate` tool writes a formula over numbers that were heard; Birbal's code evaluates it and shows the formula on a card.

By default only loans are saved. To let the AI also record other money deals (an investment, a partnership, credit from a supplier), set `MONEY_KINDS=all` and an AI key. Without a key the offline rules handle loans only. It stays silent on small talk and on anything already on screen, which also saves tokens. When it does speak, its answer **streams word by word** onto the screen, and each sentence is spoken as soon as it is complete. If Gemini doesn't start answering within `LLM_TIMEOUT_SECONDS` (default 4), hits a rate limit or errors, the same phrase goes to Groq, then OpenRouter; if all fail, the rules answer. The rules read only loans, so for a deal of another kind Birbal says plainly that it can't work this out right now and to try again in a moment. The `calculate` tool stays on with `MONEY_KINDS=loan`, for what-ifs about a loan: `MONEY_KINDS` decides only which deals are saved.

Where the AI refers to a result, it writes a placeholder such as `{interest}`, and the server fills in the number from the calculator as the answer streams.

### Web search (optional)

With `TAVILY_API_KEY` set (Tavily's free plan: 1,000 searches a month; `TAVILY_DAILY_SEARCHES`, default 100, caps a day), the AI can look up what it can't know: a rate today ("USD to INR exchange rate today") or what a term means ("what is a SAFE note"). Only the AI's search query goes to Tavily: never audio. Birbal removes numbers, amounts in words, emails and links written the usual way, phone numbers and the names it has recorded, and the AI is told never to search for people or the user's details. The query is at most 120 characters, and the deal's terms and every number, years too, are removed from it. A number from a web result counts only when the AI quotes the exact words of a result Birbal's code fetched in that phrase, and the quote holds the number (a year-like number such as 2000 counts only with a currency before it, "₹2,000", or a % or a currency word after it, "2,000 rupees"); the card then says "From the web" and shows the quote, the site and the date. After a search, the AI can only calculate or answer for the rest of that phrase: it can't save terms, notes or receipts, so nothing a web page says can change your deal, and a result worked out after a search is saved under its name only, never words the AI wrote. Results are cached for an hour, in memory.

## Try it (about two minutes)

No microphone needed for steps 1 to 4. On a laptop, **Try a demo** is open beside the app.

1. **Play "Moneylender loan" (Hinglish).** The lender offers *"Bees hazaar le lo, teen rupaye sainkda."* The period isn't said, so Birbal doesn't guess: the card turns yellow and asks **"Poochho: mahine ka ya saal ka?"** When the lender answers *"mahine ka"*, you see and hear **36% saal**, the lender's rate against the 7% bank rate, ₹7,200 interest over the year against about ₹1,400 at the bank, and the line to say back: *"Bolo 2 rupaye sainkda."*
2. **Play "Spoken receipt and repayments".** Birbal announces the record, reads the terms back, and asks you to confirm by tapping the screen three times (a spoken "haan" does not confirm). Then two payments are logged (one confirmed by the lender), "Kitna baaki hai?" gets the balance, and when the lender claims *"3 rupaye bola tha"*, Birbal shows their 3/100 against the receipt's 2/100 and reads the receipt back from its date.
3. **Open the agreement.** After the three taps, the receipt card has **Open agreement**: a page made to print or save as a PDF, with the terms, the real cost from the calculator, who signed and a link to check this version.
4. **Open My deals.** Each deal is a passbook page with lender-confirmed stamps, and *your repayment record* shows receipts, payments, how many the lender confirmed, the on-time rate and the total repaid.
5. **Speak yourself.** Press **Sunna shuru karein**, pick your language, and say a deal, for example *"Bees hazaar le lo, teen rupaye sainkda mahina."* The latency counter shows the time from the end of your phrase to the start of the whisper.

Also in the demo panel: a farmer's loan from a village moneylender (Hinglish: 36% a year, bargained down to 24%, then the spoken receipt), a gold loan for school fees (18%, down to 15%), a woman tailor's home business loan (weekly instalments, 115% a year, down to 61%), and the spoken receipt and repayments in Bengali. Each script says who is a woman and who is a man, and with ElevenLabs they speak in a woman's and a man's voice from your account (`ELEVENLABS_VOICE_FEMALE` / `ELEVENLABS_VOICE_MALE` pick them exactly). These four loan demos are always answered by Birbal's built-in rules, even with an AI key, so they play the same every time and use no AI quota; live speech uses the AI. Three more demos are for deals that are not loans: a founder and an investor (ten lakh for ten percent; the founder asks whether that is pre- or post-money, and once the investor says post-money the AI can work out what the deal implies with its `calculate` tool), a dealer's "zero percent" EMI on a phone (₹62,000 paid for a ₹58,000 phone) and a shopkeeper's udhaar with a late charge (2% a month, 24% a year). Only the AI can run these: with an AI key and `MONEY_KINDS=all` their lines go to the AI like live speech, and what is sent is the same as for any AI phrase (see *Privacy* below). Because the AI answers them, the exact wording and figures can vary between runs. Without a key the panel marks them "needs an AI key"; with a key but `MONEY_KINDS` not `all` it says they are turned off on this server; either way they don't play. Receipts are for loans only for now. **Reset demo data** restores the sample deals.

## What is real and what is simulated

| | |
|---|---|
| **Real** | Speech to text (browser or ElevenLabs Scribe), the parser, the calculator, the spoken receipt and its SHA-256 fingerprint, and the deals and payments saved in the database. |
| **Scripted** | The demo conversations and the sample lender lines. They are played through the same pipeline as live speech. The loan demos are always answered by the built-in rules, so they play the same every time, with or without keys. The three non-loan demos are answered by the AI (they need an AI key and `MONEY_KINDS=all`), so their answers can vary. |
| **Not done yet** | Automatic speaker separation, a test of the direct Wispr API with a live key, and a field study. There is no measured accuracy on recorded real speech yet: the tests below check the rules on written phrases, and [docs/EVAL_RESULTS.md](docs/EVAL_RESULTS.md) has a 20-phrase typed-text check. |
| **Free-tier limits** | The AI path depends on free quotas. When they run out or a provider is down, loans fall back to Birbal's built-in rules, and the loan demos are unaffected. Deals that aren't loans, and the three non-loan demos, show "Birbal can't work this out right now" until the quota resets. |

**Tested with people.** Tested informally by 4 people (two friends, a team member and a family member) in English, Hindi, Hinglish and Bengali. It found a loop bug, missing language detection and UI bugs, all since fixed. These were not scored; the scored results so far are in [docs/EVAL_RESULTS.md](docs/EVAL_RESULTS.md).

**Two people, one microphone.** Birbal does not identify speakers yet. It hears one stream of speech and does not know whether the lender or you said a line. When a line is unclear, it asks instead of guessing. Automatic speaker separation is the next step.

## What Birbal will and won't do

- **Maths is fixed code.** Every number comes from `backend/calculator.py`, never from an AI model.
- **It asks when unsure.** A missing or ambiguous term (per month or per year?) or an implausible one becomes a question for you to ask the lender, never a guess.
- **Facts, not advice.** It states the real cost and comparisons and suggests what to ask for. It never says "accept" or "reject".
- **The receipt is a record of what both people agreed**: read back aloud, confirmed by the borrower's three taps and signed by the lender on their own phone, with a SHA-256 fingerprint and WhatsApp share links.

## Next: hands-free, in your ear

Today it starts with a tap. Next, a double-tap on your earbud starts it, so the whisper stays private and your hands stay free.

Today's app is a demo of the engine: it needs a browser, a microphone and a screen, and the cards (the real cost, the question to ask, the receipt) are on the screen as well as spoken. The intended use is a private whisper in an earbud, started hands-free with a double-tap, so you don't have to look at a phone during a deal. Most people already own earbuds.

The whisper is ordinary audio, so it plays wherever the device's sound is routed, but we have not tested it through earbuds.

**Also planned, not built:** an optional setting that runs a web search alongside the deal and shows other lending options, such as a bank or self-help group scheme, if there are any. It would be off unless the user turns it on. Two rules would carry over: Birbal would show what it found as information, never as advice to accept or reject, and every rate or amount would be shown as found on a named source, not as a figure from Birbal's calculator. Because it sends text to a search service, the Privacy section would be updated before it ships.

What is built today towards this: the spoken whisper, a receipt both people hear and the borrower confirms, saved deals and payments, and *your repayment record*.

## Privacy

- **In short:** audio is never saved. Without keys, the only thing sent to an outside service is your speech, to be turned into text; what was heard goes to this app's own server, not to an AI.
- **Birbal never saves audio.** Speech is sent to the speech service only to be turned into text: ElevenLabs Scribe (your browser streams each phrase straight to ElevenLabs; see ElevenLabs' privacy policy for how long they keep it), Wispr Flow, or without keys the browser's own recognition service (Google's, in Chrome).
- **On a phone call** (off unless you set it up, always off on the live link), the call audio goes through Twilio and the phone network to ElevenLabs to be turned into text, and ElevenLabs speaks Birbal's whispers. Birbal saves no audio and doesn't store your number on our server (this browser remembers it on this device so you don't retype it); with an AI key set, the words heard on the call go to the AI like any other phrase; Twilio keeps call records (numbers, times, duration) under its own policy.
- **Recording a deal (Android app only)** is off unless you switch it on for that deal, and works only while ElevenLabs Scribe is listening. Birbal first says aloud that it is recording. The recording is kept in the phone's memory; you choose to save it to your phone, share it (for example on WhatsApp, as a document) or delete it. It is never sent to our server: the server keeps only its fingerprint (a SHA-256 of the file) and its length with the deal, so you can later check that a file is the one recorded. Scribe still hears the same speech to turn it into text. The fingerprint shows a file is unchanged; it is not legal proof.
- **With an ElevenLabs key**, the text of each whisper (not your speech) is sent to ElevenLabs to be spoken. Turn off "use my data for training" in your ElevenLabs settings.
- **With an AI key set**, the text of every phrase Birbal hears, the recent conversation, the deal terms heard so far and the AI's own notes are sent to Gemini (or Groq, then OpenRouter, as backups). Never audio. On Gemini's free tier, Google may use what is sent to improve its products. The AI's notes (a few short lines about the deal, no names) are kept on the server for the deal in progress and deleted on *New deal* or after an hour without a change.
- **With a Tavily key**, the AI may search the web for a general fact. Only the AI's search query goes to Tavily: never audio. Birbal removes numbers, amounts in words, emails and links written the usual way, phone numbers and the names it has recorded, and the AI is told never to search for people or the user's details. The query is not logged unless `LOG_TRANSCRIPTS=1`.
- **Deals, receipts and payments are saved in the app's database on the server**, tied to your browser by a cookie, so visitors to a shared link only see their own deals. Nothing is shared with banks. The deal you are in the middle of (its terms, not your words) is kept there for 6 hours, so reloading the page doesn't lose it; *New deal* clears it.
- **When the lender signs a receipt from the QR on their own phone**, the first name they type (needed only to say yes) and the phone number, if they give one, are saved with that receipt in the same database on our server. The number is not checked, never logged and never sent to the AI, and *Reset demo data* deletes it with your deals. The borrower's screen is told only that the lender signed or said no. The QR link works once, for 2 minutes.
- **The agreement page** is a record of what both people agreed (never a legal contract). Anyone with its link can open it: it shows the terms, the cost, the lender's first name and when each side signed, never the lender's number. *Send to lender* and *Send to someone you trust* open WhatsApp with the receipt text and that link; you pick the contact in WhatsApp, and Birbal stores no contact. The **check page** (`/check/<fingerprint>`) shows only the version number, who has signed and the date since which it is unchanged: no names, numbers or terms.
- Logs record each request's steps and timings, never keys or audio. What was said is logged only with `LOG_TRANSCRIPTS=1`, meant for local debugging and never for the live link.

## How it works

One container: a FastAPI app serving a React + Tailwind frontend and a WebSocket API.

```
Browser: ElevenLabs Scribe (or browser speech) -> transcript -> WebSocket /ws
         whisper text -> ElevenLabs voice (or the browser voice)
FastAPI, with an AI key: ReAct agent (Gemini, then Groq, then OpenRouter), streamed; tools do the maths
         and show the cards: record_terms, calculate, deal_book
FastAPI, without one (or when the AI fails): LangGraph graph of plain Python nodes
  normalize -> detect_intent --(receipt, payment, balance, claim)--> deal_memory
                             --(live)--> extract_terms -> merge -> confidence_gate
                                           -> compute -> whisper   (sure)
                                           -> question             (unsure)
SQLite: deals, versioned receipts, payments
```

- **Parser** (`backend/parser/`): rules for Hinglish, Hindi, English and Bengali, including number words (*bees hazaar*, *dedh lakh*, *saade teen*), Devanagari and Bengali digits, and rate phrases (*teen rupaye sainkda*, *dedh percent mahina*).
- **Whispers** (`backend/whispers.py`): templates in each language, with Indian digit grouping (₹1,20,000) and amounts spoken the Indian way ("1 lakh 20 hazaar rupaye").

## Assumptions in the maths

- A monthly rate is multiplied by 12 for the yearly rate (simple, not compounded).
- The bank comparison uses **7% a year**, the Kisan Credit Card rate under the Modified Interest Subvention Scheme for 2025-26 (RBI circular RBI/2025-26/193).
- For instalment loans, the effective yearly rate is solved from the payment schedule and compounded per instalment period.
- **Balance:** simple interest accrues once a month, on each monthly anniversary of the deal, on the principal still owed. Each payment clears accrued interest first, then principal.
- Money is rounded to whole rupees when shown or spoken.

## Languages

The language picker starts on **Auto**: Birbal replies in the language each phrase is spoken in (a Bengali phrase gets a Bengali whisper), and the screen follows. Pick a language to fix it. Hinglish, Hindi, English and Bengali work offline with rules. Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi and Urdu work through the AI; without an AI key the app says so.

## Live link (Render, free)

The live link runs the same Dockerfile as `docker compose up`, built from this repo by Render.

1. On Render: **New > Blueprint**, pick this repo. `render.yaml` creates one free Docker web service.
2. In the service's **Environment**, set the keys you use (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `ELEVENLABS_API_KEY`) and `KEEPALIVE_URL` = `https://<your-service>.onrender.com/api/health`. Model names, `LOG_TRANSCRIPTS=0` and `TRUSTED_PROXY_HOPS=1` (rate limits use the address Render's proxy appended, which a visitor can't fake) come from `render.yaml`.
3. Keep it awake: Render's free plan sleeps after 15 minutes without traffic. The app calls its own `KEEPALIVE_URL` every 10 minutes, and an external pinger wakes it if it ever sleeps: on [cron-job.org](https://cron-job.org) (free), a **GET** of the same URL every 5 minutes. `/api/health` also answers HEAD, which many pingers send.
4. Check from a phone on mobile data: the page loads over https, the mic works, and *Try a demo* plays.

Render's free plan has no disk, so saved deals reset when the service restarts; the demo deals reload by themselves. Free instance hours (750 a month) are shared by all free services in a Render workspace.

## Tests

```sh
docker compose run --rm app pytest -q
```

583 tests (the count `pytest --collect-only` reports): 50+ phrases per language for the parser, hand-checked calculator values, the live graph (an unknown period always asks, never shows a number), every sample conversation, deal memory and the API.

## Following a request

`docker compose logs -f app` shows one line per step, tagged with a session id (`s=`) and the phrase number (`u=`): the phrase arriving, the graph's decision (sure, unsure and what's missing, memory, or AI), the AI's provider, first output, tools and fallback, the ElevenLabs speech token and voice, each with timings. Set `LOG_TRANSCRIPTS=1` in `.env` to see the words too (local only).

In the browser, open the app with `?debug` (or run `localStorage.setItem("birbal.debug", "1")` in the console) to see each phrase's journey and a one-line breakdown: speech to text, Birbal, voice start, total.

## Developing the UI

Run `docker compose up` for the backend, then in `frontend/`: `npm install` and `npm run dev` (hot reload on http://localhost:5173, forwarding the API to port 3000).

## Credits

Fonts: Baloo 2, Baloo Da 2, Hind and Hind Siliguri, under the SIL Open Font License (`frontend/public/fonts/OFL.txt`). Sample deals use fictional first names.
