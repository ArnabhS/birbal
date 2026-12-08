// App state, screens, the WebSocket, listening and sample playback.

import { useEffect, useRef, useState } from "react";

import { ReplyCard } from "./components/Cards.jsx";
import { Header, Notice, Tabs } from "./components/Chrome.jsx";
import { Device } from "./components/Device.jsx";
import { Onboarding } from "./components/Onboarding.jsx";
import {
  BirbalStage, CardsSheet, Conversation, DealSheet, DetailsSheet, ListenDock, Welcome, engineSummary, hasTerms,
} from "./components/Live.jsx";
import { Icon } from "./components/Chrome.jsx";
import { CallLock } from "./components/CallPhone.jsx";
import { DealsScreen } from "./components/Deals.jsx";
import { EarbudChip, EarbudSettings } from "./components/EarbudPanel.jsx";
import { Earbud } from "./lib/earbud.js";
import { START_TIMEOUT_MS } from "./lib/earbud_core.js";
import { aiKindsOff, aiKindsReady, DemoBar, DemoPanel } from "./components/DemoPanel.jsx";
import { browserLanguage, defaultLanguage, languageInfo, t } from "./lib/i18n.js";
import {
  BrowserSTT, browserSpeechSupported, canSpeak, pauseSpeaking, pickFemaleVoice, pickMaleVoice, pickVoice, readingDelay, resumeSpeaking,
  speakAndWait, stopSpeaking,
} from "./lib/speech.js";
import { phraseSummary, trace } from "./lib/debug.js";
import { isLoanKind, storageGet, storageSet, wisprClientId } from "./lib/text.js";
import { PhraseDebouncer } from "./lib/debounce.js";
import { ScribeSTT } from "./lib/scribe_stt.js";
import { pauseCloud, resumeCloud, speakCloud, stopCloud } from "./lib/voice.js";
import { WisprSTT, tokenFetcher } from "./lib/wispr.js";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const MEMORY_REFRESH = ["receipt_user_signed", "receipt_signed_both", "receipt_lender_refused", "payment_logged",
  "payment_confirmed", "payment_unconfirmed"];

// The other person's role word: the lender in a loan, else what the server heard.
function otherSideWord(deal, ui) {
  if (isLoanKind(deal?.kind)) return t(ui, "lender");
  return deal.other_side || t(ui, "roleOtherFallback");
}

