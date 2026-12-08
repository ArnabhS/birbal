// My deals: "your repayment record" and a passbook page per deal.

import { useContext } from "react";

import { t } from "../lib/i18n.js";
import { cx, inr } from "../lib/text.js";
import { CallLock } from "./CallPhone.jsx";

// Who has signed the latest receipt version (older receipts have no status to show). Balance and
// claims follow the latest version signed by both, if any (ruling S16).
const SIGN_STATUS = {
  signed_both: ["signedBoth", "bg-bank/10 text-bank"],
  borrower_only: ["borrowerOnly", "bg-ink/[0.07] text-ink-soft"],
  lender_refused: ["lenderRefused", "bg-sindoor/10 text-sindoor"],
};

function Stat({ label, value }) {
  return (
    <div className="grid content-start rounded-[14px] border border-rule/60 bg-card px-3.5 py-3 shadow-edge">
      <span className="poster text-[22px] tabular-nums">{value}</span>
      <span className="mt-1 text-[11px] font-semibold leading-tight text-ink-soft">{label}</span>
    </div>
  );
}

export function RecordPanel({ record, lang, deals = [] }) {
  const onTime = record.on_time_rate === null ? "—" : `${record.on_time_rate}%`;
  const owed = deals.every((d) => d.balance !== null && d.balance !== undefined) && deals.length > 0
    ? deals.reduce((sum, d) => sum + d.balance, 0) : null;
  return (
    <section aria-labelledby="record-title" className="mb-4">
      <div className="flex items-end justify-between gap-3 rounded-[22px] bg-ink p-5 text-paper shadow-edge-ink">
        <div className="min-w-0">
          <h3 id="record-title" className="label m-0 !text-[#9AA0C0]">{owed === null ? t(lang, "record") : t(lang, "left")}</h3>
          <p className="poster m-0 mt-1.5 text-[38px] tabular-nums">{owed === null ? inr(record.total_repaid) : inr(owed)}</p>
        </div>
        <div className="text-right">
          <p className="label m-0 !text-haldi">{t(lang, "onTime")}</p>
          <p className="poster m-0 mt-1.5 text-[26px] tabular-nums">{onTime}</p>
        </div>
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2.5">
        <Stat label={t(lang, "receipts")} value={String(record.receipts)} />
        <Stat label={t(lang, "paymentsMade")} value={String(record.payments)} />
        <Stat label={t(lang, "lenderConfirmed")} value={`${record.lender_confirmed}/${record.payments}`} />
        <Stat label={t(lang, "totalRepaid")} value={inr(record.total_repaid)} />
      </div>
      {/* Never a credit score. Stored on our server for this browser only; never shared with banks. */}
      <p className="m-0 mt-3 font-serif text-[16px] italic text-ink-soft">{t(lang, "recordNote")}</p>
    </section>
  );
}

export function DealPage({ deal, lang, onAskBalance, onPlay, onNewQr }) {
  const locked = useContext(CallLock);
  const status = SIGN_STATUS[deal.receipt?.status];
  const rows = deal.payments.slice().reverse();
  let running = deal.paid;
  return (
    <article className="pinned p-5 shadow-edge">
      <header className="flex items-baseline justify-between gap-2 border-b border-rule pb-3">
        <h3 className="poster m-0 text-[28px]">{deal.counterparty || "—"}</h3>
        <span className="label tabular-nums">{deal.date_text}</span>
      </header>
      {deal.receipt && <p className="m-0 mb-3 mt-3 font-serif text-[21px] italic leading-snug text-ink">{deal.receipt.readback}</p>}
      {status && (
        <p className="m-0 mb-2">
          <span className={cx("inline-block rounded-full px-3 py-1 text-[13px] font-semibold", status[1])}>
            {t(lang, status[0])}
          </span>
        </p>
      )}
      {deal.receipt?.earlier_signed_both && (
        <p className="m-0 mb-2 font-serif text-lg italic text-bank">{t(lang, "earlierSignedBoth")}</p>
      )}
      {deal.balance !== null && (
        <p className="m-0 mb-3 flex items-baseline justify-between gap-3 rounded-xl bg-bank/[0.08] px-4 py-3 text-[15px] text-ink-soft">
          <span>{t(lang, "left")}</span>
          <strong className="poster text-[28px] font-normal tabular-nums text-bank">{inr(deal.balance)}</strong>
        </p>
      )}
      {rows.length === 0 ? (
        <p className="m-0 text-ink-soft">{t(lang, "noPayments")}</p>
      ) : (
        <ul className="m-0 list-none p-0">
          {rows.map((p) => {
            const shownRunning = running;
            running -= p.amount;
            return (
              <li key={p.id} className="flex items-center gap-3 border-b border-dashed border-rule py-3 last:border-b-0">
                <span aria-hidden="true" className={cx("grid h-[22px] w-[22px] flex-none place-items-center rounded-full", p.confirmed_by_lender ? "bg-ink text-paper" : "border-2 border-rule bg-card")}>
                  {p.confirmed_by_lender && <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l5 5L19 7" /></svg>}
                </span>
                <span className="min-w-0 flex-1 text-[14px]">
                  <span className="tabular-nums">{p.date_text}</span>
                  <span className="block text-[12px] text-ink-soft">
                    {p.confirmed_by_lender ? t(lang, "lenderStamp") : t(lang, "byYou")} · {inr(shownRunning)}
                  </span>
                </span>
                <b className="poster text-[20px] font-normal tabular-nums">{inr(p.amount)}</b>
                <span className="sr-only">{t(lang, "paid")}</span>
              </li>
            );
          })}
        </ul>
      )}
      <div className="mt-4 flex flex-wrap gap-2 border-t border-rule pt-4">
        <button type="button" className="btn-primary disabled:cursor-not-allowed disabled:opacity-50" disabled={locked} onClick={() => onAskBalance(deal)}>{t(lang, "askBalance")}</button>
        {deal.receipt && (
          <button type="button" className="btn-quiet disabled:cursor-not-allowed disabled:opacity-50" disabled={locked} onClick={() => onPlay(deal)}>{t(lang, "playReceipt")}</button>
        )}
        {deal.receipt?.status === "borrower_only" && onNewQr && (
          <button type="button" className="btn-quiet disabled:cursor-not-allowed disabled:opacity-50" disabled={locked} onClick={() => onNewQr(deal)}>{t(lang, "newQr")}</button>
        )}
      </div>
    </article>
  );
}

export function DealsScreen({ data, lang, reply, onAskBalance, onPlay, onNewQr }) {
  return (
    <section aria-labelledby="deals-title">
      <h2 id="deals-title" className="poster mb-4 mt-6 flex items-baseline text-[38px]">
        {t(lang, "myDeals")}<span aria-hidden="true" className="stop" />
      </h2>
      {reply}
      {data && <RecordPanel record={data.record} lang={lang} deals={data.deals} />}
      <div className="grid gap-4">
        {data?.deals.map((deal) => (
          <DealPage key={deal.id} deal={deal} lang={lang} onAskBalance={onAskBalance} onPlay={onPlay} onNewQr={onNewQr} />
        ))}
      </div>
    </section>
  );
}
