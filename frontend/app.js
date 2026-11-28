// App state, screens, WebSocket and the live pipeline wiring.

import { LANGUAGES, en, languageInfo, t } from "./i18n.js";
import { BrowserSTT, browserSpeechSupported, canSpeak, speak, stopSpeaking } from "./speech.js";
import { WisprSTT, tokenFetcher } from "./wispr.js";
import { el, transcriptLine, whisperCard } from "./ui.js";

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
  pending: new Map(), // utterance id -> time the phrase ended
  stt: null,
  interimLine: null,
  wisprFailed: false,
  getToken: null,
};

// An anonymous id per browser, so Wispr tokens map to one consistent client.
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
  $("ai-chip").textContent = cfg?.llm.provider ? t("en", "aiOn") : t("en", "aiNotSet");
  $("mute").textContent = state.muted ? t("en", "unmute") : t("en", "mute");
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
}

function submitUtterance(text, endedAt = performance.now()) {
  const id = state.nextId++;
  state.pending.set(id, endedAt);
  if (state.interimLine) {
    state.interimLine.holder.remove();
    state.interimLine = null;
  }
  send({ type: "utterance", id, text });
}

async function onResult(msg) {
  const box = $("transcript");
  box.append(transcriptLine(msg.transcript, msg.highlights));
  box.scrollTop = box.scrollHeight;

  const endedAt = state.pending.get(msg.id);
  state.pending.delete(msg.id);
  if (!msg.whisper) return;

  const card = whisperCard(msg.whisper, state.lang);
  $("whisper-slot").replaceChildren(card);
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  card.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });

  let started = null;
  if (!state.muted && canSpeak()) {
    if (state.stt) state.stt.paused = true; // don't transcribe our own whisper
    started = await speak(msg.whisper.speak, languageInfo(msg.whisper.lang).locale, {
      onEnd: () => { if (state.stt) state.stt.paused = false; },
    });
  }
  const shownAt = started ?? performance.now();
  if (endedAt !== undefined) {
    $("latency").textContent = `${Math.round(shownAt - endedAt)} ms`;
  }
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
  state.stt?.stop();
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
  $("latency").textContent = "—";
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

  $("ear").addEventListener("click", () => (state.listening ? stopListening() : startListening()));
  $("mute").addEventListener("click", () => {
    state.muted = !state.muted;
    localStorageSet("birbal.muted", state.muted ? "1" : "0");
    if (state.muted) stopSpeaking();
    renderChips();
  });
  $("new-deal").addEventListener("click", newDeal);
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
  fetch("/api/config")
    .then((r) => r.json())
    .then((cfg) => { state.config = cfg; renderChips(); })
    .catch(() => renderChips());
  connect();
}

init();
