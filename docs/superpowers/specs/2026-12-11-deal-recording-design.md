# Deal recording on Android: design

Draft, 11 Dec 2026. Branch `android-app`.

## Why

The person Birbal coaches wants to keep the conversation as proof of what the lender said. Birbal must not become the keeper of that audio: the person decides where it lives.

## Goals

- The person can record a whole deal conversation, from the moment listening starts to the moment it stops, in the Android app.
- At the end they can save the recording on their phone, share it (WhatsApp, Drive, anywhere Android's share menu offers) or delete it.
- The recording is believable: it is continuous (no silence cut out), and the deal keeps a fingerprint of it, so anyone can later confirm a file is the one recorded at that deal and has not been changed.
- Everyone in the conversation is told it is being recorded.

## Non-goals

- The web app (a later step, if wanted).
- Recording without the ElevenLabs key (Scribe). Android's own recognizer owns the mic and gives the app no audio; feeding it our audio (Android 13+) is a possible later step.
- Recording phone calls (Bolna or Twilio).
- Claiming legal validity. The app never says the recording is legal proof.

## Anti-goals (a failure even if it works)

- Audio reaching Birbal's server, the AI, the logs, or any cloud service other than the speech service that already hears it (ElevenLabs Scribe).
- Recording that starts without the person switching it on, or without the other side being told.
- A recording that can be swapped after the fact without the fingerprint showing it.

## Approaches considered

1. **In memory from Scribe's mic (chosen).** The mic the app already reads for Scribe (`AudioRecordMic`) also feeds an AAC encoder; the compressed audio is held in memory and becomes a file only when the person saves or shares. Closest to "Birbal never writes audio to disk"; reuses tested mic code. Cost: needs Scribe; if Android kills the app mid-deal, the recording is lost.
2. **Written to the app's private storage while recording.** Survives a crash, but the audio sits on the phone's disk for the whole deal: a clearer break from the no-audio-on-disk rule.
3. **Our mic for every engine.** On Android 13+, give Android's recognizer our audio so recording works without the ElevenLabs key. Unreliable with Google's recognizer, no help before Android 13, much more risk. Possible later on top of 1.

The user picked 1 (and option A: the whole conversation, not only the agreement).

## Design

### Recording on the phone

- A "Record this deal" switch next to the listen button (or in its dock). Off by default. Shown only when Scribe is the active engine; otherwise it shows "Recording needs ElevenLabs Scribe" and can't be switched on.
- Switched on before or during listening. Recording runs while listening runs; one recording per listening session. It ends at stop, at New deal, at 60 minutes, or when Scribe fails and the app falls back to Android's recognizer (which takes the mic). In every case the app keeps what it has and the card says when and why it stopped.
- **Screen off (decided by the user, 11 Dec 2026):** listening, and recording with it, keep running with the screen locked or the app in the background. A foreground service of type `microphone` (manifest `FOREGROUND_SERVICE` and `FOREGROUND_SERVICE_MICROPHONE`, plus `POST_NOTIFICATIONS` on Android 13+) runs while listening, with an ongoing notification: "Birbal is listening" and, while recording, "· Recording". Tapping it opens the app; it has a Stop action. This also fixes listening in a pocket when recording is off. The service is started from the user's own tap on listen (Android requires the mic service to start while the app is in front).
- When recording starts, Birbal says aloud, in the reply language, that the conversation is being recorded (for example "Yeh baatcheet record ho rahi hai."), and the dock shows a red "Recording" mark with the running time. New i18n key in every Tier 1 language. The notice is captured in the recording (useful as proof). With Birbal's voice muted, the screen tells the person to say it themselves.
- Every mic chunk (16 kHz mono PCM16, 250 ms, continuous at the mic; only `PhraseDetector` drops silence) also goes to an AAC-LC encoder. Today chunks reach only the detector (`mic.start(detector::onChunk)` in `ScribeListener`), so the tap goes in a wrapper around `ScribeListener.Mic`, and encoding runs on its own thread, not the main thread (`AudioRecordMic` posts chunks to main). The encoder (`MediaCodec`, 16 kHz mono, 32 kbps). The encoded frames, each with an ADTS header, are appended to an in-memory buffer. About 240 KB a minute, so 60 minutes is about 14 MB. Raw PCM is never kept.
- The recorder must keep working while Birbal speaks (the mic still runs then; only phrase detection pauses).
- Nothing is written to disk, logs or the network while recording.

### At the end

- When recording ends, the app finishes the encoder, computes SHA-256 of the exact `.aac` bytes, and shows a "Recording" card: length, time, short fingerprint, and three buttons:
  - **Save to phone**: Android's "create document" picker (`ACTION_CREATE_DOCUMENT`, `audio/aac`, name `birbal-deal-<date>-<time>.aac`). No storage permission needed; works from Android 8 (minSdk 26). The person chooses where.
  - **Share**: writes the bytes to `cacheDir/share/`, shares through a `FileProvider` URI with `ACTION_SEND`. The app deletes that folder on the next app start, on New deal and when the recording is deleted (Android gives no signal when the receiving app has finished reading).
  - **Delete**: drops the buffer.
- New deal with an unsaved, unshared recording asks first ("Recording not saved. Delete it?").
- Closing the app drops the recording (it lives in memory).

### The fingerprint on the deal

- When recording ends, the app sends `{"type": "recording", "sha256": "<64 hex>", "seconds": <int>}` over `/ws`, before any New deal reset (New deal ends the recording, sends the fingerprint, then resets). A recording can't outlive the app (it is in memory), so it always belongs to the current session.
- It belongs to the **deal**, not one receipt version, because the recording covers the whole conversation across versions. New `deals` columns `recording_sha256`, `recording_seconds`, `recording_added_at` (by `ALTER TABLE` like the others). If the session's deal is already saved, it is set there; if not, it waits in the session's live state (`live_sessions`, 6 hours) and is written when the deal is first saved.
- Set once per deal, never replaced: a second fingerprint is refused, so a recording can't be swapped later. A malformed hash (not `^[0-9a-f]{64}$`) or seconds outside 1..3600 is refused.
- It is not part of what the lender signed and is not in `terms_fingerprint`. The agreement page says so plainly: "Recording fingerprint (SHA-256), added from the borrower's phone at <time>". The lender's signing page doesn't show it.
- `"recording"` joins `CALL_LOCKED` and the `obs.one_of` kinds in `backend/main.py`.
- The agreement page and `GET /api/agreement/<share token>` show the recording's fingerprint and length when present ("Recording fingerprint (SHA-256)"). The check page shows only "Recording fingerprint on file: yes/no".
- The fingerprint is not audio and not personal data; it is safe to store and show.
- **Check a recording** (in the app, under My deals or the receipt card): the person picks an audio file; the app hashes it on the phone and compares it with the deal's recording fingerprint. Only the hash is compared; the file never leaves the phone.
- A copy that an app re-encoded (WhatsApp can re-encode audio sent as a voice note) won't match. The card says: "Share as a document to keep it exact."

### Privacy wording (changes)

- `CLAUDE.md` product rules: "No audio stored" becomes: Birbal's server never receives or stores audio; in the Android app, with the person's switch on, the phone holds the recording in memory and the person chooses to save or share it; the deal keeps only its fingerprint.
- `android/README.md` and the root README privacy sections say the same. Settings' "Details" line for speech mentions recording when on.
- The app never says "legal proof" or "legal contract".

## Constraints

- No real API keys in tests; mocks only.
- No audio, PII or keys in logs; the fingerprint may be logged only as its first 8 characters.
- Android: Kotlin + Compose, minSdk 26, no new dependencies (MediaCodec, FileProvider, SAF are platform/AndroidX already present; check `androidx.core` is there for FileProvider).
- Backend: pytest must pass; schema change via `ALTER TABLE`.

## Left to the builder

- Exact placement and look of the switch and the card, in the deck's poster style.
- How the encoder is wrapped for unit tests (an interface with a fake, like `ScribeListener.Mic`).
- Whether the recording buffer is a list of frames or one growing array.
