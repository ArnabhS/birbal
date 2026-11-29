// The live screen: the deal sheet (what Birbal has understood), the first-visit
// intro, the conversation so far, the listen dock and the Details sheet.

import { useState } from "react";

import { en, t } from "../lib/i18n.js";
import { cx, duration, inr } from "../lib/text.js";
import { TranscriptLine } from "./Cards.jsx";

const num = (x) => (Number.isInteger(x) ? String(x) : String(Math.round(x * 10) / 10));

// --- the deal sheet: a passbook entry that fills in as the deal is heard ---------------

function rateText(deal, lang) {
  if (deal.rate_value === undefined) return null;
  const basis = deal.rate_basis === "per_hundred" ? ` ${t(lang, "perHundred")}` : "%";
  const periods = { month: "perMonth", year: "perYear", week: "perWeek", day: "perDay" };
  const period = periods[deal.rate_period];
  return { value: `${num(deal.rate_value)}${basis}`, missing: period ? null : "?", extra: period ? t(lang, period) : null };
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
    time = { value: `${deal.instalment_count} ${t(lang, "timesWord")}` };
  } else if (deal.duration_months !== undefined) {
    time = { value: `${num(deal.duration_months)} ${t(lang, "monthsWord")}` };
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
    <div className="min-w-0 border-l border-rule px-2.5 py-2 first:border-l-0 first:pl-0">
      <dt className="text-sm text-ink-soft">{slot.label}</dt>
      <dd className="m-0">
        {heard ? (
          <>
            <span className="block font-display text-lg font-bold leading-tight tabular-nums">{slot.value}</span>
            {slot.extra && <span className="text-sm">{slot.extra}</span>}
            {slot.missing && (
              <span className="ml-1 inline-block rounded bg-haldi px-1.5 font-display text-sm font-bold">?</span>
            )}
          </>
        ) : (
          <span className="mt-0.5 inline-block rounded border border-dashed border-ink-soft px-1.5 text-sm text-ink-soft">
            {t(lang, "notHeard")}
          </span>
        )}
      </dd>
    </div>
  );
}

