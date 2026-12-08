// The borrower's confirmation: three quick taps on one button, never a spoken "haan"
// (a voice can be overheard or played back; a tap on this screen cannot).

import { useEffect, useRef, useState } from "react";

import { cx } from "../lib/text.js";

export const TAPS_NEEDED = 3;
export const TAP_WINDOW_MS = 1500; // the count starts over after this long with no tap

/** One 56 px button with three dots that fill in. Enter and Space count as taps. */
export default function TripleTap({ label, ariaLabel, countWord = "taps", disabled = false, onConfirm }) {
  const [count, setCount] = useState(0);
  const counted = useRef(0);
  const timer = useRef(null);

  useEffect(() => () => clearTimeout(timer.current), []);

  const tap = () => {
    clearTimeout(timer.current);
    counted.current += 1;
    if (counted.current >= TAPS_NEEDED) {
      counted.current = 0;
      setCount(0);
      onConfirm();
      return;
    }
    setCount(counted.current);
    timer.current = setTimeout(() => {
      counted.current = 0;
      setCount(0);
    }, TAP_WINDOW_MS);
  };

  // Enter and Space are handled here, so holding a key down (key repeat) is one tap, not many.
  const onKeyDown = (e) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    if (!e.repeat) tap();
  };
  const onKeyUp = (e) => {
    if (e.key === " ") e.preventDefault(); // some browsers click on Space release
  };

  // touch-manipulation: phones must not read three quick taps as a double-tap zoom.
  return (
    <>
    <button
      type="button"
      aria-label={ariaLabel || label}
      onClick={tap}
      disabled={disabled}
      onKeyDown={onKeyDown}
      onKeyUp={onKeyUp}
      className="btn-primary min-h-[56px] w-full touch-manipulation disabled:cursor-not-allowed disabled:opacity-50 flex-col gap-1 py-2 text-base sm:w-auto sm:min-w-[260px]"
    >
      <span>{label}</span>
      <span aria-hidden="true" className="flex items-center gap-2">
        {Array.from({ length: TAPS_NEEDED }, (_, i) => (
          <span
            key={i}
            className={cx(
              "h-3 w-3 rounded-full border-2 border-haldi motion-safe:transition-colors motion-safe:duration-150",
              i < count ? "bg-haldi" : "bg-transparent",
            )}
          />
        ))}
      </span>
    </button>
    {/* Outside the labelled button, so screen readers announce the progress. */}
    <span className="sr-only" aria-live="polite">{count > 0 ? `${count} / ${TAPS_NEEDED} ${countWord}` : ""}</span>
    </>
  );
}
