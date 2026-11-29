// The masthead (wordmark, tagline, controls), notices and the tabs.

import { LANGUAGES, t } from "../lib/i18n.js";
import { cx } from "../lib/text.js";

/** BIRBAL with the deck's rust full stop. */
export function Wordmark({ className }) {
  return (
    <span className={cx("poster inline-flex items-baseline text-ink", className)} aria-label="Birbal">
      <span aria-hidden="true">Birbal</span>
      <span aria-hidden="true" className="stop" />
    </span>
  );
}

export function Header({ lang, picked, onLang, muted, onToggleMute, canSpeak, onDetails }) {
  const muteLabel = t(lang, muted ? "unmute" : "mute");
  const iconButton = "grid h-tap w-tap flex-none place-items-center rounded-full border-[1.5px] border-ink bg-card text-ink transition-colors hover:bg-ink hover:text-paper";
  return (
    <header className="flex flex-wrap items-center gap-2 border-b border-rule px-4 pb-3 pt-4">
      <h1 className="m-0 flex-1 text-[34px]"><Wordmark /></h1>
      {canSpeak && (
        <button type="button" onClick={onToggleMute} aria-pressed={muted} aria-label={muteLabel}
          title={muteLabel} className={iconButton}>
          <svg viewBox="0 0 24 24" className="h-5 w-5" aria-hidden="true">
            <path d="M4 9h4l5-4v14l-5-4H4z" fill="currentColor" />
            {muted ? (
              <path d="M16.5 9.5l5 5M21.5 9.5l-5 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            ) : (
              <path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a7.5 7.5 0 0 1 0 11" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            )}
          </svg>
        </button>
      )}
      <button type="button" onClick={onDetails} aria-label={t(lang, "details")} title={t(lang, "details")}
        className={iconButton}>
        <svg viewBox="0 0 24 24" className="h-5 w-5" aria-hidden="true">
          <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2" />
          <path d="M12 11v6M12 7.5v.5" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
        </svg>
      </button>
      <label>
        <span className="sr-only">Language</span>
        <select value={picked ?? lang} onChange={(e) => onLang(e.target.value)}
          className="min-h-tap max-w-[7.5rem] rounded-full border-[1.5px] border-ink bg-card px-3 font-mono text-xs font-semibold uppercase tracking-[0.08em] text-ink">
          {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
      </label>
      <p className="m-0 w-full font-serif text-lg italic leading-tight text-sindoor">{t(lang, "tagline")}</p>
    </header>
  );
}

export function Notice({ notice }) {
  if (!notice) return null;
  return (
    <div role="status" className="pinned mt-4 w-full border-l-[6px] border-l-haldi px-4 py-3">
      <p className="m-0">{notice.message}</p>
      {notice.action && (
        <button type="button" className="btn-quiet mt-2" onClick={notice.action.onClick}>
          {notice.action.label}
        </button>
      )}
    </div>
  );
}

export function Tabs({ lang, screen, demoOpen, onScreen, onDemo }) {
  const tab = (selected, label, onClick) => (
    <button type="button" role="tab" aria-selected={selected} onClick={onClick}
      className={cx("relative min-h-[56px] px-1 font-mono text-xs font-semibold uppercase tracking-[0.14em] text-paper transition-opacity",
        selected ? "opacity-100" : "opacity-70 hover:opacity-90")}>
      {label}
      {selected && <span aria-hidden="true" className="absolute inset-x-8 bottom-2 h-[3px] rounded-full bg-haldi" />}
    </button>
  );
  return (
    <nav role="tablist" className="grid grid-cols-3 bg-ink">
      {tab(screen === "live", t(lang, "tabDeal"), () => onScreen("live"))}
      {tab(screen === "deals", t(lang, "tabDeals"), () => onScreen("deals"))}
      {tab(demoOpen, t(lang, "tabDemo"), onDemo)}
    </nav>
  );
}

/** Wide screens only: the deck's opening slide beside the app, for the demo video. */
export function SidePoster({ lang }) {
  return (
    <aside aria-hidden="true"
      className="fixed top-10 hidden w-[430px] select-none xl:block"
      style={{ left: "max(32px, calc(50% - 220px - 470px))" }}>
      <p className="label m-0 text-ink">Birbal · {t("en", "posterKicker")}</p>
      <p className="m-0 mt-8 font-serif text-[44px] italic leading-none">akbar had birbal.</p>
      <p className="m-0 mt-1 text-[148px] leading-[0.86]"><Wordmark /></p>
      <p className="m-0 mt-3 font-serif text-[38px] italic leading-none text-sindoor">now you have one in your ear.</p>
      <p className="poster m-0 mt-7 grid justify-items-start gap-1.5 text-[34px] leading-[1.1]">
        <span className="bar">Bharat bolta hai.</span>
        <span className="bar">Birbal sunta hai.</span>
      </p>
      <p className="m-0 mt-6 max-w-[24rem] text-lg leading-snug">{t(lang, "heroBody")}</p>
      {/* The deck's example card, as an illustration of what the app does. */}
      <div className="pinned mt-8 w-[300px] px-5 pb-4 pt-3 shadow-lift [transform:rotate(-2deg)]">
        <p className="label m-0">{t("en", "heardLabel")}</p>
        <p className="m-0 mt-1 font-serif text-[26px] italic leading-none">“teen rupaye sainkda.”</p>
        <p className="m-0 mt-1 flex items-end gap-3">
          <span className="poster text-[72px] text-sindoor">36%</span>
          <span className="pb-2 font-body text-base leading-snug">a year.<br />₹7,200 on ₹20,000.</span>
        </p>
      </div>
    </aside>
  );
}
