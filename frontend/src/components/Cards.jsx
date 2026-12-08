// The transcript, the whisper card (the one memorable thing), and the deal-memory
// cards: the stamped receipt, balance, mismatch and short replies.

import { ReceiptText } from "lucide-react";
import { useContext, useEffect, useRef, useState } from "react";

import { t } from "../lib/i18n.js";
import { CallLock } from "./CallPhone.jsx";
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
      <span className="h-2.5 overflow-hidden rounded-full bg-ink/[0.07]">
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
      className="pinned mt-5 p-5 motion-safe:animate-card-in lg:p-6">
      <p className="label">{card.label}{card.unverified && <UnverifiedChip lang={lang} />}{card.source && <WebChip lang={lang} />}</p>
      <p className="poster m-0 mt-1 break-words text-[44px] leading-none text-sindoor motion-safe:animate-figure-in lg:text-5xl">{card.figure}</p>
      {card.formula && <p className="m-0 mt-3 rounded-xl bg-paper px-3.5 py-2.5 font-serif text-[18px] italic leading-snug text-ink-soft lg:text-xl">{card.formula}</p>}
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
        className="mt-4 rounded-[18px] border border-haldi/60 bg-[#FBEFD3] p-5 shadow-[0_3px_0_#E8D3A0] motion-safe:animate-card-in">
        <p className="label flex items-center gap-2 text-ink"><span aria-hidden="true" className="grid h-5 w-5 place-items-center rounded-full bg-haldi font-poster text-[12px] leading-none">?</span>{rest.length ? cue : t(lang, "askLabel")}</p>
        {w.heard && <p className="m-0 mt-2 font-serif text-lg italic leading-tight text-ink-soft lg:text-xl">“{w.heard}”</p>}
        <p className="poster m-0 mt-3 text-[30px] motion-safe:animate-figure-in lg:text-[34px]">{question}</p>
      </section>
    );
  }
  const [figure, unit] = splitFigure(w.headline);
  const hasDetail = w.bars || w.lines?.length > 0 || w.say || (latency !== null && latency !== undefined);
  return (
    <section aria-live="assertive" aria-atomic="true"
      className="mt-4 overflow-hidden rounded-[22px] shadow-edge-rust motion-safe:animate-card-in">
      <div className="bg-sindoor p-5 text-paper">
        <p className="label m-0 !text-paper/80">{t(lang, "heardLabel")}</p>
        {w.heard && (
          <p className="m-0 mt-1.5 font-serif text-[20px] italic leading-[1.2] text-paper/90 motion-safe:animate-heard-in">“{w.heard}.”</p>
        )}
        <div className="mt-2 flex flex-wrap items-end gap-x-3 motion-safe:animate-figure-in">
          <span className="poster text-[84px] leading-[0.9] tabular-nums">{figure}</span>
          {unit && <span className="pb-2 font-serif text-[22px] italic leading-none">{unit}.</span>}
        </div>
      </div>
      {hasDetail && (
        <div className="bg-card p-5">
          {w.bars && (
            <div className="grid gap-2.5">
              <Bar label={t(lang, "theirRate")} value={w.bars.their} max={Math.max(w.bars.their, w.bars.bank)} tone="their" />
              <Bar label={t(lang, "bankRate")} value={w.bars.bank} max={Math.max(w.bars.their, w.bars.bank)} tone="bank" />
            </div>
          )}
          {w.lines?.length > 0 && (
            <ul className={cx("m-0 grid list-none gap-1.5 p-0 text-[15px] text-ink", w.bars && "mt-4 border-t border-dashed border-rule pt-3.5")}>
              {w.lines.map((l) => <li key={l}>{l}</li>)}
            </ul>
          )}
          {w.say && (
            <div className="mt-4 flex gap-3 rounded-[14px] bg-[#FBEFD3] p-3.5 shadow-[0_3px_0_#E8D3A0]">
              <span aria-hidden="true" className="grid h-7 w-7 flex-none place-items-center rounded-lg bg-haldi font-poster text-[17px] leading-none">!</span>
              <p className="m-0 font-body text-[16px] font-semibold leading-snug text-ink">{w.say}</p>
            </div>
          )}
          {latency !== null && latency !== undefined && (
            <p className="label m-0 mt-3.5 text-right normal-case tracking-[0.04em] tabular-nums">
              {duration(latency)} {t(lang, "whisperIn")}
            </p>
          )}
        </div>
      )}
    </section>
  );
}

