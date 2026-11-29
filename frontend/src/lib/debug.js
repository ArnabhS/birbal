// Browser-side lifecycle tracing, off unless asked for. Turn on with ?debug in the
// URL or, in the console: localStorage.setItem("birbal.debug", "1"). Lines go to
// the browser console only; nothing is sent anywhere.

function enabled() {
  try {
    return location.search.includes("debug") || localStorage.getItem("birbal.debug") === "1";
  } catch {
    return false;
  }
}

const ON = enabled();

export function trace(event, data) {
  if (!ON) return;
  const at = (performance.now() / 1000).toFixed(2);
  if (data === undefined) console.log(`%cbirbal%c ${at}s ${event}`, "color:#E3A21A;font-weight:bold", "");
  else console.log(`%cbirbal%c ${at}s ${event}`, "color:#E3A21A;font-weight:bold", "", data);
}

const ms = (a, b) => (a !== undefined && b !== undefined ? `${Math.round(b - a)} ms` : "—");

/**
 * One line per phrase: where the time went from the end of speech to the start
 * of the whisper. Times are performance.now() values.
 */
export function phraseSummary(id, { speechEnd, sent, result, voiceStart, voice }) {
  if (!ON) return;
  console.log(
    `%cbirbal%c phrase ${id}: speech→text ${ms(speechEnd, sent)} · Birbal ${ms(sent, result)}`
      + ` · voice starts ${ms(result, voiceStart)} (${voice}) · total ${ms(speechEnd, voiceStart)}`,
    "color:#E3A21A;font-weight:bold", "",
  );
}
