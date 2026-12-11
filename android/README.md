# Birbal for Android

A native Android app (Kotlin + Jetpack Compose) for the same Birbal backend. The server does all the
understanding and every number; the app listens, shows the cards and speaks the whispers, like the web app.
It is not part of `docker compose up` (the judges' path stays the web app).

## Run it

1. Start the backend: `docker compose up` in the repo root (no keys needed).
2. Open `android/` in Android Studio, let Gradle sync, and run the `app` configuration on an emulator or a phone.
3. The app looks for the server at `http://10.0.2.2:3000` (an emulator's view of your laptop). To change it,
   tap the settings icon (top right) → Server address → Connect:
   - a phone on the same Wi-Fi: `http://<your laptop's LAN address>:3000` (debug builds allow plain http);
   - the live link: its `https://` address.

   From the command line (debug builds): `adb shell am start -n app.birbal/.MainActivity --es server http://10.0.2.2:3000`.
   If the emulator can't reach `10.0.2.2`, use `adb reverse tcp:3000 tcp:3000` and `http://localhost:3000`.

Build without Android Studio: `cd android && ./gradlew assembleDebug` (needs `JAVA_HOME`, e.g. Android Studio's
bundled JDK: `/Applications/Android Studio.app/Contents/jbr/Contents/Home`). Unit tests: `./gradlew testDebugUnitTest`.

## What it does

- **Live coach, My deals, Demo**: the same three screens as the web app, the same cards (whisper, question,
  calculation, the AI's streamed answer, the receipt with three taps and the lender's QR, balance, mismatch).
- **Speech**: the same engines as the web, in the same order. **ElevenLabs Scribe** when the server has an
  ElevenLabs key with Speech to Text access: the app gets a single-use token from the server's `/api/scribe-token`
  and streams the microphone (16 kHz, only while someone is talking) straight to ElevenLabs. Scribe detects the
  language itself, so Auto really is automatic. If Scribe fails (no access, out of credits, unreachable), the app
  moves to **Android's own speech recognition** and keeps listening. Android's recognizer listens in the language
  picked. In Auto it starts in the phone's own language (a Bengali phone listens in Bengali, an English one in
  Hinglish), then follows the language Birbal last heard. Google's online recognizer hears one language per
  phrase, so without Scribe, Auto can't switch from Hindi to Bengali mid-deal by itself: pick Bengali for a
  Bengali deal. Phrases go through the same debouncer as the web (`PhraseDebouncer`, a port of `debounce.js`);
  Scribe's phrase detection is `PhraseDetector`, a port of `mic.js`.
- **Voice**: the ElevenLabs voice from the server's `/api/tts` when the server has that key, else the phone's voice.
- **Earbuds** (settings → Earbuds): Android media buttons through a media session. Double tap (next track) starts or
  stops listening; triple tap (previous track) confirms an open receipt read-back, with the web's rules
  (`EarbudRules`, a port of `earbud_core.js`). Brands map taps differently, so both gestures can be learned.
  Optionally listen through the earbuds' own microphone (they switch to call mode for that).
- **Record this deal** (the switch above the listen dock; needs Scribe): Birbal says it is recording, then keeps
  the conversation in the phone's memory (AAC, 16 kHz mono, at most an hour). When listening stops, a card offers
  **Save to phone** (Android's file picker), **Share** (WhatsApp and others; share as a document so the file stays
  the same) and **Delete**. New deal asks before dropping an unsaved recording. Only the recording's SHA-256
  and length go to the server, with the deal; My deals has **Check a recording**, which hashes a file you pick
  and says whether it matches.
- **Screen off**: while Scribe is listening, a foreground service (a "Sun raha hoon…" notification with a Stop
  button) keeps the microphone on when the screen is off or Birbal is in the background. Android's own
  recognizer can't run in the background, so without Scribe, leaving the app stops listening.
- **Strings**: the web app's `i18n.js`, copied by `node android/scripts/sync_i18n.mjs` into `app/src/main/assets/i18n.json`.
  Run it after changing UI strings in the web app.

## Privacy

With an ElevenLabs key on the server, speech goes to ElevenLabs Scribe to be turned into text; otherwise
Android's speech recognition (usually Google's) does it. Either way Birbal never saves audio. The text
goes to the Birbal server the app is connected to, and from there to the AI when the server has an AI key. The
server's owner cookie is kept by the app (per server address), so My deals shows only this phone's deals. Earbud
control plays a silent sound made in memory so Android sends the taps to Birbal; it records nothing.

A deal recording is made only when you switch it on, and stays on the phone: it is held in memory until you
save, share or delete it, and the server gets only its fingerprint (SHA-256) and length. Scribe still hears the
same speech to turn it into text. A shared copy is written to the app's cache and removed on New deal and at the
next start. The fingerprint shows a file is unchanged; it is not legal proof.

**Permissions**: microphone (asked when you first listen), notifications (asked once after the microphone, for
the listening notification), foreground service of type microphone (screen-off listening with Scribe), Bluetooth
connect (earbud microphone), internet.

## Limits of this first version

- Without Scribe, works only while Birbal is open (the screen stays on while listening): Android's recognizer
  doesn't run in the background. With Scribe, listening continues with the screen off.
- Android's recogniser restarts between phrases; some phones beep each time.
- Settings-only labels (server address, earbud microphone) are English for now.
- Phone calls (Bolna / Twilio) are not started from the app; a call started from the web locks the app's screen the same way.
