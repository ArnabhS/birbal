// "Call my phone": Birbal rings the user's phone and whispers there. While a call is on,
// the screen only watches it (the call owns the deal), so controls read CallLock.

import { createContext, useState } from "react";

import { t } from "../lib/i18n.js";
import { storageGet, storageSet } from "../lib/text.js";

/** True while a phone call is on: every control that changes or saves the deal is disabled. */
export const CallLock = createContext(false);

const REASON_KEYS = {
  "turned off": "callOff",
  "key not set": "callKeyNotSet",
  "voice key not set": "callVoiceKeyNotSet",
  "no allowed numbers": "callNoNumbers",
  "needs public https address": "callNeedsHttps",
};

const ERROR_KEYS = {
  "daily minutes used": "callErrMinutes",
  "daily calls used": "callErrCalls",
  "try again later": "callErrLater",
  "call failed": "callErrFailed",
  "number not allowed": "callErrNumber",
  "call already on": "callErrOn",
  "no owner": "callErrOwner",
};

/** The server's English error as words in the chosen language, with a generic fallback. */
export const errorText = (lang, error) => t(lang, ERROR_KEYS[error] || "callNotConnected");

export const reasonText = (lang, reason) => t(lang, REASON_KEYS[reason] || "callOff");

/** `phone`: config.phone ({enabled, reason}). `callState`: "idle" | "calling" | "on".
 *  `note`: "not_connected" or {error} from the server, shown on the status line. `onCall(number)`
 *  places the call. */
export function CallPhone({ lang, phone, callState, note = null, onCall, id = "call-phone" }) {
  const [number, setNumber] = useState(() => storageGet("birbal.phone") || "+91");
  const enabled = !!phone?.enabled;
  const busy = callState !== "idle";
  let status = "";
  if (!enabled) status = reasonText(lang, phone?.reason);
  else if (callState === "calling") status = t(lang, "callCalling");
  else if (callState === "on") status = t(lang, "callOn");
  else if (note === "not_connected") status = t(lang, "callNotConnected");
  else if (note?.error) status = errorText(lang, note.error);

  const submit = (e) => {
    e.preventDefault();
    const value = number.trim();
    if (!enabled || busy || value.length < 4) return;
    storageSet("birbal.phone", value);
    onCall(value);
  };

  return (
    <form onSubmit={submit} className="grid gap-1.5">
      <label htmlFor={id} className="label text-ink">{t(lang, "callPhoneLabel")}</label>
      <input id={id} type="tel" inputMode="tel" autoComplete="tel" value={number} maxLength={20}
        onChange={(e) => setNumber(e.target.value)} disabled={!enabled || busy}
        className="min-h-tap w-full rounded-full border-[1.5px] border-ink bg-white px-4 font-body text-base text-ink disabled:opacity-60" />
      <button type="submit" disabled={!enabled || busy} className="btn-primary min-h-[48px] w-full disabled:cursor-not-allowed disabled:border-ink-soft disabled:bg-grid disabled:text-ink">
        {t(lang, "callMe")}
        {lang !== "en" && <small className="ml-2 font-body text-xs font-normal normal-case tracking-normal opacity-80">{t("en", "callMe")}</small>}
      </button>
      {status && <p role="status" className={"m-0 font-serif text-base italic leading-snug " + (enabled && !note ? "text-ink" : "text-ink-soft")}>{status}</p>}
    </form>
  );
}
