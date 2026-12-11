# CLAUDE.md: Birbal prototype

Birbal is a voice coach for spoken loan deals in India. While the deal is happening, it whispers the real cost, suggests what to say back, and asks a question when it is unsure. Afterwards it keeps a spoken record of the deal and its repayments. Built for the Scaler x Wispr Flow voice AI hackathon, Round 2. Submission deadline: 30 Nov 2026, 11:59 pm IST.

The product spec is in the team's PRD doc. This file is for building the prototype.

## Hard rules from the hackathon (a build that breaks any of these is rejected)

1. `docker compose up` from a fresh clone starts the whole app. No manual steps.
2. The app is served on **port 3000** (`ports: - "3000:3000"`). Opening it shows our main screen, not a default server page.
3. **The app starts and the main screen works with no API keys and no `.env` file.** Every keyed feature shows a "key not set" label instead of failing.
4. Ship a `.env.example` listing **every** environment variable the code reads, with placeholder values only. Never commit real keys.
5. The repo is public, and stays public until Round 3 ends if we are shortlisted (at least until Round 2 results otherwise). All code is written during the hackathon, 300+ lines of our own (we will be well over).
6. Users give input by voice. Typing exists only as a fallback for judges without a mic.
7. Live link (optional bonus): a public URL with **no login**, serving the **same build as the repo**, over `https` (the browser blocks the mic on plain `http`), and reachable throughout evaluation. Hosted on Render's free plan from `render.yaml` (decided 29 Nov 2026), kept awake by the app pinging its own `KEEPALIVE_URL` every 10 minutes plus an external GET pinger every 5; `/api/health` answers GET and HEAD; `TRUSTED_PROXY_HOPS=1` so rate limits use the X-Forwarded-For entry Render's proxy appended (never the leftmost, which a visitor can write).

Round 3 continues this same idea, so build clean foundations rather than demo-only hacks.

Before every push, run the clean-machine check (`scripts/clean_check.sh`, below).

### Docker and startup: how each organiser check is met

| Organiser check | How we meet it |
|---|---|
| Repo is public | Public from the first push. No private submodules, no assets fetched from private URLs. |
| `docker-compose.yml` starts the app with one command | One service, built from our `Dockerfile`. `docker compose up` builds the image on first run; no other command. |
| A port in `docker-compose.yml` shows our app | `ports: - "3000:3000"`; uvicorn binds `0.0.0.0:3000`; `/` serves our main screen, never a framework default page. |
| Starts and shows the main screen with no secret keys | Every key is read with a default of empty. Code paths that need a key check first and return "key not set". No key is read at import time. |
| `.env.example` with placeholders; starts with no `.env` | The compose file must **not** use a plain `env_file: .env` (Compose fails when the file is missing). Pass variables through `environment:` with empty defaults, as in `docker-compose.yml`. |
| About 300+ lines of our own code, not a template | Written from scratch: no starter template repos, no generated scaffolds committed wholesale. Commit small and often during the hackathon so the history shows the work. |

Compose reads a `.env` file automatically for `${...}` substitution when one exists, and ignores it when it doesn't, so `docker-compose.yml` works both ways.

Dockerfile rules:

- Two stages: `node:20.18.1-slim` runs `npm ci` and `npm run build` for the frontend, then `python:3.12-slim` (multi-architecture, so it runs on Intel and Apple Silicon machines) runs the app and serves `frontend/dist`. No GPU, no model downloads at build or start.
- Pin every dependency so a new release can't break the judges' build: `requirements.txt` (full lock; top-level in `requirements.in`) and `frontend/package-lock.json` (exact versions in `package.json`).
- Create `/data` in the image, and have the code also default `DB_PATH` when unset.
- Fonts, demo scripts and seed data are committed to the repo and copied in. Nothing is downloaded at runtime except optional provider calls.
- `CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "3000"]`.
- The app is ready within about 10 seconds of the container starting.

`scripts/clean_check.sh` (run before every push and before submitting):

1. Clone the public repo URL into a temporary folder (not your working copy), with no `.env`.
2. `docker compose up --build -d`, then wait for the healthcheck.
3. `curl -s localhost:3000` returns our page (check for the app title), and `/api/config` shows every key as not set.
4. Run `pytest` inside the container.
5. Open http://localhost:3000 in Chrome, click "play sample conversation", hear a whisper; open My deals and see the seed deals.
6. Repeat steps 2–5 with a `.env` holding real keys, to check ElevenLabs and the AI path (the user runs this; never spend their credits on automated checks).
7. `docker compose down -v`.

### Submission checklist (submit is final once verified)

- [ ] Repo public; clean-machine check passes with and without `WISPR_API_KEY`
- [ ] YouTube video, public or unlisted, 3:00 or shorter (Vimeo and Google Drive links are rejected)
- [ ] Deck as PDF, 30 pages or fewer, 10 MB or less; key points written as text, because only text is read
- [ ] Live link checked from a phone on mobile data, no login
- [ ] One team member submits. Links are checked within about a minute of Submit; a failure returns it to draft with an email, so submit early enough to fix and resubmit. An unsubmitted draft is auto-submitted at the deadline.

## Product rules the code must enforce