// --- the spoken receipt: a stamped passbook entry ---------------------------------------------------

function Stamp({ label, tone = "bank" }) {
  return (
    <span role="img" aria-label={label}
      className={cx("stamp motion-safe:animate-stamp-in", tone === "sindoor" && "!border-sindoor/30 !bg-sindoor/10 !text-sindoor")}>
      {label}
    </span>
  );
}

const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

/** Seconds left until `until` (a Date.now() time), ticking once a second. */
function useSecondsLeft(until) {
  const left = () => (until ? Math.max(0, Math.round((until - Date.now()) / 1000)) : 0);
  const [value, setValue] = useState(left);
  useEffect(() => {
    setValue(left());
    if (!until) return undefined;
    const timer = setInterval(() => {
      const now = left();
      setValue(now);
      if (now <= 0) clearInterval(timer);
    }, 1000);
    return () => clearInterval(timer);
  }, [until]);
  return value;
}

/** The QR the other side scans with their own phone camera to sign this version. The
 *  link works once, for 2 minutes; "New QR code" makes another. */
function SignQr({ sign, lang, onNewQr }) {
  const locked = useContext(CallLock);
  const left = useSecondsLeft(sign?.until);
  const [copied, setCopied] = useState(false);
  const live = sign?.svg && left > 0;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(sign.url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch { /* no clipboard (plain http): the QR still works */ }
  };
  return (
    <div className="mt-5 border-t border-rule pt-4">
      <p className="label m-0 text-ink">{t(lang, "qrTitle")}</p>
      {live ? (
        <>
          <p className="m-0 mt-1 font-serif text-lg italic leading-tight">{t(lang, "qrScan")}</p>
          <div className="mt-3 flex flex-wrap items-end gap-4">
            <img src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(sign.svg)}`} alt={t(lang, "qrAlt")}
              width="208" height="208" className="block h-[208px] w-[208px] rounded-xl border border-rule bg-white p-2 shadow-soft" />
            <div className="grid gap-2">
              <span className="label normal-case tracking-[0.06em] tabular-nums" aria-live="off">
                {t(lang, "qrExpiresIn").replace("{time}", clock(left))}
              </span>
              {navigator.clipboard && (
                <button type="button" className="btn-quiet" onClick={copy}>
                  {copied ? t(lang, "linkCopied") : t(lang, "copyLink")}
                </button>
              )}
              {copied && <span className="sr-only" role="status">{t(lang, "linkCopied")}</span>}
            </div>
          </div>
        </>
      ) : (
        sign?.svg && <p role="status" className="m-0 mt-1 font-serif text-lg italic leading-tight">{t(lang, "qrExpired")}</p>
      )}
      {!live && onNewQr && (
        <button type="button" className="btn-primary mt-3 disabled:cursor-not-allowed disabled:opacity-50" disabled={locked} onClick={onNewQr}>{t(lang, "newQr")}</button>
      )}
    </div>
  );
}

/** Who has signed this version: the borrower's taps, and the other side's answer. */
function SignStatus({ status, lang }) {
  if (status === "signed_both") return <Stamp label={t(lang, "lenderYes")} />;
  if (status === "lender_refused") return <Stamp label={t(lang, "lenderRefused")} tone="sindoor" />;
  if (status === "borrower_only") return <span className="label normal-case tracking-[0.06em]">{t(lang, "borrowerOnly")}</span>;
  return null;
}

/** `r` is a draft being confirmed ({terms, readback, fingerprint, version, tap}) or a saved receipt. */
// `openFp`: the fingerprint of the read-back that is waiting for taps; only its card has the button.
// `sign`: the QR for the other side ({svg, url, until}); `onNewQr` asks the server for a fresh one.
export function ReceiptCard({ receipt: r, lang, saved = false, note, onTap, onPlay, openFp, sign, onNewQr }) {
  const locked = useContext(CallLock);
  return (
    <section aria-live="polite" className="pinned mt-5 overflow-hidden motion-safe:animate-card-in">
      <div className="flex items-center justify-between gap-2 border-b border-rule bg-paper/70 px-5 py-3">
        <span className="flex items-center gap-2.5">
          <span aria-hidden="true" className="grid h-8 w-8 place-items-center rounded-lg bg-ink text-paper"><ReceiptText className="h-4 w-4" strokeWidth={1.8} /></span>
          <span className="poster text-[24px]">{t(lang, "receipt")}</span>
        </span>
        {saved && <span className="label tabular-nums text-ink">{r.date_text}</span>}
      </div>
      <div className="px-5 pb-5 pt-4">
      {note && <p className="m-0 mb-2 font-serif text-lg italic text-ink-soft">{note}</p>}
      <p className="m-0 font-serif text-[22px] italic leading-[1.25] text-ink lg:text-[26px]">{r.readback}</p>
      <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-rule pt-4">
        {saved ? (
          <>
            <Stamp label={t(lang, "youYes")} />
            <SignStatus status={r.status} lang={lang} />
          </>
        ) : (
          onTap && r.tap && r.fingerprint === openFp && <TripleTap label={t(lang, "tapThree")} ariaLabel={t(lang, "tapThreeAria")}
            countWord={t(lang, "tapsCount")} disabled={locked} onConfirm={() => onTap(r.fingerprint)} />
        )}
      </div>
      {saved && (
        <>
          {/* This version's own status is above; an earlier version both signed is kept, and said so. */}
          {r.earlier_signed_both && (
            <p className="m-0 mt-2 font-serif text-lg italic text-bank">{t(lang, "earlierSignedBoth")}</p>
          )}
          <p className="label m-0 mt-3 normal-case tracking-[0.06em]">
            {t(lang, "fingerprint")}: <b className="font-semibold tracking-[0.12em] text-ink">{r.fingerprint_short}</b>
            {r.version > 1 && ` (${t(lang, "version")} ${r.version})`}
          </p>
          {/* wa.me links: the user picks who gets it in WhatsApp; Birbal stores no contact. */}
          <div className="mt-3 flex flex-wrap gap-2">
            <a className="btn-primary !min-h-[44px] !px-4 text-[14px] no-underline" href={r.whatsapp_other_url} target="_blank" rel="noopener noreferrer">
              {t(lang, "sendToLender")}
            </a>
            <a className="btn-quiet !min-h-[44px] !px-4 text-[14px] no-underline" href={r.whatsapp_trusted_url} target="_blank" rel="noopener noreferrer">
              {t(lang, "sendToTrusted")}
            </a>
            {r.agreement_url && (
              <a className="btn-quiet !min-h-[44px] !px-4 text-[14px] no-underline" href={r.agreement_url} target="_blank" rel="noopener noreferrer">
                {t(lang, "openAgreement")}
              </a>
            )}
            {onPlay && <button type="button" className="btn-quiet !min-h-[44px] !px-4 text-[14px]" onClick={onPlay}>{t(lang, "playReceipt")}</button>}
          </div>
          {r.status === "borrower_only" && (sign?.svg || onNewQr) && <SignQr sign={sign} lang={lang} onNewQr={onNewQr} />}
        </>
      )}
      </div>
    </section>
  );
}

// Cards that show a saved receipt, with the note to put above it.
const SAVED_RECEIPT_EVENTS = ["receipt_user_signed", "receipt_sign_qr", "receipt_signed_both", "receipt_lender_refused",
  "receipt_already_saved", "play_receipt"];

/** Deal-memory replies: receipt steps, balance, mismatch, payment questions. */
export function MemoryCard({ whisper: w, lang, onTap, onPlay, openFp, onNewQr, statuses }) {
  if (w.event === "receipt_readback") {
    return <ReceiptCard receipt={w.receipt} lang={lang} note={w.lines?.[0]} onTap={onTap} openFp={openFp} />;
  }
  // A spoken yes, or a tap on an older version: the read-back stays on screen with its button.
  if ((w.event === "receipt_tap_needed" || w.event === "receipt_stale") && w.receipt) {
    return <ReceiptCard receipt={w.receipt} lang={lang} note={w.headline} onTap={onTap} openFp={openFp} />;
  }
  if (SAVED_RECEIPT_EVENTS.includes(w.event) && w.receipt) {
    // An older card follows the receipt's latest status: once answered, no QR is shown.
    const status = statuses?.[w.receipt.id] || w.receipt.status;
    const receipt = status === w.receipt.status ? w.receipt : { ...w.receipt, status };
    const sign = w.sign_qr_svg && status === "borrower_only" ? { svg: w.sign_qr_svg, url: w.sign_url, until: w.sign_until } : null;
    return (
      <ReceiptCard receipt={receipt} lang={lang} saved onPlay={onPlay}
        note={w.event === "play_receipt" || receipt !== w.receipt ? undefined : w.headline}
        sign={sign} onNewQr={onNewQr ? () => onNewQr(w.receipt.deal_id) : undefined} />
    );
  }
  if (w.event === "mismatch") {
    const unit = (v) => (w.unit === "rate" ? `${v}/100` : v);
    return (
      <section aria-live="assertive" className="pinned mt-5 p-5 motion-safe:animate-card-in">
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1 rounded-xl bg-sindoor/[0.07] px-3.5 py-3">
            <span className="label">{t(lang, "theirs")}</span>
            <span className="poster text-2xl tabular-nums text-sindoor">{unit(w.theirs)}</span>
          </div>
          <div className="grid gap-1 rounded-xl bg-bank/[0.08] px-3.5 py-3">
            <span className="label">{t(lang, "yours")}</span>
            <span className="poster text-2xl tabular-nums text-bank">{unit(w.yours)}</span>
          </div>
        </div>
        <p className="m-0 mt-3 text-[15px] text-ink">{w.headline}</p>
      </section>
    );
  }
  if (w.event === "balance") {
    return (
      <section aria-live="assertive" className="pinned mt-5 p-5 motion-safe:animate-card-in">
        <p className="poster m-0 text-[40px] tabular-nums text-bank">{w.figure}</p>
        <p className="m-0 mt-2">{w.headline}</p>
      </section>
    );
  }
  const asking = w.event === "payment_logged";
  return (
    <section aria-live="assertive"
      className={cx("mt-4 rounded-[18px] p-5 motion-safe:animate-card-in", asking ? "border border-haldi/60 bg-[#FBEFD3] shadow-[0_3px_0_#E8D3A0]" : "pinned")}>
      <p className={cx("m-0", asking ? "poster text-xl" : "font-serif text-xl italic")}>{w.headline}</p>
    </section>
  );
}

const PROVIDERS = { gemini: "Gemini", groq: "Groq", openrouter: "OpenRouter" };

/** The AI's answer, filling in token by token. Numbers in it come from our calculator. */
export function AskCard({ ask, lang }) {
  const label = t(lang, "aiAnswer") + (ask.provider ? ` · ${PROVIDERS[ask.provider]}` : "");
  return (
    <section aria-live="polite" className="pinned mt-5 p-5">
      <p className="label m-0 mb-2 flex items-center gap-2"><span aria-hidden="true" className="h-2 w-2 rounded-full bg-sindoor" />{label}</p>
      <p className="m-0 min-h-[1.3em] font-serif text-[20px] italic leading-snug lg:text-[24px]">
        {ask.text}
        {!ask.done && <span aria-hidden="true" className="ml-1 inline-block h-[0.9em] w-[3px] translate-y-[2px] bg-sindoor motion-safe:animate-pulse" />}
      </p>
    </section>
  );
}

/** Whichever card a server reply calls for. Scrolls itself into view. */
export function ReplyCard({ whisper, lang, latency, onTap, onPlay, openFp, onNewQr, statuses, still = false }) {
  const ref = useRef(null);
  const key = whisper.type === "ask" ? `ask-${whisper.id}` : whisper;
  useEffect(() => {
    if (still) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    ref.current?.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
  }, [key]);
  return (
    <div ref={ref}>
      {whisper.type === "memory" && (
        <MemoryCard whisper={whisper} lang={lang} onTap={onTap} onPlay={onPlay} openFp={openFp} onNewQr={onNewQr}
          statuses={statuses} />
      )}
      {whisper.type === "ask" && <AskCard ask={whisper} lang={lang} />}
      {whisper.type === "calc" && <CalcCard card={whisper} lang={lang} />}
      {(whisper.type === "whisper" || whisper.type === "question") && (
        <WhisperCard whisper={whisper} lang={lang} latency={latency} />
      )}
    </div>
  );
}
