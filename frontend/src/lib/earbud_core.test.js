// Run: npm test  (node's built-in runner; nothing to install)

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  ACTIONS, COOLDOWN_CONFIRM_MS, COOLDOWN_LISTEN_MS, DEFAULT_BINDINGS, DEFAULT_MAPPING, MIN_READBACK_MS,
  START_TIMEOUT_MS, bindingsFromMapping, classifyLearnedKey, decide, initialState, mappingFromBindings, settle,
  validMapping,
} from "./earbud_core.js";

const armed = { armed: true, bindings: DEFAULT_BINDINGS, readbackFp: null, readbackSince: null };
const waiting = (since) => ({ ...armed, readbackFp: "f".repeat(64), readbackSince: since });

test("double tap toggles listening", () => {
  const r = decide(initialState(), "nexttrack", armed, 10_000);
  assert.equal(r.action, "toggle");
});

test("a second double tap inside the cooldown is ignored (no flip-flop)", () => {
  let s = decide(initialState(), "nexttrack", armed, 10_000).state;
  s = settle(s); // the start finished at once
  const again = decide(s, "nexttrack", armed, 10_000 + COOLDOWN_LISTEN_MS - 1);
  assert.equal(again.action, "ignore");
});

test("a deliberate second double tap after the cooldown works (stop, then start again)", () => {
  let s = decide(initialState(), "nexttrack", armed, 10_000).state;
  s = settle(s);
  const second = decide(s, "nexttrack", armed, 10_000 + COOLDOWN_LISTEN_MS + 1);
  assert.equal(second.action, "toggle");
  const third = decide(settle(second.state), "nexttrack", armed, 10_000 + 2 * COOLDOWN_LISTEN_MS + 5);
  assert.equal(third.action, "toggle");
});

test("while a start is in flight, further double taps are ignored, until it settles", () => {
  const s = decide(initialState(), "nexttrack", armed, 0).state;
  assert.equal(decide(s, "nexttrack", armed, COOLDOWN_LISTEN_MS + 100).action, "ignore");
  assert.equal(decide(s, "nexttrack", armed, START_TIMEOUT_MS - 1).action, "ignore");
  // The timeout always releases the lock, even if nobody called settle().
  assert.equal(decide(s, "nexttrack", armed, START_TIMEOUT_MS + 1).action, "toggle");
  assert.equal(decide(settle(s), "nexttrack", armed, COOLDOWN_LISTEN_MS + 1).action, "toggle");
});

test("single tap keys are kept alive, never acted on", () => {
  for (const key of ["play", "pause"]) {
    const r = decide(initialState(), key, armed, 5000);
    assert.equal(r.action, "keepalive");
  }
});

test("a single tap does not disturb a double tap that follows", () => {
  const afterTap = decide(initialState(), "pause", armed, 5000).state;
  assert.equal(decide(afterTap, "nexttrack", armed, 5050).action, "toggle");
});

test("nothing happens when earbud control is not armed", () => {
  const off = { ...armed, armed: false };
  assert.equal(decide(initialState(), "nexttrack", off, 5000).action, "ignore");
  assert.equal(decide(initialState(), "previoustrack", { ...off, readbackFp: "x" }, 9999).action, "ignore");
});

test("triple tap with no read-back waiting is a no-op", () => {
  const r = decide(initialState(), "previoustrack", armed, 5000);
  assert.equal(r.action, "nothing");
  assert.equal(r.fingerprint, undefined);
});

test("triple tap confirms the waiting read-back, with its fingerprint", () => {
  const r = decide(initialState(), "previoustrack", waiting(1000), 1000 + MIN_READBACK_MS + 1);
  assert.equal(r.action, "confirm");
  assert.equal(r.fingerprint, "f".repeat(64));
});

test("triple tap right after the read-back appears is ignored", () => {
  const r = decide(initialState(), "previoustrack", waiting(1000), 1000 + MIN_READBACK_MS - 1);
  assert.equal(r.action, "ignore");
});