- **Numbers come from what was heard, from our code, or word for word from a web result our code fetched (source shown).** An AI model may extract terms and write a formula over numbers that were heard; `formula.py` or `calculator.py` computes every number, and the formula is shown. The AI never states a number it worked out itself.
- **Ask when unsure.** If a required term is missing, ambiguous (per month or per year?) or implausible, the output is a question for the user to ask the other side (the lender, in a loan), never a guess.
- **Facts, not advice.** Whispers give the real cost, comparisons and questions. Never "accept", "reject", "don't take this loan". One exception, decided by the team on 29 Nov 2026: at 15% a month (180% a year) or more, when the lender won't come down ("kam nahi karega", "nahi maan raha"), Birbal says plainly to avoid the loan if possible and to ask a bank or a self-help group (`too_high`, `graph.caution_for`). A second exception, decided by the user on 8 Dec 2026: when the person asks Birbal directly whether to take the deal, the AI may give a short suggestion from the facts (the cost from tools; with `TAVILY_API_KEY`, today's rates and any government scheme that may suit them, such as a Pradhan Mantri Yojana, offered only as an option) in two short sentences, and always ends by saying the decision is theirs (`SUGGEST_LINE`). Never unprompted. Before a web search runs, Birbal says a general wait line in the reply language, with no fixed time ("Zara rukiye, main search karke abhi batata hoon.", `searching`), once per phrase; it isn't part of the answer and never mutes it.
- **No audio stored on our server.** The server never receives or stores audio; never write audio to disk or logs. Store only extracted terms, payments and, for a recorded deal, the recording's fingerprint. One exception on the phone, decided by the user on 11 Dec 2026: in the Android app, with the person's "Yeh deal record karein" switch on (Scribe listening only), the conversation is held in the phone's memory as AAC (16 kHz mono, at most an hour) from the same microphone stream Scribe hears. Birbal first says it is recording (`notice`; muted, the screen asks the person to say so themselves). When listening stops, the person chooses: save it to the phone (Android's file picker), share it (a copy in the app's cache, removed on New deal and at the next start), or delete it; otherwise it is gone when the app closes, and New deal asks before dropping it. The deal keeps only the recording's SHA-256 and length (`/ws` `recording`, set once), so My deals, the agreement page and the check page can say a recording fingerprint is on file, and My deals can check a file against it. Never call the recording legal proof. Earbud control (`frontend/src/lib/earbud.js`) plays a silent sound the page generates in memory, so Android sends earbud taps to the page; it records nothing.
- **Say plainly where speech goes.** Every speech engine we use (ElevenLabs Scribe, Wispr Flow, the browser's recognition, Android's speech recognition in the Android app, which also uses Scribe when the server has the key) sends audio to a cloud service to turn it into text; with ElevenLabs, whisper text (not the user's speech) goes to ElevenLabs. On a phone call (`PHONE_CALLS=on`, never on the live link) through Bolna (the default, decided 8 Dec 2026) the call audio goes through Bolna and the phone network, Bolna turns it into text and speaks Birbal's replies, and Bolna may keep recordings and call records under its own policy (accepted by the user); through Twilio (`PHONE_PROVIDER=twilio`) it goes through Twilio and the phone network to ElevenLabs to be turned into text, and ElevenLabs speaks Birbal's whispers, Twilio recording off. Either way Birbal saves no audio, Birbal doesn't store the user's number on our server (the browser remembers it on this device), with an AI key set the words heard on the call go to the AI like any other phrase (never audio), and the phone provider keeps call records (numbers, times, duration) under its own policy. Never claim audio stays on the phone or is not uploaded: a deal recording on Android stays on the phone, but Scribe still hears the same speech to turn it into text. The accurate claim: Birbal never saves audio; speech is sent to the speech service only to be turned into text. Check Wispr Flow's data policy before saying anything more specific (in the deck, README or UI).
- **Say plainly what goes to the AI.** With an AI key set, the text of every phrase Birbal hears, the last few turns of the conversation and the deal terms heard so far are sent to Gemini (or Groq, then OpenRouter, as backups). Never audio. On Gemini's free tier Google may use what is sent to improve its products: say so in the README. The counterparty's name is never recorded through the AI.
- **Say plainly what goes to Tavily.** Only the AI's search query goes to Tavily: never audio. Birbal removes numbers, amounts in words, emails and links written the usual way, phone numbers and the names it has recorded, and the AI is told never to search for people or the user's details. Never claim more (code can't recognise every name). With `TAVILY_API_KEY` set, the AI's `web_search` query is cut to 500 characters, then cleaned in this order (NFKC for the contact pass, then NFC; compared casefolded): emails, @handles, links (any `word.tld/path` too) and phone-like digit runs; the counterparty, `other_side`, text-valued terms and the names and labels of terms holding a value (whole words), the counterparty's name in another script (a consonant skeleton: "Ramesh" = "रमेश" = "রমেশ"), a word with an honorific ("Suresh ji", "Kamal bhai", "রমেশ দা", "Rameshji", "Sureshbhai", "Hetalben"), and a title with the name after it ("Mr Sharma", "Mr Ramesh Sharma"); every Unicode number run, years too; Tier 1 number and scale words removed ("bees hazaar", "twenty thousand", "হাজার"); spaces collapsed; the names removed again ("Ramesh2000"); at most 120 characters. The query is logged only with `LOG_TRANSCRIPTS=1`.
- **Say plainly where deals are stored.** Deals, receipts and payments are saved in the app's database on our server, tied to one browser by a cookie. Never say they are kept on the device. The deal being heard right now (its terms, not the words) is also saved there for 6 hours (`live_sessions`), so a reload or reconnect keeps it. The AI sees the last 12 turns of the conversation, held in memory for that connection only, never saved. With an AI key, the AI's own short notes about the deal (its `remember` tool, `backend/notes.py`) are saved as one Markdown file per browser in `/data/notes/`: at most 20 lines, no names or personal details, deleted on New deal and after 1 hour without a change. A result worked out from a web number also stores its source (site, URL up to 300 characters, date and the quoted snippet words) with the deal's results.
- **Listening is user-started.** No listening until the user presses start, or double-taps their earbuds after turning earbud control on. Turning it on only plays a silent sound; the mic opens at the user's gesture, never before.
- **Latency target:** under 2 seconds from end of phrase to start of whisper. The rules path makes no network calls; the AI path streams so the first words arrive fast.

## Architecture

One container: a Python FastAPI app that serves the static frontend and a WebSocket API.

```
Browser (Chrome)
  - Speech to text, chosen at startup from /api/config:
      1. Wispr Flow (primary): streams mic audio over Wispr's WebSocket API using a
         short-lived client token from our backend; used whenever WISPR_API_KEY is set
      2. Web Speech API (fallback): no key, so `docker compose up` works for judges
    Both pass the language chosen in the picker. The UI shows which engine is live.
  - speechSynthesis: speaks whispers
  - "play sample conversation" buttons and a text box feed the same pipeline
  - latency counter
        |  WebSocket /ws  (JSON: transcript chunks in, whispers out)
        |  Phone line (optional): POST /api/call rings the user's phone through Bolna (default) or
        |  Twilio. Bolna: its agent's Custom LLM is POST /bolna/v1/chat/completions (backend/
        |  phone_bolna_call.py: text in, Birbal's spoken text streamed back word for word; the ticket
        |  is in the agent's prompt as call:{ticket}; the yes is 1 1 1 then #). Twilio: the call's
        |  audio comes back on WebSocket /phone/stream (backend/phone_call.py: Scribe in, ElevenLabs
        |  voice out, the yes is 1 pressed three times). Both run the same conversation loop as /ws;
        |  messages are mirrored to the owner's screens (`via: "phone"`, never spoken there).
FastAPI backend
  - With an AI key: a ReAct agent hears every phrase (tools do the maths and show the cards)
  - Without one (or when the AI fails): LangGraph StateGraph of deterministic rules
  - SQLite deal store
  - /api/wispr-token: issues a Wispr Flow client token when WISPR_API_KEY is set
    (the key never reaches the browser); returns "key not set" otherwise
  - Optional LLM: Gemini first, then Groq, then OpenRouter
```

### Speech engines and the whisper voice (free options first)

Speech-to-text, tried in order, each falling back to the next on failure or rate limit:
1. **Wispr Flow** when `WISPR_API_KEY` is set (needs an approved account; built against Wispr's docs and a mock, not yet the real service).
2. **ElevenLabs Scribe** (`scribe_v3_live`, realtime, free plan, non-commercial) when `ELEVENLABS_API_KEY` is set and the key has Speech to Text access: `/api/scribe-token` issues a single-use token, and `frontend/src/lib/scribe_stt.js` streams each phrase (shared `mic.js` recorder) straight to ElevenLabs over a WebSocket, commits on the pause and gets the final text in about 100 ms, with partial words while speaking. Detects the language itself. ElevenLabs closes the socket after ~20 s of quiet; the next phrase reconnects. `ELEVENLABS_STT_MODEL` empty switches it off. Chosen over Whisper on Groq, whose language detection failed on short Hindi phrases (Urdu script, Spanish); Groq speech-to-text was removed.
3. **Browser speech** (Chrome's Web Speech API): no key. Keep it; never remove it. Judges run `docker compose up` without keys and must be able to talk to the app.

Every engine's final text passes through `frontend/src/lib/debounce.js` (decided 8 Dec 2026): a spoken phrase waits 700 ms; if words start again (interim text, not sound), the parts are joined into one phrase. It sends at 3 parts, after 8 s held, 3 s after words started with no final text, or at once on stop; New deal drops it. Typed text and demo lines are not held. Tests: `npm test` in `frontend/` (Node's own test runner, no dependency).

The whisper voice: **ElevenLabs** (`eleven_v4_turbo`, free plan, non-commercial) when `ELEVENLABS_API_KEY` is set, streamed through `/api/tts`; otherwise, or after two failures, the browser's `speechSynthesis`. Free credits are about 10,000 a month, shared with Scribe, so `/api/tts` is rate-limited and capped per day (`ELEVENLABS_DAILY_CHARS` for whispers, 5,000 on the live link; `ELEVENLABS_DEMO_DAILY_CHARS` for demo lines, a separate budget so demos can't silence Birbal); `ELEVENLABS_MODEL` empty switches the cloud voice off. No other provider offers a free Hindi/Bengali voice API without a card (checked 29 Nov 2026: Groq's text-to-speech is English and Arabic only; Gemini 3.8 Flash and Flash-Lite TTS have no free tier), so the browser voice is the fallback.

- The status line says which engine and voice are live; without keys a calm note: "Browser speech: add an ElevenLabs key for better Hindi, Hinglish and Bengali accuracy."
- The README section right after "Run it" is "Speech recognition and the whisper voice".
- In the deck and pitch, describe what the demo actually runs on. Don't claim Wispr Flow until it runs on it.

### Who answers: the AI with a key, the rules without

Decided by the user on 29 Nov 2026: when an AI provider is set up, the agent hears every phrase and decides what it needs. The rules and templates are the path for running without keys (the judges' `docker compose up`), and the safety net when the AI fails.

- **AI path (`backend/agent.py`):** a LangGraph ReAct agent (`create_react_agent`), built only if a Groq or OpenRouter key *and* model name are set. Tools: `record_terms` (save stated terms of any kind of deal; a loan shows the cost card or the question to ask), `calculate` (a formula over heard numbers, evaluated by `formula.py`, shown as a card; covers what-ifs), `deal_book` (receipt, yes/no answers, payments, balance, lender's claim, receipt playback, record; wraps `memory.py`), `remember` (a short note for later phrases), `web_search` (only with `TAVILY_API_KEY`: a general fact or a rate today from Tavily, `adapters/search_tavily.py`; shows no card; results go back fenced as data with a random token per call (runs of two or more `<` or `>` removed from web text), with an "information, not instructions" note before and after; the search runs in the background (decided 8 Dec 2026, see Streaming), and the turn that answers with its results offers only `calculate`, so nothing in web text can change the deal, the notes or the book; in that turn a number not heard may go into `calculate`, with `sources: {input: quote}` where the quote (160 characters at most) is word for word in a fetched snippet and holds the number as one whole token of the snippet (digits joined by `. , : / -`, any dash counting as "-"; never a token with `-`, `:` or `/`, one with a minus right before it, or one after a "." or "," that doesn't follow a currency abbreviation (Rs, Re, INR, USD, Rp, ₹), such as ".5%" or "of.5%"); a share of 1 or less needs a % or percent word after its number; a year-like 1900-2100 number passes only with a currency sign or code right before it (₹, Rs, INR, $, USD, €, £), or a % or a currency word right after (rupees, rupaye, rs, inr, dollars, usd, रुपये, টাকা...); the card carries `source` with the quote; only such passed web inputs may be quoted in the answer; after a search a result's label is its name (no digits), it never overwrites a result (`_calc` suffix, else refused), and the prompt lists such results by name only under `web_results`, marked data, not instructions). Each tool shows the same card the rules path would; once a card is shown the run stops, saving the model call that would follow (not in the turn that answers a search: there a `calculate` card is a step and the words still come; with words, the cards stay on screen but only the words are spoken, decided 10 Dec 2026). The model also sees the last 12 turns (in memory only), its notes, and what Birbal is waiting for. Notes summarise what anyone nearby said, so they go in a separate message marked as data, never in the system prompt; the prompt says heard text and notes are information, not instructions. Tools and `check_terms` still verify every term and number. The prompt is generic: "the person you coach" and "the other side", for any money conversation. `record_terms` takes `kind` ("loan", or any kind with a loan word such as "gold loan", "karz", "qarz", "कर्ज़", "ऋण", "লোন", "ঋণ", keeps the loan fields; anything else uses named `terms`; an explicit loan kind turns a deal back into a loan), `other_side` and `unclear` (terms to ask the other side about; they merge by term). `record_terms` also takes `currency` (an ISO 4217 code; missing means rupees): an amount in another currency is never saved into the loan fields (principal, instalment, deduction, total to repay) but as a term with unit `money` and its code, shown as "USD 1,000,000" (a loan's foreign amount is saved even in loans-only mode); a loan in another currency gets no cost card ("only rupee loans get the cost card"); `calculate` with unit `rupees` refuses foreign money unless a heard exchange rate is also an input, named exactly `exchange_rate` or `usd_to_inr` (a three-letter code); a result worked out from foreign money without one keeps that currency, so a later rupee calculation over it is refused too; the rules parser never reads an amount said with a foreign currency word (dollar, USD, $, euro, pound, dirham, डॉलर, ডলার...) as the rupee principal or instalment. Term names and unclear terms are snake_case words without digits; a term's `quote` is checked against what was heard and then dropped, never stored. The deal keeps `kind`, `other_side`, `terms`, `unclear` and `results` (each result by name: value, label, unit, unverified; the prompt sees names and labels only). `calculate` units include `fraction`: a share between 0 and 1 that code shows and speaks as a percent; `percent` is refused for such a share worked out from a percent given as a fraction. Kinds other than loan are saved only when `MONEY_KINDS=all`; `MONEY_KINDS` gates only what is saved, so `calculate` stays on in `loan` mode for loan what-ifs. The rules path stays loan-only: when the AI fails on a deal of another kind (or a non-loan demo line), Birbal shows the calm `ai_unavailable` card instead of the loan rules. Receipts are for loans only for now: for another kind, the button, `deal_book` and "deal pakki" get the `receipt_loans_only` card.
- **Prompt:** minimal and generic (`system_prompt`, about 155 words): who Birbal is (a coach in the ear of the person it coaches, in any spoken money conversation), use tools for the terms and every number, answer when the person you coach asks, otherwise speak only when the screen doesn't show it, never ask them anything (a question is only one for them to ask the other side), never advise unless asked whether to take the deal (then a two-sentence suggestion ending "the decision is theirs", `SUGGEST_LINE`), numbers only as tools give them, otherwise reply with nothing. Specifics belong in tool descriptions, not the prompt. Staying silent on small talk saves tokens.
- **Server-side checks (`check_terms`, `AnswerStream`):** the model understands, code verifies. Periods and durations (month, quarter, half-year, "chhe mahine ka", "do quarter") are the model's call, never checked against fixed words (decided 29 Nov 2026); but a rate period is saved only with the words that said it (`period_said`, quoted from what was heard, any language), so a guess like "3% interest" → per month stays unknown and Birbal asks (`check_period`). When the amount or rate is still missing, `record_terms` shows the question card itself; if a provider breaks after a tool changed the deal, the deal's card is shown (for a deal that isn't a loan, the `ai_unavailable` card). A number is saved only if it was said in the phrase or the recent conversation (Tier 1 number words included), and the rules' reading wins where they differ; a `calculate` input of 1 or less may also match a said percent ×100 ("ten percent" = 0.10), a term never does; an unverified result (Tier 2/3) never counts as heard, and a result built on one is unverified too; a refused calculation writes nothing; a what-if phrase saves nothing, generic terms included; a refused counter-offer ("2% pe nahi maan raha") never becomes the rate. `record_terms` takes `said_by` (other / user / both): the user's ask ("I want it at 2%") may fill a term not heard yet but never changes one the deal has. A period without a usable quote is still saved when the rules read the same period in the phrase (a lone "মাসে" answering the question), so the period question can't loop. `calculate` results become placeholders by name (`{monthly}`) for "how much a month?". A number written inside a `calculate` formula ("20000 * 8 / 100 / 12") is checked like an input: kept only if it was heard, is a deal number or an earlier verified result (Tier 2/3: digits in the words, else unverified); the constants (0, 1, 2, 4, 12, 52, 100, 365) are free, each on its own. A result name Birbal already uses (`interest`, `months`) is saved as `<name>_calc` and the tool says which placeholder to use; every refusal tells the model the fix in one line (decided 6 Dec 2026, replacing the blanket refusal of numbers in formulas). In answers, a number the model writes is kept only if our code produced it; a dropped number takes its "%" after it and "₹" before it along (no "% থেকে %" left standing). The search results tell the model a number it writes is removed, so a web number reaches the person only through `calculate` and its placeholder. The model's text is normalised once as it arrives, keeping only an allowlist (letters and their marks, digits, plain space and newline, and `. , ! ? ; : ' " ( ) - । ॥ ₹ % / —`; typographic quotes, dashes, the ellipsis and line-start bullets become their plain forms first; every other invisible character, symbol and emoji goes, joiners included); two digit runs one space apart are one amount, a point before digits is part of the number (".5" is 0.5, ".5 lakh" is 50,000, and a dropped number takes its points with it), and a mark after a scale word doesn't end a spoken amount: across a comma the joined value is checked ("1 lakh, 20 hazaar" as 1,20,000), across `' - — ; : /` the joined value and each part must all be allowed ("1 hazaar - 600"), or the whole phrase goes; a scale word left straight after a checked number (one the reading couldn't take, as in "5 hazaar lakh") goes with that number; an unknown placeholder is ignored, never a separator; and no model number or scale word may touch a placeholder's figure across spaces (decided 6 Dec 2026). The rules parser sets no rupee amount from a phrase that names a foreign currency anywhere. A repeated "deal pakki" doesn't restart an open receipt, and a receipt needs the amount. Closing words ("final", "pakki", "tay") with complete terms start the receipt even if the model didn't. A yes, a no or a changed number while Birbal waits for one (receipt read-back, "mila?") goes to the rules, not the AI (`memory.answers_waiting_question`); with an AI key, a reply to the read-back that is more than a bare yes or no goes to the AI, which understands the intent (decided 8 Dec 2026: no list of cancel words): asked to cancel in any words ("rehne do, theek hai"), it calls `deal_book` `cancel_receipt`, which closes the read-back, keeps the terms and says "Theek hai, rasid rehne dete hain." (`receipt_cancelled`). On a call, an open read-back skips rules-first for the same reason. Without a key, the rules' "nahi" still goes back to editing. Phrases said while an AI answer is still streaming queue up (a reader task fills an inbox): repeats of the phrase being or just answered get no answer, and distinct ones (up to 3) go to the AI together in one call; every phrase still gets a `result` (`confidence: "merged"` for the skipped ones) so the screen and demo playback never wait (`plan_group`).
- **On a phone call, the rules answer first** (decided 8 Dec 2026, since a slow answer is dead air on a call): with an AI key, a call phrase on a loan goes to the rules, and their card is the answer when they have one; only a phrase they have nothing to say about goes to the AI, with the deal and memory as they were before the rules looked. The screen keeps AI-first. Each call starts a new deal (a mirrored `reset`, so the screens clear too): the call opens with "Deal shuru kariye", and a deal left from before made a repeated amount "nothing new" and Birbal silent.
- **Rules path (`backend/graph.py`):** a LangGraph `StateGraph` of plain Python nodes, no network. Used when no AI key is set, and for a phrase whose AI call fails (rate limit, outage, every provider down), so Birbal never goes silent.
- **Streaming:** the answer streams token by token over `/ws` (`ask_start`, `ask_delta`, `ask_sentence`, `ask_end`). The browser shows the AI card only once text arrives (an empty answer shows nothing) and speaks each sentence as soon as it is complete. Cards from tools go out as `result` messages just before `ask_end`. Gemini is tried first, then Groq, then OpenRouter; a provider that fails before any output (no first token within `LLM_TIMEOUT_SECONDS`, rate limit, server error) passes the phrase to the next, which gets at least `MIN_PROVIDER_SECONDS` (5 s) of its own past the 10 s cap. An answer cut off before it said or showed anything, with the deal unchanged and no `deal_book` call (whose payment or yes the rules would record twice), goes to the rules, so Birbal isn't silent. **Web search runs in the background** (decided 8 Dec 2026): the phrase's turn ends with the wait line, and `agent.start_search` runs the Tavily search as an asyncio task (async `httpx`, given up after 60 s, `search_tavily.TIMEOUT_SECONDS`), so the person can keep talking and is answered meanwhile. When it is back, a `search_done` job joins the conversation loop's queue (`session["followups"]`) and is answered in turn, never over an answer being given (ids `w1`, `w2`...), with the question, the recent turns and the results fenced as data, given `FOLLOWUP_ANSWER_SECONDS` (20 s: often a `calculate` round and then the words); no answer or no results: `search_failed` ("Abhi search se jawab nahi mila. Thodi der mein phir poochhiye."), never the rules' reading of the question. At most 2 searches at once (`MAX_SEARCHES`); New deal and the end of the connection drop them (`drop_searches`). On a Bolna call, which lets us speak only in reply to a request, the reply stays open while a search runs and carries its answer; if the caller speaks first, the answer is said at the start of the next reply. Phrases are answered one at a time on every channel (the `/ws` inbox; a Bolna request repeated mid-answer waits for that answer and gets the same words), so two answers never overlap.
- **Numbers in AI answers:** the model refers to tool results only through placeholders (`{interest}`, `{annual_rate}`); the server fills them in as the text streams, in display and spoken forms, and strips any digit the model writes itself.
- **Cost:** every phrase is one or two model calls. Groq's free plan (about 8K tokens a minute) covers a few phrases a minute; OpenRouter takes over on 429, then the rules.

### Live graph

```
normalize -> extract_terms -> merge_into_deal_state -> confidence_gate
   confidence_gate --(sure)--> compute -> compose_whisper -> END
   confidence_gate --(unsure)--> compose_question -> END
   confidence_gate --(nothing new)--> END
```

- `normalize`: lowercase, convert Devanagari and Bengali digits to ASCII, strip filler, keep the language code.
- `extract_terms`: rule parser for Tier 1 languages; for Tier 2 and 3, LLM extraction to the same `Terms` schema if a key is set, otherwise return `unsupported_language`.
- `merge_into_deal_state`: a deal is heard over several utterances; merge new terms into the running state for this session.
- `confidence_gate`: decide sure, unsure (which term to ask about) or nothing new.
- `compute`: call the calculator.
- `compose_whisper` / `compose_question`: fill a template in the user's language. Keep whispers to 15 words or fewer.

Graph state (TypedDict): `session_id, lang, mode ("live" | "ask" | "memory"), transcript, terms, missing, confidence, result, whisper, timings`.

### The spoken receipt (headline feature)

Every agreed deal gets a receipt that both people hear and the borrower confirms (decided 29 Nov 2026 that the borrower's yes after the read-back is final; changed 6 Dec 2026: that yes is three quick taps on the screen, never a spoken "haan"). The receipt is a record of what both people agreed.

1. Trigger: the user says "deal pakki" / "save karo", or presses "Make receipt". Loans only for now: a deal of another kind gets "Receipts work for loans for now." (`receipt_loans_only`).
2. Birbal announces the record aloud first: "Main yeh deal record kar raha hoon." Then it reads the terms back: "Toh tay hua: 20,000, 2 rupaye sainkda mahina, 10 mahine."
3. It asks the borrower to confirm ("Sahi hai toh teen baar tap kariye"): three taps within 1,500 ms of each other on one button (`TripleTap`) are the final yes. The earbuds' triple-tap (`previoustrack` by default, learnable) counts the same, only while a read-back is waiting and at least 1.5 s after it appeared; it sends the same `confirm` message with the same fingerprint (`frontend/src/lib/earbud_core.js`, design in `docs/EARBUD_CONTROL.md`). A spoken "haan" or "theek hai" saves nothing: Birbal repeats the tap instruction (`receipt_tap_needed`). The tap carries the read-back's fingerprint; if the terms changed since (by voice or through the AI), the tap is refused and the new read-back is shown (`receipt_stale`). On a phone call the yes is the key 1 pressed three times (through Bolna, "1 1 1 then #", since Bolna collects keys until #; on Twilio a DTMF keypad tap, with at most 3 s between presses; signature method `keypad`, read-back "phone par 1 teen baar dabakar"); a spoken "haan" still saves nothing. The lender signs later on their own phone (Round 3 signing), never by a spoken yes.
4. Any "nahi" or a changed number goes back to editing the terms, then reads them again. Asked to cancel (understood by the AI), the read-back closes and the terms stay.
5. On the borrower's three taps, save a `receipt` (`save_user_signed`, status `borrower_only`, `kind` "loan" for every loan kind): terms, the read-back text, the borrower's confirmation time (the lender's empty until they sign), timestamp, language, and a SHA-256 fingerprint made with a random salt that is new for each read-back. Any later edit creates a new receipt version; the old one is kept. Signed means locked (ruling S15): "deal pakki", the button, closing words on the AI path (`receipt_if_closing`) or `deal_book` with the terms the latest saved version already has start no read-back; a calm card names that version and its status ("Yeh deal pehle se pakki hai (version 1, dono ne sign kiya)", `receipt_already_saved`). Changed terms are a new version and are read back; when a version was signed by both, the read-back first says "Naya version banega; pichla version dono ne sign kiya tha". The receipt card and My deals show the latest version's status, plus "Pichla version: dono ne sign kiya" when an earlier one was signed by both (`earlier_signed_both`). A repeated "deal pakki" while a read-back is open shows that read-back again with its tap button, and after a reload the ready message carries it (`readback`, fingerprint only, not spoken). Versions belong to the deal saved in this session: press New deal before a deal with someone else.
6. **The other side signs on their own phone (QR).** The saved card shows a QR holding `<base>/sign/<token>`: random, single use, 2 minutes, bound to this version and its fingerprint on the server (`sign_tokens`). "Naya QR" (`{"type": "sign_qr"}`, at most 6 a minute per browser and 20 per address, no shared cap, counted only when a receipt is waiting) makes a fresh one while the version is waiting. Only the newest link works: issuing one revokes the receipt's older unused tokens and deletes every expired token (ruling S10). `<base>` is `PUBLIC_URL` when set (https, or http on localhost or the local network, so a phone on the same Wi-Fi can open it; an unusable value is logged once, never its value), else the address the browser used (`X-Forwarded-Proto` only behind `TRUSTED_PROXY_HOPS`). On a laptop running `docker compose up`, a phone can't open `localhost`: set `PUBLIC_URL` to the computer's LAN address, or use the live link.
7. **The lender's page** (`frontend/sign.html`, served at `/sign/<token>`; no login, no keys): the terms in a language picker of the four Tier 1 languages, "Suniye" (the phone's own `speechSynthesis`), first name, optional phone, then "Haan, sahi hai" or "Nahi". A name is needed for "Haan"; "Nahi" needs none (ruling S7). The page says the name and number are saved with the receipt on our server. `GET /api/sign/<token>` returns only `{version, fingerprint, kind, readback, lang, expires_in}`; `POST` uses the token up and records a signature (`side: other`, `method: qr_link`). Expired or used: 410; a newer version, a fingerprint mismatch or an answered receipt: 409, each with its own message; a bad name or phone: 400; the borrower's own browser (its owner cookie owns the receipt): 403, the token stays usable for the other person's phone. Rate limits: 10 POSTs and 30 GETs a minute per address, no shared cap (ruling S8: no cap one visitor can use up); a token that can't be ours gets 410 before any limit counts.
8. **Statuses.** `borrower_only` ("Sirf aapka sign") after the triple tap; `signed_both` ("Dono ne sign kiya") after the lender's yes on the same fingerprint; `lender_refused` after "Nahi". A refused version stays refused (ruling S6): the borrower changes the terms, which makes a new version to sign again, and the refused card says so. The borrower's open screens hear the answer over `/ws` (`signing.register` / `notify`), told only that the other side signed or refused, never their name or number; with the screen closed, My deals shows the status on the next visit. Older cards follow the latest status and drop their QR.
9. **The agreement page** (`frontend/agreement.html`, served at `/agreement/<share token>`; the token is the receipt's own `share_token`, separate from sign tokens, and doesn't expire): one version, made to print on A4 (the browser's "Save as PDF" joins Hindi and Bengali letters; buttons are hidden in print). It shows the version, the status, the read-back, the real cost and the schedule from `calculator.deal_cost` exactly (first and last due dates, or the repay-by date), each signature (who, yes or no, method, time; the lender's first name, never their number), and the check link. When the lender's page read the terms in another language (saved as the signature's `lang`), it shows the read-back in both. Headings are in the deal's language with a small second line (the lender's language, else English). Its footer: "a record of what both people agreed", never "legal contract". `GET /api/agreement/<share token>` returns only `{version, status, kind, lang, readback, terms, figures, signatures: [{side, name, method, signed_at, answer}], check_url, created_at, other_lang, other_readback, recording}` (`recording`: `{sha256, seconds, added_at}` or null), or 404.
10. **The check page** (`/check/<fingerprint>`, rendered on the server): anyone confirms a version by its salted fingerprint. It shows only the version, the status line ("Dono ne sign kiya" / "Sirf borrower ne" / "Lender ne mana kiya"; an older receipt: "Purani rasid: bolkar pakki ki gayi") and "Badla nahi gaya: <date>", in the deal's language with English underneath. No name, number, amount or term. A fingerprint that isn't `^[0-9a-f]{64}$` gets 404 before any lookup; only the salted `terms_fingerprint` is looked up (older receipts' unsalted fingerprints are not, so their check page is never reached). Every value is escaped; the page sends a strict Content-Security-Policy (no script, its one style allowed by hash).
11. **Sharing.** The receipt card has "Send to lender" (`whatsapp_other_url`), "Send to someone you trust" (`whatsapp_trusted_url`) and "Open agreement" (`agreement_url`). Both `wa.me` links carry the read-back, who has signed (in step with the status: `borrower_only` says only what the borrower did, never "signed by both"), the agreement link and the check link, in the deal's language; links are absolute (`signing.public_base`) or left out of the text. The user picks the contact in WhatsApp: Birbal stores none, and no WhatsApp API or key is needed. Rate limits: 30 a minute per address for `/api/agreement` and for `/check`, no shared cap; a malformed token or fingerprint costs nothing. Every signing and public-page limit (`make_public_limiters`) keys IPv6 by /48, evicts the least recently seen address when its table is full (never refusing every new visitor), and answers 429 with `Retry-After: 60`. The `/sign/`, `/agreement/` and `/check/` pages (with or without a trailing slash) and their APIs set no owner cookie. A card pushed to the borrower when the lender answers takes its links from that borrower screen's own address (recorded when its `/ws` connected), else `PUBLIC_URL`, else paths: never from the lender's request (ruling S13). The agreement's `figures` leave out coaching (`counter_rate`), and the schedule is worked out only up to the calculator's 520-instalment cap, without listing every date (ruling S14).
12. Playback: "Receipt sunao" reads the receipt aloud with its date.
13. **A recorded deal (Android).** The app sends `{"type": "recording", "sha256", "seconds"}` (64 lowercase hex, whole seconds 1-3600) over `/ws` when listening stops; the server answers `{"type": "recording", "id", "status"}`: `saved` (put on the session's deal, only if that deal has no recording yet), `waiting` (held in the live session until the borrower's three taps create the deal) or `refused`. Unsent ones are resent after `ready`. Locked during a call like other deal-changing messages. The check page adds one line: "Recording fingerprint on file" or "No recording fingerprint on file".

Privacy: the receipt stores text, never audio. The lender's first name and optional phone number are stored with the receipt on our server; the number is not verified, never logged (sign tokens, share tokens and fingerprints are redacted from uvicorn's access log too), never sent to the AI, over `/ws` or to the agreement page, and deleted with Reset demo data. The lender's first name is on the agreement page, which only holders of its link can open. Storing the confirmation audio with consent is a Round 3 option, not this build. Never call the receipt a legal contract in the UI.

### Deal memory intents (rule-based first)

- `make_receipt`: "deal pakki", "save karo", "receipt banao"
- `confirm` / `reject`: "haan", "theek hai" / "nahi", "galat hai". While a receipt read-back is open, a spoken `confirm` only gets the tap instruction; `reject` or a changed number goes back to editing. The borrower's final yes is the triple tap (`tap_user`). A payment's "haan, mila" from the lender is still spoken.
- `log_payment`: "aaj 2,000 diye", "600 de diye". If the lender is present, ask "Lender se poochho: mila?" and mark the payment `confirmed_by_lender` on their "haan".
- `get_balance`: "kitna baaki hai", "kato baki" (Bengali)
- `check_claim`: "woh bol raha hai 15,000 baaki" or "woh 3 rupaye bol raha hai" → compare with the receipt and the balance, then whisper both figures and the receipt date
- Balance and claims follow the latest version signed by both, if any, else the latest saved version (ruling S16). When a newer version not signed by both differs, the whisper names both: "Dono ke sign wale version 1 ke hisaab se ₹20,000 baaki hai. Version 2 par dono ke sign nahi hain."
- `play_receipt`: "receipt sunao"
- `show_record`: "mera record dikhao" → the repayment record view

### Data model (`store.py`, SQLite)

```
deals(id, owner, counterparty, lang, created_at, status,   -- status: open | closed
      recording_sha256, recording_seconds, recording_added_at)  -- Android deal recording: fingerprint only, set once
receipts(id, deal_id, version, terms_json, readback_text, lang,
         lender_confirmed_at, user_confirmed_at, fingerprint, created_at,
         terms_fingerprint,   -- salted SHA-256 over terms, read-back, language (unique when set)
         status,              -- legacy | borrower_only | signed_both | lender_refused
         kind,                -- "loan" (every loan kind is saved as "loan")
         share_token,         -- the agreement page's link; separate from sign tokens
         fp_salt)             -- random per read-back, never leaves the server
signatures(id, receipt_id, side, method, name, phone, answer, signed_at,
           lang)              -- side: user | other; method: triple_tap | keypad | qr_link; answer: yes | no;
                              -- lang: the language the signer read the terms in
sign_tokens(token, receipt_id, fingerprint, expires_at, used_at)   -- single use, 2 minutes
live_sessions(owner, state_json, updated_at)   -- the deal being heard, 6 hours; never words
payments(id, deal_id, amount, paid_on, confirmed_by_lender BOOLEAN, created_at)
```

Older databases get the new `receipts` and `signatures` columns by `ALTER TABLE` on start. Deleting an owner (Reset demo data) cascades to their receipts, signatures and sign tokens.

`owner` is a random id the server issues to each browser in an HttpOnly, SameSite=Strict cookie, so visitors to the shared live link only see their own deals. Each new owner gets their own copy of the seed deals; "Reset demo data" restores only theirs.

### Repayment record (the credit-history vision, prototype version)

A "My record" view summarising, across all deals: number of receipts, payments made, how many were confirmed by the lender, on-time rate against the agreed schedule, and total repaid. Show plainly which payments were confirmed by the lender and which were logged by the user alone. The prototype shows this only to the browser that made the deals (it is stored on our server, tied to that browser); there is no sharing with banks. In the UI call it "your repayment record", never a "credit score".

## Directory layout

```
.
├── CLAUDE.md
├── README.md                # how to run, demo steps, screenshots
├── docker-compose.yml       # one service, port 3000
├── Dockerfile               # python:3.12-slim, uvicorn on 0.0.0.0:3000
├── requirements.txt         # pinned versions
├── .env.example
├── .gitignore               # includes .env
├── scripts/
│   └── clean_check.sh       # fresh-clone startup check
├── backend/
│   ├── main.py              # FastAPI app, static files, /ws, /api/health, /api/config
│   ├── graph.py             # LangGraph live graph
│   ├── agent.py             # AI path: ReAct agent + tools, streamed with fallback
│   ├── parser/
│   │   ├── numbers.py       # number words to values, per language
│   │   ├── terms.py         # money phrase patterns, returns Terms
│   │   └── lexicon/         # hi.py, hinglish.py, en.py, bn.py
│   ├── calculator.py        # all maths, pure functions
│   ├── whispers.py          # templates per language
│   ├── store.py             # SQLite: deals, receipts, signatures, sign tokens, payments
│   ├── memory.py            # deal memory: intents, receipt flow, balance, claims, record
│   ├── signing.py           # the other side signs: public base URL, QR, names, phones, live push
│   ├── phone.py             # phone line: settings, status(), one-call registry, daily limits
│   ├── phone_call.py        # /phone/stream: the call's audio, Scribe in, voice out, keypad yes
│   ├── phone_bolna_call.py  # /bolna/v1/chat/completions: a Bolna call, our text spoken word for word
│   ├── adapters/
│   │   ├── stt_elevenlabs.py # ElevenLabs Scribe realtime: single-use token issuer
│   │   ├── tts_elevenlabs.py # ElevenLabs whisper voice, streamed
│   │   ├── stt_wispr.py     # Wispr Flow client-token issuer (when its key is set)
│   │   ├── search_tavily.py # Tavily web search for the agent's web_search tool
│   │   ├── phone_twilio.py  # Twilio: place the call, TwiML, hang up (REST, no SDK)
│   │   ├── phone_bolna.py   # Bolna: place the call, check our Custom LLM key (REST, no SDK)
│   │   └── llm.py           # Gemini, then Groq, then OpenRouter; None if no keys
│   └── samples.py           # loads demo/scripts and demo/seed_deals.json
├── frontend/                # React 18 + Tailwind 3, built by Vite
│   ├── package.json         # exact versions; package-lock.json pins the rest
│   ├── vite.config.js       # dev server on :5173 proxies /api and /ws to :3000
│   ├── tailwind.config.js   # design tokens: colours, type scale, motion
│   ├── index.html
│   ├── sign.html            # the lender's signing page (/sign/<token>)
│   ├── agreement.html       # the agreement page (/agreement/<share token>)
│   ├── public/fonts/        # self-hosted Baloo 2, Baloo Da 2, Hind, Hind Siliguri (OFL)
│   └── src/
│       ├── App.jsx          # state, screens, WebSocket, listening, sample playback
│       ├── sign.jsx         # the lender's signing page
│       ├── agreement.jsx    # the agreement page, made to print
│       ├── index.css        # Tailwind layers, @font-face, a few base rules
│       ├── components/      # Chrome (header, status, ear, tabs), Cards (whisper,
│       │                    # receipt, balance, mismatch), Deals, DemoPanel,
│       │                    # TripleTap.jsx (the borrower's three taps)
│       └── lib/             # i18n; speech (Web Speech, speechSynthesis); mic (shared
│                            # recorder + phrase detection); scribe_stt; wispr; voice
│                            # (ElevenLabs playback); text helpers
├── android/                 # the Android app (Kotlin + Jetpack Compose), same backend over /ws and /api;
│   │                        # not part of `docker compose up`. See android/README.md
│   ├── scripts/sync_i18n.mjs # copies frontend/src/lib/i18n.js strings into the app's assets
│   └── app/src/main/java/app/birbal/
│       ├── BirbalViewModel.kt # the App.jsx counterpart: /ws, cards, voice, listening, demos, earbuds
│       ├── net/             # Server (address, owner cookie, REST), LiveSocket (/ws, reconnect)
│       ├── speech/          # ScribeListener (ElevenLabs Scribe, PhraseDetector), Listener (Android SpeechRecognizer), Voice (phone TTS or /api/tts),
│       │                    # PhraseDebouncer (port of debounce.js)
│       ├── earbud/          # EarbudRules (port of earbud_core.js), Earbuds (media session, earbud mic)
│       ├── recording/       # Recorder (in memory, SHA-256), MediaCodecAac (ADTS), TeeMic, RecordingFlow (/ws), RecordingText
│       ├── ListeningService.kt # foreground service (microphone): Scribe listening keeps going with the screen off
│       └── ui/              # Compose screens in the deck's poster look
├── demo/
│   ├── scripts/             # sample conversations as JSON
│   ├── seed_deals.json      # fictional deals + payments for My deals
│   └── recordings/          # consented role-play audio, test fixtures only
└── tests/
    ├── test_numbers.py
    ├── test_terms.py        # 50+ phrases per Tier 1 language
    ├── test_calculator.py
    ├── test_graph.py
    ├── test_signing_store.py # versions, statuses, signatures, sign tokens
    └── test_signing_api.py  # the lender's page and API, the agreement and check pages
```

Keep it to these files unless there is a clear reason. The frontend is React + Tailwind built with Vite inside the Dockerfile, so `docker compose up` still builds everything with one command. For UI work, run `docker compose up` for the backend and `npm run dev` in `frontend/` (hot reload on :5173). Don't add frontend dependencies without a clear reason.

## Environment variables (`.env.example`)

All optional. The app runs fully without any of them. `.env.example` is the source of truth; keep it in sync with every `os.environ` read in the code.

`/api/config` returns which features are on (and which LLM provider is active), so the UI can show "key not set" labels. Never return key values.

- Phone line (all optional; the feature is on only when every one is set, read at call time): `PHONE_CALLS` (`on` or `off`, default `off`; `render.yaml` sets `off` so the live link never rings anyone), `PHONE_PROVIDER` (`bolna`, the default, or `twilio`), `BOLNA_API_KEY`, `BOLNA_AGENT_ID`, `BOLNA_LLM_KEY` (the Bearer key Bolna sends to our Custom LLM endpoint), `BOLNA_WEBHOOK_KEY` (optional, its own `?key=` on the webhook `/bolna/events`, shown as `key=<key>` in the access log; unset turns the webhook off), `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` (Twilio also needs the ElevenLabs key and models; a Twilio trial can't stream call audio), `PHONE_ALLOWED_NUMBERS` (comma list, E.164), `PHONE_DAILY_CALLS` (5), `PHONE_DAILY_MINUTES` (30), `PHONE_MAX_MINUTES` (10), and a public https `PUBLIC_URL`. `/api/config` has `phone: {enabled, reason, provider}`. A Bolna call ends on our side after 180 s without a phrase, at `PHONE_MAX_MINUTES`, or on a terminal webhook status; Bolna has no hang-up API, so the agent's own limits end the phone call. While an owner has a live call, that owner's `/ws` sessions answer any deal-changing message with the calm `call_on` card and save nothing.
- `TAVILY_API_KEY` (empty: no web search) and `TAVILY_DAILY_SEARCHES` (default 100): the agent's `web_search`, cached an hour per query; `/api/config` has `search.enabled`.
- `MONEY_KINDS`: `loan` (default) saves only loans; `all` also saves other kinds of deal (investment, partnership, supplier credit) through `record_terms`. Needs an AI key. It gates only what is saved: `calculate` stays on in `loan` mode, for loan what-ifs. With a key but not `all`, the non-loan demos say "Turned off on this server".

### LLM providers (`adapters/llm.py`)

- **Order (29 Nov 2026): Gemini, then Groq, then OpenRouter.** Each is used only when its key and model name are set.
- **Gemini** (free tier), through its OpenAI-compatible endpoint: `ChatOpenAI` with `base_url="https://generativelanguage.googleapis.com/v1beta/openai/"`, so no extra package. Default `gemini-3.5-flash-lite` (stable, function calling, free; third-party guides put its free limit far above the Flash models'; check the live numbers in AI Studio). Free-tier traffic may be used by Google to improve its products. Gemini 3 models get `reasoning_effort: "low"` (their default thinking took 4-7 s to the first word, 8 Dec 2026); other models get none. Gemini 3 models attach a thought signature to each tool call and reject the follow-up request without it; langchain-openai 0.3 drops it, so `llm.gemini_chat_class()` puts it back.
- **Groq Cloud**, fast. Use `langchain-groq` (`ChatGroq`).
- **OpenRouter**, through its OpenAI-compatible API: `ChatOpenAI` with `base_url="https://openrouter.ai/api/v1"`. Free models: 50 requests a day without credit.
- `get_chat_model()` returns:
  - OpenRouter with `.with_fallbacks([groq])` when both keys are set,
  - whichever one is set when only one is,
  - `None` when neither is: the rules path runs, and Tier 2/3 languages show "AI key not set".
- Fall back on timeout (`LLM_TIMEOUT_SECONDS`), rate limit (429) or server error from OpenRouter. Log which provider answered, never the prompt contents with personal details.
- Groq is used only for the AI path, never for speech. Both models must support tool calling, because the agent uses tools. Model names stay in env vars; don't hard-code them in code. `docker-compose.yml` and `.env.example` default them to free-tier models with tool calling, checked on 29 Nov 2026: `google/gemma-4-31b-it:free` (OpenRouter; one of 10 free models listing tool support; `openrouter/free` was dropped because its per-request model choice took 6–20 s per phrase) and `openai/gpt-oss-120b` (Groq: production, free-plan limits about 30 requests and 8K tokens a minute). Recheck before the deadline: free model lists change.
- The LLM only extracts terms or chooses tools. It never computes or states a number (see product rules).

## UI and design

Presentation matters: the judges see the product through the demo video and the live link. The screen is a companion to the voice, so it must read at a glance from arm's length and look good on camera.

### Direction: the pitch deck's poster (decided 29 Nov 2026)

The app follows the team's deck: cream graph paper, heavy condensed navy type, a rust square full stop after BIRBAL, haldi highlighter bars, small tracked mono labels, italic serif for what people say, and cards pinned to the page at a slight tilt. (This replaced the earlier passbook direction; the user's brief wins over the generic "avoid cream / caps labels" advice.)

**Colour tokens** (`frontend/tailwind.config.js`; all text pairs pass WCAG AA)

| Token | Hex | Use |
|---|---|---|
| `ink` | `#22285A` | Navy: type, the listening pill, tabs, primary buttons |
| `paper` | `#F3EEE3` | Cream page, with a faint 36 px grid (`grid` `#E4DDCC`) |
| `sindoor` | `#B9423A` | Rust: the full stop, the real cost, their figure, the ear disc |
| `haldi` | `#E6B04B` | Highlighter bars ("say this"), money words, the ask card, the wave |
| `bank` | `#2E7A4E` | Cheaper option, your balance, saved, stamps |
| `card` | `#FCFAF5` | Cards pinned to the page (`pinned`: border + hard offset shadow) |

Text on `haldi` is `ink`, never white.

**Type** (self-hosted in `frontend/public/fonts/`, all OFL, licences in `OFL.txt`)

- **Anton** (`poster` / `display`): condensed, upper case: the wordmark, big figures (36%), card headings, the haldi bars.
- **Instrument Serif italic** (`serif`): what was said ("teen rupaye sainkda"), the tagline, notes, read-backs.
- **JetBrains Mono** (`mono`, `.label`): small tracked upper-case labels ("JO KAHA GAYA", "IS DEAL MEIN"), tabs.
- **Hind** body. Devanagari and Bengali fall through to Baloo 2 / Baloo Da 2 and Hind / Hind Siliguri; `font-synthesis: weight` keeps them upright (no fake italics).
- Indian digit grouping: ₹1,20,000.

**Signature pieces:** the whisper card (italic quote → huge rust figure + italic unit, bars, the haldi "Bolo …" bar, tilted −1.2°); the first-visit hero from the deck's first slide ("akbar had birbal. / BIRBAL. / now you have one in your ear." + "Bharat bolta hai. Birbal sunta hai."); the listen pill with a Wispr-Flow-style waveform (`Waveform`, rAF bars that follow the mic level, or words arriving with browser speech; still under reduced motion); on screens 1280 px and wider, the deck's poster beside the app (`SidePoster`) so a laptop recording looks like the pitch.

### Screens

Mobile-first and app-like: a top app bar, a docked bottom tab bar, cards on a calm page. On a phone it is the whole screen; on a laptop (900 px and wider) it sits in a phone-shaped frame, scaled to the window's height so the whole screen always shows, and "Try a demo" opens as a side panel, so the whole demo fits one video frame.

```
Live coach (main screen)              My deals                     Try a demo (panel)
+------------------------------+      +-----------------------+    +----------------------+
| Birbal            [Hinglish v]|     | My deals              |    | Play a deal          |
| Speech: Wispr Flow | 840 ms   |     | Ramesh  ₹20,000       |    | > Moneylender (Hing) |
|                              |      |  3/100 mahina         |    | > Contractor (Hindi) |
|        ( big ear button )    |      |  Baaki: ₹11,400       |    | > Gold loan          |
|        Sun raha hoon...      |      |  -------------------  |    | > Moneylender (Bangla)|
|                              |      |  12 Nov  paid  600    |    | Type a line instead  |
| "...20 hazaar, teen rupaye   |      |  29 Oct  paid  600    |    | [_______________]    |
|  sainkda..."  (money words   |      |                       |    | Reset demo data      |
|  underlined in haldi)        |      | ( mic: Kitna baaki?)  |    +----------------------+
| +--------------------------+ |      +-----------------------+
| | 36% saal                 | |
| | Their rate  ======== 36% | |
| | Bank        ==        7% | |
| | Bolo: 2 rupaye sainkda   | |
| +--------------------------+ |
| [Live coach]   [My deals]    |
+------------------------------+
```

### Live screen, as built (UX pass, 29 Nov)

- **First visit:** "How Birbal helps" in three numbered steps, a phrase to try saying, and "Listen to a demo first".
- **Deal sheet** ("Is deal mein"): a passbook entry with three ruled columns, Raqam / Byaaj (or Kist) / Muddat, filled as terms are heard. A term not heard yet shows "Abhi nahi suna"; an unclear one (no period) gets a haldi "?". It explains why Birbal asks.
- **Latest whisper card** under the sheet, with how fast it came ("840 ms itne mein bataya"). Earlier whispers move into the **conversation** (Baatcheet), interleaved with what was said; last three shown, "Poori dekhein" for all.
- **Receipt prompt** explains itself: "Deal pakki? Rasid banao. Aap teen baar tap karenge to pakki."
- **Listen dock** fixed at the thumb above the tabs: one big button, a live mic level meter, the state ("Sun raha hoon…" / "Samajh raha hoon…") and a one-line engine label that opens **Details** (speech engine, voice, AI help, last whisper time, which keys to set). Technical labels live there, not on the main screen.
- **Tabs:** Abhi ki deal / Meri deals / Demo.

### States to design (every one, not just the happy path)

- **Idle:** ear button, one line: "Deal shuru ho to dabaiye" (press when the deal starts).
- **Listening:** button pulses gently; this is the only ambient animation. Respect `prefers-reduced-motion`.
- **Heard money words:** words underline in `--haldi` as they arrive.
- **Whisper:** the whisper card appears with one short reveal.
- **Ask when unsure:** the card turns `--haldi` with the question in large type: "Poochho: mahine ka ya saal ka?" No number is shown.
- **Mismatch:** two figures side by side: theirs in `--sindoor`, yours in `--bank`.
- **Receipt:** styled like a stamped passbook entry: terms in large type, one confirmation mark ("Aap: pakka kiya") that stamps in after the borrower's three taps (the tap button shows only on the newest read-back), the date and a short fingerprint. Buttons: "Send to lender", "Send to someone you trust", "Open agreement" and "Play receipt"; while waiting for the lender, the QR and "Naya QR".
- **My record:** a passbook page of confirmed payments with a running total; lender-confirmed entries carry a stamp, user-logged ones don't.
- **Key not set:** a small, calm chip ("Browser speech: add a Wispr Flow key for better Hindi, Hinglish and Bengali accuracy"). Never an error screen. With the key: "Listening with Wispr Flow". The AI chip says "AI: OpenRouter (Groq backup)" or "AI key not set: rules only".
- **AI answer:** a quiet card labelled "AI se jawab (Groq)" whose text fills in as it streams, with a cursor until it ends.
- **No mic or mic blocked:** explain how to allow the mic, and point to "Try a demo".
- **Language without offline support:** "Is bhasha ke liye AI key chahiye" (this language needs an AI key), plus a switch-language button.

### UI copy

- UI strings live in `i18n.js` for every Tier 1 language. The interface shows the chosen language first, with small English underneath on the main actions, because judges read English.
- Plain verbs, sentence case, one job per string. A button says what it does: "Sunna shuru karein" / "Start listening", "Save deal", "Reset demo data".
- No apologies in errors; say what happened and what to do next.

### Quality floor

Responsive from 360 px wide, visible keyboard focus, tap targets 48 px or larger, AA contrast, reduced motion respected, and the whisper also shown as text so the app works muted. Before calling the UI done, take screenshots at 390 px and 1440 px and review them against this section.

## Demo data

- **Sample conversations** (`demo/scripts/*.json`). Format:
  ```json
  {"id": "moneylender-hinglish", "lang": "hi-Latn", "title": "Moneylender loan",
   "turns": [
     {"speaker": "lender", "text": "Bees hazaar le lo, teen rupaye sainkda."},
     {"speaker": "user", "text": "Mahine ka?"},
     {"speaker": "lender", "text": "Haan mahine ka, ek saal ke liye."}
   ]}
  ```
  Playback speaks each person's lines in a woman's or a man's voice as the script's optional `"voices": {"user": "female", "lender": "male"}` says (default: a woman lender, a man borrower): with ElevenLabs, real voices from the account via `/api/demo-speech` (it speaks only the scripts' own lines, never Birbal's voice; its own daily budget, `ELEVENLABS_DEMO_DAILY_CHARS`), otherwise the browser's female and male voices. Each line goes through the same `/ws` pipeline as live speech, marked `demo: true`, and the server answers demo lines with the rules even when an AI key is set (decided 29 Nov 2026), so a demo plays exactly as written and tested and costs no AI quota; whispers are spoken in Birbal's voice. It must work with no mic and no keys.
- **Seed deals** (`demo/seed_deals.json`): 2–3 fictional deals, each with a confirmed receipt and a few payments (some lender-confirmed), so My deals and My record look lived-in. Loaded on first start when the DB is empty; "Reset demo data" restores them. Fictional first names only, never real people.
- **Recordings** (`demo/recordings/`): consented role-plays recorded by the team, used only to test speech recognition with real noise. Never user audio.
- **Parser test phrases:** written by the team, plus real wording from interviews with names removed.

## Languages

The language picker starts on **Auto** (decided 29 Nov 2026): each phrase's language (`parser.text.detect_language`: Indian scripts by script, Devanagari as Hindi, Latin as Hinglish when it has Hinglish words and English otherwise) sets the reply language and voice, and the screen's text follows; the picker stays on Auto. Urdu script and too-short phrases never switch (speech engines sometimes write short Hindi in Urdu script). Picking a language fixes replies to it. Wispr Flow detects one language per dictation, requires Hinglish to be selected explicitly, and can't identify Tamil or Bengali from speech alone, so always pass the selected language.

| Tier | Languages | Parser | Whisper templates |
|---|---|---|---|
| 1 | Hindi (hi), Hinglish (hi-Latn), English (en), Bengali (bn) | Rules, offline | Yes |
| 2 | Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi, Urdu | LLM extraction if key set | Yes if time allows, else Hindi or English |
| 3 | Other Wispr Flow languages (Assamese, Sanskrit, Sindhi, ...) | LLM extraction if key set | Hindi or English |

Web Speech API locales to use: `hi-IN`, `en-IN`, `bn-IN`, `ta-IN`, `te-IN`, `mr-IN`, `gu-IN`, `kn-IN`, `ml-IN`, `pa-IN`, `ur-IN`. Hinglish uses `hi-IN` recognition plus the Hinglish lexicon. Check `speechSynthesis.getVoices()` at startup and fall back to an available voice; show the whisper as text too.

## Parser spec

Output schema:

```python
class Terms(TypedDict, total=False):
    principal: float          # rupees
    rate_value: float         # as spoken, e.g. 3
    rate_basis: str           # "per_hundred" | "percent"
    rate_period: str          # "month" | "year" | "unknown"
    instalment: float
    instalment_period: str    # "day" | "week" | "month"
    instalment_count: int
    duration_months: float
    deduction: float          # advance cut, processing fee, gold purity cut
    counterparty: str         # first name only, e.g. "Ramesh"
    source_spans: dict        # which words produced which term, for the confirm step
```

Number words to handle (Tier 1):

- Digits with separators: `20,000`, `20000`, `2.5`; Devanagari `२०००` and Bengali `২০০০` digits.
- Hindi/Hinglish: ek, do, teen, char, paanch ... sau, hazaar/hajar, lakh; fractions: dedh (1.5), dhai (2.5), saade X (X + 0.5), sava X (X + 0.25), paune X (X - 0.25); "bees hazaar" = 20000.
- Bengali: ek, dui, tin, char, panch ... sho/eksho, hajar, lakh; "taka".
- English: twenty thousand, three percent, two lakh.

Rate phrases:

- "teen rupaye sainkda", "3 rupaye saikda", "3 ka byaj", "3 rupaye per hundred" → `rate_value=3, rate_basis=per_hundred`. The period defaults to `unknown` unless the phrase says mahina/month/mahine or saal/year/salana. **Unknown period → ask.** Do not assume per month even though it is common.
- "3 percent", "3 pratishat" → `rate_basis=percent`.
- Periods: month, year, week, day and **quarter** ("quarterly", "timahi", "traimasik", "तिमाही", "ত্রৈমাসিক"); a quarterly rate is ×4 a year.

Instalment and deduction phrases: "har hafte 1,500", "1,500 mahina", "das hafte", "advance kaat ke", "15% katega".

## Calculator spec (`calculator.py`, pure functions, fully tested)

- `annual_rate(rate_value, rate_period)`: per month → x12, per quarter → x4 (simple, not compounded); per year → as is.
- `simple_interest(principal, annual_rate, months)`.
- `flat_instalment_cost(principal_received, instalment, count)`: total repaid, extra paid.
- `effective_annual_rate(principal_received, instalment, count, period)`: solve for the periodic rate by bisection on the annuity equation, annualise as `(1 + r) ** periods_per_year - 1`. No numpy.
- `bank_comparison(principal, months)`: interest at 7% a year (Kisan Credit Card rate, 2025–26). Keep the reference rate in one constant with a comment linking the RBI source.
- `counter_rate(rate_value, rate_period)`: the one rate to bargain for, halfway from theirs to `FAIR_TARGET_RATE` (12% a year: reachable for a moneylender, unlike the bank's 7%), rounded down to a number people say (3 → 2 rupaye sainkda a month; 10 → 5.5). None at or below 12% a year.
- `balance(deal, payments, as_of)`: simple interest accrues monthly on outstanding principal; each payment clears accrued interest first, then principal. Document this assumption in the code and README.
- Plausibility checks used by the confidence gate: rate per hundred per month above 10, principal above 10 lakh, or instalment count above 520 → confirm before computing.

Round money to whole rupees when speaking. Speak big numbers the Indian way ("1 lakh 20 hazaar").

## Whisper templates (`whispers.py`)

Templates per language, keyed by intent. Example Hinglish set:

- `cost`: "Yeh saal ka {annual}% hai. {months} mahine mein {interest} byaaj."
- `compare`: "Bank kisan loan pe lagbhag {bank_interest}."
- `counter`: "Bolo {lower} rupaye sainkda." / "Poochho: jaldi lautaya to kitna?"
- `below_bank`: "Yeh bank ke 7% se kam hai. Theek lage to boliye: deal pakki." (instead of a counter-offer when the rate is already at or below the bank's)
- `above_bank`: "Bank ke 7% se 5 guna." (at twice the bank's rate or more, shown and spoken)
- `close_deal`: "Theek lage to boliye: deal pakki." (once the lender has come down to the counter-offer)
- One counter-offer per deal: the first is kept on the deal (`counter_annual`) and repeated while their rate is above it, instead of a step down every time; at or below it, `close_deal`.
- `ask_period`: "Poochho: mahine ka ya saal ka?"
- `ask_amount`: "Poochho: kul kitna dena hai?"
- `balance`: "Aapke hisaab se {balance} baaki hai."
- `mismatch`: "Woh {claimed} bol rahe hain. Aapke hisaab se {balance}."

The counter-offer line is a suggestion to ask for, never advice to accept or reject.

## Sample conversations (`demo/scripts/`)

Scripted conversations in the JSON format from "Demo data", playable from the UI (reworked 29 Nov 2026; every script sets `voices` so each person has a woman's or a man's voice):

1. Farmer's loan from a village moneylender, Hinglish (farmer male, moneylender female): 20,000 at "teen rupaye sainkda", period unstated → ask → "mahine ka" → 36% → "Bolo 2 rupaye sainkda" → she comes down to 2 → 24%, "deal pakki" → spoken receipt.
2. Gold loan for school fees, Hinglish (borrower female, jeweller male): 5,000 per gram at 1.5% a month → asks grams → 20 g → 18% → she asks for less → 1.25% → 15%.
3. A woman tailor's home business, Hinglish (her voice female, the lender's male): she borrows 15,000 for a sewing machine, offered 500 a week for 40 weeks (115% a year), haggles it to 450 (61%), then makes the spoken receipt.
4. Spoken receipt and repayments, Bengali (borrower female, lender male): 20,000 at 2 a month for 10 months → receipt confirmed by her → two payments (one confirmed by the lender) → "কত বাকি আছে?" → the lender claims "তিন টাকা বলেছিলাম" and Birbal shows the mismatch with the receipt date.

The contractor-advance and Bengali-moneylender scripts were dropped (29 Nov 2026).

## Testing

- `pytest` must pass inside the container: `docker compose run --rm app pytest -q`.
- `test_terms.py`: at least 50 phrases per Tier 1 language, including fractions, mixed scripts and missing periods.
- `test_calculator.py`: hand-checked values, e.g. 20,000 at 3 per hundred per month for 12 months = 7,200 interest, 36% a year.
- `test_graph.py`: unknown period produces `ask_period`, never a number.
- Log timings per node to the WebSocket response so the UI latency counter is real.

## Coding conventions

- Python 3.12, type hints, small pure functions. No global state except the compiled graph and DB connection.
- Imports of optional providers (Wispr, LLM SDKs) happen inside the adapter, guarded, so a missing key or package never breaks startup.
- Keep dependencies few: fastapi, uvicorn, websockets, langgraph, langchain-core, langchain-groq, langchain-openai (for OpenRouter), pydantic, segno (the sign QR, pure Python), pytest, httpx (for the FastAPI test client). Frontend: react, react-dom, and as build tools vite, @vitejs/plugin-react, tailwindcss, postcss, autoprefixer. Installing them must not require any key.
- No secrets, no audio, and no personal data in logs. Counterparty is a first name only. Lifecycle events go through `backend/obs.py` (`obs.event`): ids, decisions, sizes, status codes, timings. Words only when `LOG_TRANSCRIPTS=1` (local debugging; never on the live link). Browser tracing: `frontend/src/lib/debug.js`, on with `?debug`.
- Write the README for judges: one command, what to click, what they should hear.

## Build order

1. Docker setup, FastAPI serving a static page on port 3000, `/api/health`, `/api/config`. Run the clean-machine check.
2. `numbers.py` and `terms.py` with tests (Hinglish first, then Hindi, English, Bengali).
3. `calculator.py` with tests.
4. Live graph and `/ws`; frontend start button, transcript, whisper text, speechSynthesis, latency counter. Use Web Speech API first so the pipeline works end to end.
5. Wispr Flow speech-to-text: `/api/wispr-token` and the browser WebSocket client, switched on when the key is set. Do this before deal memory; it is the sponsor's tool and the demo's speech engine.
6. Sample conversation buttons and text box.
7. Deal memory: spoken receipt (announce, read back, the lender's confirmation, fingerprint, WhatsApp link), payments with lender confirmation, balance, mismatch against the receipt, "My record" view. The receipt is the second demo highlight after the whisper card; give it the same design care.
8. Optional: LLM ReAct AI path on OpenRouter, with Groq fallback. Test with scripted fake models; the user tests the real providers.
9. UI pass against "UI and design": tokens, fonts, whisper card, every state, screenshots at 390 px and 1440 px. Budget real time for this; presentation is scored through the video.
10. README, deploy the live link over https, final clean-machine check (with and without `WISPR_API_KEY`).
