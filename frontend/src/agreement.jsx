// The agreement page (/agreement/<share token>): one locked version of a deal, for both
// sides to keep. The borrower opens it from the receipt card; the other side gets the
// link on WhatsApp. Made to print: the browser's own "Save as PDF" joins Hindi and
// Bengali letters correctly. Every figure comes from the server's calculator; this page
// only formats them. A record of what both people agreed, never called a contract.

import { StrictMode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Printer } from "lucide-react";

import "./index.css";
import { languageInfo, t } from "./lib/i18n.js";
import { cx, formatPct, inr } from "./lib/text.js";

const PAGE_LANGS = ["hi-Latn", "hi", "en", "bn"];
// Dates in the page's language (Latin script for Hinglish), always in India's time.
const DATE_LOCALE = { "hi-Latn": "en-IN", hi: "hi-IN", en: "en-IN", bn: "bn-IN" };

function tokenFromPath() {
  const m = window.location.pathname.match(/^\/agreement\/([A-Za-z0-9_-]{16,64})\/?$/);
  return m ? m[1] : null;
}

const pageLang = (code) => (PAGE_LANGS.includes(code) ? code : "en");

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
  return <span lang={second} className={cx("block font-body text-sm normal-case tracking-normal text-ink-soft", className)}>{t(second, k)}</span>;
}

function Heading({ lang, second, k }) {
  return (
    <h2 className="label m-0 font-mono font-semibold text-ink">
      {t(lang, k)}
      <Sub lang={lang} second={second} k={k} />
    </h2>
  );
}

const STATUS = {
  signed_both: ["agrStatusBoth", "border-bank text-bank"],
  borrower_only: ["agrStatusBorrower", "border-ink text-ink"],
  lender_refused: ["agrStatusRefused", "border-sindoor text-sindoor"],
  legacy: ["agrStatusLegacy", "border-ink text-ink"],
};

function StatusStamp({ status, lang, second }) {
  const [key, tone] = STATUS[status] || STATUS.legacy;
  return (
    <p className="m-0 mt-4">
      <span className={cx("stamp text-xl", tone)}>{t(lang, key)}</span>
      {/* Below the stamp's tilted border, not under it. */}
      <Sub lang={lang} second={second} k={key} className="mt-3" />
    </p>
  );
}

/** One figure row: what it is, and the number from the calculator. */
function Row({ label, value, note, strong }) {
  if (value === null || value === undefined) return null;
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-dashed border-rule py-2 last:border-b-0">
      <dt className="m-0">
        {label}
        {note && <span className="block text-sm text-ink-soft">{note}</span>}
      </dt>
      <dd className={cx("m-0 text-right tabular-nums", strong ? "poster text-[30px] text-sindoor" : "font-semibold")}>{value}</dd>
    </div>
  );
}

