// Speech in and out.
// In: Wispr Flow (primary, when the server has a key) or the Web Speech API
// (fallback, no key). Both share one interface: start(), stop(), setLanguage(info),
// `paused`, and callbacks onInterim(text), onFinal(text, endedAt), onState, onError.
// Out: speechSynthesis, with a voice chosen per language and a text fallback.

export function browserSpeechSupported() {
  return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
}

export class BrowserSTT {
  constructor({ locale, onInterim, onFinal, onState, onError }) {
    this.locale = locale;
    this.onInterim = onInterim;
    this.onFinal = onFinal;
    this.onState = onState;
    this.onError = onError;
    this.active = false;
    this.paused = false; // while Birbal is speaking, ignore what the mic hears
    this.rec = null;
  }

  get engine() {
    return "browser";
  }

  setLanguage(info) {
    this.locale = info.locale;
    if (this.active) {
      this.stop();
      this.start();
    }
  }

  start() {
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Rec) {
      this.onError?.("unsupported");
      return;
    }
    this.active = true;
    const rec = new Rec();
    rec.lang = this.locale;
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    rec.onresult = (event) => {
      if (this.paused) return;
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const res = event.results[i];
        const text = res[0].transcript.trim();
        if (!text) continue;
        if (res.isFinal) this.onFinal?.(text, performance.now());
        else interim += text + " ";
      }
      if (interim) this.onInterim?.(interim.trim());
    };
    rec.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        this.active = false;
        this.onError?.("blocked");
      } else if (event.error === "audio-capture") {
        this.active = false;
        this.onError?.("no-mic");
      }
      // "no-speech" and "aborted" are normal; onend restarts.
    };
    rec.onend = () => {
      // Chrome ends recognition after silence; keep listening until the user stops.
      if (this.active) {
        try {
          rec.start();
        } catch {
          /* already started */
        }
      } else {
        this.onState?.("idle");
      }
    };
    this.rec = rec;
    try {
      rec.start();
      this.onState?.("listening");
    } catch {
      this.onError?.("blocked");
    }
  }

  stop() {
    this.active = false;
    if (this.rec) {
      this.rec.onresult = null;
      this.rec.stop();
    }
    this.onState?.("idle");
  }
}

// --- speaking ------------------------------------------------------------------

let voices = [];
function loadVoices() {
  voices = window.speechSynthesis ? window.speechSynthesis.getVoices() : [];
}
if (window.speechSynthesis) {
  loadVoices();
  window.speechSynthesis.onvoiceschanged = loadVoices;
}

export function canSpeak() {
  return Boolean(window.speechSynthesis);
}

export function pickVoice(locale, { avoid } = {}) {
  const exact = voices.filter((v) => v.lang === locale || v.lang.replace("_", "-") === locale);
  const prefix = voices.filter((v) => v.lang.toLowerCase().startsWith(locale.slice(0, 2)));
  const pool = exact.length ? exact : prefix;
  const preferred = pool.filter((v) => v !== avoid);
  return preferred[0] || pool[0] || null;
}

/**
 * Speak text. Resolves with the performance.now() time speech started, or null
 * if speech is unavailable (the whisper is always shown as text too).
 */
export function speak(text, locale, { voice, rate = 1.05, onEnd } = {}) {
  return new Promise((resolve) => {
    if (!window.speechSynthesis || !text) {
      resolve(null);
      onEnd?.();
      return;
    }
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = locale;
    const v = voice || pickVoice(locale);
    if (v) u.voice = v;
    u.rate = rate;
    let started = false;
    u.onstart = () => {
      started = true;
      resolve(performance.now());
    };
    u.onend = () => {
      if (!started) resolve(null);
      onEnd?.();
    };
    u.onerror = () => {
      if (!started) resolve(null);
      onEnd?.();
    };
    window.speechSynthesis.speak(u);
    // Some browsers never fire onstart without a voice; don't hang the latency timer.
    setTimeout(() => {
      if (!started) resolve(null);
    }, 3000);
  });
}

export function stopSpeaking() {
  window.speechSynthesis?.cancel();
}
