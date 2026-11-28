// App state, screens, WebSocket and the live pipeline wiring.

import { LANGUAGES, en, languageInfo, t } from "./i18n.js";
import {
  BrowserSTT, browserSpeechSupported, canSpeak, pickVoice, readingDelay, speakAndWait, stopSpeaking,
} from "./speech.js";
import { WisprSTT, tokenFetcher } from "./wispr.js";
import { dealPage, el, memoryCard, recordPanel, transcriptLine, whisperCard } from "./ui.js";

const $ = (id) => document.getElementById(id);

const state = {
  lang: localStorageGet("birbal.lang") || "hi-Latn",
  config: null,
  listening: false,
  muted: localStorageGet("birbal.muted") === "1",
  ws: null,
  wsReady: false,
  queue: [],
  nextId: 1,
  pending: new Map(), // utterance id -> { endedAt, speaker, done }
  stt: null,
  interimLine: null,
  wisprFailed: false,
  getToken: null,
  samples: [],
  screen: "live",
  demo: null, // { run, voices } while a sample conversation is playing
};

// An anonymous id per browser, used only so Wispr tokens map to one consistent
// client. (Deals are tied to a separate server-issued HttpOnly cookie.)
function clientId() {
  let id = localStorageGet("birbal.client");
  if (!id) {
    const bytes = crypto.getRandomValues(new Uint8Array(12));
    id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    localStorageSet("birbal.client", id);
  }
  return id;
}

function useWispr() {
  return Boolean(state.config?.speech.wispr) && !state.wisprFailed;
}

function localStorageGet(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}
function localStorageSet(key, value) {
  try { localStorage.setItem(key, value); } catch { /* private mode */ }
}

// --- text ------------------------------------------------------------------------

function applyStrings() {
  document.documentElement.lang = state.lang === "hi-Latn" ? "hi-Latn" : state.lang;
  document.querySelectorAll("[data-i18n]").forEach((node) => {
    node.textContent = t(state.lang, node.dataset.i18n);
  });
  $("type-input").placeholder = t("en", "typePlaceholder");
  renderEar();
  renderChips();
}

function renderEar() {
  // Once a deal is going, the ear shrinks to a bar so the whisper fits the screen.
  $("listen").classList.toggle("compact", $("transcript").childElementCount > 0);
  const key = state.listening ? "stop" : "start";
  $("ear-text").textContent = t(state.lang, key);
  $("ear-en").textContent = en(state.lang, key);
  $("ear").setAttribute("aria-pressed", String(state.listening));
  $("listen-hint").textContent = t(state.lang, state.listening ? "listeningHint" : "idleHint");
}

function renderChips() {
  const cfg = state.config;
  const speech = $("speech-chip");
  if (!cfg) {
    speech.textContent = t(state.lang, "connecting");
  } else if (cfg.speech.wispr && state.wisprFailed) {
    speech.textContent = t("en", "wisprFailed");
  } else if (cfg.speech.wispr) {
    speech.textContent = t("en", "speechWispr");
  } else {
    speech.textContent = t("en", "wisprNotSet");
  }
  speech.classList.toggle("chip-live", Boolean(cfg?.speech.wispr && !state.wisprFailed));
  $("ai-chip").textContent = cfg?.llm.provider ? t("en", "aiOn") : t("en", "aiNotSet");
  const muteLabel = state.muted ? t(state.lang, "unmute") : t(state.lang, "mute");
  $("mute").setAttribute("aria-label", muteLabel);
  $("mute").title = muteLabel;
  $("mute").setAttribute("aria-pressed", String(state.muted));
  $("mute").hidden = !canSpeak();
}

// Notices have a kind so one cause can't clear another's message.
function showNotice(message, action, kind = "general") {
  const box = $("notice");
  box.dataset.kind = kind;
  box.replaceChildren(el("p", { class: "notice-text" }, message));
  if (action) box.append(action);
  box.hidden = false;
}

function hideNotice(kind) {
  const box = $("notice");
  if (kind === undefined || box.dataset.kind === kind) box.hidden = true;
}

