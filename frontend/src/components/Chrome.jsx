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
  const iconButton = "grid h-10 w-10 flex-none place-items-center rounded-full border-[1.5px] border-ink text-ink transition hover:bg-ink hover:text-paper active:scale-95";
  return (
    <header className="z-10 flex flex-none items-center gap-2 px-5 pb-2.5 pt-[max(0.75rem,env(safe-area-inset-top))] lg:pt-[52px]">
      <h1 className="m-0 flex min-w-0 flex-1 items-center text-[28px]"><Wordmark /></h1>
      <label className="relative">
        <span className="sr-only">Language</span>
        <select value={picked ?? lang} onChange={(e) => onLang(e.target.value)} disabled={locked}
          className="h-10 max-w-[7.5rem] cursor-pointer appearance-none rounded-full border-[1.5px] border-ink bg-transparent pl-3.5 pr-8 font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-ink transition hover:bg-ink hover:text-paper disabled:cursor-not-allowed disabled:opacity-50">
          {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
        <ChevronDown aria-hidden="true" className="pointer-events-none absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-current opacity-70" />
      </label>
      {canSpeak && (
        <button type="button" onClick={onToggleMute} aria-pressed={muted} aria-label={muteLabel}
          title={muteLabel} className={iconButton}>
          <Icon name={muted ? "muted" : "speaker"} className="h-[18px] w-[18px]" />
        </button>
      )}
      <button type="button" onClick={onDetails} aria-label={t(lang, "details")} title={t(lang, "details")}
        className={iconButton}>
        <Icon name="info" className="h-[18px] w-[18px]" />
      </button>
    </header>
  );
}

export function Notice({ notice }) {
  if (!notice) return null;
  return (
    <div role="status" className="mt-3 flex w-full flex-wrap items-center gap-x-3 gap-y-2 rounded-[18px] border border-haldi/60 bg-[#FBEFD3] px-4 py-3 shadow-[0_3px_0_#E8D3A0]">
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
  // A navy tab bar docked to the bottom: icon over a small mono label; the active one lights up.
  const tab = (selected, icon, label, onClick, toggle = false, disabled = false) => (
    <button type="button" disabled={disabled} role={toggle ? undefined : "tab"} aria-selected={toggle ? undefined : selected}
      aria-pressed={toggle ? selected : undefined} onClick={onClick}
      className={cx("flex min-h-[54px] flex-col items-center justify-center gap-1 font-mono text-[10px] font-semibold uppercase tracking-[0.1em] transition-colors duration-200 active:opacity-70 disabled:cursor-not-allowed disabled:opacity-50",
        selected ? "text-white" : "text-[#9AA0C0] hover:text-white")}>
      <Icon name={icon} className={cx("h-[22px] w-[22px] transition-colors", selected && "text-haldi")} />
      <span className="max-w-full truncate">{label}</span>
    </button>
  );
  return (
    <nav role="tablist" className="grid grid-cols-3 px-2 pt-1.5">
      {tab(screen === "live", "plus", t(lang, "newDealShort"), onNewDeal, false, locked)}
      {tab(screen === "deals", "book", t(lang, "tabDeals"), () => onScreen("deals"))}
      {tab(demoOpen, "play", t(lang, "tabDemo"), onDemo, true)}
    </nav>
  );
}
