// The agreement document: one locked version of a deal, laid out like an invoice. Used by the
// agreement page and, offscreen, by the lender's signing page, so Download PDF and Send both
// produce this same document. Every figure comes from the server's calculator.

import { useMemo } from "react";
import { BadgeCheck, Check, ShieldCheck, X } from "lucide-react";
import qrcode from "qrcode-generator";

import { nodeToPdf } from "../lib/pdf.js";
import { BirbalAvatar } from "./BirbalAvatar.jsx";
import { languageInfo, t } from "../lib/i18n.js";
import { cx, formatPct, inr } from "../lib/text.js";


const PAGE_LANGS = ["hi-Latn", "hi", "en", "bn"];
// Dates in the page's language (Latin script for Hinglish), always in India's time.
const DATE_LOCALE = { "hi-Latn": "en-IN", hi: "hi-IN", en: "en-IN", bn: "bn-IN" };

export const pageLang = (code) => (PAGE_LANGS.includes(code) ? code : "en");

function formatDate(iso, lang, withTime = false) {
  if (!iso) return "";
  // A plain date ("2027-01-06") is a calendar day: read it at noon so no time zone moves it.
  const when = new Date(/^\d{4}-\d{2}-\d{2}$/.test(iso) ? `${iso}T12:00:00+05:30` : iso);
  if (Number.isNaN(when.getTime())) return "";
  const opts = { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" };
  if (withTime) Object.assign(opts, { hour: "numeric", minute: "2-digit" });
  return new Intl.DateTimeFormat(DATE_LOCALE[lang] || "en-IN", opts).format(when);
}

const pct = (x) => (typeof x === "number" ? `${formatPct(x)}%` : null);
const money = (x) => (typeof x === "number" ? inr(x) : null);

/** A small line in the second language under a heading: the other side's, or English. */
function Sub({ lang, second, k, className = "mt-0.5" }) {
  if (!second || second === lang) return null;
  return <span lang={second} className={cx("block font-body text-[13px] font-normal normal-case tracking-normal text-ink-soft", className)}>{t(second, k)}</span>;
}

function Heading({ lang, second, k }) {
  return (
    <h2 className="label m-0 border-t border-ink/70 pt-2 font-semibold text-ink">
      <span>
        {t(lang, k)}
        <Sub lang={lang} second={second} k={k} />
      </span>
    </h2>
  );
}

const STATUS = {
  signed_both: ["agrStatusBoth", "border-bank/30 bg-bank/10 text-bank", BadgeCheck],
  borrower_only: ["agrStatusBorrower", "border-ink/20 bg-ink/[0.05] text-ink", Check],
  lender_refused: ["agrStatusRefused", "border-sindoor/30 bg-sindoor/10 text-sindoor", X],
  legacy: ["agrStatusLegacy", "border-ink/20 bg-ink/[0.05] text-ink", Check],
};

function StatusBadge({ status, lang, second }) {
  const [key, tone, Glyph] = STATUS[status] || STATUS.legacy;
  return (
    <div className="text-right">
      <span className={cx("inline-flex items-center gap-2 rounded-full border px-4 py-1.5 text-[15px] font-semibold", tone)}>
        <Glyph className="h-[18px] w-[18px]" strokeWidth={2} aria-hidden="true" />{t(lang, key)}
      </span>
      <Sub lang={lang} second={second} k={key} className="mt-1.5" />
    </div>
  );
}

/** The QR for the check link, drawn here from the link itself (nothing is sent anywhere). */
function QrCode({ url, label }) {
  const art = useMemo(() => {
    try {
      const qr = qrcode(0, "M");
      qr.addData(url);
      qr.make();
      const n = qr.getModuleCount();
      let d = "";
      for (let r = 0; r < n; r += 1) for (let c = 0; c < n; c += 1) if (qr.isDark(r, c)) d += `M${c + 2} ${r + 2}h1v1h-1z`;
      return { d, size: n + 4 };
    } catch {
      return null;
    }
  }, [url]);
  if (!art) return null;
  return (
    <svg viewBox={`0 0 ${art.size} ${art.size}`} role="img" aria-label={label} shapeRendering="crispEdges"
      className="h-[132px] w-[132px] flex-none rounded-xl border border-rule bg-white print:h-[34mm] print:w-[34mm]">
      <rect width={art.size} height={art.size} fill="#fff" />
      <path d={art.d} fill="#22285A" />
    </svg>
  );
}

/** One invoice line: what it is, and the number from the calculator. */
function Line({ label, value, note, total }) {
  if (value === null || value === undefined) return null;
  return (
    <tr className={cx("border-b border-rule last:border-b-0", total && "border-t border-ink/70")}>
      <td className={cx("py-2.5 pr-3 align-top", total && "font-semibold")}>
        {label}
        {note && <span className="block text-[13px] font-normal text-ink-soft">{note}</span>}
      </td>
      <td className={cx("whitespace-nowrap py-2.5 pl-3 text-right align-top tabular-nums", total ? "text-[18px] font-bold" : "font-semibold")}>{value}</td>
    </tr>
  );
}

function Kpi({ label, value, tone }) {
  if (!value) return null;
  return (
    <div className="min-w-0 rounded-xl border border-rule bg-paper/70 px-2.5 py-2.5 print:bg-transparent">
      <p className="m-0 text-[11px] font-semibold leading-tight text-ink-soft">{label}</p>
      <p className={cx("poster m-0 mt-1 whitespace-nowrap text-[20px] leading-none tabular-nums", tone)}>{value}</p>
    </div>
  );
}

function Figures({ data, lang, second }) {
  const f = data.figures || {};
  const unit = t(lang, "agrMonthsUnit");
  const months = typeof f.months === "number" ? `${Number.isInteger(f.months) ? f.months : f.months.toFixed(1)} ${unit}` : null;
  let kpis = null;
  let rows = null;
  if (f.kind === "interest") {
    kpis = [[t(lang, "agrYearly"), pct(f.effective_annual_rate ?? f.annual_rate), "text-sindoor"], [t(lang, "agrInterest"), money(f.interest), "text-ink"], [t(lang, "agrTotal"), money(f.total), "text-ink"]];
    rows = (
      <>
        <Line label={t(lang, "agrReceived")} value={money(f.principal ?? f.received)} />
        <Line label={t(lang, "agrMonths")} value={months} note={f.months_assumed ? t(lang, "agrMonthsAssumed") : null} />
        <Line label={t(lang, "agrInterest")} value={money(f.interest)} />
        <Line label={t(lang, "agrRepayBy")} value={f.repay_by ? formatDate(f.repay_by, lang) : null} />
        <Line label={t(lang, "agrBank").replace("{rate}", formatPct(f.bank_rate ?? 7))} value={money(f.bank_interest)} />
        <Line label={t(lang, "agrTotal")} value={money(f.total)} total />
      </>
    );
  } else if (f.kind === "instalment") {
    kpis = [[t(lang, "agrYearly"), pct(f.effective_annual_rate), "text-sindoor"], [t(lang, "agrExtra"), money(f.extra), "text-ink"], [t(lang, "agrTotal"), money(f.total), "text-ink"]];
    rows = (
      <>
        <Line label={t(lang, "agrReceived")} value={money(f.received)} />
        <Line label={t(lang, "agrInstalment")} value={`${money(f.instalment)} × ${f.count}`} />
        <Line label={t(lang, "agrFirstDue")} value={f.first_due ? formatDate(f.first_due, lang) : null} />
        <Line label={t(lang, "agrLastDue")} value={f.last_due ? formatDate(f.last_due, lang) : null} />
        <Line label={t(lang, "agrExtra")} value={money(f.extra)} />
        <Line label={t(lang, "agrTotal")} value={money(f.total)} total />
      </>
    );
  } else if (f.kind === "flat") {
    kpis = [[t(lang, "agrYearly"), pct(f.annual_rate), "text-sindoor"], [t(lang, "agrExtra"), money(f.extra), "text-ink"], [t(lang, "agrTotal"), money(f.total), "text-ink"]];
    rows = (
      <>
        <Line label={t(lang, "agrReceived")} value={money(f.received)} />
        <Line label={t(lang, "agrMonths")} value={months} />
        <Line label={t(lang, "agrExtra")} value={money(f.extra)} />
        <Line label={t(lang, "agrTotal")} value={money(f.total)} total />
      </>
    );
  }
  return (
    <section className="print:break-inside-avoid">
      <Heading lang={lang} second={second} k="agrCost" />
      {rows ? (
        <>
          <div className="mt-3 grid grid-cols-3 gap-2">
            {kpis.map(([label, value, tone]) => <Kpi key={label} label={label} value={value} tone={tone} />)}
          </div>
          <table className="mt-4 w-full border-collapse border-y border-ink/70 text-[14px]">
            <tbody>{rows}</tbody>
          </table>
        </>
      ) : <p className="m-0 mt-3">{t(lang, "agrNoCost")}</p>}
    </section>
  );
}

function SignatureBlock({ s, lang }) {
  const who = s.side === "user" ? t(lang, "agrBorrower") : t(lang, "agrLender");
  if (s.waiting) {
    return (
      <div className="flex min-h-[148px] flex-col rounded-2xl border border-dashed border-ink/30 p-4">
        <p className="m-0 text-[12px] font-semibold uppercase tracking-[0.1em] text-ink-soft">{who}</p>
        <p className="m-0 mt-auto font-serif text-[20px] italic text-ink-soft">{t(lang, "agrWaiting")}</p>
        <div className="mt-3 border-t border-ink/30" />
      </div>
    );
  }
  const yes = s.answer !== "no";
  return (
    <div className="flex min-h-[148px] flex-col rounded-2xl border border-rule bg-white p-4 print:break-inside-avoid">
      <div className="flex items-center justify-between gap-2">
        <p className="m-0 text-[12px] font-semibold uppercase tracking-[0.1em] text-ink-soft">{who}</p>
        <span className={cx("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[12px] font-semibold", yes ? "bg-bank/10 text-bank" : "bg-sindoor/10 text-sindoor")}>
          {yes ? <Check className="h-3.5 w-3.5" strokeWidth={2.5} aria-hidden="true" /> : <X className="h-3.5 w-3.5" strokeWidth={2.5} aria-hidden="true" />}
          {t(lang, yes ? "agrYes" : "agrNo")}
        </span>
      </div>
      <p className="m-0 mt-auto pt-4 font-serif text-[26px] italic leading-none text-ink">{s.name ? <bdi>{s.name}</bdi> : <span className="text-ink-soft">—</span>}</p>
      <div className="mt-3 border-t border-ink/40 pt-1.5 text-[12px] text-ink-soft">
        {t(lang, s.method === "triple_tap" ? "agrByTap" : s.method === "keypad" ? "agrByKeypad" : "agrByQr")} · <span className="tabular-nums">{formatDate(s.signed_at, lang, true)}</span>
      </div>
    </div>
  );
}

function Signatures({ data, lang, second }) {
  const other = data.signatures.find((s) => s.side === "other");
  const rows = data.signatures.map((s, i) => ({ ...s, key: i }));
  if (!other && data.status === "borrower_only") rows.push({ side: "other", waiting: true, key: "waiting" });
  return (
    <section className="print:break-inside-avoid">
      <Heading lang={lang} second={second} k="agrSigned" />
      <div className="mt-4 grid gap-3 min-[560px]:grid-cols-2">
        {rows.map((s) => <SignatureBlock key={s.key} s={s} lang={lang} />)}
      </div>
    </section>
  );
}


/** The whole document. `pdf`: laid out wide, for the PDF file. */
export function AgreementArticle({ data, innerRef, pdf = false }) {
  const lang = pageLang(data?.lang || "hi-Latn");
  const second = data?.other_lang ? pageLang(data.other_lang) : lang === "en" ? null : "en";
  const reference = data?.check_url ? data.check_url.split("/").filter(Boolean).pop().slice(0, 8).toUpperCase() : null;
  return (
        <article ref={innerRef} className={cx("overflow-hidden rounded-xl border border-rule bg-white shadow-lift print:mt-0 print:rounded-none print:border-0 print:shadow-none", pdf ? "!rounded-none !border-0 !shadow-none [&>div]:!px-10 [&>footer]:!px-10 [&>header]:!px-10" : "mt-4")}>

          {/* the document's head, laid out like an invoice: title, then From / To / Details */}
          <header className="px-5 pb-5 pt-5">
            <div className="flex items-start justify-between gap-3">
              <h1 className="m-0 font-body text-[34px] font-light leading-[1] tracking-tight text-ink">
                {t(lang, "agrTitle")}
                <Sub lang={lang} second={second} k="agrTitle" className="mt-2 leading-snug" />
              </h1>
              <p className="m-0 flex flex-none items-center gap-2">
                <span className="relative block h-10 w-10 overflow-hidden rounded-full bg-haldi/40 ring-1 ring-ink/20"><BirbalAvatar state="idle" wave={false} /></span>
                <span className="poster flex items-baseline text-[22px]">Birbal<span aria-hidden="true" className="stop" /></span>
              </p>
            </div>
            <div className="mt-4"><StatusBadge status={data.status} lang={lang} second={second} /></div>
            <div className="mt-5 grid grid-cols-3 gap-3 border-t border-ink/70 pt-3 text-[12px]">
              {[["agrBorrower", data.signatures.find((x) => x.side === "user")], ["agrLender", data.signatures.find((x) => x.side === "other")]].map(([k, sig]) => (
                <div key={k} className="min-w-0">
                  <p className="label m-0">{t(lang, k)}</p>
                  <p className="m-0 mt-1.5 break-words font-semibold text-ink">{sig?.name ? <bdi>{sig.name}</bdi> : "—"}</p>
                </div>
              ))}
              <div className="min-w-0">
                <p className="label m-0">{t(lang, "version")}</p>
                <p className="m-0 mt-1.5 font-semibold tabular-nums text-ink">{data.version}</p>
                <p className="m-0 mt-0.5 tabular-nums text-ink-soft">{formatDate(data.created_at, lang)}</p>
                {reference && <p className="m-0 mt-0.5 font-mono text-[12px] tracking-[0.08em] text-ink-soft">№ {reference}</p>}
              </div>
            </div>
          </header>

          <div className="grid gap-6 px-5 pb-6 pt-1">
            <section className="print:break-inside-avoid">
              <Heading lang={lang} second={second} k="agrTerms" />
              <p lang={lang} className="m-0 mt-4 rounded-lg bg-paper/70 px-4 py-3.5 font-serif text-[20px] italic leading-[1.2] text-ink print:bg-transparent">{data.readback}</p>
              {data.other_readback && (
                <div className="mt-3 px-1">
                  <p lang={data.other_lang} className="m-0 text-[13px] font-semibold text-ink-soft">
                    {t(data.other_lang, "agrAlsoIn").replace("{language}", languageInfo(data.other_lang).label)}
                  </p>
                  <p lang={data.other_lang} className="m-0 mt-1 font-serif text-[23px] italic leading-[1.2] text-ink">{data.other_readback}</p>
                </div>
              )}
            </section>

            <Figures data={data} lang={lang} second={second} />
            <Signatures data={data} lang={lang} second={second} />

            {data.check_url && (
              <section className="print:break-inside-avoid">
                <Heading lang={lang} second={second} k="agrCheck" />
                <div className="mt-4 flex flex-wrap items-center gap-5 rounded-2xl border border-rule bg-paper/60 p-5 print:bg-transparent">
                  <QrCode url={data.check_url} label={t(lang, "agrCheck")} />
                  <div className="min-w-0 flex-1 basis-[240px]">
                    <p className="m-0 flex items-center gap-2 text-[15px] font-semibold text-ink"><ShieldCheck className="h-5 w-5 text-bank" strokeWidth={1.8} aria-hidden="true" />{t(lang, "agrCheckNote")}</p>
                    <a href={data.check_url} className="mt-2 block break-all font-mono text-[13px] text-ink-soft underline decoration-rule underline-offset-4 hover:text-ink">{data.check_url}</a>
                  </div>
                </div>
              </section>
            )}
            {data.recording && (
              <section className="print:break-inside-avoid">
                <Heading lang={lang} second={second} k="agrRecording" />
                <p className="m-0 mt-4 break-all font-mono text-[13px] text-ink">{data.recording.sha256}</p>
                <p className="m-0 mt-2 text-[14px] text-ink-soft">
                  {t(lang, "agrRecordingNote").replace("{date}", formatDate(data.recording.added_at, lang)).replace("{minutes}", String(Math.max(1, Math.round(data.recording.seconds / 60))))}
                </p>
              </section>
            )}
          </div>

          <footer className="border-t border-rule bg-paper/60 px-5 py-4 print:bg-transparent">
            <p className="m-0 font-serif text-[19px] italic leading-snug text-ink">{t(lang, "agrFooter")}</p>
            {lang !== "en" && <p lang="en" className="m-0 mt-0.5 text-[13px] text-ink-soft">{t("en", "agrFooter")}</p>}
          </footer>
        </article>
  );
}

/** The agreement as a PDF file: this same document, drawn offscreen at A4 width. */
export async function agreementPdf(node, version) {
  const blob = await nodeToPdf(node);
  return new File([blob], `birbal-agreement-v${version}.pdf`, { type: "application/pdf" });
}

export function saveFile(file) {
  const url = URL.createObjectURL(file);
  const a = document.createElement("a");
  a.href = url;
  a.download = file.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

/** Hand the file to the phone's share sheet; a laptop saves it and opens WhatsApp with the text. */
export async function shareFile(file, text) {
  if (navigator.canShare?.({ files: [file] })) {
    try { await navigator.share({ files: [file], text }); return; } catch (e) { if (e?.name === "AbortError") return; }
  }
  saveFile(file);
  window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, "_blank", "noopener");
}

/** The document drawn offscreen at A4 width, for the PDF. */
export function PdfSheet({ data, sheetRef }) {
  return (
    <div aria-hidden="true" data-pdf-wrap style={{ position: "fixed", left: -10000, top: 0, width: 794 }}>
      <AgreementArticle data={data} innerRef={sheetRef} pdf />
    </div>
  );
}
