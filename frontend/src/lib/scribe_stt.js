// Speech-to-text with ElevenLabs Scribe Live (used when the server has an ElevenLabs
// key with Speech to Text access). Docs:
// https://elevenlabs.io/docs/api-reference/speech-to-text/v-1-speech-to-text-realtime
//
// One WebSocket straight to ElevenLabs, opened with a single-use token from our
// backend (/api/scribe-token; the key stays on the server). The shared
// PhraseRecorder (mic.js) finds phrases: audio is streamed only while someone is
// talking, partial text comes back as they speak, and on a pause we "commit" and
// get the final text in about 100 ms. Scribe detects the language itself.
//
// ElevenLabs closes a connection after a quiet spell; the next phrase reconnects
// (its audio is queued meanwhile). Audio is sent only to be turned into text;
// Birbal never saves it. If Scribe fails twice in a row, App moves to the next engine.

import { trace } from "./debug.js";
import { CHUNK_SECONDS, PhraseRecorder, SAMPLE_RATE, pcm16Base64 } from "./mic.js";

const CONNECT_TIMEOUT_MS = 6000;
const FINAL_TIMEOUT_MS = 5000;
const MIN_COMMIT_SECONDS = 0.3; // Scribe closes the session on a shorter commit
// What Scribe sometimes writes for breath or a cough: not a phrase.
const NOISE = /^(h+m+|u+m+|a+h+|हम्म*|उम्म*|अं|হুম|\(.*\)|\[.*\])$/i;
// Errors that won't fix themselves by reconnecting.
const FATAL = new Set(["auth_error", "quota_exceeded", "unaccepted_terms", "resource_exhausted"]);

class ScribeConnection {
  constructor({ onOpen, onPartial, onCommitted, onFail, onClose }) {
    Object.assign(this, { onOpen, onPartial, onCommitted, onFail, onClose });
    this.ready = false;
    this.closed = false;
    this.queue = [];
  }

  async open() {
    const res = await fetch("/api/scribe-token", { method: "POST" });
    if (!res.ok) throw new Error(`token ${res.status}`);
    const { token, ws_url: wsUrl, model } = await res.json();
    const params = new URLSearchParams({
      model_id: model, token, audio_format: `pcm_${SAMPLE_RATE}`, commit_strategy: "manual",
    });
    await new Promise((resolve, reject) => {
      const ws = new WebSocket(`${wsUrl}?${params}`);
      this.ws = ws;
      const timer = setTimeout(() => reject(new Error("connect timeout")), CONNECT_TIMEOUT_MS);
      ws.onmessage = (event) => {
        let msg;
        try { msg = JSON.parse(event.data); } catch { return; }
        if (msg.message_type === "session_started") {
          clearTimeout(timer);
          this.ready = true;
          this.queue.splice(0).forEach((m) => ws.send(m));
          resolve();
          return;
        }
        this.handle(msg);
      };
      ws.onerror = () => { clearTimeout(timer); reject(new Error("socket error")); };
      ws.onclose = (event) => {
        clearTimeout(timer);
        this.closed = true;
        if (!this.ready) reject(new Error(`closed ${event.code} ${event.reason}`));
        this.onClose(event.reason);
      };
    });
  }

  handle(msg) {
    const type = msg.message_type;
    if (type === "partial_transcript") this.onPartial((msg.text || "").trim());
    else if (type === "committed_transcript") this.onCommitted((msg.text || "").trim());
    else if (type === "committed_transcript_with_timestamps") { /* not requested */ }
    else if (msg.error || FATAL.has(type) || /error|exceeded|limited|throttled/.test(type || "")) {
      this.onFail(type || "error", FATAL.has(type));
    }
  }

  send(obj) {
    if (this.closed) return;
    const data = JSON.stringify(obj);
    if (this.ready && this.ws.readyState === WebSocket.OPEN) this.ws.send(data);
    else this.queue.push(data);
  }

  close() {
    this.closed = true;
    try { this.ws?.close(); } catch { /* already closed */ }
  }
}

/** One phrase: chunks stream as the person talks; commit on the pause. */
class ScribePhrase {
  constructor(stt) {
    this.stt = stt;
    this.seconds = 0;
  }

  append(chunk) {
    this.seconds += CHUNK_SECONDS;
    this.stt.sendAudio(chunk, false);
  }

  commit(endedAt) {
    this.stt.commit({ endedAt, keep: true, seconds: this.seconds });
  }

  cancel() {
    // A cough, or Birbal's own voice: commit it anyway (so it isn't glued onto the
    // next phrase) and drop whatever text comes back.
    this.stt.commit({ endedAt: performance.now(), keep: false, seconds: this.seconds });
  }
}

