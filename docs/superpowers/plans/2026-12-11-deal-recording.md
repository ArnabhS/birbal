# Deal Recording on Android Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Android app records a whole deal conversation in memory (with Scribe on), lets the person save, share or delete it, and the server keeps only its SHA-256 fingerprint on the deal.

**Architecture:** A tee around Scribe's mic sends each 250 ms PCM chunk to an AAC encoder on its own thread; ADTS frames build up in memory. At the end the app hashes the bytes, shows a Recording card (Save via the system "create document" picker, Share via a FileProvider copy in cache, Delete), and sends `{"type": "recording"}` over `/ws`. The server stores the fingerprint on the deal (or holds it in the session until the deal is saved) and shows it on the agreement page. A microphone foreground service keeps Scribe listening and recording with the screen off.

**Tech Stack:** Kotlin + Jetpack Compose (AGP 9.5.3, minSdk 26, compileSdk 37), `MediaCodec` (AAC-LC), `androidx.core` `FileProvider`, Storage Access Framework; FastAPI + SQLite backend; React agreement page.

**Spec:** `docs/superpowers/specs/2026-12-11-deal-recording-design.md`

## Global Constraints

- No real API keys anywhere in testing (Bolna, Twilio, ElevenLabs, Tavily, LLMs): fakes and mocks only. Docker runs use `--env-file /dev/null`. Never read `.env`.
- Never touch the user's container `birbal-app-1`.
- No audio, PII or keys in logs. The recording fingerprint may appear in logs only as its first 8 characters (`obs.safe_id`-style).
- Audio never goes to Birbal's server, the AI or the logs. Nothing is written to disk while recording; a file exists only after the person taps Save or Share.
- Never call the recording or the receipt "legal proof" or a "legal contract".
- Android: no new dependencies. Build and test: `cd android && JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home" ./gradlew -q assembleDebug testDebugUnitTest --console=plain`.
- Backend tests: `docker run --rm --env-file /dev/null -v "$PWD/backend:/app/backend:ro" -v "$PWD/tests:/app/tests:ro" -w /app birbal-app:latest python -m pytest -q -p no:cacheprovider` (all must pass).
- Commits as ArnabhS only, no `Co-Authored-By` trailer. Branch `android-app`. No push.
- Values: 16 kHz mono PCM16 in, AAC-LC 32 kbps out, ADTS (`.aac`, `audio/aac`); 60-minute cap; fingerprint `^[0-9a-f]{64}$`; seconds 1..3600.

## Review Focus

1. **Stop while frames are still encoding**: the last chunk must be in the file and the hash must be over exactly the saved bytes (Task 4 test `stop_flushes_every_chunk_before_hashing`).
2. **The fingerprint message is lost** (socket drops at stop): the app keeps it pending and resends on the next `ready` until the server acknowledges (Task 7 test in `RecordingFlowTest`).
3. **New deal or Scribe failure mid-recording**: recording ends with a reason and the card says it; New deal with an unsaved recording asks first (Task 7).
4. **A second fingerprint for the same deal** is refused, never replaces the first (Task 1/2 tests).
5. **Screen off**: listening with Scribe continues when the activity stops; Android's recognizer path still stops (Task 6, checked on the emulator).

## Ruling made while planning

- Screen-off listening applies to the Scribe engine only. With Android's recognizer, Google's service owns the mic and isn't covered by our foreground service, so `onStop` keeps stopping that path. Recording needs Scribe anyway. If wrong: listening without the key still stops in a pocket, as today.

---

### Task 1: Store the recording fingerprint on a deal

**Files:**
- Modify: `backend/store.py` (SCHEMA `deals`, migrations, new method)
- Test: `tests/test_signing_store.py`

**Interfaces:**
- Produces: `Store.set_recording(owner: str, deal_id: int, sha256: str, seconds: int) -> bool` (True if saved, False if the deal isn't this owner's or already has one). `Store.deal(...)` and `Store.deals(...)` rows gain `recording_sha256` (`''` when none), `recording_seconds` (0), `recording_added_at` (`''`).

- [ ] **Step 1: Write the failing tests**

