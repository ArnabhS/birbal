// Try a demo: sample conversations, a typed fallback, and Reset demo data.
// On a laptop it sits beside the app so the whole demo fits one video frame.

import { useEffect, useRef, useState } from "react";

import { LANGUAGES, t } from "../lib/i18n.js";
import { Icon } from "./Chrome.jsx";

export function DemoPanel({ lang, samples, playing, paused, onPause, onPlay, onStop, onType, onReset, onClose }) {
  const [text, setText] = useState("");
  const input = useRef(null);
  useEffect(() => {
    if (window.matchMedia("(max-width: 899px)").matches) input.current?.focus();
  }, []);
  const label = (code) => LANGUAGES.find((l) => l.code === code)?.label ?? code;

  return (
    <aside
      aria-labelledby="demo-title"
      className="fixed inset-x-0 bottom-0 z-10 mx-auto max-h-[80dvh] max-w-column overflow-y-auto rounded-t-3xl border border-rule bg-card p-5 shadow-lift motion-safe:animate-rise
                 lg:inset-x-auto lg:bottom-auto lg:top-6 lg:mx-0 lg:my-6 lg:max-h-[calc(100dvh-48px)] lg:w-[340px] lg:flex-none lg:self-start lg:rounded-3xl lg:sticky"
    >
      <div className="flex items-center justify-between">
        <h2 id="demo-title" className="poster m-0 text-[30px]">{t(lang, "tryDemo")}</h2>
        <button type="button" className="btn-quiet" onClick={onClose}>{t(lang, "close")}</button>
      </div>

      <h3 className="label m-0 mt-4 text-ink">{t(lang, "playDeal")}</h3>
      <p className="m-0 mt-1 font-serif text-base italic text-ink-soft">{t(lang, "playDealHint")}</p>
      <ul className="my-2 grid list-none gap-1.5 p-0">
        {samples.map((sample) => (
          <li key={sample.id}>
            <button
              type="button"
              onClick={() => onPlay(sample)}
              className="group flex min-h-tap w-full items-center gap-3 rounded border-[1.5px] border-ink bg-paper px-2.5 py-2 text-left font-body font-semibold text-ink transition-colors hover:bg-ink hover:text-paper"
            >
              <span aria-hidden="true" className="grid h-8 w-8 flex-none place-items-center rounded-full bg-sindoor">
                <span className="ml-0.5 border-y-[5px] border-l-[8px] border-y-transparent border-l-paper" />
              </span>
              <span className="flex-1">{sample.title}</span>
              <span className="font-mono text-[11px] font-normal uppercase tracking-[0.1em] text-ink-soft group-hover:text-paper/75">{label(sample.lang)}</span>
            </button>
          </li>
        ))}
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
        className="mt-3.5 grid gap-1.5"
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
            autoComplete="off"
            placeholder={t("en", "typePlaceholder")}
            className="min-h-tap min-w-0 flex-1 rounded-full border-[1.5px] border-ink bg-white px-4 font-body text-ink"
          />
          <button type="submit" className="btn-primary">{t(lang, "send")}</button>
        </div>
      </form>
      <button type="button" className="btn-quiet mt-3 w-full" onClick={onReset}>{t(lang, "resetDemo")}</button>
    </aside>
  );
}
