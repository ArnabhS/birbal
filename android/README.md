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
- **Speech**: Android's own speech recognition, in the language picked (Auto listens as Hindi, like the web's
  browser speech). Phrases go through the same debouncer as the web (`PhraseDebouncer`, a port of `debounce.js`).
- **Voice**: the ElevenLabs voice from the server's `/api/tts` when the server has that key, else the phone's voice.
- **Earbuds** (settings → Earbuds): Android media buttons through a media session. Double tap (next track) starts or
  stops listening; triple tap (previous track) confirms an open receipt read-back, with the web's rules
  (`EarbudRules`, a port of `earbud_core.js`). Brands map taps differently, so both gestures can be learned.
  Optionally listen through the earbuds' own microphone (they switch to call mode for that).
- **Strings**: the web app's `i18n.js`, copied by `node android/scripts/sync_i18n.mjs` into `app/src/main/assets/i18n.json`.
  Run it after changing UI strings in the web app.

## Privacy

Android's speech recognition (usually Google's) turns what it hears into text; Birbal never saves audio. The text
goes to the Birbal server the app is connected to, and from there to the AI when the server has an AI key. The
server's owner cookie is kept by the app (per server address), so My deals shows only this phone's deals. Earbud
control plays a silent sound made in memory so Android sends the taps to Birbal; it records nothing.

## Limits of this first version

- Works while Birbal is open: the screen stays on while listening or with earbud control on. Android gives a
  background app no microphone; a foreground service would lift that.
- Android's recogniser restarts between phrases; some phones beep each time.
- Settings-only labels (server address, earbud microphone) are English for now.
- Phone calls (Bolna / Twilio) are not started from the app; a call started from the web locks the app's screen the same way.
