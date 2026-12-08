// The live screen: the deal sheet (what Birbal has understood), the first-visit
// hero, the conversation so far, the listen dock and the Details sheet.

import { useContext, useEffect, useRef, useState } from "react";

import { en, t } from "../lib/i18n.js";
import { cx, duration, inr, isLoanKind, termValue } from "../lib/text.js";
import { ReplyCard, TranscriptLine, UnverifiedChip } from "./Cards.jsx";
import { BirbalAvatar } from "./BirbalAvatar.jsx";
import { CallLock, CallPhone } from "./CallPhone.jsx";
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

function TermRows({ deal, lang }) {
  const unclear = new Set((deal.unclear || []).map((u) => u.term));
  const named = new Set(deal.terms.map((x) => x.name));
  // An unclear term with no row yet gets its own row, so it is never lost.
  const missing = [...new Set((deal.unclear || []).map((u) => u.term))].filter((n) => !named.has(n));
  return (
    <dl className="m-0 grid grid-cols-2 gap-x-4 gap-y-2">
      {deal.terms.map((term) => (
        <div key={term.name} className="min-w-0 border-b border-dashed border-rule pb-1.5">
          <dt className="label">
            {term.label}
            {term.unverified && <UnverifiedChip lang={lang} />}
          </dt>
          <dd className="m-0 mt-0.5 flex items-center gap-1">
            <span className="poster break-words text-[22px] leading-none tabular-nums">{termValue(term.value, term.unit, term.currency)}</span>
            {unclear.has(term.name) && (
              <span className="inline-grid h-6 w-6 place-items-center rounded-full bg-haldi font-poster text-sm text-ink">?</span>
            )}
          </dd>
        </div>
      ))}
      {missing.map((name) => (
        <div key={name} className="min-w-0 border-b border-dashed border-rule pb-1.5">
          <dt className="label">{name.replace(/_/g, " ")}</dt>
          <dd className="m-0 mt-0.5">
            <span className="inline-grid h-6 w-6 place-items-center rounded-full bg-haldi font-poster text-sm text-ink">?</span>
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function DealSheet({ deal, lang, onNewDeal }) {
  const locked = useContext(CallLock);
  const generic = !isLoanKind(deal.kind);
  return (
    <section aria-labelledby="sheet-title" className="pinned mt-5 px-4 pb-4 pt-3">
      <div className="mb-2 flex items-center justify-between border-b border-rule pb-2">
        <h2 id="sheet-title" className="label m-0 text-ink">{t(lang, "sheetTitle")}</h2>
        <button type="button" onClick={onNewDeal} disabled={locked}
          className="min-h-[36px] rounded-full border border-ink px-3 font-mono text-xs font-semibold uppercase tracking-[0.1em] hover:bg-ink hover:text-paper disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-transparent disabled:hover:text-ink">
          {t(lang, "newDealShort")}
        </button>
      </div>
      {generic && <p className="label m-0 mb-2 text-ink">{deal.kind}</p>}
      {generic ? <TermRows deal={{ ...deal, terms: deal.terms || [] }} lang={lang} /> : (
        <dl className="m-0 grid grid-cols-3">
          {slots(deal, lang).map((slot) => <Slot key={slot.label} slot={slot} lang={lang} />)}
        </dl>
      )}
      {/* A loan's amount in another currency ("USD 1,000,000") is kept as a term. */}
      {!generic && deal.terms?.length > 0 && (
        <div className="mt-3 border-t border-dashed border-rule pt-2">
          <TermRows deal={{ ...deal, unclear: [] }} lang={lang} />
        </div>
      )}
    </section>
  );
}

export function hasTerms(deal) {
  return Boolean(deal) && (Boolean(deal.terms?.length) || Boolean(deal.unclear?.length) || ["principal", "rate_value", "instalment", "price_per_gram", "total_repayable"]
    .some((k) => deal[k] !== undefined));
}

// --- first visit: the voice orb, front and centre -------------------------------------------

export function Welcome({ lang, listening, working, speaking, level, engineLine, onToggle, onDetails, onDemo }) {
  const locked = useContext(CallLock);
  const status = locked ? t(lang, "callListening") : working ? t(lang, "thinking") : listening ? t(lang, "hearing") : t(lang, "idleHint");
  return (
    <section aria-labelledby="how-title" className="flex flex-col items-center pt-8 text-center sm:pt-12">
      <VoiceOrb lang={lang} listening={listening} working={working} speaking={speaking} level={level} onToggle={onToggle} />
      <p aria-live="polite" className="m-0 mt-8 font-serif text-[26px] italic leading-tight">{status}</p>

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
      <button type="button" disabled={locked} className="btn-primary mt-4 w-full motion-safe:animate-rise [animation-delay:160ms] disabled:cursor-not-allowed disabled:opacity-50" onClick={onToggle}>
        <Icon name="mic" className="h-[18px] w-[18px]" />{t(lang, listening ? "stop" : "start")}
      </button>
      <button type="button" className="btn-quiet mt-3 w-full motion-safe:animate-rise [animation-delay:220ms]" onClick={onDemo}>
        <Icon name="play" className="h-[18px] w-[18px]" />{t(lang, "demoFirst")}
      </button>
    </section>
  );
}

/** Five rounded bars in the shape of the Wispr Flow mark: tall, short, middle, short, tall.
 *  They breathe slowly while idle and bounce while anyone speaks. */
const BAR_SHAPE = [100, 46, 72, 46, 100]; // % of the full height
const BAR_TIMING = [1.05, 0.8, 0.95, 0.72, 1.12]; // seconds: each bar keeps its own rhythm

function LogoBars({ state, flip = false, small = false }) {
  const colour = state === "speaking" ? "bg-haldi" : state === "listening" ? "bg-sindoor" : "bg-ink";
  return (
    <span aria-hidden="true" className={cx("bars flex items-center", small ? "h-14" : "h-24", state !== "idle" && "is-active")} style={{ gap: "clamp(3px, 1.1vw, 6px)" }}>
      {BAR_SHAPE.map((h, i) => {
        const k = flip ? BAR_SHAPE.length - 1 - i : i;
        return (
          <span key={i} className={cx("bars-bar rounded-full transition-colors duration-300", colour)}
            style={{ width: small ? "clamp(5px, 1.5vw, 8px)" : "clamp(6px, 2.2vw, 11px)", height: `${BAR_SHAPE[k]}%`, animationDuration: `${BAR_TIMING[k] * (state === "idle" ? 2.3 : 0.75)}s`, animationDelay: `${-i * 0.23}s` }} />
        );
      })}
    </span>
  );
}

/** Birbal in the conversation view: smaller, same bars, reacting to who is talking. */
export function BirbalStage({ lang, listening, working, speaking, onToggle }) {
  const locked = useContext(CallLock);
  const state = speaking ? "speaking" : listening ? "listening" : working ? "working" : "idle";
  const key = listening ? "stop" : "start";
  return (
    <>
    <div className="relative flex items-center justify-center py-2" style={{ gap: "clamp(10px, 3vw, 22px)" }}>
      <LogoBars state={state} small />
      <div className="relative">
        {(state === "speaking" || state === "listening") && [0, 0.7].map((d) => (
          <span key={d} aria-hidden="true" style={{ animationDelay: `${d}s` }}
            className={cx("absolute inset-0 rounded-full border-2 motion-safe:animate-ripple", state === "speaking" ? "border-haldi" : "border-sindoor/50")} />
        ))}
        <button type="button" onClick={onToggle} aria-pressed={listening} disabled={locked}
          aria-label={locked ? t(lang, "callListening") : t(lang, key)}
          className="relative block h-[92px] w-[92px] overflow-hidden rounded-full border-2 border-ink bg-gradient-to-b from-haldi/40 to-card shadow-float transition duration-300 hover:scale-[1.04] active:scale-95 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:scale-100">
          <BirbalAvatar state={state} wave={false} />
        </button>
        <span aria-hidden="true" className="pointer-events-none absolute -bottom-1 -right-1 grid h-8 w-8 place-items-center rounded-full border-2 border-paper bg-sindoor text-paper shadow-soft">
          <Icon name={listening ? "stop" : "mic"} className="h-4 w-4" />
        </span>
      </div>
      <LogoBars state={state} flip small />
    </div>
    {locked && (
      <p role="status" className="m-0 mb-1 flex items-center justify-center gap-2 font-mono text-[11px] font-semibold uppercase tracking-[0.1em] text-ink">
        <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-haldi" />
        {t(lang, "callListening")}
      </p>
    )}
    </>
  );
}

/** The big voice button: Birbal himself, with the logo bars moving on both sides. */
export function VoiceOrb({ lang, listening, working, speaking, level, onToggle }) {
  const locked = useContext(CallLock);
  const key = listening ? "stop" : "start";
  const sub = en(lang, key);
  const state = speaking ? "speaking" : listening ? "listening" : working ? "working" : "idle";
  return (
    <div className="relative flex w-full items-center justify-center" style={{ gap: "clamp(10px, 3vw, 28px)" }}>
      <span aria-hidden="true" className="absolute h-56 w-56 rounded-full bg-haldi/25 blur-2xl motion-safe:animate-glow" />
      <div className="relative"><LogoBars state={state} /></div>
      <div className="relative">
        {state !== "idle" && state !== "working" && [0, 0.7].map((d) => (
          <span key={d} aria-hidden="true" style={{ animationDelay: `${d}s` }}
            className={cx("absolute inset-0 rounded-full border-2 motion-safe:animate-ripple", state === "speaking" ? "border-haldi" : "border-sindoor/50")} />
        ))}
        <button type="button" onClick={onToggle} aria-pressed={listening} disabled={locked}
          aria-label={sub ? `${t(lang, key)} / ${sub}` : t(lang, key)}
          className="relative block h-40 w-40 overflow-hidden rounded-full border-2 border-ink bg-gradient-to-b from-haldi/40 to-card shadow-lift transition duration-300 ease-out hover:scale-[1.03] active:scale-95 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:scale-100 sm:h-44 sm:w-44">
          <BirbalAvatar state={state} />
        </button>
        <span className="absolute -bottom-3 left-1/2 inline-flex -translate-x-1/2 items-center gap-1.5 whitespace-nowrap rounded-full bg-sindoor px-4 py-1.5 font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-paper shadow-soft">
          {!listening && <Icon name="up" className="h-3.5 w-3.5 motion-safe:animate-bounce" />}
          {listening ? t(lang, "stop") : t(lang, "orbStart")}
        </span>
      </div>
      <div className="relative"><LogoBars state={state} flip /></div>
    </div>
  );
}

// --- all the cards together, on one page ----------------------------------------------------------

export function CardsSheet({ lang, deal, cards, onNewDeal, onTap, onPlay, openFp, onNewQr, statuses, onClose }) {
  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="all-cards-title"
      className="fixed inset-0 z-30 overflow-y-auto bg-paper motion-safe:animate-heard-in">
      <div className="mx-auto w-full max-w-[640px] px-4 pb-10">
        <div className="sticky top-0 z-10 -mx-4 flex items-center justify-between gap-3 border-b border-rule/70 bg-paper/90 px-4 py-3 backdrop-blur-md">
          <h2 id="all-cards-title" className="poster m-0 text-[30px]">{t(lang, "allCards")}</h2>
          <button type="button" className="btn-quiet" onClick={onClose}>
            <Icon name="close" className="h-4 w-4" />{t(lang, "close")}
          </button>
        </div>
        {hasTerms(deal) && <DealSheet deal={deal} lang={lang} onNewDeal={onNewDeal} />}
        {cards.map((c) => (
          <ReplyCard key={c.key} still whisper={c.whisper} lang={lang} latency={null} onTap={onTap} openFp={openFp}
            onNewQr={onNewQr} statuses={statuses} onPlay={() => onPlay(c.whisper)} />
        ))}
      </div>
    </div>
  );
}

// --- the conversation: what was said, with Birbal's earlier whispers --------------------------

export function Conversation({ entries, lang }) {
  const box = useRef(null);
  const follow = useRef(true); // stay at the newest line unless the reader scrolled up
  const [away, setAway] = useState(false);
  const last = entries[entries.length - 1];

  useEffect(() => {
    const el = box.current;
    if (!el || !follow.current) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollTo({ top: el.scrollHeight, behavior: reduce ? "auto" : "smooth" });
  }, [entries.length, last?.text]);

  const onScroll = () => {
    const el = box.current;
    const near = el.scrollHeight - el.scrollTop - el.clientHeight < 56;
    follow.current = near;
    setAway(!near);
  };
  const toLatest = () => {
    follow.current = true;
    setAway(false);
    box.current?.scrollTo({ top: box.current.scrollHeight, behavior: "smooth" });
  };

  return (
    <section aria-labelledby="talk-title" className="mt-1 flex min-h-[140px] flex-1 flex-col">
      <h2 id="talk-title" className="label m-0 pb-1.5 text-ink">{t(lang, "conversation")}</h2>
      <div className="relative min-h-0 flex-1">
        <div ref={box} onScroll={onScroll} aria-live="polite" tabIndex={0}
          className="ruled h-full overflow-y-auto overscroll-contain border-t border-rule pr-1 [background-attachment:local]">
          {entries.map((entry) => (entry.kind === "birbal" ? (
            <p key={entry.id} className="m-0 border-l-[3px] border-sindoor pl-2.5 font-serif text-lg italic text-ink">
              <span className="label mr-1.5 not-italic text-sindoor">Birbal</span>{entry.text}
            </p>
          ) : (
            <TranscriptLine key={entry.id} line={entry} />
          )))}
        </div>
        {away && (
          <button type="button" onClick={toLatest} aria-label={t(lang, "latest")}
            className="absolute bottom-2 right-2 inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-ink px-3.5 font-mono text-[11px] font-semibold uppercase tracking-[0.1em] text-paper shadow-pin motion-safe:animate-rise">
            <Icon name="down" className="h-4 w-4" />{t(lang, "latest")}
          </button>
        )}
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

export function ListenDock({ lang, listening, working, speaking, level, engineLine, onToggle, onDetails }) {
  const locked = useContext(CallLock);
  const key = listening ? "stop" : "start";
  const sub = en(lang, key);
  let status = t(lang, "idleHint");
  if (locked) status = t(lang, "callListening");
  else if (speaking) status = t(lang, "speakingNow");
  else if (working) status = t(lang, "thinking");
  else if (listening) status = t(lang, "hearing");
  const mode = working ? "working" : listening || speaking ? "listening" : "idle";
  const state = speaking ? "speaking" : listening ? "listening" : working ? "working" : "idle";
  return (
    <div className="px-2 pt-2">
      <button type="button" onClick={onToggle} aria-pressed={listening} disabled={locked}
        className={cx("group flex min-h-[60px] w-full items-center gap-3 rounded-full border-2 border-ink pl-2 pr-5 text-left transition-colors",
          listening ? "bg-ink text-paper shadow-lift" : "bg-card text-ink hover:bg-ink hover:text-paper",
          speaking && "motion-safe:animate-speak-glow shadow-[0_0_0_3px_rgba(230,176,75,0.55),0_0_26px_6px_rgba(230,176,75,0.45)]")}>
        <span className="relative block h-12 w-12 flex-none overflow-hidden rounded-full border-2 border-ink bg-haldi/40"><BirbalAvatar state={state} wave={false} /></span>
        <span className="grid min-w-0 flex-1 leading-tight">
          <span className="poster truncate text-[18px]">{t(lang, key)}</span>
          <small className={cx("truncate font-serif text-[15px] normal-case italic tracking-normal", listening ? "text-paper/80" : "text-ink-soft group-hover:text-paper/80")}>{status}</small>
        </span>
        <Waveform mode={mode} level={level}
          className={cx("ml-auto flex-none", listening || working || speaking ? "text-haldi" : "text-ink-soft/50")} bars={12} />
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
  return { speech, speechShort: short[speech], voice, ai, search: !!config?.search?.enabled,
    keysMissing: !s?.wispr && !s?.elevenlabs };
}

export function DetailsSheet({ lang, summary, latency, onClose, phone, callState = "idle", callNote = null, onCall, children }) {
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
      <div className="max-h-[90dvh] w-full max-w-column overflow-y-auto rounded-t-3xl border border-rule bg-card p-5 shadow-lift motion-safe:animate-rise lg:rounded-3xl">
        <div className="flex items-center justify-between">
          <h2 id="details-title" className="poster m-0 text-2xl">{t(lang, "detailsTitle")}</h2>
          <button type="button" className="btn-quiet" onClick={onClose}>{t(lang, "close")}</button>
        </div>
        <dl className="m-0 mt-3">
          {row(t("en", "speechLabel"), t("en", summary.speech))}
          {row(t("en", "voiceLabel"), t("en", summary.voice))}
          {row(t("en", "aiLabel"), summary.ai || t("en", "aiOffShort"))}
          {row(t("en", "searchLabel"), t("en", summary.search ? "searchOn" : "searchOff"))}
          {row(t("en", "speedLabel"), latency === null ? "—" : duration(latency))}
        </dl>
        {(summary.keysMissing || !summary.ai) && <p className="m-0 mt-3 text-sm text-ink-soft">{t("en", "keysHint")}</p>}
        {children}
        {onCall && (
          <div className="mt-4 border-t border-rule pt-4">
            <CallPhone lang={lang} phone={phone} callState={callState} note={callNote} onCall={onCall} id="call-phone-details" />
            <p className="m-0 mt-3 text-sm text-ink-soft">{t("en", phone?.provider === "twilio" ? "callPrivacyTwilio" : "callPrivacy")}</p>
          </div>
        )}
      </div>
    </div>
  );
}