export function DealSheet({ deal, lang, onNewDeal }) {
  return (
    <section aria-labelledby="sheet-title" className="mt-4 border-t-[3px] border-double border-ink bg-card px-4 pb-3 pt-2.5">
      <div className="flex items-baseline justify-between">
        <h2 id="sheet-title" className="m-0 text-base">{t(lang, "sheetTitle")}</h2>
        <button type="button" onClick={onNewDeal}
          className="min-h-tap px-1 font-body text-sm font-semibold text-ink underline underline-offset-4">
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

// --- first visit: what Birbal does and how to start ---------------------------------------

export function Intro({ lang, onDemo }) {
  return (
    <section aria-labelledby="how-title" className="mt-5">
      <h2 id="how-title" className="m-0 text-lg">{t(lang, "howTitle")}</h2>
      <ol className="m-0 mt-3 grid list-none gap-3 p-0">
        {["step1", "step2", "step3"].map((key, i) => (
          <li key={key} className="grid grid-cols-[2rem_1fr] items-start gap-2">
            <span aria-hidden="true"
              className="grid h-8 w-8 place-items-center rounded-full border-2 border-ink font-display font-bold">
              {i + 1}
            </span>
            <span className="pt-1">{t(lang, key)}</span>
          </li>
        ))}
      </ol>
      <p className="m-0 mt-4 border-l-4 border-haldi bg-card px-3 py-2">
        <span className="text-sm text-ink-soft">{t(lang, "tryLine")}: </span>
        <q className="font-display font-semibold">{t(lang, "tryExample")}</q>
      </p>
      <button type="button" className="btn-quiet mt-4 w-full" onClick={onDemo}>{t(lang, "demoFirst")}</button>
    </section>
  );
}

// --- the conversation: what was said, with Birbal's earlier whispers --------------------------

export function Conversation({ entries, lang }) {
  const [all, setAll] = useState(false);
  if (!entries.length) return null;
  const shown = all ? entries : entries.slice(-3);
  return (
    <section aria-labelledby="talk-title" className="mt-4">
      <div className="flex items-baseline justify-between">
        <h2 id="talk-title" className="m-0 text-base">{t(lang, "conversation")}</h2>
        {entries.length > 3 && (
          <button type="button" onClick={() => setAll(!all)}
            className="min-h-tap px-1 font-body text-sm font-semibold underline underline-offset-4">
            {t(lang, all ? "showLess" : "showAll")}
          </button>
        )}
      </div>
      <div aria-live="polite" className="ruled border-t border-rule">
        {shown.map((entry) => (entry.kind === "birbal" ? (
          <p key={entry.id} className="m-0 border-l-4 border-haldi pl-2 text-ink-soft">
            <span className="font-semibold">Birbal: </span>{entry.text}
          </p>
        ) : (
          <TranscriptLine key={entry.id} line={entry} />
        )))}
      </div>
    </section>
  );
}

// --- the listen dock: one big button at the thumb, with what's happening ------------------------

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

function LevelMeter({ level }) {
  const bars = [0.15, 0.35, 0.55, 0.75, 0.95];
  return (
    <span aria-hidden="true" className="ml-auto flex h-7 items-end gap-[3px]">
      {bars.map((threshold) => (
        <span key={threshold}
          className={cx("w-[5px] rounded-sm transition-[height] duration-150 motion-reduce:transition-none",
            level >= threshold ? "bg-haldi" : "bg-paper/40")}
          style={{ height: `${8 + threshold * 20}px` }} />
      ))}
    </span>
  );
}

export function ListenDock({ lang, listening, working, level, engineLine, onToggle, onDetails }) {
  const key = listening ? "stop" : "start";
  const sub = en(lang, key);
  let status = t(lang, "idleHint");
  if (working) status = t(lang, "thinking");
  else if (listening) status = t(lang, "hearing");
  return (
    <div className="border-t border-rule bg-paper px-4 pb-3 pt-3">
      <button type="button" onClick={onToggle} aria-pressed={listening}
        className={cx("flex min-h-[64px] w-full items-center gap-3 rounded-full border-2 border-ink px-5 font-body",
          listening ? "bg-ink text-paper motion-safe:animate-breathe" : "bg-card text-ink")}>
        <EarIcon className="h-8 w-8 flex-none" />
        <span className="grid text-left leading-tight">
          <span className="font-display text-lg font-bold">{t(lang, key)}</span>
          {sub && <small className={cx("text-sm", listening ? "text-paper/80" : "text-ink-soft")}>{sub}</small>}
        </span>
        {listening && <LevelMeter level={level} />}
      </button>
      <p className="m-0 mt-2 flex items-center justify-between gap-2 text-sm text-ink-soft" aria-live="polite">
        <span>{status}</span>
        <button type="button" onClick={onDetails} className="min-h-[32px] text-right underline underline-offset-4">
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
  else if (s?.groq && !failedEngines.includes("groq")) speech = "speechGroqShort";
  const voice = config?.voice?.elevenlabs && !voiceFailed ? "voiceElevenShort" : "voiceBrowserShort";
  const providers = { "groq+openrouter": "Groq (OpenRouter backup)", groq: "Groq", openrouter: "OpenRouter" };
  const short = { speechScribeShort: "ElevenLabs Scribe", speechGroqShort: "Groq Whisper", speechWisprShort: "Wispr Flow", speechBrowserShort: "browser" };
  return { speech, speechShort: short[speech], voice, ai: providers[config?.llm?.provider] || null,
    keysMissing: !s?.groq && !s?.wispr && !s?.elevenlabs };
}

export function DetailsSheet({ lang, summary, latency, onClose }) {
  const row = (label, value) => (
    <div className="grid grid-cols-[7.5rem_1fr] gap-2 border-b border-rule py-2.5">
      <dt className="text-ink-soft">{label}</dt>
      <dd className="m-0 font-semibold">{value}</dd>
    </div>
  );
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="details-title"
      className="fixed inset-0 z-20 flex items-end justify-center bg-ink/40 lg:items-center"
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="w-full max-w-column border-t-[3px] border-ink bg-card p-4 lg:border">
        <div className="flex items-center justify-between">
          <h2 id="details-title" className="m-0 text-lg">{t(lang, "detailsTitle")}</h2>
          <button type="button" className="btn-quiet" onClick={onClose}>{t(lang, "close")}</button>
        </div>
        <dl className="m-0 mt-2">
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
