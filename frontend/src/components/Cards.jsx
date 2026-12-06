// The transcript, the whisper card (the one memorable thing), and the deal-memory
// cards: the stamped receipt, balance, mismatch and short replies.

import { useEffect, useRef } from "react";

import { t } from "../lib/i18n.js";
import TripleTap from "./TripleTap.jsx";
import { cx, duration, formatPct, normWord } from "../lib/text.js";

// --- transcript ------------------------------------------------------------------------

export function TranscriptLine({ line }) {
  const marks = new Set(line.highlights || []);
  const parts = line.text.split(/(\s+)/);
  return (
    <p className={cx("m-0", line.interim && "text-ink-soft")}>
      {line.speakerLabel && <span className="label mr-1.5 text-ink-soft">{line.speakerLabel}</span>}
      {parts.map((part, i) => {
        if (!part.trim()) return part;
        const n = normWord(part);
        const hit = n && (marks.has(n) || (n.includes("%") && marks.has(n.replace("%", ""))));
        return hit ? <mark key={i} className="money bg-transparent text-inherit">{part}</mark> : part;
      })}
    </p>
  );
}

// --- the whisper card --------------------------------------------------------------------------

function Bar({ label, value, max, tone }) {
  const pct = Math.max(2, Math.min(100, (value / max) * 100));
  return (
    <div className="grid grid-cols-[6.5em_1fr_3.2em] items-center gap-2 lg:grid-cols-[8.5em_1fr_3.6em] lg:gap-2.5">
      <span className="text-[13px] leading-tight text-ink-soft lg:text-sm">{label}</span>
      <span className="h-2.5 overflow-hidden rounded-full bg-paper">
        <span
          className={cx("block h-full origin-left rounded-full motion-safe:animate-bar-grow", tone === "their" ? "bg-sindoor" : "bg-bank")}
          style={{ width: `${pct}%` }}
        />
      </span>
      <span className={cx("poster text-right text-lg tabular-nums", tone === "their" ? "text-sindoor" : "text-bank")}>
        {formatPct(value)}%
      </span>
    </div>
  );
}

/** "36% saal" -> ["36%", "saal"]; "বছরে 36%" -> ["36%", "বছরে"]; anything else whole. */
function splitFigure(headline) {
  const m = headline.match(/₹?\d[\d.,]*\s*%?/);
  if (!m) return [headline, ""];
  return [m[0].trim(), headline.replace(m[0], "").replace(/\s+/g, " ").trim()];
}

/** A small calm chip: Birbal could not match this number to what was said. */
export function UnverifiedChip({ lang }) {
  const why = t(lang, "unverifiedWhy");
  return (
    <span title={why} aria-label={`${t(lang, "unverified")}: ${why}`}
      className="ml-2 inline-block rounded-full border border-ink-soft px-2 py-px align-middle font-mono text-[10px] font-semibold uppercase tracking-[0.1em] text-ink-soft">
      {t(lang, "unverified")}
    </span>
  );
}

/** A number in this card was found on the web (a rate today), not heard. */
export function WebChip({ lang }) {
  return (
    <span className="ml-2 inline-block rounded-full border border-bank px-2 py-px align-middle font-mono text-[10px] font-semibold uppercase tracking-[0.1em] text-bank">
      {t(lang, "fromWeb")}
    </span>
  );
}

