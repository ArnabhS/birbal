// The other side's signing page, opened on their own phone from the QR on the borrower's
// screen (/sign/<token>). No login, no keys: it shows the terms, reads them aloud with
// the phone's own voice, and posts a yes or a no. The token in the address works once,
// for 2 minutes; the server checks everything again.

import { StrictMode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Square, Volume2 } from "lucide-react";

import "./index.css";
import { languageInfo, t } from "./lib/i18n.js";
import { canSpeak, speak, stopSpeaking } from "./lib/speech.js";
import { cx } from "./lib/text.js";

const PAGE_LANGS = ["hi-Latn", "hi", "en", "bn"];
const PHONE = /^\+?[0-9]{10,13}$/;
const NAME_MAX = 40;

function tokenFromPath() {
  const m = window.location.pathname.match(/^\/sign\/([A-Za-z0-9_-]{16,64})\/?$/);
  return m ? m[1] : null;
}

const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

/** A refused request, as a page state: each reason has its own message. */
function stateFor(status, error) {
  if (status === 410) return "expired";
  if (status === 409) {
    if (error === "already answered") return "answered";
    if (error === "superseded") return "superseded";
    return "mismatch"; // "fingerprint mismatch"
  }
  if (status === 403 && error === "same browser") return "samebrowser";
  if (status === 429) return "busy";
  return "offline";
}

function LanguagePicker({ lang, onPick }) {
  return (
    <div role="group" aria-label={t(lang, "signLanguage")} className="mt-3 grid grid-cols-4 gap-1.5">
      {PAGE_LANGS.map((code) => (
        <button key={code} type="button" lang={code}
          aria-pressed={code === lang} onClick={() => onPick(code)}
          className={cx("min-h-tap rounded-full border border-ink/20 px-1 text-sm font-semibold transition",
            code === lang ? "bg-ink text-paper" : "bg-card text-ink")}>
          {languageInfo(code).label}
        </button>
      ))}
    </div>
  );
}

function Notice({ title, body }) {
  return (
    <section role="status" className="mt-6 rounded-2xl border border-haldi/70 bg-haldi/20 p-5 shadow-float">
      <p className="poster m-0 text-[30px] leading-[1.05]">{title}</p>
      {body && <p className="m-0 mt-2 text-lg">{body}</p>}
    </section>
  );
}

function Done({ lang, yes }) {
  return (
    <section role="status" className="pinned mt-6 px-4 pb-5 pt-4">
      <span className={cx("stamp text-xl motion-safe:animate-stamp-in", !yes && "border-sindoor text-sindoor")}>
        {yes ? t(lang, "signedBoth") : t(lang, "signNo")}
      </span>
      <p className="poster m-0 mt-4 text-[30px] leading-[1.05]">{t(lang, yes ? "signDoneYes" : "signDoneNo")}</p>
      <p className="m-0 mt-2 text-lg">{t(lang, yes ? "signDoneYesNote" : "signDoneNoNote")}</p>
    </section>
  );
}

