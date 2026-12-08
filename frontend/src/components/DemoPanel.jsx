// Try a demo: sample conversations, a typed fallback, and Reset demo data.
// On a laptop it sits beside the app so the whole demo fits one video frame.

import { useContext, useEffect, useRef, useState } from "react";

import { LANGUAGES, t } from "../lib/i18n.js";
import { CallLock, CallPhone } from "./CallPhone.jsx";
import { Icon } from "./Chrome.jsx";

/** Demos for deals that are not loans run only through the AI, with every kind of deal on. */
export const aiKindsReady = (config) => !!(config?.llm?.provider && config?.llm?.all_kinds);

/** A provider is set, but this server saves only loans (MONEY_KINDS is not "all"). */
export const aiKindsOff = (config) => !!(config?.llm?.provider && !config?.llm?.all_kinds);

export function DemoPanel({ lang, samples, aiReady, kindsOff = false, playing, paused, onPause, onPlay, onStop, onType, onReset, onClose, phone, callState = "idle", callNote = null, onCall }) {
  const callLocked = useContext(CallLock);
  const [text, setText] = useState("");
  const input = useRef(null);
  useEffect(() => {
    if (window.matchMedia("(max-width: 899px)").matches) input.current?.focus();
  }, []);
  const label = (code) => LANGUAGES.find((l) => l.code === code)?.label ?? code;

  return (
    <aside
      aria-labelledby="demo-title"
      className="fixed inset-x-0 bottom-0 z-10 mx-auto max-h-[78dvh] max-w-column overflow-y-auto overflow-x-hidden rounded-t-3xl border border-rule bg-card p-4 pb-6 shadow-lift lg:p-5 motion-safe:animate-rise
                 lg:inset-x-auto lg:bottom-auto lg:top-6 lg:mx-0 lg:my-6 lg:max-h-[calc(100dvh-48px)] lg:w-[340px] lg:flex-none lg:self-start lg:rounded-3xl lg:sticky"
    >
      <div className="flex items-center justify-between">
        <h2 id="demo-title" className="poster m-0 text-[24px] lg:text-[28px]">{t(lang, "tryDemo")}</h2>
        <button type="button" className="btn-quiet" onClick={onClose}>{t(lang, "close")}</button>
      </div>

      <h3 className="label m-0 mt-4 text-ink">{t(lang, "playDeal")}</h3>
      <p className="m-0 mt-1 font-serif text-[16px] italic leading-snug text-ink-soft">{t(lang, "playDealHint")}</p>
      <ul className="my-3 grid list-none gap-2 p-0">
        {samples.map((sample) => {
          const locked = !!sample.needs_ai && !aiReady;
          return (
          <li key={sample.id}>
            <button
              type="button"
              disabled={locked || callLocked}
              onClick={() => onPlay(sample)}
              className="group flex min-h-[56px] w-full items-center gap-3 rounded-xl border border-rule bg-card px-3 py-2 text-left font-body text-[15px] font-semibold leading-snug text-ink shadow-soft transition duration-200 hover:border-ink/30 hover:bg-white hover:shadow-float disabled:cursor-not-allowed disabled:hover:border-rule disabled:hover:bg-card disabled:hover:shadow-soft lg:text-base"
            >
              {/* Locked: only the play icon and the title dim; the reason stays at full contrast. */}
              <span aria-hidden="true" className={"grid h-8 w-8 flex-none place-items-center rounded-full bg-ink" + (locked ? " opacity-60" : "")}>
                <span className="ml-0.5 border-y-[5px] border-l-[8px] border-y-transparent border-l-paper" />
              </span>
              <span className="flex-1">
                <span className={locked ? "opacity-60" : undefined}>{sample.title}</span>
                {locked && <span className="mt-0.5 block font-mono text-[10px] font-normal uppercase tracking-[0.06em] text-sindoor">{t(lang, kindsOff ? "kindsOff" : "needsAiKind")}</span>}
              </span>
              <span className="flex-none rounded-full bg-paper px-2.5 py-1 font-body text-[11px] font-semibold text-ink-soft">{label(sample.lang)}</span>
            </button>
          </li>
          );
        })}
      </ul>
      {playing && (
        <div className="flex justify-center gap-3">
          <button type="button" className="btn-quiet !px-0 w-[56px]" onClick={onPause} aria-pressed={paused}
            aria-label={t(lang, paused ? "resumeDemo" : "pauseDemo")} title={t(lang, paused ? "resumeDemo" : "pauseDemo")}>
            <Icon name={paused ? "resume" : "pause"} className="h-5 w-5" />
          </button>
          <button type="button" className="btn-primary !px-0 w-[56px]" onClick={onStop}
            aria-label={t(lang, "stopDemo")} title={t(lang, "stopDemo")}>
            <Icon name="stop" className="h-5 w-5" />
          </button>
        </div>
      )}

      <form
        className="mt-4 grid gap-2 border-t border-rule pt-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) onType(text.trim());
          setText("");
        }}
      >
        <label htmlFor="type-input" className="label text-ink">{t(lang, "typeLine")}</label>
        <div className="flex gap-2">
          <input
            id="type-input"
            ref={input}
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={500}
            disabled={callLocked}
            autoComplete="off"
            placeholder={t("en", "typePlaceholder")}
            className="min-h-tap w-0 min-w-0 flex-1 rounded-xl border border-rule bg-white px-4 font-body text-base text-ink placeholder:text-ink-soft/70 focus:border-ink disabled:opacity-60 lg:w-auto"
          />
          <button type="submit" disabled={callLocked} className="btn-primary flex-none disabled:cursor-not-allowed disabled:opacity-50">{t(lang, "send")}</button>
        </div>
      </form>
      <button type="button" className="btn-quiet mt-3 w-full disabled:cursor-not-allowed disabled:opacity-50" disabled={callLocked} onClick={onReset}>{t(lang, "resetDemo")}</button>
      {onCall && (
        <div className="mt-4 border-t border-rule pt-4">
          <CallPhone lang={lang} phone={phone} callState={callState} note={callNote} onCall={onCall} />
        </div>
      )}
    </aside>
  );
}

/** Phones: the demo panel closes when a demo starts, so a slim pill floats above the tabs
 *  with play / pause and stop. */
export function DemoBar({ lang, paused, onPause, onStop }) {
  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-full z-10 mb-2 flex justify-center lg:hidden">
      <div role="group" aria-label={t(lang, "tabDemo")}
        className="pointer-events-auto flex h-11 items-center gap-2 rounded-full bg-ink/95 pl-4 pr-1.5 text-paper shadow-lift backdrop-blur-md motion-safe:animate-rise">
        <span aria-hidden="true" className={"h-2 w-2 flex-none rounded-full bg-haldi " + (paused ? "" : "motion-safe:animate-pulse")} />
        <span className="pr-1 font-mono text-[10px] font-semibold uppercase tracking-[0.12em]">{t(lang, "tabDemo")}</span>
        <button type="button" onClick={onPause} aria-pressed={paused}
          aria-label={t(lang, paused ? "resumeDemo" : "pauseDemo")}
          className="grid h-8 w-8 flex-none place-items-center rounded-full bg-haldi text-ink transition active:scale-90">
          <Icon name={paused ? "resume" : "pause"} className="h-4 w-4" />
        </button>
        <button type="button" onClick={onStop} aria-label={t(lang, "stopDemo")}
          className="grid h-8 w-8 flex-none place-items-center rounded-full border border-paper/60 text-paper transition active:scale-90">
          <Icon name="stop" className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
