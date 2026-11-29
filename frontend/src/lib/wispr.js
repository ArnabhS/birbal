// Wispr Flow speech-to-text over its client WebSocket.
// Docs: https://api-docs.wisprflow.ai/websocket_api (protocol as in their quickstart).
//
// Flow: mic -> 16 kHz mono -> 250 ms PCM16 chunks -> a voice-activity check.
// When speech starts we open a Wispr session (sending the last 500 ms we
// buffered, so the first word isn't clipped), stream chunks, and on ~0.7 s of
// silence send "commit". Wispr then returns the final transcript and closes.
// Each phrase is its own session. Audio is sent to Wispr Flow only to be turned into
// text; Birbal never saves it.

const SAMPLE_RATE = 16000;
const CHUNK_SECONDS = 0.25; // Wispr wants equal-length chunks
const CHUNK_SAMPLES = SAMPLE_RATE * CHUNK_SECONDS;
const PRE_ROLL_CHUNKS = 2;
const END_SILENCE_MS = 750;
const MIN_SPEECH_MS = 250;
const MAX_UTTERANCE_MS = 15000;
const FINAL_TIMEOUT_MS = 6000;

// Words Wispr should expect in loan talk (helps recognition).
const DICTIONARY = ["sainkda", "saikda", "byaj", "byaaj", "sood", "hazaar", "lakh", "kist",
  "mahina", "mahine", "rupaye", "dedh", "dhai", "saade", "sava", "paune", "taka", "shotokora",
  "Birbal"];

const TAP_WORKLET = `
class BirbalTap extends AudioWorkletProcessor {
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) this.port.postMessage(ch.slice(0));
    return true;
  }
}
registerProcessor("birbal-tap", BirbalTap);
`;

function rms(samples) {
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  return Math.sqrt(sum / samples.length);
}

function pcm16Base64(float32) {
  const bytes = new Uint8Array(float32.length * 2);
  const view = new DataView(bytes.buffer);
  for (let i = 0; i < float32.length; i++) {
    const s = Math.max(-1, Math.min(1, float32[i]));
    view.setInt16(i * 2, s < 0 ? s * 32768 : s * 32767, true);
  }
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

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
  constructor({ languages, getToken, onInterim, onFinal, onState, onError }) {
    this.languages = languages;
    this.getToken = getToken;
    this.onInterim = onInterim;
    this.onFinal = onFinal;
    this.onState = onState;
    this.onError = onError;
    this.active = false;
    this.paused = false;
    this.everReady = false;
    this.resetVad();
  }

  get engine() {
    return "wispr";
  }

  setLanguage(info) {
    this.languages = info.wispr;
  }

  resetVad() {
    this.buffer = new Float32Array(CHUNK_SAMPLES);
    this.filled = 0;
    this.preRoll = [];
    this.session = null;
    this.speechMs = 0;
    this.silenceMs = 0;
    this.uttMs = 0;
    this.noiseFloor = this.noiseFloor ?? 0.005;
  }

  async start() {
    let token;
    try {
      token = await this.getToken();
    } catch {
      this.onError?.("wispr-failed");
      return;
    }
    this.token = token;
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch (err) {
      this.onError?.(err?.name === "NotFoundError" ? "no-mic" : "blocked");
      return;
    }
    // Chrome resamples the mic to the context rate, so we get 16 kHz directly.
    this.ctx = new AudioContext({ sampleRate: SAMPLE_RATE });
    // Created after awaits, the context can start suspended; listening is user-started.
    if (this.ctx.state === "suspended") await this.ctx.resume();
    const url = URL.createObjectURL(new Blob([TAP_WORKLET], { type: "text/javascript" }));
    await this.ctx.audioWorklet.addModule(url);
    URL.revokeObjectURL(url);
    const source = this.ctx.createMediaStreamSource(this.stream);
    const tap = new AudioWorkletNode(this.ctx, "birbal-tap");
    const mute = this.ctx.createGain();
    mute.gain.value = 0; // keep the graph pulled without playing the mic back
    source.connect(tap).connect(mute).connect(this.ctx.destination);
    tap.port.onmessage = (e) => this.onSamples(e.data);
    // Tokens are short-lived; refresh in the background (getToken caches until near expiry).
    this.refresher = setInterval(() => {
      this.getToken().then((fresh) => { this.token = fresh; }).catch(() => {});
    }, 60_000);
    this.active = true;
    this.resetVad();
    this.onState?.("listening");
  }

  stop() {
    this.active = false;
    clearInterval(this.refresher);
    if (this.session && this.speechMs >= MIN_SPEECH_MS) this.session.commit(performance.now());
    else this.session?.cancel();
    this.session = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.ctx?.close();
    this.onState?.("idle");
  }

  onSamples(samples) {
    if (!this.active) return;
    let offset = 0;
    while (offset < samples.length) {
      const n = Math.min(samples.length - offset, CHUNK_SAMPLES - this.filled);
      this.buffer.set(samples.subarray(offset, offset + n), this.filled);
      this.filled += n;
      offset += n;
      if (this.filled === CHUNK_SAMPLES) {
        this.onChunk(this.buffer);
        this.buffer = new Float32Array(CHUNK_SAMPLES);
        this.filled = 0;
      }
    }
  }

  onChunk(chunk) {
    if (this.paused) {
      // Birbal is speaking: drop what the mic hears, and any half-heard phrase.
      this.session?.cancel();
      this.session = null;
      this.preRoll = [];
      this.speechMs = this.silenceMs = this.uttMs = 0;
      return;
    }
    const volume = rms(chunk);
    const isSpeech = volume > Math.max(0.012, this.noiseFloor * 2.5);
    if (!isSpeech) this.noiseFloor = 0.95 * this.noiseFloor + 0.05 * volume;
    const ms = CHUNK_SECONDS * 1000;

    if (!this.session) {
      this.preRoll.push([chunk, volume]);
      if (this.preRoll.length > PRE_ROLL_CHUNKS) this.preRoll.shift();
      if (!isSpeech) return;
      this.session = this.openSession();
      this.preRoll.forEach(([c, v]) => this.session.append(c, v));
      this.preRoll = [];
      this.speechMs = ms;
      this.silenceMs = 0;
      this.uttMs = ms * PRE_ROLL_CHUNKS;
      return;
    }

    this.session.append(chunk, volume);
    this.uttMs += ms;
    if (isSpeech) {
      this.speechMs += ms;
      this.silenceMs = 0;
    } else {
      this.silenceMs += ms;
    }
    if (this.silenceMs >= END_SILENCE_MS || this.uttMs >= MAX_UTTERANCE_MS) {
      const session = this.session;
      this.session = null;
      if (this.speechMs < MIN_SPEECH_MS) {
        session.cancel(); // a cough, a door: not a phrase
      } else {
        // The phrase ended when the silence began.
        session.commit(performance.now() - this.silenceMs);
      }
      this.speechMs = this.silenceMs = this.uttMs = 0;
    }
  }

  openSession() {
    return new WisprSession({
      wsUrl: this.token.ws_url,
      token: this.token.token,
      languages: this.languages,
      onPartial: (text) => this.onInterim?.(text),
      onFinal: (text, endedAt) => {
        this.everReady = true;
        this.onFinal?.(text, endedAt);
      },
      onFail: (reason, wasReady) => {
        if (wasReady) this.everReady = true;
        // Never got through to Wispr at all: switch to browser speech.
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
