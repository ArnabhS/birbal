// The live screen: the deal sheet (what Birbal has understood), the first-visit
// hero, the conversation so far, the listen dock and the Details sheet.

import { useEffect, useRef, useState } from "react";

import { en, t } from "../lib/i18n.js";
import { cx, duration, inr } from "../lib/text.js";
import { TranscriptLine } from "./Cards.jsx";
import { Wordmark } from "./Chrome.jsx";

const num = (x) => (Number.isInteger(x) ? String(x) : String(Math.round(x * 10) / 10));

// --- the deal sheet: an entry that fills in as the deal is heard ------------------------------

function rateText(deal, lang) {
  if (deal.rate_value === undefined) return null;
  // The number in poster type; "rupaye sainkda mahina" in italic beneath it.
  const perHundred = deal.rate_basis === "per_hundred";
  const periods = { month: "perMonth", quarter: "perQuarter", half_year: "perHalfYear", year: "perYear", week: "perWeek", day: "perDay" };
  const period = periods[deal.rate_period];
  const extra = [perHundred && t(lang, "perHundred"), period && t(lang, period)].filter(Boolean).join(" ");
  return { value: `${num(deal.rate_value)}${perHundred ? "" : "%"}`, missing: period ? null : "?", extra: extra || null };
}

function slots(deal, lang) {
  const amount = deal.principal !== undefined
    ? { value: inr(deal.principal) }
    : deal.price_per_gram !== undefined ? { value: `${inr(deal.price_per_gram)}/g`, missing: "?" } : null;

  let middle = { label: t(lang, "slotRate"), ...rateText(deal, lang) };
  if (deal.instalment !== undefined && deal.rate_value === undefined) {
    const periods = { month: "perMonth", week: "perWeek", day: "perDay" };
    const period = periods[deal.instalment_period];
    middle = { label: t(lang, "slotInstalment"), value: inr(deal.instalment),
      extra: period ? t(lang, period) : null, missing: period ? null : "?" };
  }
  if (middle.value === undefined) middle = { label: t(lang, "slotRate") };

  let time = null;
  if (deal.instalment_count !== undefined && deal.instalment !== undefined) {
    time = { value: String(deal.instalment_count), extra: t(lang, "timesWord") };
  } else if (deal.duration_months !== undefined) {
    time = { value: num(deal.duration_months), extra: t(lang, "monthsWord") };
  }
  return [
    { label: t(lang, "slotAmount"), ...(amount || {}) },
    middle,
    { label: t(lang, "slotTime"), ...(time || {}) },
  ];
}

function Slot({ slot, lang }) {
  const heard = slot.value !== undefined;
  return (
    <div className="min-w-0 border-l border-dashed border-rule px-3 py-1 first:border-l-0 first:pl-0">
      <dt className="label">{slot.label}</dt>
      <dd className="m-0 mt-1">
        {heard ? (
          <>
            <span className="poster block text-[26px] leading-none tabular-nums">{slot.value}</span>
            {slot.extra && <span className="block font-serif text-lg italic leading-tight">{slot.extra}</span>}
            {slot.missing && (
              <span className="ml-1 inline-grid h-6 w-6 place-items-center rounded-full bg-haldi font-poster text-sm">?</span>
            )}
          </>
        ) : (
          <span className="mt-0.5 inline-block font-serif text-base italic leading-tight text-ink-soft">
            {t(lang, "notHeard")}
          </span>
        )}
      </dd>
    </div>
  );
}

export function DealSheet({ deal, lang, onNewDeal }) {
  return (
    <section aria-labelledby="sheet-title" className="pinned mt-5 px-4 pb-4 pt-3">
      <div className="mb-2 flex items-center justify-between border-b border-rule pb-2">
        <h2 id="sheet-title" className="label m-0 text-ink">{t(lang, "sheetTitle")}</h2>
        <button type="button" onClick={onNewDeal}
          className="min-h-[36px] rounded-full border border-ink px-3 font-mono text-xs font-semibold uppercase tracking-[0.1em] hover:bg-ink hover:text-paper">
          {t(lang, "newDealShort")}
        </button>
      </div>
      <dl className="m-0 grid grid-cols-3">
        {slots(deal, lang).map((slot) => <Slot key={slot.label} slot={slot} lang={lang} />)}
      </dl>
    </section>
  );
}

export function hasTerms(deal) {
  return Boolean(deal) && ["principal", "rate_value", "instalment", "price_per_gram", "total_repayable"]
    .some((k) => deal[k] !== undefined);
}

// --- first visit: the deck's opening, then how to start ------------------------------------

