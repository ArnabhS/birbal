// Copies the web app's UI strings (frontend/src/lib/i18n.js) into the Android app's assets,
// so both apps say the same words. Run from the repo root: node android/scripts/sync_i18n.mjs
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const source = readFileSync("frontend/src/lib/i18n.js", "utf8")
  .replace(/^const EN = /m, "export const EN = ")
  .replace(/^const STRINGS = /m, "export const STRINGS = ");
const file = join(mkdtempSync(join(tmpdir(), "birbal-i18n-")), "i18n.mjs");
writeFileSync(file, source);
const { EN, STRINGS, LANGUAGES } = await import(file);
const out = { languages: LANGUAGES.map(({ code, label, locale, tier }) => ({ code, label, locale, tier })),
  strings: { ...STRINGS, en: { ...EN, ...STRINGS.en } } };
writeFileSync("android/app/src/main/assets/i18n.json", JSON.stringify(out, null, 1) + "\n");
console.log(`i18n.json: ${Object.keys(EN).length} keys, ${Object.keys(out.strings).length} languages`);
