// Try a demo: sample conversations, a typed fallback, and Reset demo data.
// On a laptop it sits beside the app so the whole demo fits one video frame.

import { useEffect, useRef, useState } from "react";

import { LANGUAGES, t } from "../lib/i18n.js";

export function DemoPanel({ lang, samples, playing, onPlay, onStop, onType, onReset, onClose }) {
  const [text, setText] = useState("");
  const input = useRef(null);
  useEffect(() => {
    if (window.matchMedia("(max-width: 899px)").matches) input.current?.focus();
  }, []);
  const label = (code) => LANGUAGES.find((l) => l.code === code)?.label ?? code;

  return (
    <aside
      aria-labelledby="demo-title"
      className="fixed inset-x-0 bottom-0 z-10 mx-auto max-h-[80dvh] max-w-column overflow-y-auto border-t-[3px] border-ink bg-card p-4
                 lg:inset-x-auto lg:bottom-auto lg:left-[calc(50%+226px)] lg:top-6 lg:mx-0 lg:max-h-[calc(100dvh-48px)] lg:w-[320px] lg:border lg:border-t-[3px] lg:border-rule lg:border-t-ink"
    >
      <div className="flex items-center justify-between">
        <h2 id="demo-title" className="m-0 text-lg">{t(lang, "tryDemo")}</h2>
        <button type="button" className="btn-quiet" onClick={onClose}>{t(lang, "close")}</button>
      </div>

      <h3 className="m-0 mt-3.5 font-body text-base font-semibold">{t(lang, "playDeal")}</h3>
      <p className="m-0 text-sm text-ink-soft">{t(lang, "playDealHint")}</p>
      <ul className="my-2 grid list-none gap-1.5 p-0">
        {samples.map((sample) => (
          <li key={sample.id}>
            <button
              type="button"
              onClick={() => onPlay(sample)}
              className="flex min-h-tap w-full items-center gap-2.5 rounded border-[1.5px] border-ink bg-paper px-3 py-2 text-left font-body font-semibold text-ink"
            >
              <span aria-hidden="true" className="flex-none border-y-[6px] border-l-[10px] border-y-transparent border-l-ink" />
              <span className="flex-1">{sample.title}</span>
              <span className="text-sm font-normal text-ink-soft">{label(sample.lang)}</span>
            </button>
          </li>
        ))}
      </ul>
      {playing && <button type="button" className="btn-quiet w-full" onClick={onStop}>{t(lang, "stopDemo")}</button>}

      <form
        className="mt-3.5 grid gap-1.5"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) onType(text.trim());
          setText("");
        }}
      >
        <label htmlFor="type-input">{t(lang, "typeLine")}</label>
        <div className="flex gap-2">
          <input
            id="type-input"
            ref={input}
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={500}
            autoComplete="off"
            placeholder={t("en", "typePlaceholder")}
            className="min-h-tap min-w-0 flex-1 rounded border-[1.5px] border-ink-soft bg-white px-3 font-body text-ink"
          />
          <button type="submit" className="btn-primary">{t(lang, "send")}</button>
        </div>
      </form>
      <button type="button" className="btn-quiet mt-3 w-full" onClick={onReset}>{t(lang, "resetDemo")}</button>
    </aside>
  );
}
