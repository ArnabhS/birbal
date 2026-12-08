// Earbud control, the decision part. No browser APIs here: a media key, the current state
// and the clock go in, a decision comes out. That keeps the rules (debounce, toggle, "only
// while a read-back is waiting") testable with `node --test` (see earbud_core.test.js).
// The browser part (silent loop, media session, wake lock, tones) is earbud.js.
//
// General by design: nothing here knows about a brand, a gesture or even "earbuds". A
// *binding table* says which media key triggers which action, so any source of media keys
// (earbuds, a wired headset, a car stereo, a keyboard) works, and a new action is one more
// entry in ACTION_RULES.

// Actions a key can trigger.
export const ACTIONS = ["toggle", "confirm"];

// The usual mapping: double tap = next track = toggle listening; triple tap = previous
// track = "haan". It varies by brand, so the table can be learned (earbud.js) and stored.
export const DEFAULT_BINDINGS = Object.freeze({ nexttrack: "toggle", previoustrack: "confirm" });

// Keys a single tap sends (play / pause). Never bound to an action: ignored, and the
// silent loop is kept playing so the media session isn't lost.
export const SINGLE_TAP_KEYS = ["play", "pause"];

// Keys that can be bound to an action.
export const BINDABLE_KEYS = ["nexttrack", "previoustrack", "seekforward", "seekbackward", "stop"];

export const COOLDOWN_LISTEN_MS = 700; // one gesture can arrive twice; a second tap can follow at once
export const COOLDOWN_CONFIRM_MS = 2500;
export const MIN_READBACK_MS = 1500; // a stray key while the read-back is still appearing can't sign
export const START_TIMEOUT_MS = 4000; // the mic must be open by then, or the start counts as failed

export function initialState() {
  return { lastListenAt: -Infinity, lastConfirmAt: -Infinity, inFlightUntil: -Infinity };
}

// What each action needs before it may run. Each rule returns { action, state, ... }.
const ignore = (state, action = "ignore") => ({ action, state });
const ACTION_RULES = {
  toggle(state, ctx, now) {
    if (now - state.lastListenAt < COOLDOWN_LISTEN_MS || now < state.inFlightUntil) return ignore(state);
    return { action: "toggle", state: { ...state, lastListenAt: now, inFlightUntil: now + START_TIMEOUT_MS } };
  },
  confirm(state, ctx, now) {
    if (now - state.lastConfirmAt < COOLDOWN_CONFIRM_MS) return ignore(state);
    if (!ctx.readbackFp) return ignore(state, "nothing");
    if (now - (ctx.readbackSince ?? -Infinity) < MIN_READBACK_MS) return ignore(state);
    return { action: "confirm", fingerprint: ctx.readbackFp, state: { ...state, lastConfirmAt: now } };
  },
};

/**
 * What a media key means right now.
 *
 * state: from initialState(), returned updated.
 * key:   a MediaSession action name ("nexttrack", "pause", ...).
 * ctx:   { armed, bindings, readbackFp, readbackSince } (readbackSince in the same clock as `now`).
 * now:   milliseconds.
 *
 * Returns { action, state, fingerprint? } with action one of:
 *   "toggle"    start listening, or stop if listening
 *   "confirm"   the borrower's "haan": send the three-tap confirmation for `fingerprint`
 *   "nothing"   a confirm key with nothing to confirm: a short low tone, no effect
 *   "keepalive" a single-tap key: keep the silent loop playing, do nothing else
 *   "ignore"    cooldown, too soon, not armed, or a key with no binding
 */
export function decide(state, key, ctx, now) {
  if (!ctx.armed) return ignore(state);
  const bound = (ctx.bindings || DEFAULT_BINDINGS)[key];
  if (bound && ACTION_RULES[bound]) return ACTION_RULES[bound](state, ctx, now);
  if (SINGLE_TAP_KEYS.includes(key)) return ignore(state, "keepalive");
  return ignore(state);
}

/** A start or stop finished (either way): the next double tap may act at once. */
export function settle(state) {
  return { ...state, inFlightUntil: -Infinity };
}

/** Is this key one a person could have meant as a gesture? Used by Learn mode. */
export function classifyLearnedKey(key) {
  if (BINDABLE_KEYS.includes(key)) return { ok: true, key };
  if (SINGLE_TAP_KEYS.includes(key)) return { ok: false, reason: "single" };
  return { ok: false, reason: "unknown" };
}

/** The two-gesture view the Learn screen uses: { start, confirm } ↔ the binding table. */
export function bindingsFromMapping(mapping) {
  return { [mapping.start]: "toggle", [mapping.confirm]: "confirm" };
}

export function mappingFromBindings(bindings) {
  const keyFor = (action) => Object.keys(bindings).find((k) => bindings[k] === action);
  return { start: keyFor("toggle"), confirm: keyFor("confirm") };
}

/** Two different bindable keys, one per action, or the earbuds can't tell the gestures apart. */
export function validMapping(mapping) {
  return !!mapping && BINDABLE_KEYS.includes(mapping.start) && BINDABLE_KEYS.includes(mapping.confirm)
    && mapping.start !== mapping.confirm;
}

export const DEFAULT_MAPPING = Object.freeze(mappingFromBindings(DEFAULT_BINDINGS));
