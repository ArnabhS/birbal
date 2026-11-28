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
