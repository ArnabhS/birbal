// Rendering helpers: transcript with highlighted money words, the whisper card.

import { t } from "./i18n.js";

const DIGITS = { "०": 0, "१": 1, "२": 2, "३": 3, "४": 4, "५": 5, "६": 6, "७": 7, "८": 8, "९": 9,
  "০": 0, "১": 1, "২": 2, "৩": 3, "৪": 4, "৫": 5, "৬": 6, "৭": 7, "৮": 8, "৯": 9 };

// Mirror of backend/parser/text.py normalize(), per word.
export function normWord(word) {
  let w = word.normalize("NFC").replace(/[०-९০-৯]/g, (d) => DIGITS[d]).toLowerCase();
  w = w.normalize("NFD").replace(/[\u0300-\u036f]/g, "").normalize("NFC");
  w = w.replace(/\u093c|\u09bc/g, "").replace(/\u0901/g, "\u0902");
  w = w.replace(/(\d),(?=\d)/g, "$1");
  // Keep combining marks (\p{M}): Devanagari and Bengali vowel signs end many words.
  return w.replace(/^[^\p{L}\p{M}\p{N}₹%]+|[^\p{L}\p{M}\p{N}₹%]+$/gu, "");
}

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

/** A line of transcript with money words underlined. Never uses innerHTML. */
export function transcriptLine(text, highlights, { interim = false, speakerLabel = "" } = {}) {
  const marks = new Set(highlights || []);
  const line = el("p", { class: interim ? "line interim" : "line" });
  if (speakerLabel) line.append(el("span", { class: "speaker" }, `${speakerLabel}: `));
  for (const part of text.split(/(\s+)/)) {
    if (!part.trim()) {
      line.append(part);
      continue;
    }
    const n = normWord(part);
    const hit = n && (marks.has(n) || (n.includes("%") && marks.has(n.replace("%", ""))));
    line.append(hit ? el("mark", { class: "money" }, part) : part);
  }
  return line;
}

function bar(label, value, max, tone) {
  const pct = Math.max(2, Math.min(100, (value / max) * 100));
  return el("div", { class: `bar bar-${tone}` },
    el("span", { class: "bar-label" }, label),
    el("span", { class: "bar-track" },
      el("span", { class: "bar-fill", style: `width:${pct}%` })),
    el("span", { class: "bar-value num" }, `${formatPct(value)}%`),
  );
}

function formatPct(x) {
  if (x >= 10) return Math.round(x).toLocaleString("en-IN");
  return String(Math.round(x * 10) / 10);
}

/** The whisper card for a whisper or question from the server. */
export function whisperCard(w, uiLang) {
  const isQuestion = w.type === "question";
  const card = el("section", {
    class: `whisper ${isQuestion ? "whisper-ask" : ""}`,
    "aria-live": "assertive",
    "aria-atomic": "true",
  });
  if (w.heard) {
    card.append(el("p", { class: "heard" },
      el("span", { class: "heard-label" }, `${t(uiLang, "heard")}: `),
      el("q", {}, w.heard)));
  }
  card.append(el("p", { class: isQuestion ? "ask-text" : "headline num" }, w.headline));
  if (w.bars) {
    const max = Math.max(w.bars.their, w.bars.bank);
    card.append(el("div", { class: "bars" },
      bar(t(uiLang, "theirRate"), w.bars.their, max, "their"),
      bar(t(uiLang, "bankRate"), w.bars.bank, max, "bank")));
  }
  if (w.lines?.length) {
    card.append(el("ul", { class: "facts" }, w.lines.map((l) => el("li", {}, l))));
  }
  if (w.say) {
    card.append(el("p", { class: "say" }, w.say));
  }
  return card;
}

// --- deal memory cards -----------------------------------------------------------------

const INR = (n) => "₹" + Math.round(n).toLocaleString("en-IN");

function stamp(label, done, tapLabel, onTap) {
  if (done) return el("span", { class: "stamp stamped", role: "img", "aria-label": label }, label);
  const slot = el("span", { class: "stamp-slot" });
  if (onTap) {
    const b = el("button", { class: "btn btn-quiet btn-small", type: "button" }, tapLabel);
    b.addEventListener("click", onTap);
    slot.append(b);
  }
  return slot;
}

/**
 * A receipt as a stamped passbook entry. `r` is either a draft being confirmed
 * ({terms, readback, lender, user}) or a saved receipt from the server.
 */
export function receiptCard(r, uiLang, { saved = false, onTap, onPlay } = {}) {
  const card = el("section", { class: `receipt ${saved ? "receipt-saved" : ""}`, "aria-live": "polite" });
  card.append(el("div", { class: "receipt-head" },
    el("span", { class: "receipt-title" }, t(uiLang, "receipt")),
    saved ? el("span", { class: "receipt-date num" }, r.date_text) : null));
  card.append(el("p", { class: "receipt-terms" }, r.readback));
  const lenderDone = saved || r.lender;
  const userDone = saved || r.user;
  card.append(el("div", { class: "stamps" },
    stamp(t(uiLang, "lenderYes"), lenderDone, t(uiLang, "tapLender"), onTap && (() => onTap("lender"))),
    stamp(t(uiLang, "youYes"), userDone, t(uiLang, "tapYou"), onTap && (() => onTap("user")))));
  if (saved) {
    card.append(el("p", { class: "fingerprint" },
      `${t(uiLang, "fingerprint")}: `, el("code", {}, r.fingerprint_short),
      r.version > 1 ? ` · ${t(uiLang, "version")} ${r.version}` : ""));
    const actions = el("div", { class: "receipt-actions" });
    actions.append(el("a", {
      class: "btn btn-primary", href: r.whatsapp_url, target: "_blank", rel: "noopener",
    }, t(uiLang, "sendToLender")));
    if (onPlay) {
      const play = el("button", { class: "btn btn-quiet", type: "button" }, t(uiLang, "playReceipt"));
      play.addEventListener("click", onPlay);
      actions.append(play);
    }
    card.append(actions);
  }
  return card;
}

