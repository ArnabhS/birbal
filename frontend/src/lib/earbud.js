// Earbud control, the browser part: double tap on the earbuds starts or stops listening,
// triple tap is the borrower's "haan" while a read-back waits.
//
// How: the earbuds send a media key (AVRCP); Android gives it to the app that owns the
// media session; Chrome gives a page a media session while it plays audio. So we play a
// silent loop that this file generates in memory (nothing recorded, nothing stored) and
// register handlers with navigator.mediaSession. What a key *means* is decided by the
// pure rules in earbud_core.js.
//
// Never-stuck rules: arm() and disarm() can be called any number of times; this class
// keeps no copy of "am I listening" (it asks the app each time); only one start or stop
// is in flight at a time, and a timeout always releases it; a watchdog restarts the loop
// if anything pauses it; every handler is wrapped so nothing throws into Chrome.

import { trace } from "./debug.js";
import {
  DEFAULT_MAPPING, bindingsFromMapping, classifyLearnedKey, decide, initialState, settle, validMapping,
} from "./earbud_core.js";
import { storageGet, storageSet } from "./text.js";

const FLAG = "birbal.earbud"; // "1" when earbud control was on (only a flag)
const MAP_KEY = "birbal.earbud.map"; // the two learned key names
const WATCHDOG_MS = 1500;
const ACTIONS = ["nexttrack", "previoustrack", "play", "pause", "stop", "seekbackward", "seekforward"];

// Tones: [frequency Hz, seconds]. Every action is acknowledged by ear, because the
// person can't look at the screen.
const TONES = {
  start: [[660, 0.09], [880, 0.12]], // rising: listening
  stop: [[880, 0.09], [660, 0.12]], // falling: stopped
  confirmed: [[988, 0.08], [988, 0.08], [1319, 0.2]], // three chimes: "haan" saved
  nothing: [[300, 0.14]], // one low tone: nothing to confirm / not accepted
  failed: [[240, 0.12], [190, 0.2]], // low double buzz: did not work
};

/** A 10 s silent WAV, made in memory. One sample in 400 is 1 (of 32767): still inaudible,
 *  but not exact zeros, which some audio pipelines treat as "no sound" and drop. */
export function silentWavUrl(seconds = 10, rate = 8000) {
  const n = seconds * rate;
  const buf = new ArrayBuffer(44 + n * 2);
  const v = new DataView(buf);
  const str = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF");
  v.setUint32(4, 36 + n * 2, true);
  str(8, "WAVEfmt ");
  v.setUint32(16, 16, true);
  v.setUint16(20, 1, true); // PCM
  v.setUint16(22, 1, true); // mono
  v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true);
  v.setUint16(32, 2, true);
  v.setUint16(34, 16, true);
  str(36, "data");
  v.setUint32(40, n * 2, true);
  for (let i = 0; i < n; i += 400) v.setInt16(44 + i * 2, 1, true);
  return URL.createObjectURL(new Blob([buf], { type: "audio/wav" }));
}

function loadMapping() {
  try {
    const m = JSON.parse(storageGet(MAP_KEY) || "null");
    if (validMapping(m)) return m;
  } catch { /* fall through */ }
  return { ...DEFAULT_MAPPING };
}

export class Earbud {
  /**
   * hooks:
   *   toggle()   → Promise<"started" | "stopped" | "failed">   start or stop listening (the app's own)
   *   confirm(fp)                                              send the three-tap confirmation
   *   context()  → { listening, readbackFp, readbackSince }    what the app knows now
   *   onChange(snapshot)                                       something to show changed
   */
  constructor(hooks) {
    this.hooks = hooks;
    this.state = "off"; // off | arming | armed | degraded
    this.reason = null; // why it is not armed: "blocked" | "audio" | "unsupported"
    this.core = initialState();
    this.mapping = loadMapping(); // { start, confirm }: the two gestures, as the Learn screen shows them
    this.bindings = bindingsFromMapping(this.mapping); // key → action: what the decision rules use
    this.lastKey = null; // { key, at }
    this.learning = null;
    this.audio = null;
    this.url = null;
    this.ctx = null;
    this.wake = null;
    this.timer = null;
    this.onVisible = () => {
      if (this.state === "off" || document.visibilityState !== "visible") return;
      this._ensurePlaying();
      this._wake();
    };
  }

  static supported() {
    return typeof navigator !== "undefined" && "mediaSession" in navigator && typeof Audio !== "undefined";
  }

