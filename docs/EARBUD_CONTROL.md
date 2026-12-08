# Earbud control: architecture and build plan

Status: **draft for review, nothing built yet.** Branch: `set-earbuds`.
Target: working and phone-tested by end of day.

## 1. What we are building

With earbuds connected to an Android phone and the Birbal web app open:

| Earbud gesture | What Birbal does |
|---|---|
| **Double tap** | Starts listening. Double tap again stops it (a toggle, like play/pause on a song). |
| **Triple tap** | Says "haan" for the receipt: the borrower's final yes, only while a read-back is waiting. |
| Single tap | Does nothing. (Deliberately different from a music player: a stray single tap must never break anything.) |

No new keys, no new dependencies, no backend change, no install. It stays inside the
hackathon rules: `docker compose up`, port 3000, works without keys. The on-screen ear button
and the on-screen triple-tap button keep working exactly as today, so judges without earbuds lose nothing.

**Scope for today:** Android Chrome, earbuds connected, **screen on** (phone in your lap or hand).
Screen locked in a pocket is **not** a goal today (see section 9).

## 2. How it works (the phenomenon)

1. The earbuds' own firmware detects the tap and sends a standard Bluetooth media command (AVRCP) to the phone.
2. Android turns it into a media key and gives it to the app that owns the active media session.
3. In Chrome, a web page owns a media session while it is **playing audio** and has registered handlers with
   `navigator.mediaSession.setActionHandler(...)`.
4. The page never sees "double tap". It sees `nexttrack` (usually a double tap) or `previoustrack`
   (usually a triple tap). Brands differ: Samsung Galaxy Buds are double = next, triple = previous;
   some Sony models use triple = next. So the mapping must be checkable and changeable.
5. Chrome only treats the page as media if the audio is at least about 5 seconds long and started from a user tap.
   So we play a **silent loop that our code generates in memory** (no file, no download, nothing recorded).

