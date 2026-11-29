// The passbook cover (header), notices and the tabs.

import { LANGUAGES, t } from "../lib/i18n.js";
import { cx } from "../lib/text.js";

export function Header({ lang, onLang, muted, onToggleMute, canSpeak, onDetails }) {
  const muteLabel = t(lang, muted ? "unmute" : "mute");
  const iconButton = "grid h-tap w-tap flex-none place-items-center rounded border-[1.5px] border-paper text-paper";
  return (
    // The indigo cover, with the haldi thread of the ledger's binding.
    <header className="flex items-center gap-2 border-b-[3px] border-haldi bg-ink px-4 py-3 text-paper">
      <div className="min-w-0 flex-1">
        <h1 className="m-0 text-xl leading-none tracking-[0.01em]">Birbal</h1>
        <p className="mt-0.5 text-sm opacity-[.85]">{t(lang, "tagline")}</p>
      </div>
      {canSpeak && (
        <button type="button" onClick={onToggleMute} aria-pressed={muted} aria-label={muteLabel}
          title={muteLabel} className={iconButton}>
          <svg viewBox="0 0 24 24" className="h-6 w-6" aria-hidden="true">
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
        <svg viewBox="0 0 24 24" className="h-6 w-6" aria-hidden="true">
          <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2" />
          <path d="M12 11v6M12 7.5v.5" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
        </svg>
      </button>
      <label>
        <span className="sr-only">Language</span>
        <select value={lang} onChange={(e) => onLang(e.target.value)}
          className="min-h-tap rounded border-[1.5px] border-paper bg-ink px-2 font-body font-semibold text-paper">
          {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
      </label>
    </header>
  );
}

export function Notice({ notice }) {
  if (!notice) return null;
  return (
    <div role="status" className="mt-3 w-full border-l-4 border-haldi bg-card px-3.5 py-3">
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
      className={cx("min-h-[56px] px-1 font-body font-semibold text-paper",
        selected ? "opacity-100 shadow-[inset_0_-4px_0_theme(colors.haldi)]" : "opacity-75")}>
      {label}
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
