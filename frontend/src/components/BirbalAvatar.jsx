// Birbal, drawn in the app's own colours. He sits still and blinks, waves a hand now and
// then when nothing is going on, leans in while the user speaks, and his mouth moves while
// he speaks. All motion is CSS (see "Birbal" in index.css), so reduced motion freezes him.

const SKIN = "#EBCB9A";

/** state: "idle" | "listening" | "working" | "speaking" */
export function BirbalAvatar({ state = "idle", wave = true, className = "" }) {
  return (
    <svg viewBox="0 0 200 200" aria-hidden="true" focusable="false"
      className={`bb ${state === "speaking" ? "is-speaking" : ""} ${state === "listening" ? "is-listening" : ""} ${state !== "idle" || !wave ? "is-active" : ""} ${className}`}>
      {/* the waving hand comes up from the bottom corner; the round frame clips it */}
      <g className="bb-hand">
        <rect x="146" y="124" width="20" height="90" rx="10" fill="#22285A" />
        <rect x="146" y="124" width="20" height="7" fill="#E6B04B" />
        <g stroke="#22285A" strokeWidth="2.5" fill={SKIN} strokeLinejoin="round">
          <rect x="147" y="95" width="6" height="18" rx="3" transform="rotate(-10 150 113)" />
          <rect x="154" y="92" width="6" height="20" rx="3" />
          <rect x="161" y="94" width="6" height="18" rx="3" transform="rotate(8 164 112)" />
          <ellipse cx="156" cy="118" rx="12" ry="11" />
          <ellipse cx="143" cy="119" rx="4.5" ry="7" transform="rotate(-30 143 119)" />
        </g>
      </g>

      {/* shoulders and the open collar */}
      <path d="M14 204 C14 162 52 150 100 150 C148 150 186 162 186 204 Z" fill="#22285A" />
      <path d="M80 150 L100 184 L120 150 Z" fill="#FCFAF5" />
      <path d="M100 184 L100 204" stroke="#E6B04B" strokeWidth="3" />
      <circle cx="100" cy="176" r="2.6" fill="#E6B04B" />
      <rect x="88" y="124" width="24" height="30" rx="9" fill={SKIN} stroke="#22285A" strokeWidth="3" />

      <g className="bb-head">
        <circle cx="66" cy="101" r="6.5" fill={SKIN} stroke="#22285A" strokeWidth="3" />
        <circle cx="134" cy="101" r="6.5" fill={SKIN} stroke="#22285A" strokeWidth="3" />
        <ellipse cx="100" cy="98" rx="34" ry="38" fill={SKIN} stroke="#22285A" strokeWidth="3" />
        <circle cx="82" cy="110" r="6" fill="#B9423A" opacity=".16" />
        <circle cx="118" cy="110" r="6" fill="#B9423A" opacity=".16" />

        {/* the turban: rust wrap, haldi band and a small plume */}
        <path d="M100 38 C96 28 104 20 112 14" fill="none" stroke="#22285A" strokeWidth="3" strokeLinecap="round" />
        <circle cx="113" cy="13" r="4" fill="#E6B04B" stroke="#22285A" strokeWidth="2.5" />
        <path d="M63 84 C62 52 80 36 100 36 C120 36 138 52 137 84 C128 71 114 66 100 66 C86 66 72 71 63 84 Z"
          fill="#B9423A" stroke="#22285A" strokeWidth="3" strokeLinejoin="round" />
        <path d="M68 66 C86 52 114 52 132 66" fill="none" stroke="#22285A" strokeWidth="2" strokeLinecap="round" opacity=".55" />
        <path d="M65 78 C84 66 116 66 135 78" fill="none" stroke="#E6B04B" strokeWidth="5" strokeLinecap="round" />
        <circle cx="100" cy="69" r="4.5" fill="#E6B04B" stroke="#22285A" strokeWidth="2.5" />

        <path d="M81 91 q9 -6 17 0 M102 91 q9 -6 17 0" fill="none" stroke="#22285A" strokeWidth="3" strokeLinecap="round" />
        <ellipse className="bb-eye" cx="90" cy="100" rx="3.4" ry="4.2" fill="#22285A" />
        <ellipse className="bb-eye" cx="110" cy="100" rx="3.4" ry="4.2" fill="#22285A" />
        <path d="M100 102 q-4 9 1 12" fill="none" stroke="#22285A" strokeWidth="2" strokeLinecap="round" opacity=".55" />

        {/* the mouth: a smile when still, an opening shape while he speaks */}
        <path className="bb-mouth-closed" d="M91 124 Q100 130 109 124" fill="none" stroke="#22285A" strokeWidth="3" strokeLinecap="round" />
        <g className="bb-mouth-x">
          <ellipse className="bb-mouth-open" cx="100" cy="126" rx="8" ry="6" fill="#8E2F28" stroke="#22285A" strokeWidth="2.5" />
        </g>
        <path d="M100 114 C92 107 80 110 74 120 C82 121 92 120 100 117 C108 120 118 121 126 120 C120 110 108 107 100 114 Z"
          fill="#22285A" stroke="#22285A" strokeWidth="2" strokeLinejoin="round" />
      </g>
    </svg>
  );
}
