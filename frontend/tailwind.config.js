/** Birbal: the pitch deck's poster look. Cream grid paper, navy condensed type, a
 * rust full stop, haldi bars, tracked mono labels, italic serif voices.
 * Contrast (WCAG AA, paper / card): ink 11.9 / 13.3, ink-soft 5.6 / 6.2, rust 4.6 / 5.2,
 * bank 4.5 / 5.0; ink on haldi 7.0; paper on ink 11.9. */
export default {
  content: ["./index.html", "./sign.html", "./agreement.html", "./src/**/*.{js,jsx}"],
  theme: {
    // From 900px the column is centred and Try a demo sits beside it; from 1280px the
    // deck's poster sits on the left, so a laptop recording looks like the pitch.
    screens: { lg: "900px", xl: "1280px" },
    colors: {
      transparent: "transparent",
      inherit: "inherit",
      current: "currentColor",
      white: "#fff",
      ink: "#22285A",        // navy: type, the listen pill, tabs
      paper: "#F3EEE3",      // cream page
      grid: "#E4DDCC",       // the page's faint grid
      haldi: "#E6B04B",      // the "say this" bar, money words, the ask card
      sindoor: "#B9423A",    // rust: the full stop, the real cost, their figure
      bank: "#2E7A4E",       // cheaper option, your balance, saved
      ledger: "#8E2F28",     // deep rust, used sparingly
      "ink-soft": "#565C7E", // secondary text
      rule: "#D9D1BE",       // rules and borders
      card: "#FCFAF5",       // a card pinned to the page
    },
    fontFamily: {
      // Latin faces first; Devanagari and Bengali fall through to Baloo and Hind.
      poster: ["Anton", '"Baloo 2"', '"Baloo Da 2"', "Impact", "sans-serif"],
      display: ["Anton", '"Baloo 2"', '"Baloo Da 2"', "Impact", "sans-serif"],
      serif: ['"Instrument Serif"', '"Baloo 2"', '"Baloo Da 2"', "Georgia", "serif"],
      mono: ['"JetBrains Mono"', "Hind", '"Hind Siliguri"', "ui-monospace", "monospace"],
      body: ["Hind", '"Hind Siliguri"', "system-ui", "sans-serif"],
    },
    fontSize: {
      xs: ["12px", "1.4"],
      sm: ["14px", "1.4"],
      base: ["16px", "1.5"],
      lg: ["20px", "1.25"],
      xl: ["28px", "1.1"],
      "2xl": ["44px", "1"],
      "3xl": ["72px", "0.95"],
      "4xl": ["96px", "0.88"],
    },
    extend: {
      minHeight: { tap: "48px" },
      height: { tap: "48px" },
      width: { tap: "48px" },
      maxWidth: { column: "480px" },
      borderRadius: { DEFAULT: "10px" },
      boxShadow: {
        edge: "0 3px 0 #E2DACA",                       // a card with a solid lower edge
        "edge-ink": "0 4px 0 #11173A",
        "edge-rust": "0 4px 0 #8E2F28",
        pin: "0 1px 2px rgba(34, 40, 90, 0.06), 0 8px 20px -10px rgba(34, 40, 90, 0.22)",   // a card resting on the page
        float: "0 1px 2px rgba(34, 40, 90, 0.06), 0 8px 24px -12px rgba(34, 40, 90, 0.22)",
        soft: "0 1px 2px rgba(34, 40, 90, 0.06)",
        lift: "0 18px 40px -18px rgba(34, 40, 90, 0.35)",
      },
      letterSpacing: { label: "0.18em" },
      keyframes: {
        "heard-in": { from: { opacity: "0", filter: "blur(6px)" }, to: { opacity: "1", filter: "blur(0)" } },
        "figure-in": {
          from: { opacity: "0", transform: "translateY(14px) scale(.96)" },
          to: { opacity: "1", transform: "none" },
        },
        "card-in": {
          from: { opacity: "0", transform: "translateY(14px)" },
          to: { opacity: "1", transform: "none" },
        },
        "bar-grow": { from: { transform: "scaleX(0)" }, to: { transform: "scaleX(1)" } },
        "stamp-in": {
          from: { opacity: "0", transform: "scale(1.25)" },
          to: { opacity: "1", transform: "none" },
        },
        "speak-glow": {
          "0%,100%": { boxShadow: "0 0 0 3px rgba(230,176,75,.55), 0 0 18px 3px rgba(230,176,75,.30)" },
          "50%": { boxShadow: "0 0 0 4px rgba(230,176,75,.85), 0 0 32px 10px rgba(230,176,75,.55)" },
        },
        rise: { from: { opacity: "0", transform: "translateY(12px)" }, to: { opacity: "1", transform: "none" } },
        breathe: { "0%,100%": { transform: "scale(1)" }, "50%": { transform: "scale(1.035)" } },
        glow: { "0%,100%": { opacity: ".5", transform: "scale(1)" }, "50%": { opacity: ".9", transform: "scale(1.08)" } },
        sheen: { from: { backgroundPosition: "200% 0" }, to: { backgroundPosition: "-200% 0" } },
        ripple: {
          from: { opacity: ".55", transform: "scale(.6)" },
          to: { opacity: "0", transform: "scale(1.5)" },
        },
      },
      animation: {
        "heard-in": "heard-in 420ms ease-out both",
        "figure-in": "figure-in 520ms 180ms cubic-bezier(.2,.8,.2,1) both",
        "card-in": "card-in 460ms cubic-bezier(.2,.8,.2,1) both",
        "bar-grow": "bar-grow 620ms 420ms ease-out both",
        "stamp-in": "stamp-in 260ms ease-out",
        ripple: "ripple 1.8s ease-out infinite",
        "speak-glow": "speak-glow 1.4s ease-in-out infinite",
        rise: "rise 480ms cubic-bezier(.2,.8,.2,1) both",
        breathe: "breathe 4s ease-in-out infinite",
        glow: "glow 4s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