```python
def test_recording_fingerprint_set_once(fresh_store):
    s = fresh_store
    deal = s.create_deal("o1", "Ramesh", "hi-Latn")
    fp = "a" * 64
    assert s.set_recording("o1", deal, fp, 600) is True
    assert s.set_recording("o1", deal, "b" * 64, 700) is False   # never replaced
    row = s.deal("o1", deal)
    assert (row["recording_sha256"], row["recording_seconds"]) == (fp, 600)
    assert row["recording_added_at"]

def test_recording_fingerprint_only_for_the_owner(fresh_store):
    deal = fresh_store.create_deal("o1", "Ramesh", "hi-Latn")
    assert fresh_store.set_recording("o2", deal, "a" * 64, 60) is False
    assert fresh_store.deal("o1", deal)["recording_sha256"] == ""

def test_old_database_gets_recording_columns(tmp_path):
    # a deals table without the new columns, as an older release made it
    ...create the old `deals` table with sqlite3, then Store(path) and assert the three columns exist
```

- [ ] **Step 2: Run them; expect FAIL** (`AttributeError: set_recording`). Use the backend test command with `-k recording`.
- [ ] **Step 3: Implement.** Add the three columns to `CREATE TABLE deals`; add `_DEAL_MIGRATIONS` and include `("deals", _DEAL_MIGRATIONS)` in the migration loop; `set_recording` is one `UPDATE deals SET ... WHERE id = ? AND owner = ? AND recording_sha256 = ''` returning `rowcount == 1`, with `recording_added_at = now_iso()`.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `Store: a deal can hold one recording fingerprint (SHA-256), never replaced`.

### Task 2: The `/ws` recording message

**Files:**
- Modify: `backend/main.py` (`handle_message`, its docstring, `CALL_LOCKED`, the `obs.one_of` kinds), `backend/memory.py` (`tap_user` path, after `create_deal`)
- Test: `tests/test_live_session.py`

**Interfaces:**
- Consumes: `Store.set_recording` (Task 1).
- Produces: message in `{"type": "recording", "sha256": "<64 hex>", "seconds": <int>, "id": <any>}`; reply `{"type": "recording", "id": ..., "status": "saved" | "waiting" | "refused"}`. `waiting` means stored in `session["memory"]["recording"] = {"sha256", "seconds"}` until the deal is first saved; `memory.py` applies it right after `create_deal` in the triple-tap path and pops it.

