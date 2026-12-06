// Text helpers shared by components.

const DIGITS = { "०": 0, "१": 1, "२": 2, "३": 3, "४": 4, "५": 5, "६": 6, "७": 7, "८": 8, "९": 9,
  "০": 0, "১": 1, "২": 2, "৩": 3, "৪": 4, "৫": 5, "৬": 6, "৭": 7, "৮": 8, "৯": 9 };

// Mirror of backend/parser/text.py normalize(), per word, for underlining money words.
export function normWord(word) {
  let w = word.normalize("NFC").replace(/[०-९০-৯]/g, (d) => DIGITS[d]).toLowerCase();
  w = w.normalize("NFD").replace(/[̀-ͯ]/g, "").normalize("NFC");
  w = w.replace(/़|়/g, "").replace(/ँ/g, "ं");
  w = w.replace(/(\d),(?=\d)/g, "$1");
  // Keep combining marks (\p{M}): Devanagari and Bengali vowel signs end many words.
  return w.replace(/^[^\p{L}\p{M}\p{N}₹%]+|[^\p{L}\p{M}\p{N}₹%]+$/gu, "");
}

/** 840 -> "840 ms", 1530 -> "1.5 s" */
export const duration = (ms) => (ms < 1000 ? `${Math.max(1, Math.round(ms))} ms` : `${(ms / 1000).toFixed(1)} s`);

// Loan words in Tier 1 languages, spelled without the nukta dot (backend agent.LOAN_WORDS).
const LOAN_WORDS = new Set(["loan", "karz", "karza", "qarz", "qarza", "कर्ज", "ऋण", "लोन", "ঋণ", "লোন", "কর্জ"]);

/** Mirror of the backend's is_loan_kind: no kind, or any word of it is a loan word. */
export function isLoanKind(kind) {
  const words = String(kind ?? "").normalize("NFC").toLowerCase().replace(/[\u093C\u09BC]/g, "")
    .split(/[^\p{L}\p{M}\p{N}_]+/u).filter(Boolean);
  return words.length === 0 || words.some((w) => LOAN_WORDS.has(w));
}

/** A term's value shown by its unit, with Indian digit grouping. Money in another
 *  currency shows its code and Western grouping: "USD 1,000,000". */
export function termValue(value, unit, currency) {
  if (unit === "text" || typeof value !== "number") return String(value);
  // Whole rupees for money; other units keep their decimals.
  if (unit === "rupees") return "₹" + Math.round(value).toLocaleString("en-IN");
  if (unit === "money") {
    return `${currency || ""} ${value.toLocaleString("en-US", { maximumFractionDigits: 2 })}`.trim();
  }
  const n = Number.isInteger(value) ? value.toLocaleString("en-IN") : String(Math.round(value * 100) / 100);
  return unit === "percent" ? `${n}%` : n;
}

export const inr = (n) => "₹" + Math.round(n).toLocaleString("en-IN");

export function formatPct(x) {
  if (x >= 10) return Math.round(x).toLocaleString("en-IN");
  return String(Math.round(x * 10) / 10);
}

// Tiny className joiner.
export const cx = (...parts) => parts.filter(Boolean).join(" ");

export function storageGet(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

export function storageSet(key, value) {
  try { localStorage.setItem(key, value); } catch { /* private mode */ }
}

// An anonymous id per browser, used only so Wispr tokens map to one consistent
// client. (Deals are tied to a separate server-issued HttpOnly cookie.)
export function wisprClientId() {
  let id = storageGet("birbal.client");
  if (!id) {
    const bytes = crypto.getRandomValues(new Uint8Array(12));
    id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    storageSet("birbal.client", id);
  }
  return id;
}
