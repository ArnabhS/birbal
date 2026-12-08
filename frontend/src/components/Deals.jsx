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
    <div className="grid content-start rounded-xl bg-paper/80 px-3 py-2.5">
      <span className="poster text-[24px] tabular-nums">{value}</span>
      <span className="mt-1 text-[12px] font-semibold leading-tight text-ink-soft">{label}</span>
    </div>
  );
}

export function RecordPanel({ record, lang }) {
  const onTime = record.on_time_rate === null ? "—" : `${record.on_time_rate}%`;
  return (
    <section aria-labelledby="record-title" className="pinned mb-5 p-4">
      <h3 id="record-title" className="label m-0 mb-3 flex items-center gap-2 text-ink"><span aria-hidden="true" className="h-2 w-2 rounded-full bg-bank" />{t(lang, "record")}</h3>
      <div className="grid grid-cols-3 gap-2.5">
        <Stat label={t(lang, "receipts")} value={String(record.receipts)} />
        <Stat label={t(lang, "paymentsMade")} value={String(record.payments)} />
        <Stat label={t(lang, "lenderConfirmed")} value={`${record.lender_confirmed}/${record.payments}`} />
        <Stat label={t(lang, "onTime")} value={onTime} />
        <Stat label={t(lang, "totalRepaid")} value={inr(record.total_repaid)} />
      </div>
      {/* Never a credit score. Stored on our server for this browser only; never shared with banks. */}
      <p className="m-0 mt-3.5 font-serif text-[16px] italic text-ink-soft">{t(lang, "recordNote")}</p>
    </section>
  );
}

export function DealPage({ deal, lang, onAskBalance, onPlay, onNewQr }) {
  const locked = useContext(CallLock);
  const status = SIGN_STATUS[deal.receipt?.status];
  const rows = deal.payments.slice().reverse();
  let running = deal.paid;
  return (
    <article className="pinned p-5">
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
        <table className="w-full border-collapse text-[14px]">
          <tbody>
            {rows.map((p) => {
              const shownRunning = running;
              running -= p.amount;
              return (
                <tr key={p.id} className="border-b border-rule/70 last:border-b-0">
                  <td className="py-2.5 pr-1 tabular-nums text-ink-soft">{p.date_text}</td>
                  <td className="px-1 py-2.5">{t(lang, "paid")}</td>
                  <td className="px-1 py-2.5 text-right font-semibold tabular-nums">{inr(p.amount)}</td>
                  <td className="px-1 py-2.5 text-right tabular-nums text-ink-soft">{inr(shownRunning)}</td>
                  <td className="py-2.5 pl-1 text-right">
                    {p.confirmed_by_lender ? (
                      <span className="inline-block rounded-full bg-bank/10 px-2.5 py-0.5 text-[12px] font-semibold text-bank">
                        {t(lang, "lenderStamp")}
                      </span>
                    ) : (
                      <span className="text-[12px] text-ink-soft">{t(lang, "byYou")}</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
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
      {data && <RecordPanel record={data.record} lang={lang} />}
      <div className="grid gap-4">
        {data?.deals.map((deal) => (
          <DealPage key={deal.id} deal={deal} lang={lang} onAskBalance={onAskBalance} onPlay={onPlay} onNewQr={onNewQr} />
        ))}
      </div>
    </section>
  );
}