function webDate(published) {
  if (!published) return "";
  const date = new Date(published);
  return Number.isNaN(date.getTime()) ? published.slice(0, 24)
    : date.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

/** "From example.com, 6 Dec 2026": where a web number came from, linked. */
function WebSource({ source, lang }) {
  const [before, after = ""] = t(lang, "webSource").split("{site}");
  const date = webDate(source.published);
  const site = /^https?:\/\//.test(source.url || "")
    ? <a href={source.url} target="_blank" rel="noopener noreferrer" className="underline">{source.site}</a>
    : source.site;
  return (
    <>
      {source.quote && <p className="m-0 mt-1 font-serif text-base italic leading-tight lg:text-lg">“{source.quote}”</p>}
      <p className="m-0 mt-1 text-sm text-ink-soft">{before}{site}{after}{date && `, ${date}`}</p>
    </>
  );
}

/** A computed figure from the calculate tool: label, the number, and how it was worked out. */
export function CalcCard({ card, lang }) {
  return (
    <section aria-live="polite" aria-atomic="true"
      className="pinned mt-5 px-4 pb-4 pt-3 shadow-lift motion-safe:animate-card-in [transform:rotate(-1.2deg)] lg:px-5 lg:pb-5 lg:pt-4">
      <p className="label">{card.label}{card.unverified && <UnverifiedChip lang={lang} />}{card.source && <WebChip lang={lang} />}</p>
      <p className="poster m-0 mt-1 break-words text-[44px] leading-none text-sindoor motion-safe:animate-figure-in lg:text-5xl">{card.figure}</p>
      {card.formula && <p className="m-0 mt-2 font-serif text-lg italic leading-tight lg:text-xl">{card.formula}</p>}
      {card.source?.site && <WebSource source={card.source} lang={lang} />}
    </section>
  );
}

/** The whisper: what was said, resolving into what it really costs (a card pinned to
 *  the page, like the deck's), or the question to ask when Birbal is unsure. */
export function WhisperCard({ whisper: w, lang, latency }) {
  const asking = w.type === "question";
  if (asking) {
    const [cue, ...rest] = w.headline.split(/:\s*/);
    const question = rest.length ? rest.join(": ") : w.headline;
    return (
      <section aria-live="assertive" aria-atomic="true"
        className="mt-5 rounded border-2 border-ink bg-haldi px-4 pb-4 pt-3 lg:px-5 lg:pb-5 lg:pt-4 shadow-pin motion-safe:animate-card-in [transform:rotate(-1.2deg)]">
        <p className="label text-ink">{rest.length ? cue : t(lang, "askLabel")}</p>
        {w.heard && <p className="m-0 mt-1 font-serif text-lg italic leading-tight lg:text-xl">“{w.heard}”</p>}
        <p className="poster m-0 mt-2 text-[30px] motion-safe:animate-figure-in lg:text-2xl">{question}</p>
      </section>
    );
  }
  const [figure, unit] = splitFigure(w.headline);
  return (
    <section aria-live="assertive" aria-atomic="true"
      className="pinned mt-5 px-4 pb-4 pt-3 shadow-lift motion-safe:animate-card-in [transform:rotate(-1.2deg)] lg:px-5 lg:pb-5 lg:pt-4">
      <p className="label">{t(lang, "heardLabel")}</p>
      {w.heard && (
        <p className="m-0 mt-1 font-serif text-[22px] italic leading-[1.1] motion-safe:animate-heard-in lg:text-[28px]">“{w.heard}.”</p>
      )}
      <div className="mt-1 flex flex-wrap items-end gap-x-3 motion-safe:animate-figure-in">
        <span className="poster text-[64px] text-sindoor tabular-nums lg:text-[88px]">{figure}</span>
        {unit && <span className="pb-2 font-serif text-[20px] italic leading-none lg:pb-3 lg:text-[26px]">{unit}.</span>}
      </div>
      {w.bars && (
        <div className="mt-3 grid gap-2">
          <Bar label={t(lang, "theirRate")} value={w.bars.their} max={Math.max(w.bars.their, w.bars.bank)} tone="their" />
          <Bar label={t(lang, "bankRate")} value={w.bars.bank} max={Math.max(w.bars.their, w.bars.bank)} tone="bank" />
        </div>
      )}
      {w.lines?.length > 0 && (
        <ul className="m-0 mt-3.5 grid list-none gap-1 border-t border-dashed border-rule p-0 pt-3">
          {w.lines.map((l) => <li key={l}>{l}</li>)}
        </ul>
      )}
      {w.say && (
        <p className="poster m-0 mt-3 text-[21px] leading-[1.2] lg:mt-4 lg:text-[26px] lg:leading-[1.15]"><span className="bar">{w.say}</span></p>
      )}
      {latency !== null && latency !== undefined && (
        <p className="label m-0 mt-3 text-right normal-case tracking-[0.06em] tabular-nums">
          {duration(latency)} {t(lang, "whisperIn")}
        </p>
      )}
    </section>
  );
}

// --- the spoken receipt: a stamped passbook entry ---------------------------------------------------

function Stamp({ label }) {
  return <span role="img" aria-label={label} className="stamp motion-safe:animate-stamp-in">{label}</span>;
}

/** `r` is a draft being confirmed ({terms, readback, lender, user}) or a saved receipt. */
// `openFp`: the fingerprint of the read-back that is waiting for taps; only its card has the button.
export function ReceiptCard({ receipt: r, lang, saved = false, note, onTap, onPlay, openFp }) {
  return (
    <section aria-live="polite" className="pinned mt-5 px-4 pb-4 pt-3 motion-safe:animate-card-in lg:px-5 lg:pb-5 lg:pt-4">
      {note && <p className="m-0 mb-2 font-serif text-lg italic text-ink-soft">{note}</p>}
      <div className="mb-3 flex items-baseline justify-between gap-2 border-b-[3px] border-double border-ink pb-1.5">
        <span className="poster text-[28px] lg:text-2xl">{t(lang, "receipt")}</span>
        {saved && <span className="label tabular-nums text-ink">{r.date_text}</span>}
      </div>
      <p className="m-0 font-serif text-[21px] italic leading-[1.2] lg:text-[26px]">{r.readback}</p>
      <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-dashed border-rule pt-3">
        {saved || r.user ? (
          <Stamp label={t(lang, "youYes")} />
        ) : (
          onTap && r.tap && r.fingerprint === openFp && <TripleTap label={t(lang, "tapThree")} ariaLabel={t(lang, "tapThreeAria")}
            countWord={t(lang, "tapsCount")} onConfirm={() => onTap(r.fingerprint)} />
        )}
      </div>
      {saved && (
        <>
          <p className="label m-0 mt-3 normal-case tracking-[0.06em]">
            {t(lang, "fingerprint")}: <b className="font-semibold tracking-[0.12em] text-ink">{r.fingerprint_short}</b>
            {r.version > 1 && ` (${t(lang, "version")} ${r.version})`}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <a className="btn-primary no-underline" href={r.whatsapp_url} target="_blank" rel="noopener noreferrer">
              {t(lang, "sendToLender")}
            </a>
            {onPlay && <button type="button" className="btn-quiet" onClick={onPlay}>{t(lang, "playReceipt")}</button>}
          </div>
        </>
      )}
    </section>
  );
}

/** Deal-memory replies: receipt steps, balance, mismatch, payment questions. */
export function MemoryCard({ whisper: w, lang, onTap, onPlay, openFp }) {
  if (w.event === "receipt_readback") {
    return <ReceiptCard receipt={w.receipt} lang={lang} note={w.lines?.[0]} onTap={onTap} openFp={openFp} />;
  }
  // A spoken yes, or a tap on an older version: the read-back stays on screen with its button.
  if ((w.event === "receipt_tap_needed" || w.event === "receipt_stale") && w.receipt) {
    return <ReceiptCard receipt={w.receipt} lang={lang} note={w.headline} onTap={onTap} openFp={openFp} />;
  }
  if (w.event === "receipt_user_signed" || w.event === "play_receipt") {
    return (
      <ReceiptCard receipt={w.receipt} lang={lang} saved onPlay={onPlay}
        note={w.event === "receipt_user_signed" ? w.headline : undefined} />
    );
  }
  if (w.event === "mismatch") {
    const unit = (v) => (w.unit === "rate" ? `${v}/100` : v);
    return (
      <section aria-live="assertive" className="pinned mt-5 px-5 pb-5 pt-4 motion-safe:animate-card-in">
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1 rounded bg-paper px-3 py-3">
            <span className="label">{t(lang, "theirs")}</span>
            <span className="poster text-2xl tabular-nums text-sindoor">{unit(w.theirs)}</span>
          </div>
          <div className="grid gap-1 rounded bg-paper px-3 py-3">
            <span className="label">{t(lang, "yours")}</span>
            <span className="poster text-2xl tabular-nums text-bank">{unit(w.yours)}</span>
          </div>
        </div>
        <p className="m-0 mt-3">{w.headline}</p>
      </section>
    );
  }
  if (w.event === "balance") {
    return (
      <section aria-live="assertive" className="pinned mt-5 px-5 pb-5 pt-4 motion-safe:animate-card-in">
        <p className="poster m-0 text-3xl tabular-nums text-bank">{w.figure}</p>
        <p className="m-0 mt-2">{w.headline}</p>
      </section>
    );
  }
  const asking = w.event === "payment_logged";
  return (
    <section aria-live="assertive"
      className={cx("mt-5 rounded px-5 pb-4 pt-4 motion-safe:animate-card-in", asking ? "border-2 border-ink bg-haldi shadow-pin" : "pinned")}>
      <p className={cx("m-0", asking ? "poster text-xl" : "font-serif text-xl italic")}>{w.headline}</p>
    </section>
  );
}

const PROVIDERS = { gemini: "Gemini", groq: "Groq", openrouter: "OpenRouter" };

/** The AI's answer, filling in token by token. Numbers in it come from our calculator. */
export function AskCard({ ask, lang }) {
  const label = t(lang, "aiAnswer") + (ask.provider ? ` · ${PROVIDERS[ask.provider]}` : "");
  return (
    <section aria-live="polite" className="pinned mt-5 px-5 pb-4 pt-4">
      <p className="label m-0 mb-1.5">{label}</p>
      <p className="m-0 min-h-[1.3em] font-serif text-[20px] italic leading-snug lg:text-[24px]">
        {ask.text}
        {!ask.done && <span aria-hidden="true" className="ml-1 inline-block h-[0.9em] w-[3px] translate-y-[2px] bg-sindoor motion-safe:animate-pulse" />}
      </p>
    </section>
  );
}

/** Whichever card a server reply calls for. Scrolls itself into view. */
export function ReplyCard({ whisper, lang, latency, onTap, onPlay, openFp, still = false }) {
  const ref = useRef(null);
  const key = whisper.type === "ask" ? `ask-${whisper.id}` : whisper;
  useEffect(() => {
    if (still) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    ref.current?.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
  }, [key]);
  return (
    <div ref={ref}>
      {whisper.type === "memory" && <MemoryCard whisper={whisper} lang={lang} onTap={onTap} onPlay={onPlay} openFp={openFp} />}
      {whisper.type === "ask" && <AskCard ask={whisper} lang={lang} />}
      {whisper.type === "calc" && <CalcCard card={whisper} lang={lang} />}
      {(whisper.type === "whisper" || whisper.type === "question") && (
        <WhisperCard whisper={whisper} lang={lang} latency={latency} />
      )}
    </div>
  );
}