export function Intro({ lang, onDemo }) {
  return (
    <section aria-labelledby="how-title" className="mt-6">
      {/* The pitch, as on the deck's first slide (beside the app on wide screens). */}
      <div className="xl:hidden">
        <p className="m-0 font-serif text-[30px] italic leading-none">akbar had birbal.</p>
        <p className="m-0 mt-1 text-4xl leading-none" aria-hidden="true"><Wordmark /></p>
        <p className="m-0 mt-2 font-serif text-[28px] italic leading-none text-sindoor">now you have one in your ear.</p>
        <p className="poster m-0 mt-5 grid justify-items-start gap-1 text-[30px] leading-[1.1]">
          <span className="bar">Bharat bolta hai.</span>
          <span className="bar">Birbal sunta hai.</span>
        </p>
        <p className="m-0 mt-4 text-lg leading-snug">{t(lang, "heroBody")}</p>
      </div>

      <h2 id="how-title" className="label m-0 mt-7 text-ink xl:mt-0">{t(lang, "howTitle")}</h2>
      <ol className="m-0 mt-3 grid list-none gap-3 p-0">
        {["step1", "step2", "step3"].map((key, i) => (
          <li key={key} className="grid grid-cols-[2.5rem_1fr] items-baseline gap-2">
            <span aria-hidden="true" className="font-mono text-sm font-semibold text-sindoor">0{i + 1}</span>
            <span>{t(lang, key)}</span>
          </li>
        ))}
      </ol>
      <div className="pinned mt-5 px-4 py-3 [transform:rotate(-0.8deg)]">
        <p className="label m-0">{t(lang, "tryLine")}</p>
        <q className="mt-1 block font-serif text-[24px] italic leading-tight">{t(lang, "tryExample")}</q>
      </div>
      <button type="button" className="btn-quiet mt-5 w-full" onClick={onDemo}>{t(lang, "demoFirst")}</button>
    </section>
  );
}

// --- the conversation: what was said, with Birbal's earlier whispers --------------------------

export function Conversation({ entries, lang }) {
  const [all, setAll] = useState(false);
  if (!entries.length) return null;
  const shown = all ? entries : entries.slice(-3);
  return (
    <section aria-labelledby="talk-title" className="mt-6">
      <div className="flex items-center justify-between">
        <h2 id="talk-title" className="label m-0 text-ink">{t(lang, "conversation")}</h2>
        {entries.length > 3 && (
          <button type="button" onClick={() => setAll(!all)}
            className="min-h-tap px-1 font-mono text-xs font-semibold uppercase tracking-[0.1em] underline underline-offset-4">
            {t(lang, all ? "showLess" : "showAll")}
          </button>
        )}
      </div>
      <div aria-live="polite" className="ruled mt-1 border-t border-rule">
        {shown.map((entry) => (entry.kind === "birbal" ? (
          <p key={entry.id} className="m-0 border-l-[3px] border-sindoor pl-2.5 font-serif text-lg italic text-ink">
            <span className="label mr-1.5 not-italic text-sindoor">Birbal</span>{entry.text}
          </p>
        ) : (
          <TranscriptLine key={entry.id} line={entry} />
        )))}
      </div>
    </section>
  );
}

// --- the voice wave: Wispr-Flow-style bars that move with the voice ----------------------------

/** Bars that ripple with the mic level while listening, settle to a soft pulse while
 *  Birbal works it out, and lie flat when idle. Drawn with requestAnimationFrame;
 *  a still line when reduced motion is asked for. */
