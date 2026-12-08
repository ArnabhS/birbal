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
  const iconButton = "grid h-11 w-11 flex-none place-items-center rounded-full lg:h-tap lg:w-tap border-[1.5px] border-ink bg-card text-ink transition-colors hover:bg-ink hover:text-paper";
  return (
    <header className="sticky top-0 z-10 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 border-b lg:gap-x-2 lg:gap-y-1 border-rule/70 bg-paper/80 px-3 py-2 backdrop-blur-md lg:border-b-0 lg:bg-transparent lg:px-2 lg:py-5 lg:backdrop-blur-none">
      <h1 className="m-0 flex-1 text-[24px] lg:text-[28px]"><Wordmark /></h1>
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
      <label className="relative">
        <span className="sr-only">Language</span>
        <select value={picked ?? lang} onChange={(e) => onLang(e.target.value)} disabled={locked}
          className="h-11 max-w-[6.5rem] cursor-pointer appearance-none disabled:cursor-not-allowed disabled:opacity-50 rounded-full border-[1.5px] border-ink bg-card pl-3 pr-7 font-mono text-[11px] font-semibold uppercase tracking-[0.04em] text-ink lg:h-tap lg:max-w-[8.5rem] lg:pl-4 lg:pr-9 lg:text-xs lg:tracking-[0.08em]">
          {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
        <ChevronDown aria-hidden="true" className="pointer-events-none absolute right-2 top-1/2 h-4 w-4 lg:right-2.5 -translate-y-1/2 text-ink-soft" />
      </label>
      <p className="m-0 w-full font-serif text-base italic leading-tight text-sindoor lg:text-lg">Bharat bolta hai. Birbal sunta hai.</p>
    </header>
  );
}

export function Notice({ notice }) {
  if (!notice) return null;
  return (
    <div role="status" className="pinned mt-4 flex w-full flex-wrap items-center gap-x-3 gap-y-2 border-l-[6px] border-l-haldi px-4 py-3">
      <p className="m-0 min-w-0 flex-1 text-[15px] leading-snug">{notice.message}</p>
      {notice.action && (
        <button type="button" className="btn-quiet" onClick={notice.action.onClick}>
          {notice.action.label}
        </button>
      )}
    </div>
  );
}

export function Tabs({ lang, screen, demoOpen, onScreen, onDemo, onNewDeal }) {
  const locked = useContext(CallLock);
  const tab = (selected, icon, label, onClick, toggle = false, disabled = false) => (
    <button type="button" disabled={disabled} role={toggle ? undefined : "tab"} aria-selected={toggle ? undefined : selected}
      aria-pressed={toggle ? selected : undefined} onClick={onClick}
      className={cx("disabled:cursor-not-allowed disabled:opacity-50 flex min-h-[52px] flex-col items-center justify-center gap-0.5 rounded-xl px-1 font-mono text-[11px] font-semibold uppercase tracking-[0.08em] transition-colors",
        toggle ? (selected ? "bg-haldi text-ink" : "text-ink-soft hover:bg-haldi/30 hover:text-ink")
          : selected ? "bg-ink text-paper shadow-soft" : "text-ink-soft hover:bg-ink/5 hover:text-ink")}>
      <Icon name={icon} className="h-[18px] w-[18px]" />
      <span className="max-w-full truncate">{label}</span>
    </button>
  );
  return (
    <nav role="tablist" className="grid grid-cols-3 gap-1 rounded-2xl border border-rule bg-card/80 p-1">
      {tab(screen === "live", "plus", t(lang, "newDealShort"), onNewDeal, false, locked)}
      {tab(screen === "deals", "book", t(lang, "tabDeals"), () => onScreen("deals"))}
      {tab(demoOpen, "play", t(lang, "tabDemo"), onDemo, true)}
    </nav>
  );
}