Sources: [Android media buttons](https://developer.android.com/media/legacy/media-buttons),
[Chrome Media Session](https://developer.chrome.com/blog/media-session),
[MDN setActionHandler](https://developer.mozilla.org/en-US/docs/Web/API/MediaSession/setActionHandler),
[Samsung Buds controls](https://www.samsung.com/us/support/answer/ANS00078137/).

## 3. Architecture

```
 Earbuds (firmware)                Android                    Chrome tab: Birbal
 ------------------        --------------------------        ------------------------------------------
 double tap  ──AVRCP──►   media key (next track)   ──►   mediaSession 'nexttrack'  ─┐
 triple tap  ──AVRCP──►   media key (prev track)   ──►   mediaSession 'previoustrack'┤
 single tap  ──AVRCP──►   media key (play/pause)   ──►   'play'/'pause' (ignored)   ─┤
                                                                                     ▼
                                                      earbud.js  (browser glue)
                                                        - silent loop + media session
                                                        - wake lock, watchdog, visibility
                                                        - earcons (tones)
                                                                                     │ raw key + timestamp
                                                                                     ▼
                                                      earbud_core.js  (pure state machine)
                                                        key + state + clock ──► decision
                                                        no browser APIs, unit-tested with node
                                                                                     │ decision
                                                                                     ▼
                                                      App.jsx (existing)
                                          toggle listening ──► startListening / stopListening (unchanged)
                                          confirm        ──► confirmByTaps(fingerprint)      (unchanged)
                                                                                     │
                                                                                     ▼
                                                      /ws  {"type":"confirm","who":"user",
                                                            "method":"triple_tap","fingerprint":...}
                                                      (server code unchanged: it already refuses a stale fingerprint)
```

Why split into two files: the part that decides what a key press *means* (debounce, toggle, "only during a
read-back") has no browser dependencies, so it can be tested fast and exactly. The part that touches the browser
(audio, media session, wake lock) is thin and is tested on your phone.

### Generalised by design

Nothing in the decision code knows about a brand, a gesture or even "earbuds". A **binding table**
(`{ nexttrack: "toggle", previoustrack: "confirm" }`) says which media key triggers which action, and each action has
one rule in `ACTION_RULES` (cooldowns, guards). So it works with any source of media keys (earbuds, a wired headset, a
car stereo, a keyboard), any gesture mapping (Learn mode rewrites the table), and a new action is one more rule plus
one more binding. An action name with no rule is ignored, never thrown on. The controller (`earbud.js`) only talks to
the app through four hooks (`toggle`, `confirm`, `context`, `onChange`), so it has no Birbal-specific code.

A start tone plays *before* the mic opens, even though the engine may still fail; a failure then gets the low double
buzz, so the order is always: tone, result, correction if needed.

### Files

| File | New / changed | Purpose |
|---|---|---|
| `frontend/src/lib/earbud_core.js` | new | Pure state machine: debounce, toggle, confirm rules. |
| `frontend/src/lib/earbud_core.test.js` | new | Unit tests, run with `node --test` (no test library to add). |
| `frontend/src/lib/earbud.js` | new | Silent loop, media session, wake lock, watchdog, earcons, learn mode. |
| `frontend/src/App.jsx` | small change | Create the controller, pass it `toggleListen`, `confirm` and state getters; report results back. |
| `frontend/src/components/Chrome.jsx` (Details) and `Live.jsx` | small change | "Earbuds" chip, Enable/Resume button, last key received, Learn button. |
| `frontend/src/lib/i18n.js` | small change | Strings for hi, hi-Latn, en, bn. |
| `frontend/package.json` | one line | `"test": "node --test src/lib/"`. |
| `README.md`, `CLAUDE.md`, `.env.example` | docs | Earbud setup note; rule updates (section 10). `.env.example` needs nothing: no new variable. |
| backend | **none** | `confirm` with `method: "triple_tap"` already exists and already checks the fingerprint. |

## 4. The state machine (earbud_core.js)

Two separate things, kept apart so they can't confuse each other:

**A. Earbud control mode** (is the media session alive?)

```
 off ──[user taps "Enable earbuds" on screen]──► arming ──[audio playing + handlers set]──► armed
 armed ──[loop lost, retry fails]──► degraded ──[retry succeeds or user taps Resume]──► armed
 armed/degraded ──[user taps "Turn off"]──► off
```

The on-screen tap is required: Chrome will not start audio without one. After a page reload, the first tap anywhere
on the page re-arms it automatically if it was on before (saved in `localStorage`, a flag only).

**B. Listening** (is the mic open?) is owned by the app, as today. The controller only *asks* for a change and
learns the result.

**Decisions** (pure function: `decide(state, key, now) → {action, cooldown...}`)

| Key | Condition | Decision |
|---|---|---|
| double-tap key | armed, not in cooldown, no start/stop in flight | `toggleListen` |
| double-tap key | in cooldown or a start/stop is still in flight | ignore (this is the anti-flip-flop rule) |
| triple-tap key | armed, a read-back is waiting, it has been on screen at least 1.5 s, not in cooldown | `confirm(fingerprint)` |
| triple-tap key | no read-back waiting | ignore, "nothing to confirm" tone, **no side effect** |
| triple-tap key | read-back waiting less than 1.5 s | ignore (a stray key while Birbal is still reading it out can't sign) |
| play / pause / stop / seek keys | any | ignore, and make sure the silent loop is still playing |
| any key | not armed | ignore |

Cooldowns: 700 ms after an accepted double-tap; 2.5 s after an accepted confirm.
Why: some earbuds or Android versions can deliver one gesture as more than one event, and a person may tap
again because nothing seemed to happen. Without a cooldown that would start then immediately stop listening.

### "What if I double-tap by mistake?" (your question)

Same as pausing a song by mistake: it is a toggle, and it is always recoverable.

| Situation | What happens |
|---|---|
| Not listening, you double-tap by mistake | Listening starts: rising two-tone beep, screen shows listening. Double-tap again stops it: falling two-tone beep. |
| Listening, you double-tap by mistake | Listening stops: falling beep. Double-tap again starts it. Nothing is lost: deal terms are kept on the server already (`live_sessions`). |
| You double-tap twice very fast | Second one is inside the 700 ms cooldown and is ignored, so it can't undo the first. A deliberate second double-tap a moment later works. |
| Start takes time (mic opening) and you tap again | Ignored until the start succeeds or fails (max 4 s), then the next double-tap works normally. |
| You single-tap by mistake | Ignored. The silent loop is kept playing so the earbuds stay connected to Birbal. |
| You triple-tap by mistake with no receipt waiting | Short "nothing to confirm" tone. Nothing is signed. |
| You triple-tap while a read-back is waiting | It counts as the borrower's "haan" (section 6). |
| A deal is playing from the demo panel | Same as today's button: the earbud toggle stops the demo first (`toggleListening` already does this). |

Every action is acknowledged by a **tone**, because you can't look at the screen:

| Event | Tone |
|---|---|
| Listening started (confirmed by the engine, not just requested) | rising two-tone |
| Listening stopped | falling two-tone |
| Receipt confirmed | three quick high chimes (then the server's own "pakka kiya" whisper) |
| Nothing to confirm / ignored | one short low tone |
| Failed to start (mic blocked, engine down) | low double buzz, and the screen shows the reason |
| Earbud control lost | low double buzz, and the screen shows "Resume" |

Tones are made with the Web Audio API (no files). The start tone plays **before** the mic opens and the stop tone
**after** it closes, so the tone is never picked up and transcribed.

## 5. Never getting stuck: failure modes and recovery

This is the part that decides whether the feature feels solid. Each risk has a detector and a recovery.

| # | What can go wrong | How we detect it | Recovery |
|---|---|---|---|
| 1 | A single tap (`pause`) pauses the silent loop, so Chrome drops the media session and later taps do nothing | `pause` event on the audio element; also a 1.5 s watchdog checking `audio.paused` | Handler for `pause`/`play` that ignores the key; `pause` event immediately calls `play()` again |
| 2 | Another app (Spotify, YouTube, a call) takes audio focus; loop pauses | Same watchdog and `pause` event | Retry `play()`; if it fails, go to `degraded` and show "Earbud control paused: tap to resume" with an error tone. Resumes on the next on-screen tap |
| 3 | Opening the mic switches the earbuds to call mode and interrupts audio focus (untested) | Same watchdog | Same retry. This is the first thing the phone test checks |
| 4 | One gesture arrives as two events, or the person taps again | Timestamps in the state machine | Cooldowns (section 4) |
| 5 | Double-tap asks to start but the mic never opens (permission, engine failure, Chrome refusing in background) | App reports `onState('listening')` or `onError`; 4 s timeout | Failure tone + the app's existing notice. State goes back to "not listening", so the next double-tap tries again. Never a state where the screen says listening but it is not |
| 6 | Listening is wanted but the engine quietly ended (browser speech ends, Scribe closes the socket after ~20 s of quiet) | Existing engine code restarts browser speech on end, and Scribe reconnects on the next phrase; the controller adds no second restart loop (two loops could fight) | Built-in restarts; a real failure shows through `onError`, the failure tone and the app's notice |
| 7 | Screen turns off after the usual timeout and Chrome stops the mic | Wake Lock released / `visibilitychange` | While armed, request the **Screen Wake Lock** (`navigator.wakeLock`, free, built in to Chrome) so the screen stays on; re-request whenever the tab becomes visible again |
| 8 | Tab reloaded or killed by Android | Page load with `localStorage` flag on | Show "Resume earbud control"; the first tap anywhere re-arms |
| 9 | Triple-tap arrives after the terms changed (read-back is out of date) | Server compares the fingerprint (already built) | Server refuses with `receipt_stale` and speaks the new read-back; we play the "ignored" tone. The person triple-taps again on the new one |
| 10 | Triple-tap arrives twice | 2.5 s cooldown; server also clears the read-back after signing | Second one is ignored |
| 11 | Earbuds map the gestures differently from our defaults | Last-key line in Details shows what arrived; Learn mode | Learn mode (section 7) or remap in the earbud's own app |
| 12 | Both gestures send the same key (earbud can't tell them apart) | Learn mode sees the same key for both; a binding table can't hold one key for two actions | Tell the user plainly, and show how to remap in the earbud app. We do not guess |
| 13 | WebSocket dropped when the triple-tap fires | App's existing `send` queues messages and reconnects | The confirm is queued and sent on reconnect (existing behaviour); the fingerprint check still protects it |
| 14 | Silent loop element garbage-collected or its blob URL revoked | Watchdog finds `audio.src` empty | Rebuild the loop and re-register handlers (one function `arm()` is safe to call repeatedly) |

Design rules that keep it from getting stuck:

- `arm()` and `disarm()` are **idempotent**: calling them twice does no harm.
- The controller holds **no copy of "am I listening"**. It asks the app each time, so the two can't disagree.
- Only one start/stop may be in flight; a timeout (4 s) always releases the lock.
- Every handler is wrapped in try/catch and logs through `debug.js` (`?debug`), never throws into Chrome.
- The state is visible on screen: **Off / On / Paused**, plus the last key received and when.

## 6. Triple-tap as "haan": rules

Existing rule: a spoken "haan" saves nothing; the final yes is three quick taps on the screen, and the tap carries
the read-back's fingerprint. We extend it, not weaken it:

- The earbud triple-tap (`previoustrack`) counts **only** while a read-back is waiting for taps.
- It sends the same message as the screen button: `{"type":"confirm","who":"user","method":"triple_tap","fingerprint":...}`.
  The server cannot tell the difference and needs no change.
- The read-back must have been on screen at least **1.5 s**, so a stray key during the read-out can't sign.
- A stale fingerprint is refused by the server, exactly as today.
- The lender still signs on their own phone (QR). Nothing here touches that.

One honest weakness: an earbud triple-tap is **one** key event, whereas the screen needs three separate taps on a button.
A different app or a car stereo could also send "previous track". The 1.5 s rule, the fingerprint and "only while a
read-back is open" reduce this; they do not remove it. This is your decision (section 11, question 2).

## 7. Learn mode (checks your earbuds' mapping)

In Details → "Test my earbuds":

1. "Double-tap now": the next key received within 10 s is stored as the **start** key.
2. "Triple-tap now": the next key received is stored as the **confirm** key.
3. If both are the same key: show "Your earbuds send the same signal for both. Change one in your earbud app."
4. Saved in `localStorage` (just two key names). Default without learning: double = `nexttrack`, triple = `previoustrack`.

A live line also shows "Last key: nexttrack, 2 s ago" whenever earbud control is on, so a wrong mapping is obvious.

## 8. Privacy and rules

- The silent loop is generated sound, never a recording. Nothing is saved or uploaded. We say so in the README.
- The mic opens **only** at the user's own gesture (the on-screen button or a double-tap), never when earbud
  control is enabled. Enabling only plays silence.
- Tones and the loop use the phone's audio output; no server involved.
- Logs: key names and timings only (`debug.js`), never words.

## 9. Known limits (be honest in the demo)

- **Android Chrome only, screen on.** With the screen locked, Chrome may refuse to open the mic or start speech
  recognition (old Chromium notes say new requests are blocked in a hidden tab; not confirmed for current Chrome).
  The Wake Lock keeps the screen on while armed, which is why the phone-in-lap demo should work.
- Opening the mic may switch Bluetooth earbuds to call mode, so the whisper may sound lower quality, and Chrome might
  briefly interrupt the silent loop (the watchdog handles it). Untested until the phone test.
- Some earbuds can't remap gestures; some use different defaults (Learn mode tells you).
- If another app plays audio, Android may send the earbud keys to that app. The "Paused" state tells the user.
- The wake lock uses battery faster. It is only held while earbud control is on.

## 10. Proposed edits to `CLAUDE.md` (only after you approve)

- Receipt step 3: the final yes is three quick taps on the screen button **or the earbuds' triple-tap
  while the read-back waits**, same fingerprint check.
- "Listening is user-started": the user presses start **or double-taps their earbuds** (after enabling earbud
  control). The mic opens only at that gesture.
- "Say plainly": earbud control plays a generated silent sound so Android sends the earbud taps to the page.
  No audio is recorded or stored.
- Directory layout: `earbud.js`, `earbud_core.js`, `earbud_core.test.js`.

## 11. Decisions I need from you

1. **Double-tap toggles start/stop**, with the cooldown and tones (as you described). OK?
2. **Earbud triple-tap counts as the final yes** with the 1.5 s rule and the fingerprint check. OK, or keep the
   final yes on screen only?
3. **Single tap is ignored** (not play/pause). OK?
4. **Screen kept on while armed** (wake lock) and screen-locked use is out of scope today. OK?
5. **Learn mode** in today's scope (about 45 min), or later with the defaults hard-coded?

## 12. Build order and time (today)

| Step | What | Time |
|---|---|---|
| 1 | `earbud_core.js` + `node --test` tests (all rows in sections 4 and 5 that are pure logic) | 1 h |
| 2 | `earbud.js`: silent loop, media session, wake lock, watchdog, tones | 1.5 h |
| 3 | Wire into `App.jsx`; Enable/Resume chip, state and last-key line; i18n | 1 h |
| 4 | **Phone test** (you, with your earbuds, via the live link or a local https address): checklist below | 1 h |
| 5 | Fixes from the test; Learn mode if approved | 45 min |
| 6 | README note, CLAUDE.md edits, clean-machine check (no keys) | 45 min |

About 6 hours. If step 4 shows a blocker, the fallback is that the on-screen controls keep working, and we
adjust: mapping, loop amplitude, or pre-opening the mic (needs your approval, as it bends the "listen only when
the user presses start" rule).

### Phone test checklist (step 4)

1. Connect earbuds, open the app, tap **Enable earbuds**. Android shows a media notification "Birbal".
2. Double-tap: rising tone, screen shows listening, speak a phrase, a whisper comes back through the earbuds.
3. Double-tap again: falling tone, listening stops. Double-tap again: starts again.
4. Double-tap twice very fast: ends in one clean state, no flip-flop.
5. Single-tap three times: nothing changes; double-tap still works afterwards.
6. Play music in another app, come back: "Paused" appears; tap Resume; double-tap works.
7. Run the Bengali or Hinglish demo until a read-back appears; triple-tap: three chimes, the receipt is marked signed.
8. Change a term after the read-back appears, then triple-tap the old read-back: refused, new read-back is spoken.
9. Leave it on for 10 minutes with the screen untouched: screen stays on, double-tap still works.
10. Check whisper sound quality while the mic is open; note anything worse.

Pass = items 2 to 9 behave exactly as written, with no stuck state.
