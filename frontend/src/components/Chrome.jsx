// The passbook cover (header), status chips, the ear button, notices and tabs.

import { LANGUAGES, en, t } from "../lib/i18n.js";
import { cx } from "../lib/text.js";

export function Header({ lang, onLang, muted, onToggleMute, canSpeak }) {
  const muteLabel = t(lang, muted ? "unmute" : "mute");
  return (
    // The indigo cover, with the haldi thread of the ledger's binding.
    <header className="flex items-center gap-2.5 border-b-[3px] border-haldi bg-ink px-4 py-3 text-paper">
      <div className="min-w-0 flex-1">
        <h1 className="m-0 text-xl leading-none tracking-[0.01em]">Birbal</h1>
        <p className="mt-0.5 text-sm opacity-[.85]">{t(lang, "tagline")}</p>
      </div>
      {canSpeak && (
        <button
          type="button"
          onClick={onToggleMute}
          aria-pressed={muted}
          aria-label={muteLabel}
          title={muteLabel}
          className="grid h-tap w-tap flex-none place-items-center rounded border-[1.5px] border-paper text-paper"
        >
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
      <label>
        <span className="sr-only">Language</span>
        <select
          value={lang}
          onChange={(e) => onLang(e.target.value)}
          className="min-h-tap rounded border-[1.5px] border-paper bg-ink px-2.5 font-body font-semibold text-paper"
        >
          {LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>{l.label}</option>
          ))}
        </select>
      </label>
    </header>
  );
}

const chip = "rounded border border-rule bg-card px-2.5 py-0.5 text-sm text-ink-soft";

export function StatusBar({ config, failedEngines = [], voiceFailed, latency }) {
  // Which speech engine is live: Wispr Flow, then Whisper on Groq, then browser speech.
  const s = config?.speech;
  const wispr = s?.wispr && !failedEngines.includes("wispr");
  const groq = s?.groq && !failedEngines.includes("groq");
  let speech = t("en", "connecting");
  let live = false;
  if (wispr) { speech = t("en", "speechWispr"); live = true; }
  else if (groq) { speech = t("en", "speechGroq"); live = true; }
  else if (s?.groq) speech = t("en", "groqFailed");
  else if (s?.wispr) speech = t("en", "wisprFailed");
  else if (config) speech = t("en", "wisprNotSet");
  const voice = config?.voice?.elevenlabs ? t("en", voiceFailed ? "voiceFailed" : "voiceEleven") : null;
  const names = { groq: "Groq", openrouter: "OpenRouter" };
  const provider = config?.llm.provider;
  let ai = t("en", "aiNotSet");
  if (provider === "groq+openrouter") ai = `${t("en", "aiFallback")}: Groq (${t("en", "aiBackup")} OpenRouter)`;
  else if (provider) ai = `${t("en", "aiFallback")}: ${names[provider]}`;
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5 border-b border-rule px-4 py-2">
      <span className={cx(chip, live && "border-bank text-bank")}>{speech}</span>
      <span className={chip}>{ai}</span>
      {voice && <span className={cx(chip, !voiceFailed && "border-bank text-bank")}>{voice}</span>}
      <span
        className="ml-auto whitespace-nowrap text-sm text-ink-soft"
        title="Time from the end of a phrase to the start of the whisper"
      >
        <span className="font-display text-base font-semibold tabular-nums text-ink">
          {latency === null ? "—" : `${Math.round(latency)} ms`}
        </span>{" "}
        {t("en", "latency")}
      </span>
    </div>
  );
}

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

/** Big round button when idle; a slim bar once a deal is going, so the whisper fits. */
export function EarButton({ lang, listening, compact, onClick }) {
  const key = listening ? "stop" : "start";
  const sub = en(lang, key);
  return (
    <div className={cx("grid justify-items-center gap-2.5", compact ? "pb-2 pt-3" : "pb-4 pt-6")}>
      <button
        type="button"
        onClick={onClick}
        aria-pressed={listening}
        className={cx(
          "font-body text-ink",
          compact
            ? "flex min-h-[56px] w-full items-center gap-3 rounded-full border-2 border-ink px-4 py-2"
            : "grid h-[196px] w-[196px] content-center justify-items-center gap-1.5 rounded-full border-[3px] border-ink p-4",
          listening ? "bg-ink text-paper motion-safe:animate-breathe" : "bg-card",
        )}
      >
        <EarIcon className={compact ? "h-[30px] w-[30px]" : "h-[60px] w-[60px]"} />
        <span className={cx(compact ? "flex items-baseline gap-2.5 text-left" : "grid text-center")}>
          <span className="font-display text-lg font-bold">{t(lang, key)}</span>
          {sub && <small className={cx("text-sm", listening ? "text-paper/80" : "text-ink-soft")}>{sub}</small>}
        </span>
      </button>
      {!compact && (
        <p className="m-0 text-center text-ink-soft">{t(lang, listening ? "listeningHint" : "idleHint")}</p>
      )}
    </div>
  );
}

export function Notice({ notice }) {
  if (!notice) return null;
  return (
    <div role="status" className="w-full border-l-4 border-haldi bg-card px-3.5 py-3">
      <p className="m-0">{notice.message}</p>
      {notice.action && (
        <button type="button" className="btn-quiet mt-2" onClick={notice.action.onClick}>
          {notice.action.label}
        </button>
      )}
    </div>
  );
}

export function Tabs({ lang, screen, onScreen }) {
  const tab = (name, key) => (
    <button
      type="button"
      role="tab"
      aria-selected={screen === name}
      onClick={() => onScreen(name)}
      className={cx(
        "min-h-[56px] font-body font-semibold text-paper",
        screen === name ? "opacity-100 shadow-[inset_0_-4px_0_theme(colors.haldi)]" : "opacity-75",
      )}
    >
      {t(lang, key)}
    </button>
  );
  return (
    <nav role="tablist" className="sticky bottom-0 z-[5] grid grid-cols-2 bg-ink">
      {tab("live", "liveCoach")}
      {tab("deals", "myDeals")}
    </nav>
  );
}