export function Waveform({ mode, level, bars = 30, className }) {
  const box = useRef(null);
  const live = useRef({ level, mode });
  live.current = { level, mode };
  useEffect(() => {
    const el = box.current;
    if (!el || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return undefined;
    let raf = 0;
    let energy = 0;
    const start = performance.now();
    const tick = (now) => {
      const { level: lv, mode: m } = live.current;
      const target = m === "listening" ? Math.max(0.32, Math.min(1, lv * 1.4)) : m === "working" ? 0.22 : 0;
      energy += (target - energy) * 0.14; // ease towards the voice, so it never jumps
      const s = (now - start) / 1000;
      const speed = m === "working" ? 2.2 : 7;
      for (let i = 0; i < el.children.length; i += 1) {
        const x = i / (el.children.length - 1);
        const envelope = Math.sin(Math.PI * x) ** 1.4; // taller in the middle, like a voice
        const wave = 0.5 + 0.5 * Math.sin(s * speed + i * 0.62) * Math.cos(s * speed * 0.37 + i * 0.23);
        const h = 0.1 + envelope * energy * (0.35 + 0.65 * wave);
        el.children[i].style.transform = `scaleY(${Math.min(1, h).toFixed(3)})`;
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);
  return (
    <span ref={box} aria-hidden="true" className={cx("flex h-10 items-center gap-[3px]", className)}>
      {Array.from({ length: bars }, (_, i) => (
        <span key={i} className="h-full w-[3px] origin-center rounded-full bg-current" style={{ transform: "scaleY(0.1)" }} />
      ))}
    </span>
  );
}

function EarIcon({ className }) {
  return (
    <svg viewBox="0 0 48 48" className={className} aria-hidden="true">
      <path d="M24 6c-8 0-14 6-14 14 0 5 2 7 4 9 2 2 3 4 3 7 0 4 3 6 6 6s5-2 6-4"
        fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" />
      <path d="M18 20c0-3.5 2.7-6 6-6s6 2.5 6 6c0 3-2 4-3.5 5.5"
        fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" />
    </svg>
  );
}

// --- the listen dock: one big pill at the thumb, with the voice wave ---------------------------

export function ListenDock({ lang, listening, working, level, engineLine, onToggle, onDetails }) {
  const key = listening ? "stop" : "start";
  const sub = en(lang, key);
  let status = t(lang, "idleHint");
  if (working) status = t(lang, "thinking");
  else if (listening) status = t(lang, "hearing");
  const mode = working ? "working" : listening ? "listening" : "idle";
  return (
    <div className="border-t border-rule bg-paper/95 px-4 pb-3 pt-3 backdrop-blur">
      <button type="button" onClick={onToggle} aria-pressed={listening}
        className={cx("group flex min-h-[68px] w-full items-center gap-3 rounded-full border-2 border-ink pl-2 pr-5 text-left transition-colors",
          listening ? "bg-ink text-paper shadow-lift" : "bg-card text-ink hover:bg-ink hover:text-paper")}>
        {/* The ear, in a rust disc that ripples while listening. */}
        <span className="relative grid h-[52px] w-[52px] flex-none place-items-center rounded-full bg-sindoor text-paper">
          {listening && <span aria-hidden="true" className="absolute inset-0 rounded-full bg-sindoor motion-safe:animate-ripple" />}
          <EarIcon className="relative h-7 w-7" />
        </span>
        <span className="grid min-w-0 flex-1 leading-tight">
          <span className="poster truncate text-[19px]">{t(lang, key)}</span>
          {sub && <small className={cx("truncate font-mono text-[11px] uppercase tracking-[0.1em]", listening ? "text-paper/75" : "text-ink-soft group-hover:text-paper/75")}>{sub}</small>}
        </span>
        <Waveform mode={mode} level={level}
          className={cx("ml-auto flex-none", listening || working ? "text-haldi" : "text-ink-soft/50")} bars={12} />
      </button>
      <p className="m-0 mt-2 flex items-center justify-between gap-2" aria-live="polite">
        <span className="font-serif text-lg italic leading-tight">{status}</span>
        <button type="button" onClick={onDetails}
          className="min-h-[32px] text-right font-mono text-xs uppercase tracking-[0.1em] text-ink-soft underline underline-offset-4">
          {engineLine}
        </button>
      </p>
    </div>
  );
}

// --- Details: which engines are live, for the curious and for judges --------------------------------

export function engineSummary(config, failedEngines, voiceFailed) {
  const s = config?.speech;
  let speech = "speechBrowserShort";
  if (s?.wispr && !failedEngines.includes("wispr")) speech = "speechWisprShort";
  else if (s?.elevenlabs && !failedEngines.includes("elevenlabs")) speech = "speechScribeShort";
  const voice = config?.voice?.elevenlabs && !voiceFailed ? "voiceElevenShort" : "voiceBrowserShort";
  const NAMES = { gemini: "Gemini", groq: "Groq", openrouter: "OpenRouter" };
  const chain = (config?.llm?.provider || "").split("+").filter(Boolean).map((n) => NAMES[n] || n);
  const ai = chain.length ? chain[0] + (chain.length > 1 ? ` (backup: ${chain.slice(1).join(", ")})` : "") : null;
  const short = { speechScribeShort: "ElevenLabs Scribe", speechWisprShort: "Wispr Flow", speechBrowserShort: "browser" };
  return { speech, speechShort: short[speech], voice, ai,
    keysMissing: !s?.wispr && !s?.elevenlabs };
}

export function DetailsSheet({ lang, summary, latency, onClose }) {
  const row = (label, value) => (
    <div className="grid grid-cols-[7.5rem_1fr] gap-2 border-b border-dashed border-rule py-2.5">
      <dt className="label self-center">{label}</dt>
      <dd className="m-0 font-semibold">{value}</dd>
    </div>
  );
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="details-title"
      className="fixed inset-0 z-20 flex items-end justify-center bg-ink/40 backdrop-blur-[2px] lg:items-center"
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="w-full max-w-column rounded-t-[18px] border border-rule bg-card p-5 shadow-lift lg:rounded">
        <div className="flex items-center justify-between">
          <h2 id="details-title" className="poster m-0 text-2xl">{t(lang, "detailsTitle")}</h2>
          <button type="button" className="btn-quiet" onClick={onClose}>{t(lang, "close")}</button>
        </div>
        <dl className="m-0 mt-3">
          {row(t("en", "speechLabel"), t("en", summary.speech))}
          {row(t("en", "voiceLabel"), t("en", summary.voice))}
          {row(t("en", "aiLabel"), summary.ai || t("en", "aiOffShort"))}
          {row(t("en", "speedLabel"), latency === null ? "—" : duration(latency))}
        </dl>
        {(summary.keysMissing || !summary.ai) && <p className="m-0 mt-3 text-sm text-ink-soft">{t("en", "keysHint")}</p>}
      </div>
    </div>
  );
}