function Figures({ data, lang, second }) {
  const f = data.figures || {};
  const unit = t(lang, "agrMonthsUnit");
  const months = typeof f.months === "number" ? `${Number.isInteger(f.months) ? f.months : f.months.toFixed(1)} ${unit}` : null;
  let rows;
  if (f.kind === "interest") {
    rows = (
      <>
        <Row label={t(lang, "agrYearly")} value={pct(f.effective_annual_rate ?? f.annual_rate)} strong />
        <Row label={t(lang, "agrReceived")} value={f.received !== f.principal ? money(f.received) : null} />
        <Row label={t(lang, "agrMonths")} value={months} note={f.months_assumed ? t(lang, "agrMonthsAssumed") : null} />
        <Row label={t(lang, "agrInterest")} value={money(f.interest)} />
        <Row label={t(lang, "agrTotal")} value={money(f.total)} />
        <Row label={t(lang, "agrRepayBy")} value={f.repay_by ? formatDate(f.repay_by, lang) : null} />
        <Row label={t(lang, "agrBank").replace("{rate}", formatPct(f.bank_rate ?? 7))} value={money(f.bank_interest)} />
      </>
    );
  } else if (f.kind === "instalment") {
    const per = t(lang, "agrInstalment");
    rows = (
      <>
        <Row label={t(lang, "agrYearly")} value={pct(f.effective_annual_rate)} strong />
        <Row label={t(lang, "agrReceived")} value={money(f.received)} />
        <Row label={per} value={`${money(f.instalment)} × ${f.count}`} />
        <Row label={t(lang, "agrTotal")} value={money(f.total)} />
        <Row label={t(lang, "agrExtra")} value={money(f.extra)} />
        <Row label={t(lang, "agrFirstDue")} value={f.first_due ? formatDate(f.first_due, lang) : null} />
        <Row label={t(lang, "agrLastDue")} value={f.last_due ? formatDate(f.last_due, lang) : null} />
      </>
    );
  } else if (f.kind === "flat") {
    rows = (
      <>
        <Row label={t(lang, "agrYearly")} value={pct(f.annual_rate)} strong />
        <Row label={t(lang, "agrReceived")} value={money(f.received)} />
        <Row label={t(lang, "agrTotal")} value={money(f.total)} />
        <Row label={t(lang, "agrExtra")} value={money(f.extra)} />
        <Row label={t(lang, "agrMonths")} value={months} />
      </>
    );
  }
  return (
    <section className="pinned mt-5 px-4 pb-3 pt-3 print:break-inside-avoid">
      <Heading lang={lang} second={second} k="agrCost" />
      {rows ? <dl className="m-0 mt-2">{rows}</dl> : <p className="m-0 mt-2">{t(lang, "agrNoCost")}</p>}
    </section>
  );
}