  /** Was it on before this page load? Then the first tap anywhere may re-arm it (Chrome needs a tap). */
  wanted() {
    return storageGet(FLAG) === "1";
  }

  snapshot() {
    return {
      supported: Earbud.supported(), state: this.state, reason: this.reason, lastKey: this.lastKey,
      mapping: this.mapping, wakeLock: !!this.wake && !this.wake.released,
    };
  }

  _emit() {
    try { this.hooks.onChange?.(this.snapshot()); } catch (err) { trace("earbud.onChange failed", { error: String(err) }); }
  }

  _set(state, reason = null) {
    this.state = state;
    this.reason = reason;
    trace(`earbud.state ${state}`, reason ? { reason } : undefined);
    this._emit();
  }

  // --- arm / disarm: safe to call repeatedly ----------------------------------------------

  /** Needs a tap on the page (Chrome won't start audio otherwise). Resolves true when armed. */
  async arm() {
    if (!Earbud.supported()) {
      this._set("off", "unsupported");
      return false;
    }
    if (this.state === "arming") return false;
    if (this.state === "armed") return this._ensurePlaying();
    storageSet(FLAG, "1");
    this._set("arming");
    try {
      this._ensureAudio();
      this._ensureTones();
      await this.ctx?.resume?.();
      const played = await this._play();
      if (this.state !== "arming") {
        // Turned off while starting: stay off, and don't leave the loop playing.
        try { this.audio?.pause(); } catch { /* already stopped */ }
        return false;
      }
      if (!played) {
        this._set("off", "blocked");
        return false;
      }
      this._register();
      this._mediaState();
      await this._wake();
      this._startWatch();
      document.addEventListener("visibilitychange", this.onVisible);
      this._set("armed");
      return true;
    } catch (err) {
      trace("earbud.arm failed", { error: String(err) });
      this._set("off", "blocked");
      return false;
    }
  }

  disarm() {
    clearInterval(this.timer);
    this.timer = null;
    document.removeEventListener("visibilitychange", this.onVisible);
    this.learning = null;
    this._set("off"); // before pause(): the 'pause' event below must not restart the loop
    storageSet(FLAG, "0");
    try { this.audio?.pause(); } catch { /* already stopped */ }
    this._unregister();
    try { navigator.mediaSession.playbackState = "none"; } catch { /* not supported */ }
    try { this.wake?.release(); } catch { /* already released */ }
    this.wake = null;
    this._emit();
  }

  // --- the silent loop, media session, wake lock ------------------------------------------

  _ensureAudio() {
    if (this.audio && this.audio.src) return;
    if (!this.url) this.url = silentWavUrl();
    const a = new Audio();
    a.src = this.url;
    a.loop = true;
    a.preload = "auto";
    a.setAttribute("playsinline", "");
    // Anything that pauses the loop drops the media session, so every pause starts it again.
    const again = () => { if (this.state !== "off") this._ensurePlaying(); };
    a.addEventListener("pause", again);
    a.addEventListener("ended", again);
    this.audio = a;
  }

  _ensureTones() {
    if (this.ctx) return;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (AC) {
      try { this.ctx = new AC(); } catch { this.ctx = null; }
    }
  }

  async _play() {
    try {
      this._ensureAudio();
      await this.audio.play();
      return true;
    } catch (err) {
      trace("earbud.play failed", { error: String(err) });
      return false;
    }
  }

  /** Keep the loop playing. After arming, a failure means "degraded": the screen offers Resume. */
  async _ensurePlaying() {
    if (this.state === "off") return false;
    const ok = await this._play();
    if (this.state === "off") return false;
    if (ok) {
      this._mediaState();
      if (this.state === "degraded") this._set("armed");
      return true;
    }
    if (this.state !== "degraded" && this.state !== "arming") this._set("degraded", "audio");
    return false;
  }

  _mediaState() {
    try {
      const ms = navigator.mediaSession;
      ms.playbackState = "playing";
      ms.metadata = new MediaMetadata({
        title: "Birbal earbud control",
        artist: "Double-tap: listen · Triple-tap: yes",
      });
    } catch { /* metadata is only a nicety */ }
  }

  _register() {
    for (const action of ACTIONS) {
      try {
        navigator.mediaSession.setActionHandler(action, () => this._onKey(action));
      } catch { /* this Chrome has no such action: fine */ }
    }
  }

