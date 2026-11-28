/** Birbal: the bank passbook, not a fintech dashboard. Tokens from CLAUDE.md.
 * Contrast (WCAG): ink/paper 11.7, ink-soft/paper 6.4, ink/haldi 6.2,
 * sindoor/card 4.9, bank/card 4.7; sindoor and bank on paper (4.5 / 4.3) are
 * used only for figures 28px and larger. */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    // One breakpoint: from 900px the column is centred and Try a demo sits beside it.
    screens: { lg: "900px" },
    colors: {
      transparent: "transparent",
      inherit: "inherit",
      current: "currentColor",
      white: "#fff",
      ink: "#1E2A5A",        // passbook-cover indigo
      paper: "#E9EFEA",      // pale passbook green-grey
      haldi: "#E3A21A",      // whisper highlight, money words, the ask card
      sindoor: "#C8372D",    // high real cost, the lender's figure
      bank: "#2F7D4F",       // cheaper option, your balance, saved
      ledger: "#8E1B1B",     // red-ledger accent, used sparingly
      "ink-soft": "#4A5378", // secondary text
      rule: "#C9D3CC",       // passbook ruling
      card: "#F6F8F5",       // an entry on the page
    },
    fontFamily: {
      display: ['"Baloo 2"', '"Baloo Da 2"', "system-ui", "sans-serif"],
      body: ["Hind", '"Hind Siliguri"', "system-ui", "sans-serif"],
    },
    fontSize: {
      xs: ["12px", "1.4"],
      sm: ["14px", "1.4"],
      base: ["16px", "1.5"],
      lg: ["20px", "1.3"],
      xl: ["28px", "1.2"],
      "2xl": ["44px", "1.05"],
      "3xl": ["72px", "1"],
    },
    extend: {
      minHeight: { tap: "48px" },
      height: { tap: "48px" },
      width: { tap: "48px" },
      maxWidth: { column: "420px" },
      borderRadius: { DEFAULT: "6px" },
      keyframes: {
        breathe: {
          "0%, 100%": { boxShadow: "0 0 0 0 rgba(227, 162, 26, 0.55)" },
          "50%": { boxShadow: "0 0 0 12px rgba(227, 162, 26, 0)" },
        },
        "heard-in": { from: { opacity: "0" }, to: { opacity: "1" } },
        "figure-in": {
          from: { opacity: "0", transform: "translateY(-10px)" },
          to: { opacity: "1", transform: "none" },
        },
        "bar-grow": { from: { transform: "scaleX(0)" }, to: { transform: "scaleX(1)" } },
        "stamp-in": {
          from: { opacity: "0", transform: "scale(1.7) rotate(-12deg)" },
          to: { opacity: "1", transform: "scale(1) rotate(-4deg)" },
        },
      },
      animation: {
        breathe: "breathe 2.4s ease-in-out infinite",
        "heard-in": "heard-in 220ms ease-out both",
        "figure-in": "figure-in 380ms 160ms cubic-bezier(.2,.8,.2,1) both",
        "bar-grow": "bar-grow 520ms 380ms ease-out both",
        "stamp-in": "stamp-in 240ms ease-out",
      },
    },
  },
  plugins: [],
};