// --- WebSocket -------------------------------------------------------------------

function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  state.ws = ws;
  ws.onopen = () => {
    ws.send(JSON.stringify({ type: "hello", lang: state.lang }));
  };
  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.type === "ready") {
      state.wsReady = true;
      hideNotice("offline");
      state.queue.splice(0).forEach((m) => ws.send(JSON.stringify(m)));
    } else if (msg.type === "highlight") {
      if (state.interimLine) state.interimLine.update(msg.highlights);
    } else if (msg.type === "result") {
      onResult(msg);
    }
  };
  ws.onclose = () => {
    state.wsReady = false;
    showNotice(t("en", "offline"), null, "offline");
    setTimeout(connect, 1500);
  };
}

function send(msg) {
  if (state.wsReady) state.ws.send(JSON.stringify(msg));
  else state.queue.push(msg);
}

// --- the live pipeline -----------------------------------------------------------

function onInterim(text) {
  const box = $("transcript");
  if (!state.interimLine) {
    const holder = el("div");
    box.append(holder);
    state.interimLine = {
      text,
      holder,
      update(highlights) {
        holder.replaceChildren(transcriptLine(this.text, highlights, { interim: true }));
      },
    };
  }
  state.interimLine.text = text;
  state.interimLine.update([]);
  send({ type: "interim", text });
  box.scrollTop = box.scrollHeight;
  renderEar();
}

/** Send a final phrase; resolves once its result is shown (and whisper spoken). */
function submitUtterance(text, endedAt = performance.now(), speaker = null) {
  const id = state.nextId++;
  const done = new Promise((resolve) => state.pending.set(id, { endedAt, speaker, done: resolve }));
  if (state.interimLine) {
    state.interimLine.holder.remove();
    state.interimLine = null;
  }
  send({ type: "utterance", id, text });
  return done;
}

async function onResult(msg) {
  const pending = state.pending.get(msg.id) || {};
  state.pending.delete(msg.id);
  const { endedAt, speaker, done = () => {} } = pending;

  const box = $("transcript");
  const speakerLabel = speaker ? t(state.lang, speaker === "lender" ? "lender" : "you") : "";
  if (msg.transcript) box.append(transcriptLine(msg.transcript, msg.highlights, { speakerLabel }));
  box.scrollTop = box.scrollHeight;
  renderEar();
  if (!msg.whisper) {
    done();
    return;
  }

  const w = msg.whisper;
  const card = w.type === "memory"
    ? memoryCard(w, state.lang, {
      onTap: (who) => sendControl({ type: "confirm", who }),
      onPlay: () => sendControl({ type: "ask", intent: "play_receipt", deal_id: w.receipt.deal_id }),
    })
    : whisperCard(w, state.lang);
  const slot = state.screen === "deals" ? $("deals-slot") : $("whisper-slot");
  slot.replaceChildren(card);
  // A computed whisper means the terms are complete: offer the spoken receipt.
  $("make-receipt").hidden = !(w.type === "whisper" || w.event === "receipt_editing");
  if (["receipt_readback", "receipt_confirm"].includes(w.event)) $("make-receipt").hidden = true;
  if (["receipt_saved", "payment_logged", "payment_confirmed", "payment_unconfirmed"].includes(w.event)) {
    loadDeals();
  }
  if (w.event === "show_record") showScreen("deals");
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  card.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });

  const shownAt = performance.now();
  let startedAt = null;
  if (!state.muted && canSpeak() && msg.whisper.speak) {
    if (state.stt) state.stt.paused = true; // don't transcribe our own whisper
    const locale = languageInfo(msg.whisper.lang).locale;
    const spoken = speakAndWait(msg.whisper.speak, locale, { voice: state.demo?.voices.whisper });
    // Latency is measured to when the whisper starts, not ends.
    spoken.then(() => { if (state.stt) state.stt.paused = false; });
    startedAt = await Promise.race([
      spoken.then((r) => r.startedAt),
      new Promise((r) => setTimeout(() => r(null), 3000)),
    ]);
    if (endedAt !== undefined) showLatency((startedAt ?? shownAt) - endedAt);
    await spoken;
  } else if (endedAt !== undefined) {
    showLatency(shownAt - endedAt);
  }
  done();
}

