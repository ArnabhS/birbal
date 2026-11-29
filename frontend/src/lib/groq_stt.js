// Speech-to-text with Whisper on Groq (used when the server has a Groq key).
//
// The shared PhraseRecorder (mic.js) finds each phrase; when the person pauses,
// the phrase is sent as a small WAV to our backend (/api/transcribe), which holds
// the key and asks Groq's Whisper. Whisper detects the language itself. The
// transcript then goes through the same pipeline as browser speech.
//
// Audio is sent only to be turned into text; Birbal never saves it. If Groq is
// unreachable or over its limit, App falls back to browser speech.

import { trace } from "./debug.js";
import { PhraseRecorder, wavBlob } from "./mic.js";

const TRANSCRIBE_TIMEOUT_MS = 8000;

class UploadPhrase {
  constructor(stt) {
    this.stt = stt;
    this.chunks = [];
  }

  append(chunk) {
    this.chunks.push(chunk);
  }

  cancel() {
    this.chunks = [];
  }

  commit(endedAt) {
    trace("speech.end (pause detected)", { chunks: this.chunks.length, seconds: this.chunks.length / 4 });
    const wav = wavBlob(this.chunks);
    this.chunks = [];
    this.stt.transcribe(wav, endedAt);
  }
}

export class GroqSTT {
  constructor({ onInterim, onFinal, onState, onError, onLevel, onWorking }) {
    this.onInterim = onInterim;
    this.onFinal = onFinal;
    this.onState = onState;
    this.onError = onError;
    this.onWorking = onWorking; // true while a phrase is being turned into text
    this.failures = 0;
    this.recorder = new PhraseRecorder({ openPhrase: () => this.openPhrase(), onLevel });
  }

  get engine() {
    return "groq";
  }

  get paused() {
    return this.recorder.paused;
  }

  set paused(value) {
    this.recorder.paused = value;
  }

  setLanguage() {
    // Whisper detects the language from the audio; nothing to change.
  }

  async start() {
    try {
      await this.recorder.start();
    } catch (err) {
      this.onError?.(err?.name === "NotFoundError" ? "no-mic" : "blocked");
      return;
    }
    this.onState?.("listening");
  }

  stop() {
    this.recorder.stop();
    this.onState?.("idle");
  }

  openPhrase() {
    trace("speech.start");
    return new UploadPhrase(this);
  }

  async transcribe(wav, endedAt) {
    this.onWorking?.(true);
    const t0 = performance.now();
    trace("stt.upload → /api/transcribe", { bytes: wav.size });
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), TRANSCRIBE_TIMEOUT_MS);
    try {
      const res = await fetch("/api/transcribe", {
        method: "POST",
        headers: { "Content-Type": "audio/wav" },
        body: wav,
        signal: controller.signal,
      });
      if (!res.ok) throw new Error(`transcribe ${res.status}`);
      const data = await res.json();
      trace("stt.text ←", { ms: Math.round(performance.now() - t0), lang: data.language, text: data.text });
      this.failures = 0;
      if (data.text) this.onFinal?.(data.text, endedAt);
    } catch (err) {
      trace("stt.failed", { ms: Math.round(performance.now() - t0), error: String(err) });
      // One failure can be a blip; two in a row: switch to browser speech.
      this.failures += 1;
      if (this.failures >= 2) {
        this.stop();
        this.onError?.("groq-failed");
      }
    } finally {
      clearTimeout(timer);
      this.onWorking?.(false);
    }
  }
}