function Signatures({ data, lang, second }) {
  const other = data.signatures.find((s) => s.side === "other");
  const rows = data.signatures.map((s, i) => ({ ...s, key: i }));
  if (!other && data.status === "borrower_only") rows.push({ side: "other", waiting: true, key: "waiting" });
  return (
    <section className="pinned mt-5 px-4 pb-3 pt-3 print:break-inside-avoid">
      <Heading lang={lang} second={second} k="agrSigned" />
      <ul className="m-0 mt-2 list-none p-0">
        {rows.map((s) => {
          const who = s.side === "user" ? t(lang, "agrBorrower") : t(lang, "agrLender");
          const yes = s.answer !== "no";
          return (
            <li key={s.key} className="grid gap-0.5 border-b border-dashed border-rule py-2.5 last:border-b-0">
              <span className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="font-semibold">
                  {who}
                  {s.name && <>: <bdi className="font-serif text-xl italic">{s.name}</bdi></>}
                </span>
                {s.waiting ? (
                  <span className="text-ink-soft">{t(lang, "agrWaiting")}</span>
                ) : (
                  <span className={cx("poster text-xl", yes ? "text-bank" : "text-sindoor")}>{t(lang, yes ? "agrYes" : "agrNo")}</span>
                )}
              </span>
              {!s.waiting && (
                <span className="text-sm text-ink-soft">
                  {t(lang, s.method === "triple_tap" ? "agrByTap" : s.method === "keypad" ? "agrByKeypad" : "agrByQr")} · <span className="tabular-nums">{formatDate(s.signed_at, lang, true)}</span>
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Notice({ title, body }) {
  return (
    <section role="status" className="mt-6 rounded border-2 border-ink bg-haldi px-4 pb-4 pt-3 shadow-pin">
      <p className="poster m-0 text-[30px] leading-[1.05]">{title}</p>
      {body && <p className="m-0 mt-2 text-lg">{body}</p>}
    </section>
  );
}

function AgreementPage() {
  const token = useRef(tokenFromPath()).current;
  const [data, setData] = useState(null);
  const [state, setState] = useState(token ? "loading" : "nolink");
  const lang = pageLang(data?.lang || "hi-Latn");
  // The second language: the other side's, when their page read the terms in another one;
  // otherwise English, for readers who don't read the deal's language.
  const second = data?.other_lang ? pageLang(data.other_lang) : lang === "en" ? null : "en";

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dataset.script = lang === "hi-Latn" || lang === "en" ? "latin" : "indic";
  }, [lang]);

  const load = async () => {
    try {
      const res = await fetch(`/api/agreement/${token}`, { cache: "no-store" });
      const body = await res.json().catch(() => ({}));
      if (res.ok) {
        setData(body);
        setState("ready");
      } else {
        setState(res.status === 404 ? "notfound" : res.status === 429 ? "busy" : "offline");
      }
    } catch {
      setState("offline");
    }
  };

  useEffect(() => {
    if (token) load();
  }, []);

  return (
    <main className="mx-auto max-w-column px-4 pb-12 pt-5 print:max-w-none print:p-0">
      <header className="flex items-start justify-between gap-3">
        <p className="poster m-0 flex items-baseline text-[34px]">Birbal<span aria-hidden="true" className="stop" /></p>
        {state === "ready" && (
          <button type="button" className="btn-quiet print:hidden" onClick={() => window.print()}>
            <Printer size={18} aria-hidden="true" />
            {t(lang, "agrPrint")}
          </button>
        )}
      </header>

      {state === "loading" && <p role="status" className="mt-6 font-serif text-xl italic">{t(lang, "agrLoading")}</p>}
      {state === "nolink" && <Notice title={t(lang, "agrNoLink")} />}
      {state === "notfound" && <Notice title={t(lang, "agrNotFound")} body={t(lang, "agrNotFoundBody")} />}
      {state === "busy" && <Notice title={t(lang, "signBusy")} />}
      {state === "offline" && (
        <>
          <Notice title={t(lang, "signOffline")} />
          <button type="button" className="btn-primary mt-4 w-full print:hidden" onClick={() => { setState("loading"); load(); }}>
            {t(lang, "signTryAgain")}
          </button>
        </>
      )}

      {state === "ready" && data && (
        <article>
          <h1 className="poster m-0 mt-4 text-[52px]">
            {t(lang, "agrTitle")}
            <Sub lang={lang} second={second} k="agrTitle" />
          </h1>
          <p className="label m-0 mt-2 normal-case tracking-[0.06em] tabular-nums">
            {t(lang, "version")} {data.version} · {t(lang, "agrMade")} {formatDate(data.created_at, lang)}
          </p>
          <StatusStamp status={data.status} lang={lang} second={second} />

          <section className="pinned mt-6 px-4 pb-4 pt-3 print:break-inside-avoid">
            <Heading lang={lang} second={second} k="agrTerms" />
            <p lang={lang} className="m-0 mt-2 font-serif text-[24px] italic leading-[1.2]">{data.readback}</p>
            {data.other_readback && (
              <div className="mt-3 border-t border-dashed border-rule pt-2">
                <p lang={data.other_lang} className="m-0 text-sm font-semibold text-ink-soft">
                  {t(data.other_lang, "agrAlsoIn").replace("{language}", languageInfo(data.other_lang).label)}
                </p>
                <p lang={data.other_lang} className="m-0 mt-1 font-serif text-[22px] italic leading-[1.2]">{data.other_readback}</p>
              </div>
            )}
          </section>

          <Figures data={data} lang={lang} second={second} />
          <Signatures data={data} lang={lang} second={second} />

          {data.check_url && (
            <section className="mt-5 px-1 print:break-inside-avoid">
              <Heading lang={lang} second={second} k="agrCheck" />
              <a href={data.check_url} className="mt-1 block break-all font-mono text-sm text-ink underline">{data.check_url}</a>
              <p className="m-0 mt-1 text-sm text-ink-soft">{t(lang, "agrCheckNote")}</p>
            </section>
          )}

          <footer className="mt-8 border-t-[3px] border-double border-ink pt-3">
            <p className="m-0 font-serif text-xl italic">{t(lang, "agrFooter")}</p>
            {lang !== "en" && <p lang="en" className="m-0 text-sm text-ink-soft">{t("en", "agrFooter")}</p>}
          </footer>
        </article>
      )}
    </main>
  );
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <AgreementPage />
  </StrictMode>,
);