export default function App() {
  const [lang, setLang] = useState(() => storageGet("birbal.lang") || defaultLanguage());
  // With Auto picked, the screen's language follows the last language Birbal heard.
  const [heardLang, setHeardLang] = useState(null);
  const ui = lang === "auto" ? heardLang || browserLanguage() : lang;
  useEffect(() => {
    // Labels are tracked out for Latin text only (see index.css).
    document.documentElement.dataset.script = ui === "hi-Latn" || ui === "en" ? "latin" : "indic";
  }, [ui]);
  const [config, setConfig] = useState(null);
  const [listening, setListening] = useState(false);
  const [onboarded, setOnboarded] = useState(() => storageGet("birbal.onboarded") === "1");
  const [muted, setMuted] = useState(() => storageGet("birbal.muted") === "1");
  const [failedEngines, setFailedEngines] = useState([]); // cloud speech engines that failed
  const [voiceFailed, setVoiceFailed] = useState(false);
  const [lines, setLines] = useState([]);
  const [interim, setInterim] = useState(null);
  const [deal, setDeal] = useState({}); // the terms understood so far, for the deal sheet
  const [working, setWorking] = useState(false); // a phrase is being turned into a whisper
  const [speaking, setSpeaking] = useState(false); // Birbal's voice is playing (his mouth moves)
  const [level, setLevel] = useState(0); // microphone level, for the meter
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [reply, setReply] = useState(null); // { whisper, screen }
  const [openFp, setOpenFp] = useState(null); // the read-back waiting for the three taps
  // The latest known signing status per receipt id, so older cards show what is true now
  // (signed by both, refused) rather than a QR that can no longer be used.
  const [receiptStatus, setReceiptStatus] = useState({});
  const noteStatuses = (receipts) => setReceiptStatus((m) => {
    const next = { ...m };
    receipts.forEach((r) => { if (r?.id && r.status) next[r.id] = r.status; });
    return next;
  });
  const [receiptButton, setReceiptButton] = useState(false);
  const [latency, setLatency] = useState(null);
  const [screen, setScreen] = useState("live");
  const [notice, setNotice] = useState(null); // { message, action, kind }
  // On a laptop the demo panel sits beside the app, so open it: judges find it at once.
  const [demoOpen, setDemoOpen] = useState(() => window.matchMedia("(min-width: 900px)").matches);
  const [samples, setSamples] = useState([]);
  const [playing, setPlaying] = useState(false);
  const [paused, setPaused] = useState(false); // the demo is paused
  const [cards, setCards] = useState([]); // every card shown this deal, for "view all"
  const [allOpen, setAllOpen] = useState(false);
  const [deals, setDeals] = useState(null);
  // A phone call: "idle" | "calling" | "on". While on, the screen only watches the call.
  const [callState, setCallState] = useState("idle");
  const [callNote, setCallNote] = useState(null); // "not_connected" or {error} from the server
  const locked = callState !== "idle"; // ringing or on: the server refuses deal changes too

  // Mutable things async code needs to see as they are now, not as they were.
  const io = useRef({
    ws: null, ready: false, queue: [], nextId: 1, lineId: 1, pending: new Map(),
    stt: null, demoRun: null, demoVoices: null, getToken: null,
  });
  const now = useRef({});
  now.current = { ...now.current, lang, ui, muted, screen, config, failedEngines, voiceFailed, listening };

  // Earbud control (double tap = listen, triple tap = "haan"). The controller is made once and
  // reaches the app's current functions through `earbudHooks`, which is refreshed every render.
  const earbudHooks = useRef({});
  const earbudRef = useRef(null);
  if (!earbudRef.current) {
    earbudRef.current = new Earbud({
      toggle: () => earbudHooks.current.toggle(),
      confirm: (fingerprint) => earbudHooks.current.confirm(fingerprint),
      context: () => earbudHooks.current.context(),
      onChange: (snapshot) => setEarbud(snapshot),
    });
  }
  const [earbud, setEarbud] = useState(() => earbudRef.current.snapshot());

  // --- notices ------------------------------------------------------------------------

  // Notices have a kind so one cause can't clear another's message.
  const showNotice = (message, action = null, kind = "general") => setNotice({ message, action, kind });
  const hideNotice = (kind) => setNotice((n) => (kind === undefined || n?.kind === kind ? null : n));

  // --- WebSocket ------------------------------------------------------------------------

  const send = (msg) => {
    const { ws, ready, queue } = io.current;
    if (ready && ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
    else queue.push(msg);
  };

  /** Send a final phrase; resolves once its result is shown (and the whisper spoken). */
  // `demo`: a line from a sample script; the server answers it with the fixed rules,
  // so a demo plays exactly as written and tested, and costs no AI quota.
  const submitUtterance = (text, endedAt = performance.now(), speaker = null, demo = false, demoAi = false) => {
    const id = io.current.nextId++;
    const sent = performance.now();
    const done = new Promise((resolve) => io.current.pending.set(id, { endedAt, sent, speaker, done: resolve }));
    trace(`utterance.send #${id} → /ws`, { text, speaker });
    setInterim(null);
    setWorking(true);
    send({ type: "utterance", id, text, ...(demo ? { demo: true } : {}), ...(demoAi ? { demo_ai: true } : {}) });
    return done;
  };
  io.current.submitUtterance = submitUtterance;

  /** Spoken phrases wait briefly in case the sentence goes on (lib/debounce.js); typed
   *  text and demo lines go straight to submitUtterance. */
  const heldPhrases = () => (io.current.held ??= new PhraseDebouncer({
    send: (text, endedAt) => io.current.submitUtterance(text, endedAt),
    onHeld: (text) => setInterim(text ? { text, highlights: [] } : null),
  }));

  /** A button press for the server (receipt, taps, deal questions). */
  const sendControl = (msg) => {
    const id = io.current.nextId++;
    const done = new Promise((resolve) => io.current.pending.set(id, { done: resolve }));
    send({ ...msg, id });
    return done;
  };

  /** The borrower's three taps: the message carries the fingerprint of the read-back shown. */
  const confirmByTaps = (fingerprint) =>
    sendControl({ type: "confirm", who: "user", method: "triple_tap", fingerprint });

  /** "New QR code": a fresh single-use link for the other side to sign this deal's receipt. */
  const newSignQr = (dealId) => sendControl({ type: "sign_qr", ...(dealId ? { deal_id: dealId } : {}) });

  /** Speak a whisper: the ElevenLabs voice when set up, else (or on failure) the
   *  browser's own voice. Resolves { startedAt } when done. */
  const speakWhisper = async (text, langCode, speakId) => {
    while (io.current.demoPaused) await sleep(120); // a paused demo holds Birbal's voice too
    io.current.speaking = (io.current.speaking || 0) + 1;
    setSpeaking(true);
    try {
      return await speakWhisperNow(text, langCode, speakId);
    } finally {
      io.current.speaking -= 1;
      if (io.current.speaking <= 0) setSpeaking(false);
    }
  };

  const speakWhisperNow = async (text, langCode, speakId) => {
    if (speakId && now.current.config?.voice?.elevenlabs && !now.current.voiceFailed) {
      try {
        trace("voice.request → /api/tts (ElevenLabs)");
        const done = await speakCloud(speakId);
        trace("voice.done (ElevenLabs)");
        io.current.voiceErrors = 0;
        return done;
      } catch (err) {
        trace("voice.failed → browser voice", { error: String(err) });
        // Two failures in a row (no credits, outage): stay on the browser voice.
        io.current.voiceErrors = (io.current.voiceErrors || 0) + 1;
        if (io.current.voiceErrors >= 2) {
          now.current.voiceFailed = true;
          setVoiceFailed(true);
        }
      }
    }
    return speakAndWait(text, languageInfo(langCode).locale, { voice: io.current.demoVoices?.whisper });
  };

  const stopAllSpeech = () => {
    stopCloud();
    stopSpeaking();
  };

  const onResult = async (msg) => {
    const pending = io.current.pending.get(msg.id) || {};
    // The AI will answer this phrase: keep it pending until the answer ends.
    const asking = msg.confidence === "ask";
    if (!asking) io.current.pending.delete(msg.id);
    const { endedAt, speaker, done = () => {} } = pending;
    const resultAt = performance.now();
    trace(`utterance.result #${msg.id} ←`, {
      confidence: msg.confidence, card: msg.whisper?.event || msg.whisper?.type || null,
      serverMs: msg.server_ms, nodes: msg.timings,
    });
    setWorking(false);
    // The server heard another language (a Bengali phrase with Hinglish picked): follow it.
    // Auto: the server heard another language; the screen follows it.
    if (msg.lang && now.current.lang === "auto") setHeardLang(msg.lang);
    if (msg.deal) setDeal(msg.deal);
    if (msg.transcript) {
      const speakerLabel = speaker ? speaker === "lender" ? otherSideWord(msg.deal, now.current.ui) : t(now.current.ui, "you") : "";
      setLines((ls) => [...ls, {
        id: io.current.lineId++, kind: "said", text: msg.transcript, highlights: msg.highlights, speakerLabel,
      }]);
    }
    if (asking) {
      // The AI is thinking: its card appears only if it has something to say.
      setWorking(true);
      return;
    }
    const w = msg.whisper;
    if (!w) {
      done();
      return;
    }
    // The sign QR works for a set time from now; the card counts down to this moment.
    if (w.sign_expires_in) w.sign_until = Date.now() + w.sign_expires_in * 1000;
    if (w.receipt?.id) noteStatuses([w.receipt]);
    // One read-back at a time waits for taps: the newest. Signing or editing closes it.
    if (w.receipt?.tap && w.receipt.fingerprint) {
      // When a *new* read-back appears: the earbuds' "haan" is accepted only a moment later.
      if (io.current.readbackFingerprint !== w.receipt.fingerprint) io.current.readbackSince = performance.now();
      io.current.readbackFingerprint = w.receipt.fingerprint;
      setOpenFp(w.receipt.fingerprint);
    } else if (["receipt_user_signed", "receipt_editing", "receipt_cancelled", "receipt_nothing_to_confirm"].includes(w.event)) {
      io.current.readbackFingerprint = null;
      setOpenFp(null);
    }
    // A "haan" from the earbuds is answered by ear: three chimes when it was saved, a low tone when not.
    if (io.current.earbudAwaiting) {
      if (Date.now() > io.current.earbudAwaiting) {
        io.current.earbudAwaiting = 0;
      } else if (w.event === "receipt_user_signed") {
        io.current.earbudAwaiting = 0;
        earbudRef.current.tone("confirmed");
      } else if (["receipt_stale", "receipt_nothing_to_confirm", "receipt_editing"].includes(w.event)) {
        io.current.earbudAwaiting = 0;
        earbudRef.current.tone("nothing");
      }
    }
    setReply({ whisper: w, screen: now.current.screen });
    setCards((c) => [...c, { key: `r${msg.id}-${c.length}`, whisper: w }]);
    // Earlier whispers stay in the conversation; only the latest gets the big card.
    if (w.headline) setLines((ls) => [...ls, { id: io.current.lineId++, kind: "birbal", text: w.headline }]);
    // A computed whisper means the terms are complete: offer the spoken receipt.
    setReceiptButton(w.type === "whisper" || w.event === "receipt_editing" || w.event === "receipt_cancelled");
    if (MEMORY_REFRESH.includes(w.event)) loadDeals();
    if (w.event === "show_record") goScreen("deals");

    const shownAt = performance.now();
    if (!now.current.muted && canSpeak() && w.speak && msg.via !== "phone") {
      const { stt } = io.current;
      if (stt) stt.paused = true; // don't transcribe our own whisper
      // One voice at a time: wait for anything Birbal is already saying (an AI sentence).
      const spoken = (io.current.speech || Promise.resolve())
        .then(() => speakWhisper(w.speak, w.lang, w.speak_id));
      io.current.speech = spoken.catch(() => {});
      spoken.then(() => { if (io.current.stt) io.current.stt.paused = false; });
      // Latency is measured to when the whisper starts, not ends.
      const startedAt = await Promise.race([spoken.then((s) => s.startedAt), sleep(3000).then(() => null)]);
      if (endedAt !== undefined) setLatency((startedAt ?? shownAt) - endedAt);
      phraseSummary(msg.id, { speechEnd: endedAt, sent: pending.sent, result: resultAt,
        voiceStart: startedAt ?? shownAt, voice: w.speak_id && !now.current.voiceFailed ? "ElevenLabs or fallback" : "browser" });
      await spoken;
    } else if (endedAt !== undefined) {
      setLatency(shownAt - endedAt);
      phraseSummary(msg.id, { speechEnd: endedAt, sent: pending.sent, result: resultAt, voiceStart: shownAt, voice: "muted" });
    }
    done();
  };

  // --- the AI's streamed answer --------------------------------------------------------

  const updateAsk = (id, change) => setReply((r) => (
    r?.whisper.type === "ask" && r.whisper.id === id ? { ...r, whisper: { ...r.whisper, ...change(r.whisper) } } : r
  ));

  const firstOutput = (id, at) => {
    const pending = io.current.pending.get(id);
    if (pending && pending.endedAt !== undefined && !pending.measured) {
      pending.measured = true;
      setLatency(at - pending.endedAt);
    }
  };

  const onAsk = (msg) => {
    if (msg.type !== "ask_delta") trace(`${msg.type} #${msg.id}`, msg.type === "ask_end"
      ? { provider: msg.provider, ms: msg.ms, error: msg.error, text: msg.text } : msg.speak ? { speak: msg.speak } : undefined);
    if (msg.type === "ask_delta") {
      if (now.current.muted || !canSpeak()) firstOutput(msg.id, performance.now());
      setReply((r) => (r?.whisper.type === "ask" && r.whisper.id === msg.id
        ? { ...r, whisper: { ...r.whisper, text: r.whisper.text + msg.text } }
        : { whisper: { type: "ask", id: msg.id, text: msg.text, provider: null, done: false },
            screen: now.current.screen }));
      setReceiptButton(false);
    } else if (msg.type === "ask_sentence") {
      // Speak each sentence as soon as it is complete, in order.
      if (msg.via === "phone" || now.current.muted || !canSpeak()) return;
      io.current.speech = (io.current.speech || Promise.resolve()).then(async () => {
        if (io.current.stt) io.current.stt.paused = true;
        const spoken = speakWhisper(msg.speak, now.current.ui, msg.speak_id);
        spoken.then((s) => firstOutput(msg.id, s.startedAt ?? performance.now()));
        await spoken;
        if (io.current.stt) io.current.stt.paused = false;
      });
    } else if (msg.type === "ask_end") {
      setWorking(false);
      // The AI didn't answer (free limit reached, outage): say so once, calmly.
      if (msg.error === "ai unavailable" && !io.current.aiBusyShown) {
        io.current.aiBusyShown = true;
        showNotice(t(now.current.ui, "aiBusy"), null, "ai");
      }
      if (msg.text) {
        updateAsk(msg.id, () => ({ text: msg.text, provider: msg.provider, done: true }));
        // A call's answer arrives without deltas: make it the main card, so the screen shows what the phone said.
        if (msg.via === "phone") {
          setReply((r) => (r?.whisper.type === "ask" && r.whisper.id === msg.id ? r
            : { whisper: { type: "ask", id: msg.id, text: msg.text, provider: msg.provider, done: true },
                screen: now.current.screen }));
        }
        setCards((c) => [...c, { key: `a${msg.id}`, whisper: { type: "ask", id: msg.id, text: msg.text, provider: msg.provider, done: true } }]);
        setLines((ls) => [...ls, { id: io.current.lineId++, kind: "birbal", text: msg.text }]);
      }
      const pending = io.current.pending.get(msg.id);
      io.current.pending.delete(msg.id);
      (io.current.speech || Promise.resolve()).then(() => pending?.done?.());
    }
  };

  // The call's own messages: shown like the screen's, never spoken by the browser. Ids are
  // prefixed so they can't match a phrase this screen sent.
  const onPhoneMessage = (msg) => {
    if (msg.type === "call_started") {
      setCallState("on");
      setCallNote(null);
      hideNotice("call");
      stopDemo();
      stopListening();
      stopAllSpeech();
    } else if (msg.type === "call_ended") {
      setCallState("idle");
      setWorking(false);
      const notConnected = msg.reason === "not_connected";
      setCallNote(notConnected ? "not_connected" : null);
      if (notConnected) showNotice(t(now.current.ui, "callNotConnected"), null, "call");
      io.current.reopen?.(); // the screen picks up the deal as the call left it
    } else if (msg.type === "reset") {
      clearScreen(); // the call started a new deal
    } else if (msg.type === "result") {
      onResult({ ...msg, id: `phone-${msg.id ?? ""}` });
    } else if (msg.type?.startsWith("ask_")) {
      onAsk({ ...msg, id: `phone-${msg.id ?? ""}` });
    }
  };

  const callMyPhone = async (number) => {
    setCallNote(null);
    setCallState("calling");
    try {
      const res = await fetch("/api/call", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone: number, lang: now.current.lang }),
      });
      if (res.ok) return;
      const body = await res.json().catch(() => ({}));
      setCallNote(body.error ? { error: body.error } : "not_connected");
    } catch {
      setCallNote("not_connected");
    }
    setCallState("idle");
  };

  const onMessage = useRef(null);
  onMessage.current = (msg) => {
    if (msg.via === "phone") {
      onPhoneMessage(msg);
    } else if (msg.type === "ready") {
      io.current.ready = true;
      hideNotice("offline");
      // A reload or reconnect mid-call: the server says whether this owner has a live call.
      setCallState((c) => (msg.call ? (c === "idle" ? "on" : c) : "idle"));
      // After a reload or reconnect the server hands back the deal heard so far; show it.
      // (No "previous deal is back" notice: the New deal tab already starts a fresh one.)
      if (msg.deal && Object.keys(msg.deal).length) setDeal(msg.deal);
      // A read-back was waiting for the three taps: show it again with its button (silently;
      // a reconnect while it is already showing changes nothing).
      if (msg.readback?.receipt?.fingerprint && msg.readback.receipt.fingerprint !== io.current.readbackFingerprint) {
        onResult({ type: "result", confidence: "memory", whisper: msg.readback });
      }
      io.current.queue.splice(0).forEach((m) => io.current.ws.send(JSON.stringify(m)));
    } else if (msg.type === "highlight") {
      setInterim((i) => (i ? { ...i, highlights: msg.highlights } : i));
    } else if (msg.type === "result") {
      onResult(msg);
    } else if (msg.type?.startsWith("ask_")) {
      onAsk(msg);
    }
  };

  useEffect(() => {
    let closed = false;
    let retry;
    const connect = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${location.host}/ws`);
      io.current.ws = ws;
      ws.onopen = () => ws.send(JSON.stringify({ type: "hello", lang: now.current.lang }));
      ws.onmessage = (event) => onMessage.current(JSON.parse(event.data));
      ws.onclose = () => {
        io.current.ready = false;
        if (closed) return;
        if (io.current.reopening) { // the call ended: reconnect at once, without the offline notice
          io.current.reopening = false;
          connect();
          return;
        }
        showNotice(t("en", "offline"), null, "offline");
        retry = setTimeout(connect, 1500);
      };
    };
    connect();
    io.current.reopen = () => {
      const ws = io.current.ws;
      if (ws?.readyState !== WebSocket.OPEN) return; // already down: its own retry reconnects
      io.current.reopening = true;
      ws.close();
    };
    return () => {
      closed = true;
      clearTimeout(retry);
      io.current.ws?.close();
    };
  }, []);

  useEffect(() => {
    fetch("/api/samples").then((r) => r.json()).then(setSamples).catch(() => {});
    fetch("/api/config").then((r) => r.json()).then(setConfig).catch(() => {});
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  // --- listening -------------------------------------------------------------------------

  const onInterim = (text) => {
    // A held phrase waits for these words and shows in front of them.
    const held = io.current.held?.text;
    if (held) {
      io.current.held.speaking();
      text = `${held} ${text}`;
    }
    setInterim({ text, highlights: [] });
    send({ type: "interim", text });
    // Browser speech reports no mic level: let words arriving move the wave instead.
    if (io.current.stt?.engine === "browser") {
      setLevel(0.75);
      clearTimeout(io.current.levelTimer);
      io.current.levelTimer = setTimeout(() => setLevel(0), 450);
    }
  };

  const demoAction = () => ({ label: t(now.current.ui, "tryDemo"), onClick: () => setDemoOpen(true) });

  const startListening = () => {
    // Opened as http://0.0.0.0:3000 or a LAN address: the browser blocks the mic.
    if (!window.isSecureContext) {
      const url = `http://localhost:${location.port || 80}${location.pathname}`;
      showNotice(t("en", "insecure"), { label: t("en", "openLocalhost"), onClick: () => location.assign(url) });
      return false;
    }
    const info = languageInfo(now.current.lang);
    const handlers = {
      onInterim,
      // While listening, a phrase is held in case the sentence goes on; one that
      // arrives after stop goes at once.
      onFinal: (text, endedAt) => (io.current.stt ? heldPhrases().final(text, endedAt) : submitUtterance(text, endedAt)),
      onState: (s) => {
        setListening(s === "listening");
        if (s !== "listening") setLevel(0);
        if (s === "listening") io.current.startWaiter?.("started"); // an earbud double tap is waiting for the mic
      },
      onLevel: (v) => setLevel(v),
      onWorking: (busy) => setWorking(busy),
      onError: (kind) => {
        setListening(false);
        const failed = { "wispr-failed": "wispr", "scribe-failed": "elevenlabs" }[kind];
        if (failed) {
          // A cloud engine is unreachable or over its limit: try the next one.
          now.current.failedEngines = [...(now.current.failedEngines || []), failed];
          setFailedEngines(now.current.failedEngines);
          startListening();
          return;
        }
        showNotice(t(now.current.ui, kind === "unsupported" ? "noSpeech" : "micBlocked"), demoAction());
        io.current.startWaiter?.("failed");
      },
    };
    // Speech engines in order: Wispr Flow, ElevenLabs Scribe, the browser's own.
    const failed = now.current.failedEngines || [];
    const speech = now.current.config?.speech;
    let stt;
    if (speech?.wispr && !failed.includes("wispr")) {
      io.current.getToken ??= tokenFetcher(wisprClientId());
      stt = new WisprSTT({ languages: info.wispr, getToken: io.current.getToken, ...handlers });
    } else if (speech?.elevenlabs && !failed.includes("elevenlabs")) {
      stt = new ScribeSTT(handlers);
    } else if (browserSpeechSupported()) {
      stt = new BrowserSTT({ locale: info.locale, ...handlers });
    } else {
      showNotice(t(now.current.ui, "noSpeech"), demoAction());
      return false;
    }
    hideNotice();
    io.current.stt = stt;
    stt.start();
    return true;
  };

  const stopListening = () => {
    if (!io.current.stt) return;
    io.current.stt.stop();
    io.current.stt = null;
    io.current.held?.flush(); // the last phrase goes now, not after the hold
    setListening(false);
    stopAllSpeech();
  };

  // --- earbuds: double tap = listen, triple tap = "haan" (rules in lib/earbud_core.js) ----------

  /** Start or stop listening for the earbuds. Resolves "started", "stopped" or "failed" (and a
   *  failed start is cleaned up, so the next double tap starts fresh instead of stopping). */
  const earbudToggle = () => new Promise((resolve) => {
    stopDemo();
    if (now.current.listening) {
      stopListening();
      resolve("stopped");
      return;
    }
    let timer = null;
    const finish = (result) => {
      if (!io.current.startWaiter) return; // already answered
      io.current.startWaiter = null;
      clearTimeout(timer);
      if (result === "failed") stopListening();
      resolve(result);
    };
    io.current.startWaiter = finish;
    timer = setTimeout(() => finish("failed"), START_TIMEOUT_MS);
    if (startListening() === false) finish("failed");
  });

  /** The earbuds' "haan": the same message as the three taps on screen, with the read-back's fingerprint. */
  const earbudConfirm = (fingerprint) => {
    io.current.earbudAwaiting = Date.now() + 8000; // the server's answer decides the tone (see onResult)
    confirmByTaps(fingerprint);
  };

  earbudHooks.current = {
    toggle: earbudToggle,
    confirm: earbudConfirm,
    context: () => ({
      listening: now.current.listening,
      readbackFp: io.current.readbackFingerprint,
      readbackSince: io.current.readbackSince,
    }),
  };

  // After a reload Chrome needs a tap before it will play audio: if earbud control was on, the
  // first tap anywhere turns it back on.
  useEffect(() => {
    const controller = earbudRef.current;
    if (!Earbud.supported() || !controller.wanted()) return undefined;
    const rearm = () => {
      window.removeEventListener("pointerdown", rearm, true);
      if (controller.state === "off") controller.arm();
    };
    window.addEventListener("pointerdown", rearm, true);
    return () => window.removeEventListener("pointerdown", rearm, true);
  }, []);

  // --- deals, demo data, screens ------------------------------------------------------------------

  const loadDeals = () => {
    fetch("/api/deals").then((r) => (r.ok ? r.json() : null)).then((d) => {
      if (!d) return;
      setDeals(d);
      noteStatuses(d.deals.map((x) => x.receipt));
    }).catch(() => {});
  };

  const goScreen = (name) => {
    now.current.screen = name;
    setScreen(name);
    if (name === "deals") loadDeals();
  };

  const newDeal = () => {
    io.current.held?.cancel(); // a half-said phrase belongs to the old deal
    send({ type: "reset" });
    clearScreen();
  };

  const clearScreen = () => {
    io.current.readbackFingerprint = null;
    setOpenFp(null);
    setLines([]);
    setInterim(null);
    setDeal({});
    setWorking(false);
    setReply(null);
    setCards([]);
    setAllOpen(false);
    setReceiptButton(false);
    setLatency(null);
  };

  const resetDemoData = async () => {
    stopDemo();
    await fetch("/api/demo/reset", { method: "POST" });
    newDeal();
    loadDeals();
  };

  const changeLanguage = (code) => {
    now.current.lang = code;
    setLang(code);
    storageSet("birbal.lang", code);
    send({ type: "lang", lang: code });
    io.current.stt?.setLanguage(languageInfo(code));
    if (languageInfo(code).tier > 1 && !now.current.config?.llm.provider) {
      showNotice(t(code, "needsKey"), {
        label: t(code, "switchLanguage"),
        onClick: () => changeLanguage("hi-Latn"),
      }, "language");
    } else {
      hideNotice("language");
    }
  };

  const toggleMute = () => {
    const next = !now.current.muted;
    now.current.muted = next;
    setMuted(next);
    storageSet("birbal.muted", next ? "1" : "0");
    if (next) stopAllSpeech();
  };

  // --- sample conversations --------------------------------------------------------------------------

  function stopDemo() {
    if (!io.current.demoRun) return;
    io.current.demoRun = null;
    io.current.demoVoices = null;
    io.current.demoPaused = false;
    setPaused(false);
    setPlaying(false);
    stopAllSpeech();
    resumeSpeaking(); // a cancelled, paused voice would otherwise stay paused
  }

  const togglePause = () => {
    if (!io.current.demoRun) return;
    const next = !io.current.demoPaused;
    io.current.demoPaused = next;
    setPaused(next);
    if (next) {
      pauseCloud();
      pauseSpeaking();
    } else {
      resumeCloud();
      resumeSpeaking();
    }
  };
  const holdWhilePaused = async (run) => {
    while (io.current.demoPaused && io.current.demoRun === run) await sleep(120);
  };

  const playSample = async (sample) => {
    if (sample.needs_ai && !aiKindsReady(now.current.config)) return; // the panel marks it; nothing to play
    stopListening();
    stopDemo();
    if (now.current.lang !== "auto" && sample.lang !== now.current.lang) changeLanguage(sample.lang);
    newDeal();
    goScreen("live");
    if (window.matchMedia("(max-width: 899px)").matches) setDemoOpen(false);

    const run = {};
    const locale = languageInfo(sample.lang).locale;
    // Each person has a woman's or a man's voice, as the script says (default: a woman
    // lender, a man borrower). With ElevenLabs, real voices from the account; otherwise
    // the browser's, a female and a male one where it has them.
    const genders = { lender: "female", user: "male", ...(sample.voices || {}) };
    const sampleLine = sample.turns[0]?.text || "";
    const browserVoices = {
      female: pickFemaleVoice(locale) || pickVoice(locale),
      male: pickMaleVoice(locale, sampleLine) || pickVoice(locale),
    };
    io.current.demoRun = run;
    io.current.demoVoices = { ...browserVoices,
      whisper: pickVoice(locale, { avoid: [browserVoices.female, browserVoices.male] }) };
    setPlaying(true);

    const speakTurn = async (turn, index) => {
      const gender = genders[turn.speaker] || "female";
      if (now.current.config?.voice?.elevenlabs && !now.current.voiceFailed) {
        try {
          const res = await fetch("/api/demo-speech", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ script: sample.id, turn: index }),
          });
          if (res.ok) {
            await speakCloud((await res.json()).speak_id);
            return;
          }
        } catch (err) {
          trace("demo voice failed → browser voice", { error: String(err) });
        }
      }
      // Same voice for both only when the browser has one voice: then a slight shift.
      const v = io.current.demoVoices;
      const shared = v.female === v.male;
      await speakAndWait(turn.text, locale, {
        voice: v[gender], pitch: shared && gender === "female" ? 1.08 : 1, rate: 0.98,
      });
    };

    for (const [index, turn] of sample.turns.entries()) {
      await holdWhilePaused(run);
      if (io.current.demoRun !== run) return;
      if (turn.action === "triple_tap") {
        // The borrower taps three times: a pause so the button is seen, then the same
        // message the button sends, with the fingerprint of the read-back on screen.
        // Wait for the read-back to arrive (its fingerprint), up to 8 seconds.
        for (let waited = 0; !io.current.readbackFingerprint && waited < 8000; waited += 100) {
          await sleep(100);
          if (io.current.demoRun !== run) return;
        }
        if (!io.current.readbackFingerprint) {
          showNotice(t(now.current.ui, "demoNoReadback"), null, "demo");
          break;
        }
        await sleep(900); // so the button is seen before the taps
        await holdWhilePaused(run);
        if (io.current.demoRun !== run) return;
        await confirmByTaps(io.current.readbackFingerprint);
        await sleep(350);
        continue;
      }
      if (!now.current.muted && canSpeak()) {
        await speakTurn(turn, index);
      } else {
        await sleep(readingDelay(turn.text));
      }
      await holdWhilePaused(run);
      if (io.current.demoRun !== run) return;
      await submitUtterance(turn.text, performance.now(), turn.speaker, true, !!sample.needs_ai);
      await sleep(350);
    }
    if (io.current.demoRun === run) {
      io.current.demoRun = null;
      io.current.demoVoices = null;
      setPlaying(false);
    }
  };

  // --- render -----------------------------------------------------------------------------------------

  const said = interim ? [...lines, { id: "interim", kind: "said", interim: true, ...interim }] : lines;
  const summary = engineSummary(config, failedEngines, voiceFailed);
  const replyCard = (where) => reply && reply.screen === where && (
    <ReplyCard
      whisper={reply.whisper}
      lang={ui}
      latency={latency}
      onTap={confirmByTaps}
      openFp={openFp}
      onNewQr={newSignQr}
      statuses={receiptStatus}
      onPlay={() => sendControl({ type: "ask", intent: "play_receipt", deal_id: reply.whisper.receipt?.deal_id })}
    />
  );
  const started = said.length > 0 || hasTerms(deal) || reply;
  const toggleListening = () => {
    stopDemo();
    if (listening) stopListening();
    else startListening();
  };

  return (
    <CallLock.Provider value={locked}>
      {/* The app is the page: no frame, straight on the grid. From 900 px the demo sits at its right. */}
      <div className="mx-auto flex h-dvh w-full max-w-[1120px] justify-center lg:items-center lg:gap-12 lg:px-8">
      <Device>{(framed) => (
      <div className={framed ? "app-bg relative flex h-full w-full flex-col" : "app-bg relative flex h-dvh w-full max-w-[640px] flex-1 flex-col"}>
        {!onboarded && (
          <Onboarding lang={lang} onLang={changeLanguage} earbudSupported={earbud.supported}
            onArmEarbuds={() => earbudRef.current.arm()} onDemo={() => setDemoOpen(true)}
            onDone={() => { storageSet("birbal.onboarded", "1"); setOnboarded(true); }} />
        )}
        <Header lang={ui} picked={lang} onLang={changeLanguage} muted={muted} onToggleMute={toggleMute}
          canSpeak={canSpeak()} onDetails={() => setDetailsOpen(true)} />

        <main className="flex min-h-0 flex-1 flex-col overflow-y-auto overscroll-contain px-5 pb-5">
          {screen === "live" ? (
            <section aria-label={t(ui, "tabDeal")} className="flex min-h-0 flex-1 flex-col">
              <EarbudChip lang={ui} earbud={earbud} onEnable={() => earbudRef.current.arm()} />
              <Notice notice={notice} />
              {!started ? (
                <Welcome lang={ui} listening={listening} working={working} speaking={speaking} level={level}
                  engineLine={`${t("en", "engineLine")}: ${summary.speechShort}`}
                  onToggle={toggleListening} onDetails={() => setDetailsOpen(true)}
                  onDemo={() => setDemoOpen(true)} />
              ) : (
                <>
                  <BirbalStage lang={ui} listening={listening} working={working} speaking={speaking} onToggle={toggleListening} />

                  {/* Everything Birbal shows (the deal, the cost, questions, receipt) lives in this panel;
                      "view all" floats at its corner. */}
                  <div className="relative shrink-0 pb-5">
                    <div className="px-1 pb-3 [&>*:first-child]:mt-0">
                      {hasTerms(deal) && <DealSheet deal={deal} lang={ui} onNewDeal={() => { stopDemo(); newDeal(); }} />}
                      {replyCard("live")}
                      {receiptButton && (
                        <button type="button" disabled={locked}
                          className="mt-5 flex w-full items-center gap-3 rounded-2xl bg-ink px-5 py-4 text-left text-paper shadow-lift transition hover:bg-[#30387A] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
                          onClick={() => sendControl({ type: "receipt" })}>
                          <span className="font-serif text-xl italic leading-snug">{t(ui, "receiptPrompt")}</span>
                          <span aria-hidden="true" className="ml-auto grid h-8 w-8 flex-none place-items-center rounded-full bg-haldi text-ink"><Icon name="plus" className="h-4 w-4" /></span>
                        </button>
                      )}
                    </div>
                    {cards.length > 0 && (
                      <button type="button" onClick={() => setAllOpen(true)}
                        className="group absolute -bottom-1 right-2 z-10 inline-flex min-h-[44px] items-center gap-2 rounded-full bg-ink pl-4 pr-2 font-body text-[13px] font-semibold text-paper shadow-lift transition duration-200 hover:-translate-y-0.5 active:scale-95 motion-safe:animate-rise">
                        <Icon name="grid" className="h-4 w-4 transition-transform duration-200 group-hover:rotate-90" />
                        {t(ui, "viewAll")}
                        <span key={cards.length} className="grid h-7 min-w-[28px] place-items-center rounded-full bg-haldi px-1.5 text-ink motion-safe:animate-figure-in">{cards.length}</span>
                      </button>
                    )}
                  </div>

                  <Conversation entries={said} lang={ui} />
                </>
              )}
            </section>
          ) : (
            <DealsScreen
              data={deals}
              lang={ui}
              reply={replyCard("deals")}
              onAskBalance={(d) => sendControl({ type: "ask", intent: "get_balance", deal_id: d.id })}
              onPlay={(d) => sendControl({ type: "ask", intent: "play_receipt", deal_id: d.id })}
              onNewQr={(d) => newSignQr(d.id)}
            />
          )}
        </main>

        <div className="relative z-[5] flex-none bg-ink pb-[max(0.5rem,env(safe-area-inset-bottom))] lg:pb-5">
          {/* The listen dock is switched off: Birbal at the top is the start / stop button now.
          {screen === "live" && started && (
            <ListenDock
              lang={ui}
              listening={listening}
              working={working}
              speaking={speaking}
              level={level}
              engineLine={`${t("en", "engineLine")}: ${summary.speechShort}`}
              onToggle={toggleListening}
              onDetails={() => setDetailsOpen(true)}
            />
          )}
          */}
          {playing && <DemoBar lang={ui} paused={paused} onPause={togglePause} onStop={stopDemo} />}
          <div><Tabs lang={ui} screen={screen} demoOpen={demoOpen} onScreen={goScreen}
            onNewDeal={() => { stopDemo(); newDeal(); goScreen("live"); }}
            onDemo={() => setDemoOpen(!demoOpen)} /></div>
        </div>
      </div>
      )}</Device>

      {demoOpen && (
        <DemoPanel
          lang={ui}
          samples={samples}
          aiReady={aiKindsReady(config)}
          kindsOff={aiKindsOff(config)}
          playing={playing}
          paused={paused}
          onPause={togglePause}
          onPlay={playSample}
          onStop={stopDemo}
          onType={(text) => submitUtterance(text)}
          onReset={resetDemoData}
          phone={config?.phone}
          callState={callState}
          callNote={callNote}
          onCall={callMyPhone}
          onClose={() => setDemoOpen(false)}
        />
      )}
      </div>
      {allOpen && (
        <CardsSheet lang={ui} deal={deal} cards={cards} onClose={() => setAllOpen(false)}
          onNewDeal={() => { stopDemo(); newDeal(); }}
          onTap={confirmByTaps}
          openFp={openFp}
          onNewQr={newSignQr}
          statuses={receiptStatus}
          onPlay={(w) => sendControl({ type: "ask", intent: "play_receipt", deal_id: w?.receipt?.deal_id })} />
      )}
      {detailsOpen && (
        <DetailsSheet lang={ui} summary={summary} latency={latency} onClose={() => setDetailsOpen(false)}
          phone={config?.phone} callState={callState} callNote={callNote} onCall={callMyPhone}>
          <EarbudSettings lang={ui} earbud={earbud} controller={earbudRef.current}
            onEnable={() => earbudRef.current.arm()} onDisable={() => earbudRef.current.disarm()} />
        </DetailsSheet>
      )}
    </CallLock.Provider>
  );
}
