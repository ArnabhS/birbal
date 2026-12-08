// The app bar (wordmark, controls), notices and the bottom tabs.

import { ArrowDown, ArrowUp, BookOpenText, ChevronDown, CirclePlay, Ear, Info, LayoutGrid, Mic, Pause, Play, Plus, Sparkles, Square, Volume2, VolumeX, X } from "lucide-react";

import { useContext } from "react";

import { LANGUAGES, t } from "../lib/i18n.js";
import { CallLock } from "./CallPhone.jsx";
import { cx } from "../lib/text.js";

/** BIRBAL with the rust full stop. */
export function Wordmark({ className }) {
  return (
    <span className={cx("poster inline-flex items-baseline text-ink", className)} aria-label="Birbal">
      <span aria-hidden="true">Birbal</span>
      <span aria-hidden="true" className="stop" />
    </span>
  );
}

const ICONS = {
  mic: Mic, book: BookOpenText, play: CirclePlay, info: Info, speaker: Volume2, muted: VolumeX, ear: Ear,
  chevron: ChevronDown, stop: Square, sparkle: Sparkles, pause: Pause, resume: Play, grid: LayoutGrid, down: ArrowDown, up: ArrowUp, close: X, plus: Plus,
};

/** One stroke weight for every icon in the app (Lucide). */
export function Icon({ name, className = "h-5 w-5" }) {
  const Glyph = ICONS[name];
  return <Glyph className={className} strokeWidth={1.8} aria-hidden="true" />;
}

export function Header({ lang, picked, onLang, muted, onToggleMute, canSpeak, onDetails }) {
  const locked = useContext(CallLock);
  const muteLabel = t(lang, muted ? "unmute" : "mute");
  const iconButton = "grid h-10 w-10 flex-none place-items-center rounded-full text-ink-soft transition hover:bg-ink/5 hover:text-ink active:scale-95";
  return (
    <header className="z-10 flex flex-none items-center gap-1 border-b border-rule/70 bg-card/90 px-3 pb-2 pt-[max(0.5rem,env(safe-area-inset-top))] backdrop-blur-md lg:pt-9">
      <h1 className="m-0 flex min-w-0 flex-1 items-center pl-1 text-[24px]"><Wordmark /></h1>
      {canSpeak && (
        <button type="button" onClick={onToggleMute} aria-pressed={muted} aria-label={muteLabel}
          title={muteLabel} className={iconButton}>
          <Icon name={muted ? "muted" : "speaker"} />
        </button>
      )}
      <button type="button" onClick={onDetails} aria-label={t(lang, "details")} title={t(lang, "details")}
        className={iconButton}>
        <Icon name="info" />
      </button>
      <label className="relative ml-1">
        <span className="sr-only">Language</span>
        <select value={picked ?? lang} onChange={(e) => onLang(e.target.value)} disabled={locked}
          className="h-9 max-w-[7rem] cursor-pointer appearance-none rounded-full bg-ink/[0.06] pl-3.5 pr-8 font-body text-[13px] font-semibold text-ink transition hover:bg-ink/10 disabled:cursor-not-allowed disabled:opacity-50">
          {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
        <ChevronDown aria-hidden="true" className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-soft" />
      </label>
    </header>
  );
}

export function Notice({ notice }) {
  if (!notice) return null;
  return (
    <div role="status" className="mt-4 flex w-full flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border border-haldi/60 bg-haldi/15 px-4 py-3">
      <Info aria-hidden="true" className="h-5 w-5 flex-none text-ledger" strokeWidth={1.8} />
      <p className="m-0 min-w-0 flex-1 text-[15px] leading-snug">{notice.message}</p>
      {notice.action && (
        <button type="button" className="btn-quiet !min-h-[40px] !px-4 text-[14px]" onClick={notice.action.onClick}>
          {notice.action.label}
        </button>
      )}
    </div>
  );
}

export function Tabs({ lang, screen, demoOpen, onScreen, onDemo, onNewDeal }) {
  const locked = useContext(CallLock);
  // A docked tab bar, like a native app's: icon over label, a line marks where you are.
  const tab = (selected, icon, label, onClick, toggle = false, disabled = false) => (
    <button type="button" disabled={disabled} role={toggle ? undefined : "tab"} aria-selected={toggle ? undefined : selected}
      aria-pressed={toggle ? selected : undefined} onClick={onClick}
      className={cx("relative flex min-h-[54px] flex-col items-center justify-center gap-0.5 pt-1 font-body text-[11px] font-semibold transition-colors duration-200 active:bg-ink/5 disabled:cursor-not-allowed disabled:opacity-50",
        selected ? "text-ink" : "text-ink-soft hover:text-ink")}>
      <span aria-hidden="true" className={cx("absolute left-1/2 top-0 h-[3px] -translate-x-1/2 rounded-b-full transition-all duration-300",
        selected ? (toggle ? "w-9 bg-haldi" : "w-9 bg-ink") : "w-0 bg-transparent")} />
      <Icon name={icon} className="h-[22px] w-[22px]" />
      <span className="max-w-full truncate">{label}</span>
    </button>
  );
  return (
    <nav role="tablist" className="grid grid-cols-3">
      {tab(screen === "live", "plus", t(lang, "newDealShort"), onNewDeal, false, locked)}
      {tab(screen === "deals", "book", t(lang, "tabDeals"), () => onScreen("deals"))}
      {tab(demoOpen, "play", t(lang, "tabDemo"), onDemo, true)}
    </nav>
  );
}
