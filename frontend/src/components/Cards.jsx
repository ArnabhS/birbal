// The transcript, the whisper card (the one memorable thing), and the deal-memory
// cards: the stamped receipt, balance, mismatch and short replies.

import { useEffect, useRef } from "react";

import { t } from "../lib/i18n.js";
import { cx, duration, formatPct, normWord } from "../lib/text.js";

// --- transcript ------------------------------------------------------------------------

export function TranscriptLine({ line }) {
  const marks = new Set(line.highlights || []);
  const parts = line.text.split(/(\s+)/);
  return (
    <p className={cx("m-0", line.interim && "text-ink-soft")}>
      {line.speakerLabel && <span className="font-semibold text-ink-soft">{line.speakerLabel}: </span>}
      {parts.map((part, i) => {
        if (!part.trim()) return part;
        const n = normWord(part);
        const hit = n && (marks.has(n) || (n.includes("%") && marks.has(n.replace("%", ""))));
        return hit ? <mark key={i} className="money bg-transparent text-inherit">{part}</mark> : part;
      })}
    </p>
  );
}

export function Transcript({ lines }) {
  const box = useRef(null);
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [lines]);
  if (!lines.length) return null;
  return (
    <div ref={box} aria-live="polite" className="ruled max-h-[168px] overflow-y-auto border-t border-rule">
      {lines.map((line) => <TranscriptLine key={line.id} line={line} />)}
    </div>
  );
}

// --- the whisper card --------------------------------------------------------------------------

function Bar({ label, value, max, tone }) {
  const pct = Math.max(2, Math.min(100, (value / max) * 100));
  return (
    <div className="grid grid-cols-[8em_1fr_4.2em] items-center gap-2.5">
      <span className="text-sm">{label}</span>
      <span className="h-3 bg-paper">
        <span
          className={cx("block h-full origin-left motion-safe:animate-bar-grow", tone === "their" ? "bg-sindoor" : "bg-bank")}
          style={{ width: `${pct}%` }}
        />
      </span>
      <span className="text-right font-display font-bold tabular-nums">{formatPct(value)}%</span>
    </div>
  );
}

const cardBase = "mt-4 rounded border-2 px-[18px] pb-[18px] pt-4";

/** A computed whisper (sindoor figure, bars, facts, the line to say back) or an
 *  "ask the lender" question (haldi, no number). */
export function WhisperCard({ whisper: w, lang, latency }) {
  const asking = w.type === "question";
  return (
    <section
      aria-live="assertive"
      aria-atomic="true"
      className={cx(cardBase, asking ? "border-haldi bg-haldi text-ink" : "border-ink bg-card")}
    >
      {w.heard && (
        // What they said settles into what it really costs: one reveal per whisper.
        <p className={cx("m-0 mb-0.5 motion-safe:animate-heard-in", asking ? "text-ink" : "text-ink-soft")}>
          {t(lang, "heard")}: <q className="italic">{w.heard}</q>
        </p>
      )}
      {asking ? (
        <p className="m-0 font-display text-xl font-bold motion-safe:animate-figure-in">{w.headline}</p>
      ) : (
        <p className="m-0 break-words font-display text-3xl font-extrabold tracking-[-0.01em] text-sindoor tabular-nums motion-safe:animate-figure-in">
          {w.headline}
        </p>
      )}
      {w.bars && (
        <div className="mt-4 grid gap-2">
          <Bar label={t(lang, "theirRate")} value={w.bars.their} max={Math.max(w.bars.their, w.bars.bank)} tone="their" />
          <Bar label={t(lang, "bankRate")} value={w.bars.bank} max={Math.max(w.bars.their, w.bars.bank)} tone="bank" />
        </div>
      )}
      {w.lines?.length > 0 && (
        <ul className="m-0 mt-3.5 grid list-none gap-1 border-t border-rule p-0 pt-3">
          {w.lines.map((l) => <li key={l}>{l}</li>)}
        </ul>
      )}
      {w.say && (
        <p className="m-0 mt-3.5 border-l-4 border-ink bg-paper px-3 py-2.5 font-display text-lg font-bold">{w.say}</p>
      )}
      {latency !== null && latency !== undefined && (
        <p className="m-0 mt-2 text-right text-sm text-ink-soft tabular-nums">
          {duration(latency)} {t(lang, "whisperIn")}
        </p>
      )}
    </section>
  );
}

// --- the spoken receipt: a stamped passbook entry ---------------------------------------------------

function Stamp({ label, done, tapLabel, onTap }) {
  if (done) {
    return <span role="img" aria-label={label} className="stamp motion-safe:animate-stamp-in">{label}</span>;
  }
  return (
    <span className="inline-flex min-h-tap items-center">
      {onTap && (
        <button type="button" className="btn-quiet px-3 text-sm" onClick={onTap}>{tapLabel}</button>
      )}
    </span>
  );
}

