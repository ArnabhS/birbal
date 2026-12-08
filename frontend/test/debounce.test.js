// Run: npm test (in frontend/), or node --test frontend/test/*.test.js
import { test } from "node:test";
import assert from "node:assert/strict";
import { PhraseDebouncer, HOLD_MS, MAX_HOLD_MS, SPEAKING_WAIT_MS } from "../src/lib/debounce.js";

/** A fake clock: timers fire only when the test moves time on. */
function clock() {
  let t = 0;
  let next = 1;
  const due = new Map();
  return {
    now: () => t,
    timers: {
      setTimeout: (fn, ms) => { const id = next++; due.set(id, [t + ms, fn]); return id; },
      clearTimeout: (id) => due.delete(id),
    },
    advance(ms) {
      const end = t + ms;
      for (;;) {
        const ready = [...due].filter(([, [at]]) => at <= end).sort((a, b) => a[1][0] - b[1][0]);
        if (!ready.length) break;
        const [id, [at, fn]] = ready[0];
        due.delete(id);
        t = at;
        fn();
      }
      t = end;
    },
  };
}

function setup() {
  const c = clock();
  const sent = [];
  const held = [];
  const d = new PhraseDebouncer({ send: (text, endedAt) => sent.push([text, endedAt]),
    onHeld: (text) => held.push(text), timers: c.timers, now: c.now });
  return { c, d, sent, held };
}

test("a phrase is sent once the hold passes with no new words", () => {
  const { c, d, sent, held } = setup();
  d.final("bees hazaar teen rupaye sainkda mahina", 5);
  c.advance(HOLD_MS - 1);
  assert.deepEqual(sent, []);
  assert.deepEqual(held, ["bees hazaar teen rupaye sainkda mahina"]);
  c.advance(1);
  assert.deepEqual(sent, [["bees hazaar teen rupaye sainkda mahina", 5]]);
  assert.equal(held.at(-1), "");
});

test("words starting again join the two parts into one phrase", () => {
  const { c, d, sent } = setup();
  d.final("main das hazaar", 10);
  c.advance(400);
  d.speaking(); // interim words: the sentence goes on
  c.advance(1500); // longer than the hold: still waiting for the words
  assert.deepEqual(sent, []);
  d.final("rupaye le raha hoon", 20);
  c.advance(HOLD_MS);
  assert.deepEqual(sent, [["main das hazaar rupaye le raha hoon", 20]]);
});

test("words that never turn into text don't hold the phrase for long", () => {
  const { c, d, sent } = setup();
  d.final("teen percent", 1);
  d.speaking();
  c.advance(SPEAKING_WAIT_MS);
  assert.deepEqual(sent, [["teen percent", 1]]);
});

test("speaking with nothing held does nothing", () => {
  const { c, d, sent } = setup();
  d.speaking();
  c.advance(MAX_HOLD_MS);
  assert.deepEqual(sent, []);
});

test("three parts are sent at once", () => {
  const { d, sent } = setup();
  d.final("ek", 1);
  d.final("do", 2);
  assert.deepEqual(sent, []);
  d.final("teen", 3);
  assert.deepEqual(sent, [["ek do teen", 3]]);
});

test("a phrase never waits past the limit, however long the talking", () => {
  const { c, d, sent } = setup();
  d.final("pehla hissa", 1);
  for (let i = 0; i < 10; i++) {
    c.advance(1000);
    d.speaking();
  }
  assert.deepEqual(sent, [["pehla hissa", 1]]);
  assert.equal(c.now(), 10000);
});

test("flush sends at once; cancel drops; empty text is ignored", () => {
  const { c, d, sent, held } = setup();
  d.final("  ", 1);
  assert.deepEqual(held, []);
  d.final("rasid banao", 2);
  d.flush();
  assert.deepEqual(sent, [["rasid banao", 2]]);
  d.final("purani deal", 3);
  d.cancel();
  c.advance(MAX_HOLD_MS);
  assert.deepEqual(sent, [["rasid banao", 2]]);
  assert.equal(held.at(-1), "");
});