test("a second confirm key inside the cooldown is ignored", () => {
  const first = decide(initialState(), "previoustrack", waiting(0), 5000);
  assert.equal(first.action, "confirm");
  const second = decide(first.state, "previoustrack", waiting(0), 5000 + COOLDOWN_CONFIRM_MS - 1);
  assert.equal(second.action, "ignore");
});

test("confirm uses the newest fingerprint it is given (a changed read-back)", () => {
  const ctx = { ...armed, readbackFp: "b".repeat(64), readbackSince: 0 };
  assert.equal(decide(initialState(), "previoustrack", ctx, 5000).fingerprint, "b".repeat(64));
});

test("confirm and listen cooldowns are independent", () => {
  const c = decide(initialState(), "previoustrack", waiting(0), 5000);
  assert.equal(decide(c.state, "nexttrack", armed, 5100).action, "toggle");
});

test("bindings are general: any key can be bound to any action; unbound keys do nothing", () => {
  const bindings = bindingsFromMapping({ start: "seekforward", confirm: "seekbackward" });
  const ctx = { ...armed, bindings };
  assert.equal(decide(initialState(), "seekforward", ctx, 5000).action, "toggle");
  assert.equal(decide(initialState(), "nexttrack", ctx, 5000).action, "ignore");
  assert.equal(decide(initialState(), "seekbackward", { ...ctx, readbackFp: "f", readbackSince: 0 }, 5000).action, "confirm");
});

test("the binding table can swap the two gestures", () => {
  const swapped = { nexttrack: "confirm", previoustrack: "toggle" };
  assert.equal(decide(initialState(), "previoustrack", { ...armed, bindings: swapped }, 5000).action, "toggle");
  assert.equal(decide(initialState(), "nexttrack", { ...armed, bindings: swapped }, 5000).action, "nothing");
});

test("an action name with no rule is ignored, never thrown on", () => {
  const ctx = { ...armed, bindings: { nexttrack: "launch_rockets" } };
  assert.equal(decide(initialState(), "nexttrack", ctx, 5000).action, "ignore");
});

test("without a bindings table the defaults apply", () => {
  assert.equal(decide(initialState(), "nexttrack", { armed: true }, 5000).action, "toggle");
});

test("unknown keys are ignored", () => {
  assert.equal(decide(initialState(), "skipad", armed, 5000).action, "ignore");
});

test("decide never changes the state it was given", () => {
  const s = initialState();
  const copy = { ...s };
  decide(s, "nexttrack", armed, 5000);
  assert.deepEqual(s, copy);
});

test("every action in ACTIONS has a default binding", () => {
  for (const a of ACTIONS) assert.ok(Object.values(DEFAULT_BINDINGS).includes(a), a);
});

test("mapping and bindings convert both ways", () => {
  assert.deepEqual(DEFAULT_MAPPING, { start: "nexttrack", confirm: "previoustrack" });
  assert.deepEqual(mappingFromBindings(bindingsFromMapping(DEFAULT_MAPPING)), DEFAULT_MAPPING);
});

test("learn mode: next/previous accepted, play/pause explained, others unknown", () => {
  assert.deepEqual(classifyLearnedKey("nexttrack"), { ok: true, key: "nexttrack" });
  assert.deepEqual(classifyLearnedKey("pause"), { ok: false, reason: "single" });
  assert.deepEqual(classifyLearnedKey("skipad"), { ok: false, reason: "unknown" });
});

test("a mapping is valid only with two different bindable keys", () => {
  assert.equal(validMapping(DEFAULT_MAPPING), true);
  assert.equal(validMapping({ start: "nexttrack", confirm: "nexttrack" }), false);
  assert.equal(validMapping({ start: "pause", confirm: "nexttrack" }), false);
  assert.equal(validMapping(null), false);
});
