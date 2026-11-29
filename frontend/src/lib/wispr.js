// Wispr Flow speech-to-text over its client WebSocket (used only when the server
// has WISPR_API_KEY). Docs: https://api-docs.wisprflow.ai/websocket_api (protocol as
// in their quickstart).
//
// The shared PhraseRecorder (mic.js) finds phrases; each phrase is one Wispr
// session: chunks stream as the person talks, "commit" on silence, and Wispr
// returns the final transcript and closes. Audio is sent to Wispr Flow only to be
// turned into text; Birbal never saves it.

import { CHUNK_SECONDS, PhraseRecorder, pcm16Base64 } from "./mic.js";

const FINAL_TIMEOUT_MS = 6000;

// Words Wispr should expect in loan talk (helps recognition).
const DICTIONARY = ["sainkda", "saikda", "byaj", "byaaj", "sood", "hazaar", "lakh", "kist",
  "mahina", "mahine", "rupaye", "dedh", "dhai", "saade", "sava", "paune", "taka", "shotokora",
  "Birbal"];

/** One phrase = one Wispr session. */
class WisprSession {
  constructor({ wsUrl, token, languages, onPartial, onFinal, onFail }) {
    this.onPartial = onPartial;
    this.onFinal = onFinal;
    this.onFail = onFail;
    this.queue = [];
    this.position = 0;
    this.ready = false;
    this.finished = false;
    this.committed = false;
    this.lastText = "";
    this.endedAt = null;

    const url = `${wsUrl}?client_key=${encodeURIComponent(`Bearer ${token}`)}`;
    const ws = new WebSocket(url);
    this.ws = ws;
    ws.onopen = () => {
      ws.send(JSON.stringify({
        type: "auth",
        access_token: token,
        language: languages,
        context: { app: { name: "Birbal", type: "other" }, dictionary_context: DICTIONARY },
      }));
    };
    ws.onmessage = (event) => {
      let msg;
      try { msg = JSON.parse(event.data); } catch { return; }
      this.handle(msg);
    };
    ws.onerror = () => this.fail("socket error");
    ws.onclose = () => {
      if (this.finished) return;
      if (this.committed && this.lastText) this.finish(this.lastText);
      else this.fail("closed");
    };
  }

  handle(msg) {
    const status = msg.status;
    // The docs show both an "auth" ack and a "session_started" info event.
    if (status === "auth" || (status === "info" && msg.message?.event === "session_started")) {
      if (!this.ready) {
        this.ready = true;
        this.queue.splice(0).forEach((m) => this.ws.send(m));
      }
      return;
    }
    if (status === "text" || status === "partial" || status === "success") {
      const text = (msg.body?.text ?? msg.text ?? "").trim();
      const final = msg.final === true || status === "success";
      if (final) this.finish(text || this.lastText);
      else if (text) {
        this.lastText = text;
        this.onPartial(text);
      }
      return;
    }
    if (status === "error" || msg.error) this.fail(String(msg.error || msg.message || "error"));
  }

  send(obj) {
    const data = JSON.stringify(obj);
    if (this.ready && this.ws.readyState === WebSocket.OPEN) this.ws.send(data);
    else this.queue.push(data);
  }

  append(chunk, volume) {
    this.send({
      type: "append",
      position: this.position,
      audio_packets: {
        packets: [pcm16Base64(chunk)],
        volumes: [volume],
        packet_duration: CHUNK_SECONDS,
        audio_encoding: "wav",
        byte_encoding: "base64",
      },
    });
    this.position += 1;
  }

  commit(endedAt) {
    this.endedAt = endedAt;
    this.committed = true;
    this.send({ type: "commit", total_packets: this.position });
    this.timer = setTimeout(() => {
      if (!this.finished) this.lastText ? this.finish(this.lastText) : this.fail("timeout");
    }, FINAL_TIMEOUT_MS);
  }

  cancel() {
    this.finished = true;
    clearTimeout(this.timer);
    try { this.ws.close(); } catch { /* already closed */ }
  }

  finish(text) {
    if (this.finished) return;
    this.finished = true;
    clearTimeout(this.timer);
    try { this.ws.close(); } catch { /* already closed */ }
    if (text) this.onFinal(text, this.endedAt ?? performance.now());
  }

  fail(reason) {
    if (this.finished) return;
    this.finished = true;
    clearTimeout(this.timer);
    try { this.ws.close(); } catch { /* already closed */ }
    this.onFail(reason, this.ready);
  }
}

export class WisprSTT {
  constructor({ languages, getToken, onInterim, onFinal, onState, onError, onLevel }) {
    this.languages = languages;
    this.getToken = getToken;
    this.onInterim = onInterim;
    this.onFinal = onFinal;
    this.onState = onState;
    this.onError = onError;
    this.everReady = false;
    this.credentials = null;
    this.recorder = new PhraseRecorder({ openPhrase: () => this.openSession(), onLevel });
  }

  get engine() {
    return "wispr";
  }

  get paused() {
    return this.recorder.paused;
  }

  set paused(value) {
    this.recorder.paused = value;
  }

  setLanguage(info) {
    this.languages = info.wispr;
  }

  async start() {
    try {
      this.credentials = await this.getToken();
    } catch {
      this.onError?.("wispr-failed");
      return;
    }
    try {
      await this.recorder.start();
    } catch (err) {
      this.onError?.(err?.name === "NotFoundError" ? "no-mic" : "blocked");
      return;
    }
    // Tokens are short-lived; refresh in the background (getToken caches until near expiry).
    this.refresher = setInterval(() => {
      this.getToken().then((fresh) => { this.credentials = fresh; }).catch(() => {});
    }, 60_000);
    this.onState?.("listening");
  }

  stop() {
    clearInterval(this.refresher);
    this.recorder.stop();
    this.onState?.("idle");
  }

  openSession() {
    return new WisprSession({
      wsUrl: this.credentials.ws_url,
      token: this.credentials.token,
      languages: this.languages,
      onPartial: (text) => this.onInterim?.(text),
      onFinal: (text, endedAt) => {
        this.everReady = true;
        this.onFinal?.(text, endedAt);
      },
      onFail: (reason, wasReady) => {
        if (wasReady) this.everReady = true;
        // Never got through to Wispr at all: switch to the next speech engine.
        if (!wasReady && !this.everReady) {
          this.stop();
          this.onError?.("wispr-failed");
        }
      },
    });
  }
}

/** Fetches and caches short-lived client tokens from our backend. */
export function tokenFetcher(clientId) {
  let cached = null;
  return async function getToken() {
    if (cached && cached.expiresAt - Date.now() > 60_000) return cached;
    const res = await fetch(`/api/wispr-token?client_id=${encodeURIComponent(clientId)}`, {
      method: "POST",
    });
    if (!res.ok) throw new Error(`token ${res.status}`);
    const data = await res.json();
    cached = { ...data, expiresAt: Date.now() + data.expires_in * 1000 };
    return cached;
  };
}