- [ ] **Step 1: Write the failing tests** (use the module's existing session helpers):
  - `test_recording_before_receipt_waits_then_lands_on_the_deal`: send `recording` → status `waiting`; make a receipt and confirm with the open read-back's fingerprint → `store.deal(owner, deal_id)["recording_sha256"] == fp` and `"recording" not in session["memory"]`.
  - `test_recording_after_receipt_saved_directly`: after a confirmed receipt, `recording` → `saved`.
  - `test_second_recording_refused`: second message for the same deal → `refused`, first hash kept.
  - `test_bad_recording_refused`: `sha256` "xyz", uppercase hex, 63 chars; `seconds` 0, 3601, "10", True → `refused`, nothing stored.
  - `test_reset_drops_waiting_recording`: `waiting`, then `reset` → memory empty.
  - `test_recording_locked_during_call`: with a live call for the owner, `recording` gets the `call_on` result (it is in `CALL_LOCKED`).
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** in `handle_message`: validate `sha256` with `re.fullmatch(r"[0-9a-f]{64}", ...)` and `seconds` as a real `int` (not bool) in 1..3600; if `memory.receipt_deal_id` names this owner's deal → `set_recording` → `saved`/`refused`; else if `memory.recording` already set → `refused`; else stash → `waiting`. Log `obs.event("recording.in", s=..., status=..., fp=sha256[:8])`. Add `"recording"` to `CALL_LOCKED` and to the `control.in` `one_of` set.
- [ ] **Step 4: Run; expect PASS; then the full backend suite.**
- [ ] **Step 5: Commit** `/ws recording message: the fingerprint goes on the deal, or waits for the receipt`.

### Task 3: Show the fingerprint on the agreement page, My deals and the check page

**Files:**
- Modify: `backend/memory.py` (`deal_view`), `backend/main.py` (`agreement_view`, `agreement_details`, check page body, `whispers.CHECK_PAGE` lines if the label lives there), `backend/whispers.py` (check-page line in every Tier 1 language), `frontend/src/agreement.jsx`
- Test: `tests/test_signing_api.py`

**Interfaces:**
- Produces: `deal_view(...)["recording"]` and `GET /api/agreement/<token>` `"recording"`: `{"sha256": str, "seconds": int, "added_at": str}` or `None`. Check page line: recording fingerprint on file yes/no.

- [ ] **Step 1: Write the failing tests**: agreement API returns `recording` after `set_recording` and `None` before; `/api/deals` view has it; the check page contains the "on file" line in Hinglish and English and never the hash itself.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** `agreement_view` takes the deal row (look it up by `receipt["deal_id"]`; add `Store.deal_by_id(deal_id)` if no owner-free lookup exists). `agreement.jsx`: a section after the signatures, heading "Recording fingerprint (SHA-256)", the full hash in mono, length in minutes, and "added from the borrower's phone at <time>; not part of what was signed". Keep `/api/agreement`'s documented field list in `CLAUDE.md` in step (Task 8).
- [ ] **Step 4: Run backend tests; `cd frontend && npm ci && npm run build` must succeed.**
- [ ] **Step 5: Commit** `Agreement page, My deals and check page show the recording fingerprint`.

### Task 4: The recorder (pure Kotlin, unit-tested)

**Files:**
- Create: `android/app/src/main/java/app/birbal/recording/Recorder.kt`
- Test: `android/app/src/test/java/app/birbal/recording/RecorderTest.kt`

**Interfaces:**
- Produces:
  - `interface AudioEncoder { fun encode(pcm: ShortArray): ByteArray; fun finish(): ByteArray; fun release() }` (returns ADTS bytes ready to append).
  - `enum class StopReason { STOPPED, NEW_DEAL, LIMIT, SCRIBE_FAILED, MIC_LOST }`
  - `data class Recording(val bytes: ByteArray, val seconds: Int, val sha256: String, val startedAt: Long, val reason: StopReason)`
  - `class Recorder(newEncoder: () -> AudioEncoder, worker: java.util.concurrent.Executor, now: () -> Long, onLimit: () -> Unit)` with `val active: Boolean`, `fun start()`, `fun onChunk(pcm: ShortArray)`, `fun stop(reason: StopReason, done: (Recording?) -> Unit)` (`done` gets null if nothing was recorded), `val elapsedSeconds: Int`. Constant `MAX_SECONDS = 3600`.
  - `fun sha256Hex(bytes: ByteArray): String`

- [ ] **Step 1: Write the failing tests** (fake encoder returning e.g. `byteArrayOf(chunk[0].toByte())` per chunk and `byteArrayOf(99)` on finish; a queue-backed manual executor):
  - `chunks_encode_in_order_off_the_caller`: three chunks, run executor → bytes `[1,2,3,99]`; before running, nothing encoded.
  - `stop_flushes_every_chunk_before_hashing`: chunks queued, `stop` → `done` only after the executor runs; `sha256 == sha256Hex(bytes)`.
  - `seconds_count_audio_not_wall_clock`: 8 chunks of 4000 samples → `seconds == 2`.
  - `cap_stops_at_an_hour`: feed 14400 chunks → `onLimit` called once, chunks after it ignored.
  - `stop_without_chunks_gives_null`, `chunk_when_inactive_ignored`, `start_twice_keeps_first`.
  - `sha256Hex` of `"abc"` bytes equals `ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** Bytes collect in a `ByteArrayOutputStream` touched only on the worker; `done` is called from the worker (the caller posts to main). Recorder never logs or writes files.
- [ ] **Step 4: Run; expect PASS.**
- [ ] **Step 5: Commit** `Recorder: a deal recording held in memory, encoded off the main thread, with its SHA-256`.

### Task 5: AAC encoder, ADTS header and the mic tee

**Files:**
- Create: `android/app/src/main/java/app/birbal/recording/AacEncoder.kt`, `android/app/src/main/java/app/birbal/recording/TeeMic.kt`
- Modify: `android/app/src/main/java/app/birbal/BirbalViewModel.kt` (wrap `AudioRecordMic` in `TeeMic`)
- Test: `android/app/src/test/java/app/birbal/recording/AdtsTest.kt`, `TeeMicTest.kt`

**Interfaces:**
- Produces: `fun adtsHeader(payloadBytes: Int): ByteArray` (7 bytes, AAC-LC profile 1, sampling index 8 = 16000 Hz, 1 channel, no CRC); `class MediaCodecAac : AudioEncoder` (`MediaCodec.createEncoderByType("audio/mp4a-latm")`, `KEY_AAC_PROFILE` LC, 16000, mono, `KEY_BIT_RATE` 32000; drops codec-config output; prefixes each frame with `adtsHeader`); `class TeeMic(inner: ScribeListener.Mic, tap: (ShortArray) -> Unit) : ScribeListener.Mic` (passes each chunk to `tap` then to the listener's `onChunk`).

- [ ] **Step 1: Write the failing tests**: `adtsHeader(100)` equals `FF F1 60 40 0D 7F FC` (frame length 107, buffer fullness 0x7FF); `adtsHeader` rejects payloads over 8184 bytes; `TeeMic` sends the same chunk to tap and listener, in that order, and `stop` stops the inner mic.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** `MediaCodecAac` isn't unit-tested (needs a device); keep it thin. In the view model, `AudioRecordMic(...)` becomes `TeeMic(AudioRecordMic(...)) { recorder.onChunk(it) }`.
- [ ] **Step 4: Run; expect PASS.** Build the APK.
- [ ] **Step 5: Commit** `AAC encoder with ADTS frames, and a tee that copies Scribe's mic to the recorder`.

### Task 6: Listening service (screen off)

**Files:**
- Create: `android/app/src/main/java/app/birbal/ListeningService.kt`
- Modify: `AndroidManifest.xml` (permissions `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_MICROPHONE`, `POST_NOTIFICATIONS`; `<service android:name=".ListeningService" android:foregroundServiceType="microphone" android:exported="false"/>`), `MainActivity.kt` (`onStop` stops only the Android-recognizer path; ask notification permission on Android 13+ at the first listen), `BirbalViewModel.kt` (start the service in `startListening` when the engine is Scribe, stop it in `stopListening`; update its text when recording changes)

**Interfaces:**
- Produces: `ListeningService.start(context, recording: Boolean)`, `ListeningService.update(context, recording: Boolean)`, `ListeningService.stop(context)`; companion `var onStopTapped: (() -> Unit)?` set by the view model (the notification's Stop action calls it). Notification channel `listening`, low importance, ongoing; text "Birbal is listening" plus " · Recording" while recording; tap opens `MainActivity`.

- [ ] **Step 1: Implement** (Android framework code; no unit test). `startForeground(id, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)` on API 29+.
- [ ] **Step 2: Verify on the emulator** against a keyless mock server that says `speech.elevenlabs` is on and returns a token, with a local WebSocket stub that answers `session_started` (no real ElevenLabs). Start listening, press Home: the notification shows, `adb logcat` shows mic chunks continuing; Stop in the notification ends listening. With Android's recognizer, Home still stops listening.
- [ ] **Step 3: Commit** `Listening service: Scribe listening keeps running with the screen off, with a notification and Stop`.

### Task 7: Recording in the app: switch, notice, card, save, share, delete, check

**Files:**
- Create: `android/app/src/main/java/app/birbal/recording/RecordingText.kt` (Android-only strings in hi, hi-Latn, en, bn; others fall back to English), `android/app/src/main/java/app/birbal/recording/RecordingFlow.kt` (pure state: pending fingerprint, saved/shared flags, reply handling), `android/app/src/main/java/app/birbal/ui/RecordingCard.kt`, `android/app/src/main/res/xml/share_paths.xml`
- Modify: `BirbalViewModel.kt`, `ui/Live.kt` (switch and timer in `ListenDock`, the card), `ui/Deals.kt` ("Check a recording" on a deal with a fingerprint), `MainActivity.kt` (launchers: `CreateDocument("audio/aac")`, `OpenDocument`; share intent; delete `cacheDir/share` on create), `AndroidManifest.xml` (`FileProvider` authority `app.birbal.share`)
- Test: `android/app/src/test/java/app/birbal/recording/RecordingFlowTest.kt`

**Interfaces:**
- Consumes: `Recorder`, `TeeMic`, `ListeningService`, the `/ws` `recording` message and its reply (Task 2), `deal.recording` from `/api/deals` (Task 3).
- Produces: view-model state `recordOn: Boolean` (switch; off by default, not persisted), `recordingSeconds: Int`, `recording: Recording?` (the finished one), `recordingKept: Boolean` (saved or shared), `confirmDropRecording: Boolean` (New deal dialog); functions `toggleRecord()`, `saveRecording(uri)`, `shareRecording()`, `deleteRecording()`, `checkRecording(dealId, uri)`. `RecordingFlow` holds `pending: List<Pair<String, Int>>` (oldest first; a reply acknowledges the oldest) and decides `fun onRecorded(r: Recording): JSONObject` (the message), `fun onReply(status: String)`, `fun onReady(): List<JSONObject>` (resend everything still pending).

Behaviour (from the spec):
- Switch shown only when `scribeOn`; otherwise disabled with "Recording needs ElevenLabs Scribe".
- Recording starts when the switch is on and listening is running (whichever comes second). Birbal then speaks the notice in the reply language (e.g. hi-Latn "Yeh baatcheet record ho rahi hai."); when `muted`, a notice on screen tells the person to say it themselves. Dock shows a red mark and `mm:ss`.
- Ends at stop (`STOPPED`), New deal (`NEW_DEAL`, before the `reset` is sent), the cap (`LIMIT`), `CLOUD_FAILED` fallback (`SCRIBE_FAILED`), or a mic error (`MIC_LOST`). The card states length, start time, short fingerprint (first 8), why it ended when not `STOPPED`, and the fingerprint status (saved on the deal / waiting for the receipt / not saved).
- Save: `CreateDocument("audio/aac")` named `birbal-deal-<yyyyMMdd-HHmm>.aac`, write bytes, mark kept. Share: write to `cacheDir/share/<same name>`, `FileProvider` URI, `ACTION_SEND` with `FLAG_GRANT_READ_URI_PERMISSION`, mark kept; card line "Share as a document to keep it exact." Delete: drop it and clear `cacheDir/share`.
- New deal with a finished, unkept recording (or one running) shows a dialog "Recording not saved. Delete it?"; Cancel keeps everything.
- Check a recording: `OpenDocument("audio/*")`, hash the stream on a background thread, compare with the deal's `recording.sha256`, show "Matches this deal's recording" or "Doesn't match: this isn't the same file".

- [ ] **Step 1: Write the failing `RecordingFlowTest`**: message shape `{"type":"recording","sha256":...,"seconds":...}`; `onReady` resends what is pending and returns an empty list after `onReply("saved")`, `("waiting")` or `("refused")`; `onRecorded` while an earlier fingerprint is still pending keeps both pending, oldest first (both are sent; the server refuses a second one for the same deal, and a new deal's one waits).
- [ ] **Step 2: Run; expect FAIL. Step 3: Implement `RecordingFlow`; run; PASS.**
- [ ] **Step 4: Wire the view model, UI and activity.** Handle `type == "recording"` replies in the socket message handler; call `flow.onReady()` on `ready`.
- [ ] **Step 5: Build; run all unit tests; emulator check** with the mock from Task 6: record ~20 s of emulator mic, stop, the card appears; Save writes a file that plays in the emulator's Files app; Share opens the share sheet; New deal asks; Check a recording on the saved file says it matches. Use no real keys.
- [ ] **Step 6: Commit** `Android: record a deal in memory, then save, share or delete it; the fingerprint goes to the deal`.

### Task 8: Words and docs

**Files:**
- Modify: `CLAUDE.md` (product rule "No audio stored" → server never receives or stores audio; Android, with the person's switch on, holds the recording in memory and the person chooses to save or share; the deal keeps only its fingerprint. Data model `deals(...)` gains the three columns; `/api/agreement` field list gains `recording`; `/ws` messages list gains `recording`; `android/` layout lists `recording/` and `ListeningService`), `README.md` privacy section, `android/README.md` (recording, screen-off listening, permissions), `ui/Settings.kt` details line ("Recording: on this phone only, when you switch it on").
- [ ] **Step 1: Edit the docs; no claim of legal proof; say plainly ElevenLabs Scribe still hears the speech to turn it into text.**
- [ ] **Step 2: Full backend suite and Android build + tests pass.**
- [ ] **Step 3: Commit** `Docs: deal recording on Android, the fingerprint on the deal, screen-off listening`.