/** `r` is a draft being confirmed ({terms, readback, lender, user}) or a saved receipt. */
export function ReceiptCard({ receipt: r, lang, saved = false, note, onTap, onPlay }) {
  return (
    <section aria-live="polite" className="mt-4 rounded border-2 border-ink bg-card px-[18px] pb-4 pt-3.5">
      {note && <p className="m-0 mb-2 text-sm text-ink-soft">{note}</p>}
      <div className="mb-2.5 flex items-baseline justify-between gap-2 border-b-[3px] border-double border-ink pb-1.5">
        <span className="font-display text-lg font-bold">{t(lang, "receipt")}</span>
        {saved && <span className="tabular-nums">{r.date_text}</span>}
      </div>
      <p className="m-0 font-display text-xl font-bold leading-[1.25]">{r.readback}</p>
      <div className="mt-3.5 flex flex-wrap items-center gap-3 border-t border-dashed border-ink-soft pt-3">
        <Stamp label={t(lang, "lenderYes")} done={saved || r.lender} tapLabel={t(lang, "tapLender")}
          onTap={onTap && (() => onTap("lender"))} />
        <Stamp label={t(lang, "youYes")} done={saved || r.user} tapLabel={t(lang, "tapYou")}
          onTap={onTap && (() => onTap("user"))} />
      </div>
      {saved && (
        <>
          <p className="m-0 mt-3 text-sm text-ink-soft">
            {t(lang, "fingerprint")}: <b className="font-semibold tracking-[0.04em] text-ink">{r.fingerprint_short}</b>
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
export function MemoryCard({ whisper: w, lang, onTap, onPlay }) {
  if (w.event === "receipt_readback" || w.event === "receipt_confirm") {
    return <ReceiptCard receipt={w.receipt} lang={lang} note={w.lines?.[0]} onTap={onTap} />;
  }
  if (w.event === "receipt_saved" || w.event === "play_receipt") {
    return (
      <ReceiptCard receipt={w.receipt} lang={lang} saved onPlay={onPlay}
        note={w.event === "receipt_saved" ? w.headline : undefined} />
    );
  }
  if (w.event === "mismatch") {
    const unit = (v) => (w.unit === "rate" ? `${v}/100` : v);
    return (
      <section aria-live="assertive" className={cx(cardBase, "border-ink bg-card")}>
        <div className="grid grid-cols-2 gap-2.5">
          <div className="grid gap-0.5 bg-paper px-3 py-2.5">
            <span className="text-sm">{t(lang, "theirs")}</span>
            <span className="font-display text-2xl font-extrabold tabular-nums text-sindoor">{unit(w.theirs)}</span>
          </div>
          <div className="grid gap-0.5 bg-paper px-3 py-2.5">
            <span className="text-sm">{t(lang, "yours")}</span>
            <span className="font-display text-2xl font-extrabold tabular-nums text-bank">{unit(w.yours)}</span>
          </div>
        </div>
        <p className="m-0 mt-3">{w.headline}</p>
      </section>
    );
  }
  if (w.event === "balance") {
    return (
      <section aria-live="assertive" className={cx(cardBase, "border-ink bg-card")}>
        <p className="m-0 font-display text-3xl font-extrabold tabular-nums text-bank">{w.figure}</p>
        <p className="m-0 mt-1">{w.headline}</p>
      </section>
    );
  }
  const asking = w.event === "payment_logged";
  return (
    <section aria-live="assertive" className={cx(cardBase, asking ? "border-haldi bg-haldi" : "border-ink bg-card")}>
      <p className={cx("m-0 font-display font-bold", asking ? "text-xl" : "text-lg")}>{w.headline}</p>
    </section>
  );
}

const PROVIDERS = { groq: "Groq", openrouter: "OpenRouter" };

/** The AI's answer, filling in token by token. Numbers in it come from our calculator. */
export function AskCard({ ask, lang }) {
  const label = t(lang, "aiAnswer") + (ask.provider ? ` (${PROVIDERS[ask.provider]})` : "");
  return (
    <section aria-live="polite" className={cx(cardBase, "border-ink bg-card")}>
      <p className="m-0 mb-1 text-sm text-ink-soft">{label}</p>
      <p className="m-0 min-h-[1.3em] font-display text-lg font-bold">
        {ask.text}
        {!ask.done && <span aria-hidden="true" className="ml-0.5 inline-block w-2 bg-ink motion-safe:animate-pulse">&nbsp;</span>}
      </p>
    </section>
  );
}

/** Whichever card a server reply calls for. Scrolls itself into view. */
export function ReplyCard({ whisper, lang, latency, onTap, onPlay }) {
  const ref = useRef(null);
  const key = whisper.type === "ask" ? `ask-${whisper.id}` : whisper;
  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    ref.current?.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
  }, [key]);
  return (
    <div ref={ref}>
      {whisper.type === "memory" && <MemoryCard whisper={whisper} lang={lang} onTap={onTap} onPlay={onPlay} />}
      {whisper.type === "ask" && <AskCard ask={whisper} lang={lang} />}
      {(whisper.type === "whisper" || whisper.type === "question") && (
        <WhisperCard whisper={whisper} lang={lang} latency={latency} />
      )}
    </div>
  );
}
