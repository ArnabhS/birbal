// My deals: "your repayment record" and a passbook page per deal.

import { t } from "../lib/i18n.js";
import { inr } from "../lib/text.js";

function Stat({ label, value }) {
  return (
    <div className="grid content-start">
      <span className="font-display text-xl font-bold tabular-nums">{value}</span>
      <span className="text-sm text-ink-soft">{label}</span>
    </div>
  );
}

export function RecordPanel({ record, lang }) {
  const onTime = record.on_time_rate === null ? "—" : `${record.on_time_rate}%`;
  return (
    <section aria-labelledby="record-title" className="mb-[18px] border border-rule bg-card px-4 py-3.5">
      <h3 id="record-title" className="m-0 mb-2.5 text-lg">{t(lang, "record")}</h3>
      <div className="grid grid-cols-3 gap-x-2.5 gap-y-3">
        <Stat label={t(lang, "receipts")} value={String(record.receipts)} />
        <Stat label={t(lang, "paymentsMade")} value={String(record.payments)} />
        <Stat label={t(lang, "lenderConfirmed")} value={`${record.lender_confirmed}/${record.payments}`} />
        <Stat label={t(lang, "onTime")} value={onTime} />
        <Stat label={t(lang, "totalRepaid")} value={inr(record.total_repaid)} />
      </div>
      {/* Never a credit score. Stored on our server for this browser only; never shared with banks. */}
      <p className="m-0 mt-2.5 text-sm text-ink-soft">{t(lang, "recordNote")}</p>
    </section>
  );
}

export function DealPage({ deal, lang, onAskBalance, onPlay }) {
  const rows = deal.payments.slice().reverse();
  let running = deal.paid;
  return (
    <article className="border border-t-4 border-rule border-t-ledger bg-card px-4 py-3.5">
      <header className="flex items-baseline justify-between gap-2">
        <h3 className="m-0 text-xl">{deal.counterparty || "—"}</h3>
        <span className="text-sm tabular-nums text-ink-soft">{deal.date_text}</span>
      </header>
      {deal.receipt && <p className="m-0 mb-2 mt-1">{deal.receipt.readback}</p>}
      {deal.balance !== null && (
        <p className="m-0 mb-1.5 text-lg">
          {t(lang, "left")}:{" "}
          <strong className="font-display text-xl font-extrabold tabular-nums text-bank">{inr(deal.balance)}</strong>
        </p>
      )}
      {rows.length === 0 ? (
        <p className="m-0 text-ink-soft">{t(lang, "noPayments")}</p>
      ) : (
        <table className="w-full border-collapse text-sm">
          <tbody>
            {rows.map((p) => {
              const shownRunning = running;
              running -= p.amount;
              return (
                <tr key={p.id} className="border-b border-rule">
                  <td className="py-2 pr-1 tabular-nums">{p.date_text}</td>
                  <td className="px-1 py-2">{t(lang, "paid")}</td>
                  <td className="px-1 py-2 text-right font-semibold tabular-nums">{inr(p.amount)}</td>
                  <td className="px-1 py-2 text-right tabular-nums text-ink-soft">{inr(shownRunning)}</td>
                  <td className="py-2 pl-1 text-right">
                    {p.confirmed_by_lender ? (
                      <span className="inline-block rotate-[-3deg] rounded-[3px] border-2 border-bank px-1.5 font-display text-xs font-semibold text-bank">
                        {t(lang, "lenderStamp")}
                      </span>
                    ) : (
                      <span className="text-xs text-ink-soft">{t(lang, "byYou")}</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className="btn-primary" onClick={() => onAskBalance(deal)}>{t(lang, "askBalance")}</button>
        {deal.receipt && (
          <button type="button" className="btn-quiet" onClick={() => onPlay(deal)}>{t(lang, "playReceipt")}</button>
        )}
      </div>
    </article>
  );
}

export function DealsScreen({ data, lang, reply, onAskBalance, onPlay }) {
  return (
    <section aria-labelledby="deals-title">
      <h2 id="deals-title" className="mb-3.5 mt-5 border-b-[3px] border-double border-ledger pb-1.5 text-xl">
        {t(lang, "myDeals")}
      </h2>
      {reply}
      {data && <RecordPanel record={data.record} lang={lang} />}
      <div className="grid gap-4">
        {data?.deals.map((deal) => (
          <DealPage key={deal.id} deal={deal} lang={lang} onAskBalance={onAskBalance} onPlay={onPlay} />
        ))}
      </div>
    </section>
  );
}