/** A button press for the server (receipt, taps, deal questions); resolves when shown. */
function sendControl(msg) {
  const id = state.nextId++;
  const done = new Promise((resolve) => state.pending.set(id, { done: resolve }));
  send({ ...msg, id });
  return done;
}

// --- My deals ----------------------------------------------------------------------------

async function loadDeals() {
  try {
    const res = await fetch("/api/deals");
    if (!res.ok) return;
    const data = await res.json();
    $("record").replaceChildren(recordPanel(data.record, state.lang));
    $("deal-list").replaceChildren(...data.deals.map((deal) => dealPage(deal, state.lang, {
      onAskBalance: (d) => sendControl({ type: "ask", intent: "get_balance", deal_id: d.id }),
      onPlay: (d) => sendControl({ type: "ask", intent: "play_receipt", deal_id: d.id }),
    })));
  } catch {
    /* offline: keep what is shown */
  }
}

async function resetDemoData() {
  stopDemo();
  await fetch("/api/demo/reset", { method: "POST" });
  newDeal();
  $("deals-slot").replaceChildren();
  loadDeals();
}

function showLatency(ms) {
  $("latency").textContent = `${Math.round(ms)} ms`;
}

// --- sample conversations ----------------------------------------------------------

function renderSamples() {
  const list = $("samples");
  const label = (code) => LANGUAGES.find((l) => l.code === code)?.label ?? code;
  list.replaceChildren(...state.samples.map((sample) => {
    const b = el("button", { class: "sample", type: "button" },
      el("span", { class: "sample-title" }, sample.title),
      el("span", { class: "sample-lang" }, label(sample.lang)));
    b.addEventListener("click", () => playSample(sample));
    return el("li", {}, b);
  }));
}

function demoVoices(locale) {
  const lender = pickVoice(locale);
  return { lender, whisper: pickVoice(locale, { avoid: lender }) };
}

async function playSample(sample) {
  stopListening();
  stopDemo();
  if (sample.lang !== state.lang) {
    $("lang").value = sample.lang;
    setLanguage(sample.lang);
  }
  newDeal();
  if (window.matchMedia("(max-width: 899px)").matches) $("demo").hidden = true;

  const run = {};
  const locale = languageInfo(sample.lang).locale;
  state.demo = { run, voices: demoVoices(locale) };
  $("stop-demo").hidden = false;

  for (const turn of sample.turns) {
    if (state.demo?.run !== run) return;
    if (!state.muted && canSpeak()) {
      // Lender and user share a voice at different pitches; whispers use another.
      await speakAndWait(turn.text, locale, {
        voice: state.demo.voices.lender,
        pitch: turn.speaker === "lender" ? 0.85 : 1.25,
      });
    } else {
      await new Promise((r) => setTimeout(r, readingDelay(turn.text)));
    }
    if (state.demo?.run !== run) return;
    await submitUtterance(turn.text, performance.now(), turn.speaker);
    await new Promise((r) => setTimeout(r, 350));
  }
  if (state.demo?.run === run) {
    state.demo = null;
    $("stop-demo").hidden = true;
  }
}

function stopDemo() {
  if (!state.demo) return;
  state.demo = null;
  stopSpeaking();
  $("stop-demo").hidden = true;
}

// --- listening -------------------------------------------------------------------