function SignPage() {
  const token = useRef(tokenFromPath()).current;
  const [lang, setLang] = useState("hi-Latn"); // the page's language and the terms' reading
  const [view, setView] = useState(null); // { version, fingerprint, kind, readback, lang, expires_in }
  const [state, setState] = useState(token ? "loading" : "nolink");
  const [left, setLeft] = useState(null); // seconds until the link closes
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [fieldError, setFieldError] = useState(null); // "name" | "phone"
  const [reading, setReading] = useState(false);
  const nameRef = useRef(null);
  const phoneRef = useRef(null);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dataset.script = lang === "hi-Latn" || lang === "en" ? "latin" : "indic";
  }, [lang]);

  const load = async (pick) => {
    try {
      const query = pick ? `?lang=${encodeURIComponent(pick)}` : "";
      const res = await fetch(`/api/sign/${token}${query}`, { cache: "no-store" });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setState(stateFor(res.status, data.error));
        return;
      }
      setView(data);
      if (PAGE_LANGS.includes(data.lang)) setLang(data.lang);
      setLeft(data.expires_in);
      setState((s) => (s === "loading" ? "ready" : s));
    } catch {
      setState("offline");
    }
  };

  useEffect(() => {
    if (token) load("");
    return () => stopSpeaking();
  }, []);

  // The link closes 2 minutes after the QR was made; count down so nobody types in vain.
  const open = state === "ready" || state === "sending";
  useEffect(() => {
    if (!open || left === null) return undefined;
    if (left <= 0) {
      if (state === "ready") setState("expired");
      return undefined;
    }
    const timer = setTimeout(() => setLeft((s) => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [open, left, state]);

  const pickLanguage = (code) => {
    stopSpeaking();
    setReading(false);
    setLang(code);
    if (state === "ready") load(code);
  };

  const listen = () => {
    if (reading) {
      stopSpeaking();
      setReading(false);
      return;
    }
    setReading(true);
    speak(view.readback, languageInfo(lang).locale, { rate: 0.95, onEnd: () => setReading(false) });
  };

  // A name is needed to say yes; saying no needs none (a name given is still checked).
  const answer = async (yes) => {
    const cleanName = name.replace(/\s+/g, " ").trim();
    const cleanPhone = phone.replace(/[\s-]/g, "");
    if ((yes && !cleanName) || cleanName.length > NAME_MAX) {
      setFieldError("name");
      nameRef.current?.focus();
      return;
    }
    if (cleanPhone && !PHONE.test(cleanPhone)) {
      setFieldError("phone");
      phoneRef.current?.focus();
      return;
    }
    setFieldError(null);
    stopSpeaking();
    setState("sending");
    try {
      const res = await fetch(`/api/sign/${token}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        // `lang`: the language the terms were read in here, so the agreement can show both.
        body: JSON.stringify({ fingerprint: view.fingerprint, answer: yes ? "yes" : "no", name: cleanName, phone: cleanPhone,
          lang: view.lang }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setState(data.status === "signed_both" ? "signed" : "refused");
      } else if (res.status === 400 && (data.error === "bad name" || data.error === "bad phone")) {
        setFieldError(data.error === "bad phone" ? "phone" : "name");
        setState("ready");
      } else {
        setState(stateFor(res.status, data.error));
      }
    } catch {
      setState("offline");
    }
  };

  const ended = {
    nolink: [t(lang, "signNoLink"), t(lang, "signAskNew")],
    expired: [t(lang, "signExpired"), t(lang, "signAskNew")],
    superseded: [t(lang, "signSuperseded"), t(lang, "signAskNew")],
    mismatch: [t(lang, "signMismatch"), t(lang, "signAskNew")],
    answered: [t(lang, "signAnswered"), null],
    samebrowser: [t(lang, "signSameBrowser"), t(lang, "signSameBrowserBody")],
  }[state];

  return (
    <main className="mx-auto max-w-column px-4 pb-12 pt-5">
      <header>
        <p className="poster m-0 flex items-baseline text-[34px]">Birbal<span aria-hidden="true" className="stop" /></p>
        <LanguagePicker lang={lang} onPick={pickLanguage} />
      </header>

      <h1 className="label m-0 mt-5 font-mono font-semibold">{t(lang, "signKicker")}</h1>
      {(open || state === "loading") && <h2 className="poster m-0 mt-1 text-[44px]">{t(lang, "signTitle")}</h2>}

      {state === "loading" && <p role="status" className="mt-6 font-serif text-xl italic">{t(lang, "signLoading")}</p>}
      {ended && <Notice title={ended[0]} body={ended[1]} />}
      {state === "busy" && <Notice title={t(lang, "signBusy")} />}
      {state === "offline" && (
        <>
          <Notice title={t(lang, "signOffline")} />
          <button type="button" className="btn-primary mt-4 w-full" onClick={() => { setState("loading"); load(lang); }}>
            {t(lang, "signTryAgain")}
          </button>
        </>
      )}
      {(state === "signed" || state === "refused") && <Done lang={lang} yes={state === "signed"} />}

      {open && view && (
        <>
          <p className="m-0 mt-2 font-serif text-lg italic leading-snug text-ink-soft">{t(lang, "signIntro")}</p>
          <section className="pinned mt-4 px-4 pb-4 pt-3">
            <div className="mb-3 flex items-baseline justify-between gap-2 border-b-[3px] border-double border-ink pb-1.5">
              <span className="label text-ink">{t(lang, "signAgreed")}</span>
              <span className="label tabular-nums normal-case tracking-[0.06em]">
                {t(lang, "version")} {view.version} · {view.fingerprint.slice(0, 8)}
              </span>
            </div>
            <p className="m-0 font-serif text-[24px] italic leading-[1.2]">{view.readback}</p>
            {canSpeak() && (
              <button type="button" className="btn-quiet mt-4" onClick={listen} aria-pressed={reading}>
                {reading ? <Square size={18} aria-hidden="true" /> : <Volume2 size={20} aria-hidden="true" />}
                {t(lang, "signListen")}
              </button>
            )}
          </section>
          <p className="m-0 mt-3 text-base">{t(lang, "signRecord")}</p>

          <form className="mt-5 grid gap-4" noValidate onSubmit={(e) => { e.preventDefault(); answer(true); }}>
            <label className="grid gap-1.5">
              <span className="font-semibold">{t(lang, "signName")}</span>
              <input ref={nameRef} type="text" autoComplete="given-name" maxLength={NAME_MAX} value={name}
                onChange={(e) => setName(e.target.value)} aria-invalid={fieldError === "name"}
                aria-describedby={fieldError === "name" ? "name-error stored-hint" : "stored-hint"}
                className="min-h-tap rounded-xl border border-rule bg-white px-3 text-lg focus:border-ink text-ink" />
              {fieldError === "name" && <span id="name-error" role="alert" className="text-sindoor">{t(lang, "signBadName")}</span>}
            </label>
            <label className="grid gap-1.5">
              <span className="font-semibold">{t(lang, "signPhone")}</span>
              <input ref={phoneRef} type="tel" inputMode="tel" autoComplete="tel" maxLength={20} value={phone}
                onChange={(e) => setPhone(e.target.value)} aria-invalid={fieldError === "phone"}
                aria-describedby={fieldError === "phone" ? "phone-error stored-hint" : "stored-hint"}
                className="min-h-tap rounded-xl border border-rule bg-white px-3 text-lg focus:border-ink tabular-nums text-ink" />
              {fieldError === "phone" && <span id="phone-error" role="alert" className="text-sindoor">{t(lang, "signBadPhone")}</span>}
            </label>
            {/* Both the name and the number are kept: say so under both. */}
            <p id="stored-hint" className="m-0 -mt-2 text-sm text-ink-soft">{t(lang, "signStoredHint")}</p>
            <div className="mt-1 grid gap-3">
              <button type="submit" className="btn-primary min-h-[56px] w-full text-lg" disabled={state === "sending"}>
                {state === "sending" ? t(lang, "signSending") : t(lang, "signYes")}
              </button>
              <button type="button" className="btn-quiet w-full text-lg" disabled={state === "sending"} onClick={() => answer(false)}>
                {t(lang, "signNo")}
              </button>
            </div>
          </form>
          {left !== null && (
            <p className="label m-0 mt-4 text-center normal-case tracking-[0.06em] tabular-nums">
              {t(lang, "signExpiresIn").replace("{time}", clock(Math.max(0, left)))}
            </p>
          )}
        </>
      )}
    </main>
  );
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <SignPage />
  </StrictMode>,
);