export class ScribeSTT {
  constructor({ onInterim, onFinal, onState, onError, onLevel, onWorking }) {
    Object.assign(this, { onInterim, onFinal, onState, onError, onWorking });
    this.conn = null;
    this.pending = []; // commits waiting for their final text, in order
    this.failures = 0;
    this.recorder = new PhraseRecorder({ openPhrase: () => this.openPhrase(), onLevel });
  }

  get engine() {
    return "elevenlabs";
  }

  get paused() {
    return this.recorder.paused;
  }

  set paused(value) {
    this.recorder.paused = value;
  }

  setLanguage() {
    // Scribe detects the language from the audio; nothing to change.
  }

  async start() {
    this.stopped = false;
    // Connect first, so a key without Speech to Text access falls back straight away.
    try {
      await this.connect();
    } catch (err) {
      trace("scribe.failed", { error: String(err) });
      this.onError?.("scribe-failed");
      return;
    }
    try {
      await this.recorder.start();
    } catch (err) {
      this.conn?.close();
      this.onError?.(err?.name === "NotFoundError" ? "no-mic" : "blocked");
      return;
    }
    this.onState?.("listening");
  }

  stop() {
    this.stopped = true;
    this.recorder.stop(); // commits a phrase in progress
    // Give that last phrase a moment to come back, then close.
    const conn = this.conn;
    setTimeout(() => conn?.close(), this.pending.length ? FINAL_TIMEOUT_MS : 0);
    this.onState?.("idle");
  }

  connect() {
    const t0 = performance.now();
    const conn = new ScribeConnection({
      onPartial: (text) => text && !NOISE.test(text) && this.onInterim?.(text),
      onCommitted: (text) => this.finished(text),
      onFail: (kind, fatal) => this.failed(kind, fatal),
      onClose: (reason) => {
        trace("scribe.closed", { reason });
        if (this.conn === conn) this.conn = null;
        // Commits still waiting will never come back on this connection.
        this.pending.splice(0).forEach((p) => clearTimeout(p.timer));
        this.onWorking?.(false);
      },
    });
    this.conn = conn;
    return conn.open().then(() => {
      trace("scribe.connected", { ms: Math.round(performance.now() - t0) });
      this.failures = 0;
    });
  }

  openPhrase() {
    trace("speech.start");
    if (!this.conn || this.conn.closed) {
      // Reconnect after a quiet spell; this phrase's audio is queued until it opens.
      this.connect().catch((err) => {
        trace("scribe.reconnect failed", { error: String(err) });
        this.failed("connect", false);
      });
    }
    return new ScribePhrase(this);
  }

  sendAudio(chunk, commit) {
    this.conn?.send({
      message_type: "input_audio_chunk",
      audio_base_64: pcm16Base64(chunk),
      commit,
      sample_rate: SAMPLE_RATE,
    });
  }

  commit({ endedAt, keep, seconds }) {
    if (!this.conn || seconds < MIN_COMMIT_SECONDS) return;
    trace("speech.end (pause detected)", { seconds, keep });
    const entry = { endedAt, keep, sentAt: performance.now() };
    entry.timer = setTimeout(() => {
      // No final text: drop this phrase rather than hold up the next ones.
      const i = this.pending.indexOf(entry);
      if (i >= 0) this.pending.splice(i, 1);
      if (!this.pending.length) this.onWorking?.(false);
      this.failed("final timeout", false);
    }, FINAL_TIMEOUT_MS);
    this.pending.push(entry);
    if (keep) this.onWorking?.(true);
    this.conn.send({ message_type: "input_audio_chunk", audio_base_64: "", commit: true,
                     sample_rate: SAMPLE_RATE });
  }

  finished(text) {
    const entry = this.pending.shift();
    if (!entry) return;
    clearTimeout(entry.timer);
    if (!this.pending.some((p) => p.keep)) this.onWorking?.(false);
    trace("stt.text ←", { ms: Math.round(performance.now() - entry.sentAt), keep: entry.keep, text });
    this.failures = 0;
    if (entry.keep && text && !NOISE.test(text)) this.onFinal?.(text, entry.endedAt);
  }

  failed(kind, fatal) {
    trace("scribe.error", { kind, fatal });
    this.failures += 1;
    // Out of credits or no access: switch now. Otherwise one failure can be a blip.
    if (!this.stopped && (fatal || this.failures >= 2)) {
      this.stop();
      this.onError?.("scribe-failed");
    }
  }
}
