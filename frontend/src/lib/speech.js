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
        if (res.isFinal) {
          if (globalThis.__birbalTrace) globalThis.__birbalTrace("speech.final (browser)", { text });
          this.onFinal?.(text, performance.now());
        }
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

/** A voice for the locale, avoiding the ones given (a voice or a list), so the demo's
 *  lender, borrower and Birbal can sound different. Falls back to any match. */
export function pickVoice(locale, { avoid } = {}) {
  const taken = new Set([avoid].flat().filter(Boolean));
  const exact = voices.filter((v) => v.lang === locale || v.lang.replace("_", "-") === locale);
  const prefix = voices.filter((v) => v.lang.toLowerCase().startsWith(locale.slice(0, 2)));
  const pool = exact.length ? exact : prefix;
  const preferred = pool.filter((v) => !taken.has(v));
  return preferred[0] || pool[0] || null;
}

// Male voices by name, best first (system voices don't report gender). Aman (macOS,
// Indian English) also reads Devanagari and Bengali; Rishi and Ravi read Latin only.
const MALE_VOICES = ["aman", "hemant", "madhur", "bashkar", "prabhat", "kunal", "arjun", "ravi", "rishi"];
const LATIN_ONLY = ["ravi", "rishi"];
const INDIC_SCRIPT = /[\u0900-\u0DFF]/;

// Female voices by name, best first: macOS (Lekha, Piya, Tara), Windows (Kalpana, Swara,
// Heera), and Chrome's own Google voices, which are female for Hindi and Bengali.
const FEMALE_VOICES = ["lekha", "piya", "tara", "kalpana", "swara", "heera", "tanishaa", "google"];

/** A female voice for a demo person, for the locale if the browser has one. */
export function pickFemaleVoice(locale) {
  const lang2 = locale.slice(0, 2).toLowerCase();
  const rank = (v) => FEMALE_VOICES.findIndex((n) => v.name.toLowerCase().includes(n));
  const own = voices.filter((v) => v.lang.toLowerCase().startsWith(lang2));
  return own.filter((v) => rank(v) >= 0).sort((a, b) => rank(a) - rank(b))[0] || own[0] || null;
}

/** A male voice for the demo's borrower: one for the locale if the browser has it,
 *  else a male Indian-English voice that can read the lines' script. Null if none. */
export function pickMaleVoice(locale, sampleText = "") {
  const rank = (v) => MALE_VOICES.findIndex((n) => v.name.toLowerCase().includes(n));
  const male = voices.filter((v) => rank(v) >= 0).sort((a, b) => rank(a) - rank(b));
  const lang2 = locale.slice(0, 2).toLowerCase();
  const own = male.find((v) => v.lang.toLowerCase().startsWith(lang2));
  if (own) return own;
  const indic = INDIC_SCRIPT.test(sampleText);
  return male.find((v) => /[-_]IN$/i.test(v.lang)
    && (!indic || !LATIN_ONLY.some((n) => v.name.toLowerCase().includes(n)))) || null;
}

/**
 * Speak text. Resolves with the performance.now() time speech started, or null
 * if speech is unavailable (the whisper is always shown as text too).
 */
export function speak(text, locale, { voice, rate = 1.05, pitch = 1, onEnd } = {}) {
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
    u.pitch = pitch;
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

export function pauseSpeaking() {
  window.speechSynthesis?.pause();
}

export function resumeSpeaking() {
  window.speechSynthesis?.resume();
}

export function stopSpeaking() {
  window.speechSynthesis?.cancel();
}

/**
 * Speak and wait until finished. Resolves { startedAt } (null if nothing was
 * spoken). Never hangs: browsers without voices resolve after a reading delay.
 */
export function speakAndWait(text, locale, opts = {}) {
  return new Promise((resolve) => {
    let startedAt = null;
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      clearTimeout(guard);
      resolve({ startedAt });
    };
    const guard = setTimeout(finish, Math.max(2500, text.length * 110));
    speak(text, locale, { ...opts, onEnd: finish }).then((t) => { startedAt = t; });
  });
}

/** How long to pause on a line when it is shown but not spoken. */
export function readingDelay(text) {
  return Math.min(3500, Math.max(900, text.length * 45));
}
