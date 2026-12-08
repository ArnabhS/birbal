// The agreement page (/agreement/<share token>): one locked version of a deal, for both
// sides to keep. The borrower opens it from the receipt card; the other side gets the
// link on WhatsApp. Made to print: the browser's own "Save as PDF" joins Hindi and
// Bengali letters correctly. Every figure comes from the server's calculator; this page
// only formats them. A record of what both people agreed, never called a contract.

import { StrictMode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Download, Send } from "lucide-react";

import "./index.css";
import { AgreementArticle, PdfSheet, agreementPdf, pageLang, saveFile, shareFile } from "./components/AgreementDoc.jsx";
import { Device } from "./components/Device.jsx";
import { t } from "./lib/i18n.js";
import { cx } from "./lib/text.js";

function tokenFromPath() {
  const m = window.location.pathname.match(/^\/agreement\/([A-Za-z0-9_-]{16,64})\/?$/);
  return m ? m[1] : null;
}

function Notice({ title, body }) {
  return (
    <section role="status" className="mt-6 rounded-2xl border border-haldi/70 bg-haldi/20 p-5 shadow-float">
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
  // "Download PDF" from the signing page opens this page with #pdf: print once it has loaded.
  useEffect(() => {
    if (state === "ready" && window.location.hash === "#pdf") {
      window.history.replaceState(null, "", window.location.pathname);
      setTimeout(() => document.getElementById("agr-download")?.click(), 800);
    }
  }, [state]);

  // Download PDF and Send use the same file: this agreement, drawn at A4 width.
  const sheet = useRef(null);
  const [busy, setBusy] = useState(""); // "save" | "send" while the PDF is being made
  const makeFile = () => agreementPdf(sheet.current, data.version);
  const download = async () => {
    if (busy || !sheet.current) return;
    setBusy("save");
    try { saveFile(await makeFile()); } finally { setBusy(""); }
  };
  const send = async () => {
    if (busy || !sheet.current) return;
    setBusy("send");
    try { await shareFile(await makeFile(), `${data.readback}
${window.location.href}`); } finally { setBusy(""); }
  };

  const page = (framed) => (
    <div className={framed ? "app-bg h-full overflow-y-auto overscroll-contain pt-12 print:h-auto print:overflow-visible print:pt-0" : ""}>
    <main className="mx-auto max-w-[820px] px-4 pb-14 pt-5 print:max-w-none print:p-0">
      <header className={cx("flex items-center gap-3 print:hidden", state === "ready" ? "justify-end" : "justify-between")}>
        {state !== "ready" && <p className="poster m-0 flex items-baseline text-[30px]">Birbal<span aria-hidden="true" className="stop" /></p>}
        {state === "ready" && (
          <div className="flex w-full gap-2">
            <button type="button" className="btn-primary !min-h-[44px] flex-1 !px-3 text-[14px]" id="agr-download" disabled={!!busy} onClick={download}>
              <Download size={16} aria-hidden="true" />
              {busy === "save" ? "…" : lang === "en" ? "Download PDF" : "PDF"}
            </button>
            <button type="button" className="btn-quiet !min-h-[44px] flex-1 !px-3 text-[14px]" disabled={!!busy} onClick={send}>
              <Send size={16} aria-hidden="true" />
              {busy === "send" ? "…" : lang === "en" ? "Send PDF" : "PDF bhejiye"}
            </button>
          </div>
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
        <>
          <AgreementArticle data={data} />
          <PdfSheet data={data} sheetRef={sheet} />
        </>
      )}
    </main>
    </div>
  );
  return <div className="flex min-h-dvh items-center justify-center print:block"><Device>{page}</Device></div>;
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <AgreementPage />
  </StrictMode>,
);
