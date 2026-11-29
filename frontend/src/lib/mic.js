// Microphone capture and phrase detection, shared by the cloud speech engines
// (Groq Whisper, Wispr Flow). Audio stays in memory; Birbal never saves it.
//
// mic -> 16 kHz mono -> 250 ms chunks -> a voice-activity check. When speech
// starts, a "phrase" is opened (with the last 500 ms of pre-roll, so the first
// word isn't clipped); chunks are appended while the person talks; after ~0.75 s
// of silence the phrase is committed with the time the speech ended.
//
// A phrase is any object with append(chunk, volume), commit(endedAt) and cancel().

export const SAMPLE_RATE = 16000;
export const CHUNK_SECONDS = 0.25;
const CHUNK_SAMPLES = SAMPLE_RATE * CHUNK_SECONDS;
const PRE_ROLL_CHUNKS = 2;
const END_SILENCE_MS = 750;
const MIN_SPEECH_MS = 250;
const MAX_PHRASE_MS = 15000;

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

export function rms(samples) {
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  return Math.sqrt(sum / samples.length);
}

function pcm16Bytes(float32) {
  const bytes = new Uint8Array(float32.length * 2);
  const view = new DataView(bytes.buffer);
  for (let i = 0; i < float32.length; i++) {
    const s = Math.max(-1, Math.min(1, float32[i]));
    view.setInt16(i * 2, s < 0 ? s * 32768 : s * 32767, true);
  }
  return bytes;
}

export function pcm16Base64(float32) {
  const bytes = pcm16Bytes(float32);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

/** A 16 kHz mono 16-bit WAV file from Float32 chunks. */
export function wavBlob(chunks) {
  const pcm = chunks.map(pcm16Bytes);
  const dataLength = pcm.reduce((n, b) => n + b.length, 0);
  const header = new DataView(new ArrayBuffer(44));
  const text = (offset, s) => [...s].forEach((c, i) => header.setUint8(offset + i, c.charCodeAt(0)));
  text(0, "RIFF");
  header.setUint32(4, 36 + dataLength, true);
  text(8, "WAVE");
  text(12, "fmt ");
  header.setUint32(16, 16, true);          // fmt chunk size
  header.setUint16(20, 1, true);           // PCM
  header.setUint16(22, 1, true);           // mono
  header.setUint32(24, SAMPLE_RATE, true);
  header.setUint32(28, SAMPLE_RATE * 2, true);
  header.setUint16(32, 2, true);
  header.setUint16(34, 16, true);
  text(36, "data");
  header.setUint32(40, dataLength, true);
  return new Blob([header.buffer, ...pcm], { type: "audio/wav" });
}

export class PhraseRecorder {
  /** openPhrase(): returns a new phrase sink when speech starts.
   *  onLevel(volume 0-1, isSpeech): for a level meter, four times a second. */
  constructor({ openPhrase, onLevel }) {
    this.openPhrase = openPhrase;
    this.onLevel = onLevel;
    this.active = false;
    this.paused = false; // while Birbal is speaking, drop what the mic hears
    this.noiseFloor = 0.005;
    this.reset();
  }

  reset() {
    this.buffer = new Float32Array(CHUNK_SAMPLES);
    this.filled = 0;
    this.preRoll = [];
    this.phrase = null;
    this.speechMs = this.silenceMs = this.phraseMs = 0;
  }

  /** Throws the getUserMedia error (err.name "NotAllowedError", "NotFoundError"...). */
  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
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
    this.reset();
    this.active = true;
  }

  stop() {
    this.active = false;
    if (this.phrase && this.speechMs >= MIN_SPEECH_MS) this.phrase.commit(performance.now());
    else this.phrase?.cancel();
    this.phrase = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.ctx?.close();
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
      this.phrase?.cancel();
      this.reset();
      return;
    }
    const volume = rms(chunk);
    const isSpeech = volume > Math.max(0.012, this.noiseFloor * 2.5);
    this.onLevel?.(Math.min(1, volume * 8), isSpeech);
    if (!isSpeech) this.noiseFloor = 0.95 * this.noiseFloor + 0.05 * volume;
    const ms = CHUNK_SECONDS * 1000;

    if (!this.phrase) {
      this.preRoll.push([chunk, volume]);
      if (this.preRoll.length > PRE_ROLL_CHUNKS) this.preRoll.shift();
      if (!isSpeech) return;
      this.phrase = this.openPhrase();
      this.preRoll.forEach(([c, v]) => this.phrase.append(c, v));
      this.preRoll = [];
      this.speechMs = ms;
      this.silenceMs = 0;
      this.phraseMs = ms * PRE_ROLL_CHUNKS;
      return;
    }

    this.phrase.append(chunk, volume);
    this.phraseMs += ms;
    if (isSpeech) {
      this.speechMs += ms;
      this.silenceMs = 0;
    } else {
      this.silenceMs += ms;
    }
    if (this.silenceMs >= END_SILENCE_MS || this.phraseMs >= MAX_PHRASE_MS) {
      const phrase = this.phrase;
      const speechMs = this.speechMs;
      const endedAt = performance.now() - this.silenceMs; // speech ended when silence began
      this.phrase = null;
      this.speechMs = this.silenceMs = this.phraseMs = 0;
      if (speechMs < MIN_SPEECH_MS) phrase.cancel(); // a cough, a door: not a phrase
      else phrase.commit(endedAt);
    }
  }
}
