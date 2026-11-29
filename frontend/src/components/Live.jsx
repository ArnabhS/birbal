// The live screen: the deal sheet (what Birbal has understood), the first-visit
// hero, the conversation so far, the listen dock and the Details sheet.

import { useEffect, useRef, useState } from "react";

import { en, t } from "../lib/i18n.js";
import { cx, duration, inr } from "../lib/text.js";
import { TranscriptLine } from "./Cards.jsx";
import { Icon } from "./Chrome.jsx";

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

// --- first visit: the voice orb, front and centre -------------------------------------------

export function Welcome({ lang, listening, working, level, engineLine, onToggle, onDetails, onDemo }) {
  const status = working ? t(lang, "thinking") : listening ? t(lang, "hearing") : t(lang, "idleHint");
  return (
    <section aria-labelledby="how-title" className="flex flex-col items-center pt-8 text-center sm:pt-12">
      <VoiceOrb lang={lang} listening={listening} working={working} level={level} onToggle={onToggle} />
      <p aria-live="polite" className="m-0 mt-8 font-serif text-[26px] italic leading-tight">{status}</p>
      <button type="button" onClick={onDetails}
        className="mt-3 inline-flex min-h-[40px] items-center gap-2 rounded-full border border-rule bg-card px-3.5 font-mono text-[11px] uppercase tracking-[0.1em] text-ink-soft shadow-soft transition hover:border-ink/40 hover:text-ink active:scale-95">
        <span aria-hidden="true" className={cx("h-1.5 w-1.5 rounded-full", listening ? "bg-bank motion-safe:animate-pulse" : "bg-haldi")} />
        {engineLine}
      </button>

      <div className="surface mt-8 w-full px-4 py-4 text-left motion-safe:animate-rise [animation-delay:120ms]">
        <h2 id="how-title" className="label m-0 text-ink">{t(lang, "howTitle")}</h2>
        <ol className="m-0 mt-3 grid list-none gap-2.5 p-0">
          {["step1", "step2", "step3"].map((key, i) => (
            <li key={key} className="grid grid-cols-[1.75rem_1fr] items-start gap-2.5 text-[15px] leading-snug">
              <span aria-hidden="true" className="grid h-7 w-7 place-items-center rounded-lg bg-haldi/25 font-mono text-xs font-semibold text-ink">{i + 1}</span>
              <span className="pt-0.5">{t(lang, key)}</span>
            </li>
          ))}
        </ol>
        <div className="mt-4 rounded-xl bg-paper px-3.5 py-3">
          <p className="label m-0">{t(lang, "tryLine")}</p>
          <q className="mt-1 block font-serif text-[22px] italic leading-tight">{t(lang, "tryExample")}</q>
        </div>
      </div>
      <button type="button" className="btn-quiet mt-4 w-full motion-safe:animate-rise [animation-delay:200ms]" onClick={onDemo}>
        <Icon name="play" className="h-[18px] w-[18px]" />{t(lang, "demoFirst")}
      </button>
    </section>
  );
}

/** The big voice button: ink orb, haldi wave, rings that spread while listening. */
export function VoiceOrb({ lang, listening, working, level, onToggle }) {
  const key = listening ? "stop" : "start";
  const sub = en(lang, key);
  const mode = working ? "working" : listening ? "listening" : "idle";
  return (
    <div className="relative grid place-items-center">
      <span aria-hidden="true" className="absolute h-56 w-56 rounded-full bg-haldi/25 blur-2xl motion-safe:animate-glow" />
      {listening && [0, 0.6, 1.2].map((d) => (
        <span key={d} aria-hidden="true" style={{ animationDelay: `${d}s` }}
          className="absolute h-44 w-44 rounded-full border-2 border-sindoor/50 motion-safe:animate-ripple" />
      ))}
      <button type="button" onClick={onToggle} aria-pressed={listening}
        aria-label={sub ? `${t(lang, key)} / ${sub}` : t(lang, key)}
        className={cx("relative grid h-44 w-44 place-items-center rounded-full border border-ink/80 text-paper shadow-lift transition duration-300 ease-out hover:scale-[1.03] active:scale-95",
          "bg-gradient-to-b from-[#2d3470] to-ink",
          !listening && !working && "motion-safe:animate-breathe")}>
        {listening || working ? (
          <Waveform mode={mode} level={level} bars={15} className="!h-20 gap-[4px] text-haldi" />
        ) : (
          <Icon name="mic" className="h-14 w-14" />
        )}
        <span className="absolute -bottom-3 rounded-full bg-sindoor px-3.5 py-1 font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-paper shadow-soft">
          {t(lang, key)}
        </span>
      </button>
    </div>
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

// --- the listen dock: a compact voice bar at the thumb, once the deal is under way -----------

export function ListenDock({ lang, listening, working, level, engineLine, onToggle, onDetails }) {
  const key = listening ? "stop" : "start";
  const sub = en(lang, key);
  let status = t(lang, "idleHint");
  if (working) status = t(lang, "thinking");
  else if (listening) status = t(lang, "hearing");
  const mode = working ? "working" : listening ? "listening" : "idle";
  return (
    <div className="px-2 pt-2">
      <button type="button" onClick={onToggle} aria-pressed={listening}
        className={cx("group flex min-h-[60px] w-full items-center gap-3 rounded-full border-2 border-ink pl-2 pr-5 text-left transition-colors",
          listening ? "bg-ink text-paper shadow-lift" : "bg-card text-ink hover:bg-ink hover:text-paper")}>
        <span className="relative grid h-12 w-12 flex-none place-items-center rounded-full bg-sindoor text-paper">
          {listening && <span aria-hidden="true" className="absolute inset-0 rounded-full bg-sindoor motion-safe:animate-ripple" />}
          <Icon name={listening ? "stop" : "mic"} className="relative h-6 w-6" />
        </span>
        <span className="grid min-w-0 flex-1 leading-tight">
          <span className="poster truncate text-[18px]">{t(lang, key)}</span>
          <small className={cx("truncate font-serif text-[15px] normal-case italic tracking-normal", listening ? "text-paper/80" : "text-ink-soft group-hover:text-paper/80")}>{status}</small>
        </span>
        <Waveform mode={mode} level={level}
          className={cx("ml-auto flex-none", listening || working ? "text-haldi" : "text-ink-soft/50")} bars={12} />
      </button>
      <span className="sr-only" aria-live="polite">{status}</span>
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
    <div className="grid grid-cols-[7.5rem_1fr] gap-2 border-b border-rule py-2.5 last:border-b-0">
      <dt className="label self-center">{label}</dt>
      <dd className="m-0 font-semibold">{value}</dd>
    </div>
  );
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="details-title"
      className="fixed inset-0 z-20 flex items-end justify-center bg-ink/40 backdrop-blur-[3px] motion-safe:animate-heard-in lg:items-center"
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="w-full max-w-column rounded-t-3xl border border-rule bg-card p-5 shadow-lift motion-safe:animate-rise lg:rounded-3xl">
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