/** Cards for deal-memory replies: balance, mismatch, payment, receipt events. */
export function memoryCard(w, uiLang, handlers = {}) {
  if (w.event === "receipt_readback" || w.event === "receipt_confirm") {
    const card = receiptCard(w.receipt, uiLang, { onTap: handlers.onTap });
    if (w.lines?.length) card.prepend(el("p", { class: "receipt-note" }, w.lines[0]));
    return card;
  }
  if (w.event === "receipt_saved" || w.event === "play_receipt") {
    const card = receiptCard(w.receipt, uiLang, { saved: true, onPlay: handlers.onPlay });
    if (w.event === "receipt_saved") card.prepend(el("p", { class: "receipt-note" }, w.headline));
    return card;
  }
  if (w.event === "mismatch") {
    const unit = (v) => (w.unit === "rate" ? `${v}/100` : v);
    return el("section", { class: "whisper whisper-mismatch", "aria-live": "assertive" },
      el("div", { class: "versus" },
        el("div", { class: "side side-theirs" },
          el("span", { class: "side-label" }, t(uiLang, "theirs")),
          el("span", { class: "side-figure num" }, unit(w.theirs))),
        el("div", { class: "side side-yours" },
          el("span", { class: "side-label" }, t(uiLang, "yours")),
          el("span", { class: "side-figure num" }, unit(w.yours)))),
      el("p", { class: "mismatch-text" }, w.headline));
  }
  if (w.event === "balance") {
    return el("section", { class: "whisper whisper-balance", "aria-live": "assertive" },
      el("p", { class: "balance-figure num" }, w.figure),
      el("p", {}, w.headline));
  }
  const asking = w.event === "payment_logged";
  return el("section", { class: `whisper ${asking ? "whisper-ask" : ""}`, "aria-live": "assertive" },
    el("p", { class: asking ? "ask-text" : "memory-text" }, w.headline));
}

// --- My deals: the passbook ---------------------------------------------------------------

function statCell(label, value) {
  return el("div", { class: "stat" },
    el("span", { class: "stat-value num" }, value),
    el("span", { class: "stat-label" }, label));
}

export function recordPanel(record, uiLang) {
  const onTime = record.on_time_rate === null ? "—" : `${record.on_time_rate}%`;
  return el("section", { class: "record", "aria-labelledby": "record-title" },
    el("h3", { id: "record-title", class: "record-title" }, t(uiLang, "record")),
    el("div", { class: "stats" },
      statCell(t(uiLang, "receipts"), String(record.receipts)),
      statCell(t(uiLang, "paymentsMade"), String(record.payments)),
      statCell(t(uiLang, "lenderConfirmed"), `${record.lender_confirmed}/${record.payments}`),
      statCell(t(uiLang, "onTime"), onTime),
      statCell(t(uiLang, "totalRepaid"), INR(record.total_repaid))),
    el("p", { class: "hint record-note" }, t(uiLang, "recordNote")));
}

export function dealPage(deal, uiLang, { onAskBalance, onPlay } = {}) {
  const page = el("article", { class: "passbook" });
  page.append(el("header", { class: "passbook-head" },
    el("h3", { class: "passbook-name" }, deal.counterparty || "—"),
    el("span", { class: "passbook-date num" }, deal.date_text)));
  if (deal.receipt) page.append(el("p", { class: "passbook-terms" }, deal.receipt.readback));
  if (deal.balance !== null) {
    page.append(el("p", { class: "passbook-balance" },
      el("span", {}, `${t(uiLang, "left")}: `),
      el("strong", { class: "num" }, INR(deal.balance))));
  }
  const rows = deal.payments.slice().reverse();
  if (!rows.length) {
    page.append(el("p", { class: "hint" }, t(uiLang, "noPayments")));
  } else {
    let running = deal.paid;
    page.append(el("table", { class: "ledger" },
      el("tbody", {}, rows.map((p) => {
        const row = el("tr", {},
          el("td", { class: "num" }, p.date_text),
          el("td", {}, t(uiLang, "paid")),
          el("td", { class: "num amount" }, INR(p.amount)),
          el("td", { class: "num running" }, INR(running)),
          el("td", {}, p.confirmed_by_lender
            ? el("span", { class: "mini-stamp" }, t(uiLang, "lenderStamp"))
            : el("span", { class: "by-you" }, t(uiLang, "byYou"))));
        running -= p.amount;
        return row;
      }))));
  }
  const actions = el("div", { class: "passbook-actions" });
  const ask = el("button", { class: "btn btn-primary", type: "button" }, t(uiLang, "askBalance"));
  ask.addEventListener("click", () => onAskBalance?.(deal));
  actions.append(ask);
  if (deal.receipt) {
    const play = el("button", { class: "btn btn-quiet", type: "button" }, t(uiLang, "playReceipt"));
    play.addEventListener("click", () => onPlay?.(deal));
    actions.append(play);
  }
  page.append(actions);
  return page;
}