  _unregister() {
    for (const action of ACTIONS) {
      try { navigator.mediaSession.setActionHandler(action, null); } catch { /* ignore */ }
    }
  }

  async _wake() {
    try {
      if (!("wakeLock" in navigator) || document.visibilityState !== "visible") return;
      if (this.wake && !this.wake.released) return;
      this.wake = await navigator.wakeLock.request("screen");
      this._emit();
    } catch (err) {
      trace("earbud.wakeLock failed", { error: String(err) });
    }
  }

  _startWatch() {
    clearInterval(this.timer);
    this.timer = setInterval(() => {
      if (this.state === "off") return;
      if (this.audio?.paused || !this.audio?.src) this._ensurePlaying();
      else this._mediaState();
      this._wake();
    }, WATCHDOG_MS);
  }

  // --- tones ----------------------------------------------------------------------------

  /** Play a named tone; resolves when it has finished (or at once if tones are unavailable). */
  tone(name) {
    const notes = TONES[name];
    const ctx = this.ctx;
    if (!notes || !ctx) return Promise.resolve();
    try {
      if (ctx.state === "suspended") ctx.resume();
      let t = ctx.currentTime + 0.02;
      for (const [freq, dur] of notes) {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.value = freq;
        gain.gain.setValueAtTime(0.0001, t);
        gain.gain.exponentialRampToValueAtTime(0.25, t + 0.015);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + dur);
        osc.connect(gain).connect(ctx.destination);
        osc.start(t);
        osc.stop(t + dur + 0.02);
        t += dur + 0.04;
      }
      return new Promise((resolve) => setTimeout(resolve, (t - ctx.currentTime) * 1000));
    } catch (err) {
      trace("earbud.tone failed", { error: String(err) });
      return Promise.resolve();
    }
  }

  // --- keys -----------------------------------------------------------------------------

  _onKey(key) {
    try {
      this.lastKey = { key, at: Date.now() };
      trace(`earbud.key ${key}`);
      if (this.learning) {
        if (key === "play" || key === "pause") this._ensurePlaying();
        this.learning(key);
        this._emit();
        return;
      }
      const ctx = { armed: this.state !== "off", bindings: this.bindings, ...this.hooks.context() };
      const result = decide(this.core, key, ctx, performance.now());
      this.core = result.state;
      trace(`earbud.decide ${key} → ${result.action}`);
      switch (result.action) {
        case "toggle":
          this._toggle();
          break;
        case "confirm":
          this.hooks.confirm(result.fingerprint); // the chime comes from the server's answer
          break;
        case "nothing":
          this.tone("nothing");
          break;
        case "keepalive":
          this._ensurePlaying();
          break;
        default:
          break;
      }
      this._emit();
    } catch (err) {
      trace("earbud.key failed", { key, error: String(err) });
    }
  }

  async _toggle() {
    try {
      const listening = !!this.hooks.context().listening;
      // Start tone first so the mic never hears it; stop tone after the mic is closed.
      if (!listening) await this.tone("start");
      const result = await this.hooks.toggle();
      if (result === "stopped") await this.tone("stop");
      else if (result === "failed") await this.tone("failed");
    } catch (err) {
      trace("earbud.toggle failed", { error: String(err) });
      this.tone("failed");
    } finally {
      this.core = settle(this.core); // the next double tap may act (after the short cooldown)
    }
  }

  // --- learn mode -------------------------------------------------------------------------

  /** Resolve with the next key the earbuds send: { ok: true, key } or { ok: false, reason }. */
  learnKey(timeoutMs = 10000) {
    return new Promise((resolve) => {
      const finish = (value) => {
        clearTimeout(timer);
        this.learning = null;
        resolve(value);
      };
      const timer = setTimeout(() => finish({ ok: false, reason: "timeout" }), timeoutMs);
      this.learning = (key) => finish(classifyLearnedKey(key));
    });
  }

  /** Save { start, confirm } if valid (two different learnable keys). Returns whether it was saved. */
  setMapping(mapping) {
    if (!validMapping(mapping)) return false;
    this.mapping = { start: mapping.start, confirm: mapping.confirm };
    this.bindings = bindingsFromMapping(this.mapping);
    storageSet(MAP_KEY, JSON.stringify(this.mapping));
    this._emit();
    return true;
  }

  resetMapping() {
    this.mapping = { ...DEFAULT_MAPPING };
    this.bindings = bindingsFromMapping(this.mapping);
    storageSet(MAP_KEY, "");
    this._emit();
  }
}
