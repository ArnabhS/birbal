// Earbud control on screen: a small chip on the live screen (turn on / resume), and the
// settings block inside Details (state, last key received, learn the two gestures).

import { useState } from "react";

import { t } from "../lib/i18n.js";
import { cx } from "../lib/text.js";

/** One line above the deal: tap to turn on, shows it is on, or offers Resume. Hidden when the
 *  browser can't do it. A person who never turns it on only ever sees the quiet "off" line. */
export function EarbudChip({ lang, earbud, onEnable }) {
  if (!earbud.supported) return null;
  const { state, reason } = earbud;
  const on = state === "armed";
  const needsTap = state === "degraded" || (state === "off" && reason === "blocked");
  const text = on ? t(lang, "earbudOn")
    : state === "degraded" ? t(lang, "earbudPaused")
      : state === "off" && reason === "blocked" ? t(lang, "earbudBlocked")
        : t(lang, "earbudOff");
  return (
    <div className="mt-2 flex">
      <button
        type="button"
        onClick={on ? undefined : onEnable}
        disabled={on || state === "arming"}
        aria-live="polite"
        className={cx(
          "inline-flex min-h-[34px] max-w-full items-center gap-1.5 whitespace-nowrap rounded-full border px-3 text-left text-[11px] font-semibold leading-none shadow-soft",
          on ? "border-bank/40 bg-bank/10 text-ink"
            : needsTap ? "border-haldi bg-haldi/30 text-ink"
              : "border-rule bg-card text-ink-soft hover:border-ink/30 hover:text-ink",
        )}
      >
        <span aria-hidden="true" className={cx("h-2 w-2 flex-none rounded-full", on ? "bg-bank" : needsTap ? "bg-sindoor" : "bg-ink/30")} />
        <span className="truncate">{text}</span>
      </button>
    </div>
  );
}

/** The Details block: on/off, the last key the earbuds sent, and Learn for the two gestures. */
export function EarbudSettings({ lang, earbud, controller, onEnable, onDisable }) {
  const [learning, setLearning] = useState(null); // "start" | "confirm" | null
  const [message, setMessage] = useState(null);
  const { state, supported, lastKey, mapping } = earbud;
  const armed = state === "armed";

  const learn = async (which) => {
    setMessage(null);
    setLearning(which);
    const found = await controller.learnKey();
    setLearning(null);
    if (!found.ok) {
      const key = { timeout: "earbudTimeout", single: "earbudSingle", unknown: "earbudUnknownKey" }[found.reason];
      setMessage(t("en", key));
      return;
    }
    const next = { ...controller.mapping, [which]: found.key };
    if (next.start === next.confirm) {
      setMessage(t("en", "earbudSame"));
      return;
    }
    controller.setMapping(next);
    setMessage(`${t("en", "earbudLearned")}: ${found.key}`);
  };

  const ago = lastKey ? `${Math.max(0, Math.round((Date.now() - lastKey.at) / 1000))} s` : null;
  return (
    <div className="mt-4 border-t border-rule pt-3">
      <div className="flex items-center justify-between gap-3">
        <h3 className="label m-0">{t("en", "earbudTitle")}</h3>
        {supported ? (
          armed ? (
            <button type="button" className="btn-quiet" onClick={onDisable}>{t("en", "earbudDisable")}</button>
          ) : (
            <button type="button" className="btn-primary" disabled={state === "arming"} onClick={onEnable}>
              {state === "degraded" ? t("en", "earbudResume") : t("en", "earbudEnable")}
            </button>
          )
        ) : (
          <span className="text-sm text-ink-soft">{t("en", "earbudUnsupported")}</span>
        )}
      </div>
      {supported && (
        <>
          <dl className="m-0 mt-2 text-sm">
            <div className="grid grid-cols-[7.5rem_1fr] gap-2 py-1.5">
              <dt className="label self-center">{t("en", "earbudTitle")}</dt>
              <dd className="m-0 font-semibold">
                {t("en", state === "armed" ? "earbudStateOn" : state === "degraded" ? "earbudStatePaused" : "earbudStateOff")}
              </dd>
            </div>
            <div className="grid grid-cols-[7.5rem_1fr] gap-2 py-1.5">
              <dt className="label self-center">{t("en", "earbudMapping")}</dt>
              <dd className="m-0 font-mono text-[13px]">{mapping.start} / {mapping.confirm}</dd>
            </div>
            <div className="grid grid-cols-[7.5rem_1fr] gap-2 py-1.5">
              <dt className="label self-center">{t("en", "earbudLastKey")}</dt>
              <dd className="m-0 font-mono text-[13px]">{lastKey ? `${lastKey.key} · ${ago}` : t("en", "earbudNoKey")}</dd>
            </div>
          </dl>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" className="btn-quiet" disabled={!armed || !!learning} onClick={() => learn("start")}>
              {learning === "start" ? t("en", "earbudLearnNowStart") : t("en", "earbudLearnStart")}
            </button>
            <button type="button" className="btn-quiet" disabled={!armed || !!learning} onClick={() => learn("confirm")}>
              {learning === "confirm" ? t("en", "earbudLearnNowConfirm") : t("en", "earbudLearnConfirm")}
            </button>
            <button type="button" className="btn-quiet" disabled={!!learning}
              onClick={() => { controller.resetMapping(); setMessage(null); }}>
              {t("en", "earbudReset")}
            </button>
          </div>
          {message && <p role="status" className="m-0 mt-2 text-sm">{message}</p>}
          <p className="m-0 mt-2 text-sm text-ink-soft">{t("en", "earbudNote")}</p>
        </>
      )}
    </div>
  );
}