function startListening() {
  const info = languageInfo(state.lang);
  const handlers = {
    onInterim,
    onFinal: (text, endedAt) => submitUtterance(text, endedAt),
    onState: (s) => {
      state.listening = s === "listening";
      renderEar();
    },
    onError: (kind) => {
      state.listening = false;
      renderEar();
      if (kind === "wispr-failed") {
        // Wispr Flow unreachable or token refused: carry on with browser speech.
        state.wisprFailed = true;
        renderChips();
        startListening();
        return;
      }
      showNotice(t(state.lang, kind === "unsupported" ? "noSpeech" : "micBlocked"), demoButton());
    },
  };
  if (useWispr()) {
    hideNotice();
    state.getToken ??= tokenFetcher(clientId());
    state.stt = new WisprSTT({ languages: info.wispr, getToken: state.getToken, ...handlers });
  } else if (browserSpeechSupported()) {
    hideNotice();
    state.stt = new BrowserSTT({ locale: info.locale, ...handlers });
  } else {
    showNotice(t(state.lang, "noSpeech"), demoButton());
    return;
  }
  state.stt.start();
}

function stopListening() {
  if (!state.stt) return;
  state.stt.stop();
  state.stt = null;
  state.listening = false;
  stopSpeaking();
  renderEar();
}

function demoButton() {
  const b = el("button", { class: "btn btn-quiet", type: "button" }, t(state.lang, "tryDemo"));
  b.addEventListener("click", openDemo);
  return b;
}

// --- screens, panel, controls ---------------------------------------------------------

function showScreen(name) {
  state.screen = name;
  if (name === "deals") loadDeals();
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.setAttribute("aria-selected", String(tab.dataset.screen === name));
  });
  $("screen-live").hidden = name !== "live";
  $("screen-deals").hidden = name !== "deals";
}

function openDemo() {
  $("demo").hidden = false;
  $("type-input").focus();
}

function newDeal() {
  send({ type: "reset" });
  $("transcript").replaceChildren();
  $("whisper-slot").replaceChildren();
  $("make-receipt").hidden = true;
  $("latency").textContent = "—";
  renderEar();
}

function setLanguage(code) {
  state.lang = code;
  localStorageSet("birbal.lang", code);
  send({ type: "lang", lang: code });
  state.stt?.setLanguage(languageInfo(code));
  applyStrings();
  const info = languageInfo(code);
  if (info.tier > 1 && !state.config?.llm.provider) {
    const back = el("button", { class: "btn btn-quiet", type: "button" }, t(code, "switchLanguage"));
    back.addEventListener("click", () => {
      $("lang").value = "hi-Latn";
      setLanguage("hi-Latn");
    });
    showNotice(t(code, "needsKey"), back, "language");
  } else {
    hideNotice("language");
  }
}

function init() {
  const select = $("lang");
  for (const l of LANGUAGES) {
    select.append(el("option", { value: l.code }, l.label));
  }
  select.value = state.lang;
  select.addEventListener("change", () => setLanguage(select.value));

  $("ear").addEventListener("click", () => {
    stopDemo();
    if (state.listening) stopListening();
    else startListening();
  });
  $("mute").addEventListener("click", () => {
    state.muted = !state.muted;
    localStorageSet("birbal.muted", state.muted ? "1" : "0");
    if (state.muted) stopSpeaking();
    renderChips();
  });
  $("new-deal").addEventListener("click", () => { stopDemo(); newDeal(); });
  $("stop-demo").addEventListener("click", stopDemo);
  $("make-receipt").addEventListener("click", () => sendControl({ type: "receipt" }));
  $("reset-demo").addEventListener("click", resetDemoData);
  $("open-demo").addEventListener("click", openDemo);
  $("close-demo").addEventListener("click", () => { $("demo").hidden = true; });
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => showScreen(tab.dataset.screen));
  });
  $("type-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = $("type-input");
    const text = input.value.trim();
    if (!text) return;
    submitUtterance(text);
    input.value = "";
  });

  applyStrings();
  // On a laptop the demo panel sits beside the app, so open it: judges find it at once.
  if (window.matchMedia("(min-width: 900px)").matches) $("demo").hidden = false;
  fetch("/api/samples")
    .then((r) => r.json())
    .then((samples) => { state.samples = samples; renderSamples(); })
    .catch(() => {});
  fetch("/api/config")
    .then((r) => r.json())
    .then((cfg) => { state.config = cfg; renderChips(); })
    .catch(() => renderChips());
  connect();
}

init();
