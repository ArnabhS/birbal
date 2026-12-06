// The home page. "Try our product" goes to the app at #/app (see main.jsx).
// Look: the pitch deck's poster (cream grid paper, navy condensed type, rust full stop,
// haldi bars), built from shadcn-style surfaces and Aceternity-style effects in plain
// React + Tailwind + CSS, so no extra dependency.

import {
  ArrowRight, Calculator, Check, CircleHelp, Ear, Globe, Headphones, Languages, Lock, Mic, ReceiptText, Rotate3d, Scale,
  ShieldCheck, WifiOff,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { BirbalAvatar } from "./components/BirbalAvatar.jsx";

const APP = "#/app";
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// --- small building blocks -------------------------------------------------------------------

/** Fades and lifts into view once. */
function Reveal({ children, delay = 0, className = "", as: Tag = "div" }) {
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion() || !("IntersectionObserver" in window)) { el?.classList.add("is-in"); return undefined; }
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) { el.classList.add("is-in"); io.disconnect(); }
    }, { threshold: 0.12, rootMargin: "0px 0px -6% 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return <Tag ref={ref} style={{ "--d": `${delay}ms` }} className={`lp-reveal ${className}`}>{children}</Tag>;
}

/** A card whose edge lights up under the cursor. */
function SpotCard({ children, className = "", dark = false }) {
  const move = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty("--mx", `${e.clientX - r.left}px`);
    e.currentTarget.style.setProperty("--my", `${e.clientY - r.top}px`);
  };
  return <div onMouseMove={move} className={`lp-spot ${dark ? "lp-spot-dark" : ""} ${className}`}>{children}</div>;
}

/** Primary call to action with a travelling haldi-to-rust border. */
function MovingButton({ children, large = false, light = false }) {
  return (
    <a href={APP} className="group lp-moving-border inline-flex rounded-full p-[2px] shadow-lift">
      <span className={`inline-flex items-center gap-3 rounded-full font-body font-semibold transition-colors duration-200 ${large ? "min-h-[52px] px-8 text-[16px]" : "min-h-tap px-7 text-[16px]"} ${light ? "bg-paper text-ink group-hover:bg-haldi" : "bg-ink text-paper group-hover:bg-ledger"}`}>
        {children}
        <ArrowRight size={large ? 22 : 18} strokeWidth={2.4} className="transition-transform duration-200 group-hover:translate-x-1" aria-hidden="true" />
      </span>
    </a>
  );
}

function Eyebrow({ n, children, light = false }) {
  return (
    <p className={`label mb-6 flex items-center gap-3 ${light ? "!text-haldi" : "!text-sindoor"}`}>
      <span className="inline-block h-[2px] w-8 bg-current" aria-hidden="true" />{n} · {children}
    </p>
  );
}

const Wordmark = ({ className = "text-[23px]" }) => (
  <span className={`poster inline-flex items-end leading-none ${className}`}>Birbal<span className="stop mb-[0.08em]" /></span>
);

// --- the earbuds illustration -----------------------------------------------------------------

function Bud({ x, y, rot = 0, flip = false, scale = 1, delay = 0 }) {
  return (
    <g transform={`translate(${x} ${y}) rotate(${rot}) scale(${flip ? -scale : scale} ${scale})`}>
      {[0, 1, 2].map((i) => (
        <path key={i} className="lp-ring" d="M-52 -14 A30 30 0 0 0 -52 34" fill="none" stroke="#E6B04B" strokeWidth="4" strokeLinecap="round"
          style={{ animationDelay: `${delay + i * 0.9}s` }} />
      ))}
      {/* stem */}
      <path d="M14 16 L36 20 C44 22 44 32 42 40 L30 142 C29 152 11 152 12 142 L8 44Z" fill="#22285A" />
      <path d="M33 52 L28 138" stroke="#F3EEE3" strokeWidth="3" strokeLinecap="round" opacity=".28" />
      {/* body */}
      <path d="M-30 -30 C-6 -52 40 -48 46 -8 C50 22 30 44 4 44 C-22 44 -40 24 -40 0 C-40 -12 -36 -22 -30 -30Z" fill="#22285A" />
      {/* silicone tip and speaker mesh */}
      <ellipse cx="-38" cy="6" rx="12" ry="19" fill="#E6B04B" />
      <ellipse cx="-42" cy="6" rx="5" ry="10" fill="#22285A" />
      <path d="M2 -34 C18 -34 32 -22 34 -6" stroke="#F3EEE3" strokeWidth="5" strokeLinecap="round" fill="none" opacity=".35" />
      <circle cx="26" cy="22" r="3.5" fill="#B9423A" />
    </g>
  );
}

function Earbuds({ className = "" }) {
  return (
    <svg viewBox="0 0 420 380" role="img" aria-label="A pair of wireless earbuds with sound rings, a whisper arriving at the ear" className={className}>
      <g className="lp-float" style={{ "--r": "0deg" }}>
        <Bud x={142} y={178} rot={-14} flip scale={0.95} delay={0.6} />
        <Bud x={282} y={150} rot={12} delay={0} />
      </g>
    </svg>
  );
}

// --- navigation --------------------------------------------------------------------------------

const NAV = [["#earbuds", "Earbuds"], ["#language", "Auto language"], ["#languages", "Languages"], ["#how", "How it works"], ["#trust", "Trust"]];

function Nav() {
  const [solid, setSolid] = useState(false); // past the hero: the white pill, with the button
  const [lifted, setLifted] = useState(false); // scrolling inside the hero: just a light blur
  useEffect(() => {
    const on = () => {
      const hero = document.getElementById("hero");
      const end = (hero ? hero.offsetHeight : window.innerHeight) - 96;
      setLifted(window.scrollY > 24);
      setSolid(window.scrollY > end);
    };
    on(); window.addEventListener("scroll", on, { passive: true }); window.addEventListener("resize", on);
    return () => { window.removeEventListener("scroll", on); window.removeEventListener("resize", on); };
  }, []);
  // At the top: a transparent full-width bar. Past the hero: it narrows into a white floating pill and
  // "Try our product" joins it (the hero has its own button until then).
  return (
    <header className="fixed inset-x-0 top-0 z-40 flex justify-center">
      <div
        style={{ maxWidth: solid ? 1100 : "100%", marginTop: solid ? 12 : 0, ...(solid ? {} : { paddingLeft: "clamp(20px, 3vw, 56px)", paddingRight: "clamp(12px, 3vw, 56px)" }) }}
        className={`flex w-full items-center justify-between gap-3 py-2 pr-2 transition-[max-width,margin,border-radius,background-color,box-shadow,padding] duration-500 ease-out ${solid
          ? "mx-3 rounded-full border border-rule bg-card/90 pl-5 shadow-float backdrop-blur-xl lg:pl-8"
          : `rounded-none border-b bg-transparent ${lifted ? "border-rule/60 backdrop-blur-md" : "border-transparent"}`}`}>
        <a href="#top" aria-label="Birbal, back to top" className="text-ink"><Wordmark /></a>
        <div className={solid ? "contents" : "flex items-center gap-3 lg:gap-6"}>
          <nav aria-label="Sections" className="hidden items-center gap-1 lg:flex">
            {NAV.map(([href, label]) => (
              <a key={href} href={href} className="rounded-full px-4 py-2 text-[15px] font-semibold text-ink-soft transition-colors duration-300 hover:bg-ink/5 hover:text-ink">{label}</a>
            ))}
          </nav>
          {solid && (
            <a href={APP} className="btn lp-pop !min-h-[44px] border-2 border-ink bg-ink text-paper transition-colors duration-300 hover:border-ledger hover:bg-ledger">
              Try our product <ArrowRight size={16} strokeWidth={2.4} aria-hidden="true" />
            </a>
          )}
        </div>
      </div>
    </header>
  );
}

// --- scroll helpers ----------------------------------------------------------------------------

/** 0 to 1 as an element scrolls through the viewport; used by the scroll-driven pieces. */
function useScrollProgress(ref) {
  const [p, setP] = useState(0);
  useEffect(() => {
    if (reducedMotion()) { setP(1); return undefined; }
    let raf = 0;
    const on = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const el = ref.current; if (!el) return;
        const r = el.getBoundingClientRect();
        const total = r.height - window.innerHeight;
        setP(Math.min(1, Math.max(0, total > 0 ? -r.top / total : 0)));
      });
    };
    on(); window.addEventListener("scroll", on, { passive: true }); window.addEventListener("resize", on);
    return () => { cancelAnimationFrame(raf); window.removeEventListener("scroll", on); window.removeEventListener("resize", on); };
  }, [ref]);
  return p;
}

/** Counts up to a number the first time it scrolls into view. */
function CountUp({ to, suffix = "", prefix = "" }) {
  const ref = useRef(null);
  const [v, setV] = useState(reducedMotion() ? to : 0);
  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion() || !("IntersectionObserver" in window)) { setV(to); return undefined; }
    let raf = 0;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      const t0 = performance.now();
      const tick = (t) => {
        const k = Math.min(1, (t - t0) / 1400);
        setV(Math.round(to * (1 - Math.pow(1 - k, 3))));
        if (k < 1) raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    }, { threshold: 0.5 });
    io.observe(el);
    return () => { io.disconnect(); cancelAnimationFrame(raf); };
  }, [to]);
  return <span ref={ref}>{prefix}{v}{suffix}</span>;
}

function ScrollBar() {
  return <div id="lp-progress" aria-hidden="true" className="fixed inset-x-0 top-0 z-50 h-[3px] origin-left scale-x-0 bg-gradient-to-r from-haldi to-sindoor" />;
}

// --- hero --------------------------------------------------------------------------------------

const PHRASES = [
  "teen rupaye sainkda", "মাসে দুই টাকা সুদ", "बीस हज़ार, महीने का तीन रुपये सैकड़ा", "three percent a month", "deal pakki",
  "কত বাকি আছে?", "kitna baaki hai?", "रसीद सुनाओ", "mahine ka ya saal ka?", "receipt sunao",
];

// The product itself, in 3D: a pair of earbuds built from stacked slices, so they have real depth
// and turn under your finger. Tap to play a whisper from a real kind of deal.
const HA = 62, HB = 70, HC = 52; // head half-sizes (x, y, z)
const DEALS = [
  { who: "Kisan · village moneylender", said: "“teen rupaye sainkda.”", whisper: "“Yeh saal ka 36% hai.”" },
  { who: "Gold loan · school fees", said: "“dedh percent mahina.”", whisper: "“Yeh saal ka 18% hai.”" },
  { who: "Bengal · মহাজন", said: "“মাসে দুই টাকা সুদ।”", whisper: "“এটা বছরে ২৪%।”" },
];
// One line about the product for each deal that plays.
const NOTES = [
  "Whispers the real cost, in your language.",
  "Fixed-code maths. It never guesses a number.",
  "Only you hear it. Birbal never saves audio.",
];
const shade = (t) => `rgb(${Math.round(30 + 14 * t)},${Math.round(36 + 16 * t)},${Math.round(88 + 22 * t)})`;

/** side = +1: left bud (speaker faces right); side = -1: right bud (speaker faces left). */
function Earbud({ side, x, on, delay }) {
  const slices = Array.from({ length: 19 }, (_, i) => {
    const z = (i - 9) * (HC / 9);
    return { z, f: Math.sqrt(Math.max(0, 1 - (z / HC) ** 2)), t: (z + HC) / (2 * HC) };
  });
  return (
    <div style={{ position: "absolute", left: 0, top: 0, transformStyle: "preserve-3d", transform: `translate3d(${x}px, 0, 0) rotateY(${side * -20}deg) rotateZ(${on ? side * 7 : 0}deg)`, transition: "transform 700ms cubic-bezier(.3,1.3,.4,1)" }}>
      <div className="lp-bob" style={{ transformStyle: "preserve-3d", animationDelay: `${delay}s` }}>
        {/* stem */}
        <div style={{ position: "absolute", left: -side * 26 - 12, top: HB - 34, width: 24, height: 128, transformStyle: "preserve-3d", transformOrigin: "50% 0", transform: `rotateZ(${side * 9}deg)` }}>
          {[-3, -2, -1, 0, 1, 2, 3].map((k) => (
            <div key={k} style={{ position: "absolute", inset: 0, borderRadius: 13, background: shade(0.35 + (k + 3) / 14), transform: `translateZ(${k * 3.4}px) scale(${1 - Math.abs(k) * 0.045})` }} />
          ))}
        </div>
        {/* head, as an ellipsoid of slices */}
        {slices.map(({ z, f, t }, i) => (
          <div key={i} style={{ position: "absolute", width: HA * 2 * f, height: HB * 2 * f, left: -HA * f, top: -HB * f, borderRadius: "50%", background: shade(t), transform: `translateZ(${z}px)` }} />
        ))}
        {/* gloss and the Birbal red light */}
        <div style={{ position: "absolute", width: 66, height: 66, left: -33, top: -37, borderRadius: "50%", border: "5px solid transparent", borderTopColor: "rgba(255,255,255,.34)", borderLeftColor: side === 1 ? "rgba(255,255,255,.34)" : "transparent", borderRightColor: side === -1 ? "rgba(255,255,255,.34)" : "transparent", transform: `translateZ(${HC * 0.72}px) rotate(${side * -8}deg)` }} />
        <div style={{ position: "absolute", width: 7, height: 7, left: -side * 30 - 3.5, top: 22, borderRadius: "50%", background: "#B9423A", boxShadow: on ? "0 0 10px 3px rgba(185,66,58,.7)" : "none", transform: `translateZ(${HC * 0.9}px)` }} />
        {/* the speaker, facing the ear */}
        <div style={{ position: "absolute", left: 0, top: 0, transformStyle: "preserve-3d", transform: `translate3d(${side * (HA - 1)}px, -4px, 0) rotateY(90deg)` }}>
          {[0, 1].map((n) => (
            <div key={n} style={{ position: "absolute", width: 64 - n * 4, height: 76 - n * 4, left: -(64 - n * 4) / 2, top: -(76 - n * 4) / 2, borderRadius: "50%", background: "#E6B04B", border: "3px solid #22285A", boxShadow: on ? "0 0 22px 6px rgba(230,176,75,.75)" : "none", transform: `translateZ(${n * 7}px)`, transition: "box-shadow 500ms" }} />
          ))}
          <div style={{ position: "absolute", width: 26, height: 30, left: -13, top: -15, borderRadius: "50%", background: "#22285A", transform: "translateZ(9px)" }} />
          {on && [0, 1, 2].map((n) => (
            <div key={`r${n}`} className="lp-ring3" style={{ position: "absolute", width: 64, height: 76, left: -32, top: -38, borderRadius: "50%", border: "3px solid #E6B04B", transform: "translateZ(8px)", animationDelay: `${n * 0.9}s` }} />
          ))}
        </div>
      </div>
    </div>
  );
}

function EarbudsStage() {
  const [n, setN] = useState(1); // 1 to 3: the deal being played; they play by default and take turns
  const stage = useRef(null);
  const scene = useRef(null);
  const [k, setK] = useState(1);
  useEffect(() => {
    const el = stage.current; if (!el) return undefined;
    const fit = () => setK(Math.max(0.4, Math.min(1.15, el.clientWidth * 0.94 / 430, el.clientWidth * 0.68 / 300)));
    fit();
    const ro = new ResizeObserver(fit); ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const st = useRef({ bx: -8, by: 0, hx: 0, cx: -8, cy: 0, down: false, moved: 0, px: 0, py: 0, inside: false, resumeAt: 0 });

  // A slow, gentle sway on its own (a three-quarter view that drifts side to side). Drag to turn it
  // yourself, within reason; it settles back into the sway a moment after you let go.
  useEffect(() => {
    const still = reducedMotion();
    let raf = 0;
    const loop = (t) => {
      const v = st.current;
      if (!v.down && t > v.resumeAt) v.by *= 0.985;
      const sway = still ? 0 : Math.sin(t / 1700) * 16;
      v.cx += (v.bx + v.hx - v.cx) * 0.1;
      v.cy += (-20 + sway + v.by - v.cy) * 0.08;
      if (scene.current) scene.current.style.transform = `rotateX(${v.cx.toFixed(2)}deg) rotateY(${v.cy.toFixed(2)}deg)`;
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);

  const next = () => setN((v) => (v % DEALS.length) + 1);
  const down = (e) => { const v = st.current; v.down = true; v.resumeAt = Infinity; v.moved = 0; v.px = e.clientX; v.py = e.clientY; e.currentTarget.setPointerCapture?.(e.pointerId); };
  const move = (e) => {
    const v = st.current;
    if (v.down) {
      const dx = e.clientX - v.px, dy = e.clientY - v.py;
      v.px = e.clientX; v.py = e.clientY; v.moved += Math.abs(dx) + Math.abs(dy);
      v.by = Math.max(-70, Math.min(70, v.by + dx * 0.55)); v.bx = Math.max(-30, Math.min(18, v.bx - dy * 0.35));
    } else {
      const r = stage.current.getBoundingClientRect();
      v.hx = -((e.clientY - r.top) / r.height - 0.5) * 10;
    }
  };
  const up = () => { const v = st.current; if (v.down && v.moved < 6) next(); v.down = false; v.resumeAt = performance.now() + 2200; };
  const key = (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); next(); }
    if (e.key === "ArrowLeft") { st.current.by = Math.max(-70, st.current.by - 24); st.current.resumeAt = performance.now() + 2200; }
    if (e.key === "ArrowRight") { st.current.by = Math.min(70, st.current.by + 24); st.current.resumeAt = performance.now() + 2200; }
  };
  const on = true;
  const deal = DEALS[n - 1];
  // The next deal comes up by itself every few seconds, unless someone is playing with the earbuds.
  useEffect(() => {
    if (reducedMotion()) return undefined;
    const id = setInterval(() => { const v = st.current; if (!v.inside && !v.down) setN((x) => (x % DEALS.length) + 1); }, 5200);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="mx-auto w-full max-w-[520px]">
      <div className="relative mx-auto w-[min(100%,clamp(290px,54vh,500px))]">
        <div
          ref={stage} role="button" tabIndex={0} aria-pressed={on}
          aria-label={`Birbal earbuds playing: ${deal.who}. Press for the next deal. Arrow keys turn them.`}
          onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
          onPointerEnter={() => { st.current.inside = true; }} onPointerLeave={() => { const v = st.current; v.inside = false; v.hx = 0; }}
          onKeyDown={key}
          className="relative aspect-square w-full cursor-grab touch-pan-y select-none overflow-hidden rounded-full border-[3px] border-haldi/70 bg-paper shadow-lift outline-offset-4 active:cursor-grabbing"
          style={{ perspective: 1200 }}>
          <div aria-hidden="true" className="absolute inset-0" style={{ background: "radial-gradient(62% 62% at 50% 46%, #FFF9EA 0%, rgba(252,240,205,.9) 55%, rgba(240,205,140,.55) 100%)" }} />
          <div aria-hidden="true" className="absolute inset-0 opacity-50" style={{ backgroundImage: "radial-gradient(rgba(34,40,90,.16) 1px, transparent 1.3px)", backgroundSize: "20px 20px", WebkitMaskImage: "radial-gradient(70% 70% at 50% 50%, #000 25%, transparent 100%)", maskImage: "radial-gradient(70% 70% at 50% 50%, #000 25%, transparent 100%)" }} />
          <div className="absolute left-1/2 top-[50%]" style={{ width: 0, height: 0, transformStyle: "preserve-3d", transform: `translateY(${-40 * k}px) scale(${k})` }}>
            <div ref={scene} style={{ transformStyle: "preserve-3d", position: "absolute", left: 0, top: 0 }}>
              <Earbud side={1} x={-122} on={on} delay={0} />
              <Earbud side={-1} x={122} on={on} delay={-1.6} />
            </div>
          </div>
          <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-[5%] flex justify-center">
            <span className="inline-flex items-center gap-2 rounded-full border border-rule bg-card/90 px-4 py-2 text-[13px] font-semibold text-ink-soft shadow-float backdrop-blur">
              <Rotate3d size={16} aria-hidden="true" /> Drag to rotate
            </span>
          </div>
        </div>

        {/* the deal being played: pinned over the edge of the circle */}
        <div key={n} className="lp-pop pointer-events-none absolute inset-0">
          <div className="pinned absolute -left-3 top-[5%] w-[42%] max-w-[190px] -rotate-2 p-3 text-left shadow-lift">
            <p className="label !text-[10px]">The lender says</p>
            <p className="font-serif text-[18px] italic leading-tight text-ink">{deal.said}</p>
          </div>
          <div className="absolute -right-3 bottom-[15%] w-[42%] max-w-[190px] rotate-2 rounded-2xl bg-ink p-3 text-left text-paper shadow-lift">
            <p className="label !text-[10px] !text-haldi">Birbal, in your ear</p>
            <p className="font-serif text-[18px] italic leading-tight">{deal.whisper}</p>
            <div className="mt-2 flex h-4 items-end gap-[3px]" aria-hidden="true">
              {Array.from({ length: 18 }, (_, i) => <span key={i} className="lp-eq w-[3px] rounded-full bg-haldi" style={{ height: `${6 + ((i * 7) % 11)}px`, animationDelay: `${-(i * 83) % 1100}ms` }} />)}
            </div>
          </div>
        </div>
      </div>

      <div className="mt-4 text-center">
        <p className="label !text-[10px] !text-sindoor">{deal.who}</p>
        <p key={n} className="lp-pop mt-1 font-serif text-[clamp(19px,2vw,24px)] italic leading-tight text-ink">{NOTES[n - 1]}</p>
        <div className="mt-3 flex items-center justify-center gap-2" role="group" aria-label="Choose a deal">
          {DEALS.map((d, k) => (
            <button key={d.who} type="button" aria-label={`Deal ${k + 1} of ${DEALS.length}: ${d.who}`} aria-current={k + 1 === n} onClick={() => setN(k + 1)}
              className={`h-2.5 rounded-full transition-all duration-300 ${k + 1 === n ? "w-7 bg-sindoor" : "w-2.5 bg-ink/25 hover:bg-ink/50"}`} />
          ))}
        </div>
      </div>
    </div>
  );
}

function Hero() {
  const scripts = [["अ", "Hindi"], ["অ", "Bengali"], ["A", "English"], ["த", "Tamil"], ["+8", "more"]];
  return (
    <section id="hero" className="relative flex min-h-[100svh] flex-col overflow-hidden pt-[72px] lg:h-[100svh] lg:min-h-[580px]">
      <div aria-hidden="true" className="pointer-events-none absolute -left-40 top-20 h-[520px] w-[520px] rounded-full bg-haldi/25 blur-3xl" />
      <div className="relative mx-auto grid w-full max-w-[1360px] flex-1 items-center gap-8 px-5 py-5 lg:grid-cols-[1.08fr_1fr] lg:gap-16 lg:px-10">
        <div>
          <p className="lp-pop label mb-5 flex items-center gap-3"><span className="inline-block h-2.5 w-2.5 bg-sindoor" aria-hidden="true" />India runs on voice</p>
          <p className="font-serif text-[clamp(24px,2.9vw,37px)] italic leading-none text-ink">akbar had birbal.</p>
          <h1 className="poster mt-1 flex items-end text-[clamp(60px,min(10.5vw,19vh),155px)] text-ink">Birbal<span className="stop mb-[0.07em]" /></h1>
          <p className="font-serif text-[clamp(24px,2.9vw,37px)] italic leading-[1.05] text-sindoor">now you have one in your ear.</p>
          <p className="mt-[clamp(10px,2.4vh,24px)] max-w-[33rem] text-[clamp(15px,min(1.4vw,2.1vh),17px)] leading-relaxed text-ink-soft">
            Crores of Indians borrow on a spoken promise and nobody tells them what it really costs. Birbal hears the deal in whichever language you speak and <strong className="font-semibold text-ink">whispers the real cost into your earbuds</strong> before you say haan.
          </p>
          <div className="mt-[clamp(12px,3vh,28px)] flex flex-wrap items-center gap-x-6 gap-y-4">
            <MovingButton large>Test our product</MovingButton>
            <a href="#earbuds" className="group inline-flex items-center gap-2 text-[16px] font-semibold text-ink underline decoration-haldi decoration-[3px] underline-offset-[6px] transition-colors hover:text-sindoor">
              See how it whispers <ArrowRight size={18} className="rotate-90 transition-transform group-hover:translate-y-0.5" aria-hidden="true" />
            </a>
          </div>
          <ul className="mt-[clamp(12px,3vh,32px)] flex flex-wrap items-center gap-2.5" aria-label="Auto-detected languages">
            <li className="label mr-1 !text-[10px]">Auto-detects</li>
            {scripts.map(([g, n]) => (
              <li key={n} className="flex items-center gap-2 rounded-full border border-rule bg-card/90 py-1 pl-1 pr-3 shadow-soft">
                <span className="grid h-7 w-7 place-items-center rounded-full bg-ink text-[15px] font-semibold text-paper" style={{ fontFamily: '"Baloo 2","Baloo Da 2",sans-serif' }}>{g}</span>
                <span className="text-[13px] font-semibold text-ink-soft">{n}</span>
              </li>
            ))}
          </ul>
        </div>
        <EarbudsStage />
      </div>

      <div className="lp-marquee-wrap overflow-hidden border-y border-ink bg-ink py-3" aria-label="Phrases Birbal understands">
        <div className="lp-marquee" aria-hidden="true">
          {[...PHRASES, ...PHRASES].map((p, i) => (
            <span key={i} className="flex items-center gap-8 pr-8 font-serif text-[23px] italic text-paper">{p}<span className="inline-block h-2 w-2 bg-haldi" /></span>
          ))}
        </div>
      </div>
    </section>
  );
}

// --- manifesto: words light up as you scroll ------------------------------------------------------

const MANIFESTO = [
  ["Birbal", 0], ["is", 0], ["named", 0], ["for", 0], ["Akbar’s", 0], ["wittiest", 0], ["courtier.", 0],
  ["Now", 0], ["he", 0], ["sits", 0], ["in", 0], ["your", 0], ["ear:", 1], ["he", 0], ["hears", 0], ["the", 0], ["deal", 0], ["in", 0], ["your", 0], ["language,", 0],
  ["does", 0], ["the", 0], ["maths", 0], ["in", 0], ["fixed", 0], ["code,", 0], ["and", 0], ["whispers", 0], ["the", 0], ["real", 1], ["cost", 1], ["before", 0], ["you", 0], ["say", 0], ["haan.", 2],
];

function Manifesto() {
  const ref = useRef(null);
  const p = useScrollProgress(ref);
  const lit = p * 1.25 * MANIFESTO.length;
  return (
    <section ref={ref} aria-label="What Birbal is" className="relative h-[180vh]">
      <div className="sticky top-0 flex h-screen items-center">
        <div className="mx-auto max-w-[1100px] px-5 lg:px-10">
          <p className="label mb-6 !text-sindoor">Who is Birbal</p>
          <p className="font-serif text-[clamp(29px,4.8vw,63px)] leading-[1.08] text-ink">
            {MANIFESTO.map(([w, k], i) => {
              const on = lit > i;
              const color = !on ? "rgba(34,40,90,.16)" : k === 2 ? "#B9423A" : k === 1 ? "#B9423A" : "#22285A";
              return <span key={i} className={`transition-colors duration-300 ${k === 1 || k === 2 ? "italic" : ""}`} style={{ color }}>{w} </span>;
            })}
          </p>
        </div>
      </div>
    </section>
  );
}

// --- numbers ---------------------------------------------------------------------------------------------

function Stats() {
  const items = [
    [<CountUp key="a" to={36} suffix="%" />, "a year", "what “teen rupaye sainkda” really is"],
    [<CountUp key="b" to={12} />, "languages", "four with no key, eight with an AI key"],
    [<CountUp key="c" to={0} />, "audio saved", "terms and payments only, never recordings"],
    [<span key="d">&lt;<CountUp to={2} />s</span>, "to whisper", "our target from end of phrase to first words"],
  ];
  return (
    <section aria-label="Birbal in numbers" className="mx-auto max-w-[1360px] px-5 pb-10 lg:px-10">
      <div className="grid gap-px overflow-hidden rounded-3xl border border-rule bg-rule shadow-float min-[600px]:grid-cols-2 lg:grid-cols-4">
        {items.map(([n, t, d], i) => (
          <Reveal key={t} delay={i * 80} className="bg-card p-6">
            <p className="poster text-[clamp(48px,5.5vw,70px)] leading-[.9] text-ink">{n}</p>
            <p className="mt-2 text-[16px] font-semibold text-sindoor">{t}</p>
            <p className="mt-1 text-[14px] leading-snug text-ink-soft">{d}</p>
          </Reveal>
        ))}
      </div>
    </section>
  );
}

// --- the earbuds: the left panel stays put, and changes with each step you scroll to ------------------

const STEPS = [
  ["01", "The lender speaks", "“Bees hazaar, teen rupaye sainkda.”", "Birbal listens only after you press start. It hears the amount, the rate and the period, and asks when one is missing."],
  ["02", "Birbal does the maths", "3 per ₹100 a month, over 12 months, is 36% a year.", "Fixed, tested code does every figure. An AI model may read the words, but it never works out or says a number."],
  ["03", "A whisper reaches only you", "“Yeh saal ka 36% hai. Bolo: 2 rupaye sainkda.”", "Spoken quietly in your language through your earbuds, with a fair line to say back. Never accept or reject."],
];

function EarbudsSection() {
  const [step, setStep] = useState(0);
  const refs = useRef([]);
  useEffect(() => {
    if (!("IntersectionObserver" in window)) return undefined;
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) setStep(Number(e.target.dataset.i)); });
    }, { rootMargin: "-42% 0px -42% 0px" });
    refs.current.forEach((el) => el && io.observe(el));
    return () => io.disconnect();
  }, []);
  const s = STEPS[step];
  return (
    <section id="earbuds" className="relative bg-ink text-paper">
      <div aria-hidden="true" className="lp-dots absolute inset-0" />
      <div aria-hidden="true" className="absolute -right-24 -top-24 h-[420px] w-[420px] rounded-full bg-haldi/20 blur-3xl" />
      <div className="relative mx-auto grid max-w-[1360px] gap-9 px-5 py-12 lg:grid-cols-2 lg:gap-24 lg:px-10 lg:py-16">
        {/* sticky panel */}
        <div className="lg:sticky lg:top-[96px] lg:self-start">
          <Reveal className="relative mx-auto w-full max-w-[440px] xl:max-w-[520px]">
            <div className="relative aspect-square">
              <div aria-hidden="true" className="absolute inset-[4%] rounded-full bg-paper" />
              <div aria-hidden="true" className={`absolute inset-[4%] rounded-full border-[3px] border-haldi/70 transition-transform duration-700 ${step === 2 ? "scale-[1.04]" : ""}`} />
              <Earbuds className="absolute inset-0 m-auto w-[92%]" />
              <div className="absolute left-[6%] top-[8%] h-20 w-20 overflow-hidden rounded-full border-[3px] border-ink bg-haldi shadow-lift">
                <BirbalAvatar state={step === 2 ? "speaking" : "listening"} wave={false} />
              </div>
              <div key={step} className="pinned lp-pop absolute bottom-[2%] right-0 w-[240px] rotate-2 p-4 !text-ink shadow-lift">
                <p className="label !text-[10px]">{["The lender says", "Fixed-code maths", "Birbal, in your ear"][step]}</p>
                {step === 1 ? (
                  <p className="poster mt-1 text-[37px] leading-none text-sindoor">3 × 12 = 36%</p>
                ) : (
                  <p className="mt-1 font-serif text-[20px] italic leading-tight text-ink">{step === 0 ? "“teen rupaye sainkda.”" : "“Yeh saal ka 36% hai.”"}</p>
                )}
                <div className="mt-3 flex h-6 items-end gap-[3px]" aria-hidden="true">
                  {Array.from({ length: 22 }, (_, i) => (
                    <span key={i} className={`lp-eq w-[4px] rounded-full ${step === 2 ? "bg-sindoor" : "bg-ink/25"}`} style={{ height: `${8 + ((i * 7) % 16)}px`, animationDelay: `${-(i * 83) % 1100}ms` }} />
                  ))}
                </div>
              </div>
            </div>
          </Reveal>
        </div>

        {/* scrolling copy */}
        <div>
          <Reveal>
            <Eyebrow n="01" light>The earbuds</Eyebrow>
            <h2 className="poster !leading-[1.1] text-[clamp(40px,6.3vw,81px)]">A <span className="bar !text-ink">whisper</span><br />only you hear.</h2>
            <p className="mt-5 max-w-[34rem] text-[17px] leading-relaxed text-paper/80">
              No screen to stare at while the other person waits. Put in your earbuds, press start once, and keep your phone in your pocket. It plays through whatever earbuds your phone is connected to, wired or Bluetooth.
            </p>
          </Reveal>
          <ol className="mt-8 space-y-4 lg:mt-12 lg:space-y-0">
            {STEPS.map(([n, title, line, text], i) => (
              <li key={n} ref={(el) => { refs.current[i] = el; }} data-i={i} className="lg:flex lg:min-h-[46vh] lg:items-center">
                <SpotCard dark className={`w-full rounded-2xl border p-6 transition-all duration-500 ${i === step ? "border-haldi/60 bg-paper/[0.09] lg:scale-100 lg:opacity-100" : "border-paper/15 bg-paper/[0.04] lg:scale-[.97] lg:opacity-40"}`}>
                  <span className="poster text-[37px] leading-none text-haldi" aria-hidden="true">{n}</span>
                  <p className="mt-3 text-[19px] font-semibold">{title}</p>
                  <p className={`mt-2 font-serif text-[23px] italic leading-snug ${i === 2 ? "text-haldi" : "text-paper"}`}>{line}</p>
                  <p className="mt-3 text-[14px] leading-relaxed text-paper/70">{text}</p>
                </SpotCard>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}

// --- auto language detection ---------------------------------------------------------------------

const SAMPLES = [
  { id: "hi", lang: "Hindi", native: "हिन्दी", script: "Devanagari", voice: "hi-IN",
    heard: "बीस हज़ार रुपये, महीने का तीन रुपये सैकड़ा।", whisper: "यह साल का 36% है। 12 महीने में 7,200 रुपये ब्याज।", say: "बोलो: 2 रुपये सैकड़ा", unit: "साल" },
  { id: "hl", lang: "Hinglish", native: "Hinglish", script: "Latin", voice: "hi-IN",
    heard: "Bees hazaar, mahine ka teen rupaye sainkda.", whisper: "Yeh saal ka 36% hai. 12 mahine mein 7,200 byaaj.", say: "Bolo: 2 rupaye sainkda", unit: "saal" },
  { id: "bn", lang: "Bengali", native: "বাংলা", script: "Bengali", voice: "bn-IN",
    heard: "বিশ হাজার টাকা, মাসে দুই টাকা সুদ।", whisper: "এটা বছরে ২৪%। ১২ মাসে সুদ ৪,৮০০ টাকা।", say: "বলুন: মাসে দেড় টাকা", unit: "বছর" },
  { id: "en", lang: "English", native: "English", script: "Latin", voice: "en-IN",
    heard: "Twenty thousand rupees, three percent a month.", whisper: "That’s 36% a year. ₹7,200 interest over 12 months.", say: "Say: 2% a month", unit: "year" },
];
const FIGURES = { hi: "36%", hl: "36%", bn: "২৪%", en: "36%" };

function Typed({ text }) {
  const [n, setN] = useState(reducedMotion() ? text.length : 0);
  useEffect(() => {
    if (reducedMotion()) { setN(text.length); return undefined; }
    setN(0);
    const id = setInterval(() => setN((v) => (v >= text.length ? (clearInterval(id), v) : v + 1)), 26);
    return () => clearInterval(id);
  }, [text]);
  return <>{text.slice(0, n)}<span className="lp-caret ml-0.5 inline-block h-[1em] w-[2px] translate-y-[3px] bg-sindoor" aria-hidden="true" /></>;
}

function LanguageDetect() {
  const [i, setI] = useState(0);
  const [auto, setAuto] = useState(!reducedMotion());
  useEffect(() => {
    if (!auto) return undefined;
    const id = setInterval(() => setI((v) => (v + 1) % SAMPLES.length), 6200);
    return () => clearInterval(id);
  }, [auto]);
  const s = SAMPLES[i];
  return (
    <section id="language" className="mx-auto max-w-[1360px] px-5 lg:px-10 py-9 lg:py-12">
      <Reveal className="max-w-[46rem]">
        <Eyebrow n="02">Auto language detection</Eyebrow>
        <h2 className="poster !leading-[1.08] text-[clamp(37px,5.7vw,72px)] text-ink">Just <span className="bar">speak.</span></h2>
        <p className="mt-5 font-serif text-[clamp(18px,2.4vw,27px)] italic leading-[1.1] text-sindoor">Birbal works out the language from every phrase.</p>
        <p className="mt-5 max-w-[36rem] text-[16px] leading-relaxed text-ink-soft">
          There is no menu to fiddle with mid-deal. The picker starts on <strong className="font-semibold text-ink">Auto</strong>: Birbal reads the script and the words of each phrase, then replies, and speaks, in that same language. Switch from Hindi to English halfway and it follows.
        </p>
      </Reveal>

      <Reveal className="mt-8 grid gap-5 lg:grid-cols-[280px_1fr]">
        <div role="tablist" aria-label="Try a language" className="flex gap-3 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible lg:pb-0">
          {SAMPLES.map((x, k) => (
            <button key={x.id} role="tab" aria-selected={k === i} type="button"
              onClick={() => { setI(k); setAuto(false); }}
              className={`group min-h-[62px] min-w-[180px] shrink-0 rounded-2xl border px-5 py-3 text-left transition-all duration-200 lg:min-w-0 ${k === i ? "border-ink bg-ink text-paper shadow-lift" : "border-rule bg-card text-ink shadow-soft hover:border-ink/40 hover:shadow-float"}`}>
              <span className="block text-[18px] font-semibold leading-tight">{x.native}</span>
              <span className={`label mt-1 block !text-[10px] ${k === i ? "!text-haldi" : ""}`}>{x.script} script</span>
            </button>
          ))}
          <button type="button" onClick={() => setAuto((a) => !a)} className="btn-quiet !min-h-[44px] shrink-0 text-[14px] hover:bg-ink hover:text-paper lg:mt-1">
            {auto ? "Pause the demo" : "Play the demo"}
          </button>
        </div>

        <div className="surface relative overflow-hidden p-5 shadow-lift lg:p-8" aria-live="polite">
          <div aria-hidden="true" className="absolute right-0 top-0 h-40 w-40 rounded-bl-full bg-haldi/25" />
          <div key={s.id} className="lp-pop relative">
            <p className="label flex items-center gap-2"><Mic size={14} aria-hidden="true" /> Heard</p>
            <p className="mt-2 min-h-[2.6em] font-serif text-[clamp(18px,2.4vw,25px)] italic leading-[1.15] text-ink" lang={s.id === "hi" ? "hi" : s.id === "bn" ? "bn" : "en"}>
              “<Typed text={s.heard} />”
            </p>

            <div className="mt-6 grid gap-3 min-[600px]:grid-cols-3">
              {[["Script", s.script], ["Language", s.lang], ["Replying in", `${s.native} · ${s.voice}`]].map(([k, v], j) => (
                <div key={k} className="lp-pop rounded-xl border border-rule bg-paper p-3" style={{ animationDelay: `${200 + j * 140}ms` }}>
                  <p className="label !text-[10px]">{k}</p>
                  <p className="mt-1 flex items-center gap-2 text-[16px] font-semibold text-ink">
                    {j === 1 && <Check size={16} className="text-bank" strokeWidth={3} aria-hidden="true" />}{v}
                  </p>
                </div>
              ))}
            </div>

            <div className="lp-pop mt-6 rounded-2xl bg-ink p-5 text-paper" style={{ animationDelay: "600ms" }}>
              <p className="label !text-haldi">Whisper</p>
              <div className="mt-2 flex flex-wrap items-end gap-x-4 gap-y-1">
                <span className="poster text-[clamp(45px,6.3vw,63px)] leading-[.85]">{FIGURES[s.id]}</span>
                <span className="pb-1 font-serif text-[21px] italic text-haldi">{s.unit}</span>
              </div>
              <p className="mt-3 text-[16px] leading-snug text-paper/90">{s.whisper}</p>
              <p className="mt-4 inline-block rounded-full bg-haldi px-4 py-2 text-[15px] font-semibold text-ink">{s.say}</p>
            </div>
          </div>
        </div>
      </Reveal>
      <p className="mt-5 text-[14px] text-ink-soft">Picking a language yourself fixes the replies to it. Very short phrases and Urdu script never switch the language, because speech engines sometimes write short Hindi in Urdu script.</p>
    </section>
  );
}

// --- multilingual -------------------------------------------------------------------------------------

const TIER1 = [
  ["हिन्दी", "Hindi", "Devanagari"], ["Hinglish", "Hindi in Latin letters", "the way people text"],
  ["বাংলা", "Bengali", "Bengali script"], ["English", "Indian English", "Latin"],
];
const TIER2 = [["தமிழ்", "Tamil"], ["తెలుగు", "Telugu"], ["मराठी", "Marathi"], ["ગુજરાતી", "Gujarati"], ["ಕನ್ನಡ", "Kannada"], ["മലയാളം", "Malayalam"], ["ਪੰਜਾਬੀ", "Punjabi"], ["اردو", "Urdu"]];

function Languages_() {
  return (
    <section id="languages" className="relative border-y border-rule bg-card/60">
      <div className="mx-auto max-w-[1360px] px-5 lg:px-10 py-9 lg:py-12">
        <Reveal className="grid items-end gap-5 lg:grid-cols-[1.2fr_1fr] lg:gap-20">
          <div>
            <Eyebrow n="03">Multilingual</Eyebrow>
            <h2 className="poster !leading-[1.22] text-[clamp(37px,5.7vw,72px)] text-ink">One voice,<br /><span className="text-sindoor">every</span> <span className="bar">language.</span></h2>
          </div>
          <p className="max-w-[28rem] text-[16px] leading-relaxed text-ink-soft">
            Loans in India are spoken in dozens of languages, often mixed in one sentence. Birbal handles number words like <em className="font-serif text-[17px]">dedh, dhai, saade teen</em> and the Hindi, Bengali and Latin-script spellings of each.
          </p>
        </Reveal>

        <div className="mt-7 grid gap-4 min-[600px]:grid-cols-2 lg:grid-cols-4">
          {TIER1.map(([native, name, note], i) => (
            <Reveal key={name} delay={i * 90}>
              <SpotCard className="surface h-full p-5 transition-transform duration-300 hover:-translate-y-1">
                <p className="label flex items-center gap-1.5 !text-bank"><WifiOff size={13} aria-hidden="true" /> Works with no key</p>
                <p className="mt-6 text-[clamp(29px,3.6vw,37px)] font-semibold leading-none text-ink" style={{ fontFamily: '"Baloo 2","Baloo Da 2",Anton,sans-serif' }}>{native}</p>
                <p className="mt-3 text-[16px] font-semibold text-ink">{name}</p>
                <p className="text-[14px] text-ink-soft">{note}</p>
              </SpotCard>
            </Reveal>
          ))}
        </div>

        <Reveal className="mt-5" delay={120}>
          <SpotCard className="relative overflow-hidden rounded-3xl bg-ink p-5 text-paper shadow-lift" dark>
            <div aria-hidden="true" className="lp-dots absolute inset-0 opacity-70" />
            <div className="relative grid items-center gap-5 lg:grid-cols-[280px_1fr]">
              <div>
                <p className="label flex items-center gap-2 !text-haldi"><Globe size={14} aria-hidden="true" /> And eight more</p>
                <p className="mt-3 text-[18px] font-semibold leading-snug">Tamil to Urdu, when an AI key is set.</p>
                <p className="mt-2 text-[14px] leading-relaxed text-paper/70">Without a key these show “AI key not set” with a one-tap switch back to a supported language. Never a wrong number.</p>
              </div>
              <ul className="flex flex-wrap gap-3">
                {TIER2.map(([native, name]) => (
                  <li key={name} className="rounded-full border border-paper/20 bg-paper/[0.07] py-2 pl-5 pr-4 transition-colors hover:border-haldi hover:bg-paper/10">
                    <span className="text-[18px] font-semibold leading-none" lang={name === "Urdu" ? "ur" : undefined}>{native}</span>
                    <span className="label ml-2 !text-[10px] !text-paper/60">{name}</span>
                  </li>
                ))}
              </ul>
            </div>
          </SpotCard>
        </Reveal>
      </div>
    </section>
  );
}

// --- how it works / bento ------------------------------------------------------------------------------

function Bento() {
  const card = "surface h-full w-full p-5 transition-transform duration-300 hover:-translate-y-1";
  return (
    <section id="how" className="mx-auto max-w-[1360px] px-5 lg:px-10 py-9 lg:py-12">
      <Reveal>
        <Eyebrow n="04">What it does</Eyebrow>
        <h2 className="poster !leading-[1.08] text-[clamp(37px,5.7vw,72px)] text-ink">A whisper <span className="bar">during.</span></h2>
        <p className="mt-4 font-serif text-[clamp(18px,2.4vw,27px)] italic leading-[1.1] text-sindoor">A record after.</p>
      </Reveal>

      <div className="mt-7 grid gap-4 lg:grid-cols-6">
        <Reveal className="flex lg:col-span-4">
          <SpotCard className={`${card} !bg-[#FBF1D9] !p-5`}>
            <p className="label"><Calculator size={13} className="mr-1.5 inline" aria-hidden="true" />Whisper the real cost</p>
            <p className="mt-3 max-w-[30rem] font-serif text-[clamp(18px,2.1vw,24px)] italic leading-[1.1]">“Teen rupaye sainkda” becomes 36% a year, said in your language.</p>
            <div className="mt-5 space-y-4">
              {[["Moneylender", "36%", "₹7,200", 100, "bg-sindoor", "text-sindoor"], ["Bank (KCC)", "7%", "₹1,400", 19.5, "bg-bank", "text-bank"]].map(([who, r, amt, w, bg, tx]) => (
                <div key={who} className="flex items-center gap-4">
                  <div className="w-[110px] shrink-0"><p className="font-semibold">{who}</p><p className="text-[13px] text-ink-soft">{r} a year</p></div>
                  <div className="flex min-w-0 flex-1 items-center gap-3">
                    <div className="h-9 min-w-0 flex-1"><span className={`block h-full rounded-lg ${bg} origin-left motion-safe:animate-bar-grow`} style={{ width: `${w}%` }} /></div>
                    <span className={`poster w-[96px] shrink-0 text-[23px] ${tx}`}>{amt}</span>
                  </div>
                </div>
              ))}
            </div>
            <p className="mt-5 text-[12px] text-ink-soft">Interest on ₹20,000 for one year, simple interest. Reference rates: 36% is the common small-farmer rate (RBI-funded NSSO study, 2012–13); KCC 7% (RBI).</p>
          </SpotCard>
        </Reveal>

        <Reveal className="flex lg:col-span-2" delay={80}>
          <SpotCard className={`${card} !bg-haldi`}>
            <p className="label !text-ink"><CircleHelp size={13} className="mr-1.5 inline" aria-hidden="true" />Ask when unsure</p>
            <p className="poster mt-5 text-[clamp(27px,3.1vw,37px)] text-ink">Mahine ka ya saal ka?</p>
            <p className="mt-4 text-[14px] leading-snug text-ink">If a term is missing or unclear, Birbal gives you a question to ask the lender. It never guesses a number.</p>
          </SpotCard>
        </Reveal>

        <Reveal className="flex lg:col-span-2" delay={60}>
          <SpotCard className={`${card} !bg-[#F8E7E3]`}>
            <p className="label"><Scale size={13} className="mr-1.5 inline" aria-hidden="true" />Facts, not advice</p>
            <p className="mt-4 font-serif text-[21px] italic leading-tight">“Bolo: 2 rupaye sainkda.”</p>
            <p className="mt-3 text-[14px] leading-snug text-ink-soft">A fair line to say back, and cheaper options to ask about. Birbal never says accept or reject.</p>
          </SpotCard>
        </Reveal>

        <Reveal className="flex lg:col-span-2" delay={120}>
          <SpotCard className={`${card} !bg-[#E6F0E8]`}>
            <p className="label"><ReceiptText size={13} className="mr-1.5 inline" aria-hidden="true" />Spoken receipt</p>
            <p className="mt-4 font-serif text-[18px] italic leading-snug">“Tay hua: 20,000, 2 rupaye sainkda mahina, 10 mahine.”</p>
            <span className="stamp mt-4 text-[18px]">Aap: haan</span>
            <p className="mt-3 text-[13px] text-ink-soft">Read back aloud, confirmed by your “haan”. Not a legal contract.</p>
          </SpotCard>
        </Reveal>

        <Reveal className="flex lg:col-span-2" delay={180}>
          <SpotCard className={card}>
            <p className="label"><Check size={13} className="mr-1.5 inline" aria-hidden="true" />Your repayment record</p>
            <table className="mt-4 w-full border-collapse text-[14px]">
              <thead>
                <tr className="border-b-2 border-ink/80 text-left">
                  <th scope="col" className="label pb-2 pr-3 font-semibold">Date</th>
                  <th scope="col" className="label pb-2 pr-6 text-left font-semibold">Paid</th>
                  <th scope="col" className="label pb-2 text-left font-semibold">Status</th>
                </tr>
              </thead>
              <tbody>
                {[["12 Nov", "₹600", true], ["29 Oct", "₹600", true], ["15 Oct", "₹600", false]].map(([d, a, ok]) => (
                  <tr key={d} className="border-b border-dashed border-rule">
                    <td className="py-2.5 pr-3 font-mono text-[13px] text-ink-soft">{d}</td>
                    <td className="py-2.5 pr-6 text-left font-semibold tabular-nums">{a}</td>
                    <td className="py-2.5 text-left">
                      <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 font-mono text-[10px] font-semibold uppercase tracking-[0.08em] ${ok ? "bg-bank/10 text-bank" : "bg-ink/[0.06] text-ink-soft"}`}>
                        {ok && <Check size={11} strokeWidth={3} aria-hidden="true" />}{ok ? "Lender confirmed" : "You logged"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row" className="pt-3 text-left font-semibold">Total repaid</th>
                  <td className="pt-3 text-left font-semibold tabular-nums">₹1,800</td>
                  <td />
                </tr>
              </tfoot>
            </table>
            <p className="mt-4 text-[14px] text-ink-soft">Ask <em className="font-serif text-[16px]">“Kitna baaki hai?”</em> and hear the balance.</p>
          </SpotCard>
        </Reveal>
      </div>
    </section>
  );
}

// --- trust ----------------------------------------------------------------------------------------------------

function Trust() {
  const items = [
    [Calculator, "Maths is fixed code", "An AI model may read the terms. It never works out or says a number; every figure comes from tested code."],
    [Lock, "Never saves audio", "Birbal keeps terms and payments only. Speech goes to the speech service just to be turned into text."],
    [Scale, "Facts, not advice", "Real cost, comparisons and questions to ask. It does not tell you to take or refuse a deal, bar one plain warning at 180% a year or more."],
    [WifiOff, "Works with no key", "Browser speech and built-in rules run out of the box. Keys only add better accuracy and AI help."],
  ];
  return (
    <section id="trust" className="mx-auto max-w-[1360px] px-5 lg:px-10 pb-4">
      <div className="relative overflow-hidden rounded-[32px] bg-ink p-5 text-paper shadow-lift lg:p-7">
        <div aria-hidden="true" className="absolute -right-20 -top-20 h-72 w-72 rounded-full bg-haldi/30 blur-3xl" />
        <Reveal className="relative max-w-[40rem]">
          <Eyebrow n="05" light>Safe by design</Eyebrow>
          <h2 className="font-serif text-[clamp(24px,3.3vw,39px)] italic leading-[1.04]">Nobody protects the borrower at the moment of the deal. <span className="text-haldi">Birbal does.</span></h2>
        </Reveal>
        <div className="relative mt-8 grid gap-4 min-[600px]:grid-cols-2 lg:grid-cols-4">
          {items.map(([I, t, d], i) => (
            <Reveal key={t} delay={i * 80}>
              <SpotCard dark className="h-full rounded-2xl border border-paper/15 bg-paper/[0.05] p-5">
                <span className="grid h-10 w-10 place-items-center rounded-xl bg-haldi text-ink"><I size={20} aria-hidden="true" /></span>
                <p className="mt-4 text-[16px] font-semibold">{t}</p>
                <p className="mt-1.5 text-[14px] leading-relaxed text-paper/75">{d}</p>
              </SpotCard>
            </Reveal>
          ))}
        </div>
        <p className="relative mt-6 flex items-start gap-2 text-[13px] text-paper/60">
          <ShieldCheck size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
          Deals and receipts are saved on our server, tied to your browser by a cookie. With an AI key set, the text of what Birbal hears (never audio) goes to the AI provider.
        </p>
      </div>
    </section>
  );
}

// --- who ---------------------------------------------------------------------------------------------------------

const ART = {
  kisan: (
    <svg viewBox="0 0 300 170" preserveAspectRatio="xMidYMax slice" className="absolute inset-0 h-full w-full" aria-hidden="true">
      <rect width="300" height="170" fill="#DCE8D6" />
      <circle cx="238" cy="38" r="20" fill="#E6B04B" />
      <path d="M0 150 Q75 118 150 142 T300 130 V170 H0Z" fill="#2E7A4E" />
      <path d="M0 162 Q90 138 170 158 T300 150 V170 H0Z" fill="#1F5C39" />
      <g stroke="#F3EEE3" strokeWidth="3" strokeLinecap="round"><path d="M40 150V120M60 148V114M80 150V122M100 146V116" /></g>
      <circle cx="170" cy="92" r="14" fill="#F3EEE3" />
      <path d="M146 150 Q148 112 170 108 Q192 112 194 150Z" fill="#22285A" />
      <path d="M150 84 H190 L180 76 H160Z" fill="#B9423A" />
    </svg>
  ),
  redi: (
    <svg viewBox="0 0 300 170" preserveAspectRatio="xMidYMax slice" className="absolute inset-0 h-full w-full" aria-hidden="true">
      <rect width="300" height="170" fill="#F6E3B4" />
      <rect x="40" y="96" width="150" height="14" rx="4" fill="#22285A" />
      <path d="M46 110 V150 M184 110 V150" stroke="#22285A" strokeWidth="6" />
      <circle cx="62" cy="152" r="12" fill="#161B45" /><circle cx="172" cy="152" r="12" fill="#161B45" />
      <path d="M40 96 Q115 40 190 96Z" fill="#B9423A" />
      <g fill="#E6B04B"><circle cx="80" cy="88" r="7" /><circle cx="104" cy="90" r="7" /><circle cx="128" cy="88" r="7" /><circle cx="152" cy="90" r="7" /></g>
      <circle cx="238" cy="96" r="14" fill="#22285A" />
      <path d="M216 150 Q218 112 238 108 Q258 112 260 150Z" fill="#E6B04B" />
    </svg>
  ),
  group: (
    <svg viewBox="0 0 300 170" preserveAspectRatio="xMidYMax slice" className="absolute inset-0 h-full w-full" aria-hidden="true">
      <rect width="300" height="170" fill="#2F3C80" />
      <circle cx="80" cy="96" r="13" fill="#22285A" /><path d="M58 150 Q60 112 80 108 Q100 112 102 150Z" fill="#B9423A" />
      <circle cx="150" cy="86" r="14" fill="#22285A" /><path d="M126 150 Q128 104 150 98 Q172 104 174 150Z" fill="#E6B04B" />
      <circle cx="220" cy="96" r="13" fill="#22285A" /><path d="M198 150 Q200 112 220 108 Q240 112 242 150Z" fill="#2E7A4E" />
      <circle cx="150" cy="54" r="18" fill="#F3EEE3" />
      <text x="150" y="62" fontSize="22" fontWeight="700" textAnchor="middle" fill="#22285A" fontFamily="Anton,Impact,sans-serif">₹</text>
    </svg>
  ),
};

function Who() {
  const people = [
    ["kisan", "Kisan", "“Fasal se pehle paise chahiye the.”", "Seed and fertiliser on credit. Birbal says what it costs, and that KCC lends cheaper.", "Meri deal check karo", false],
    ["redi", "Redi-wala", "“Subah maal, shaam ko hisaab.”", "Daily stock on credit. Ask about PM SVANidhi, and what the rate adds up to.", "Rate samjhiye", false],
    ["group", "Mahila group", "“Sab ne suna, sab ne haan kaha.”", "Hear the deal together and keep a spoken receipt everyone agreed to.", "Receipt dekhiye", true],
  ];
  return (
    <section className="mx-auto max-w-[1360px] px-5 py-10 lg:px-10 lg:py-14">
      <Reveal>
        <Eyebrow n="06">Aapki kahani</Eyebrow>
        <h2 className="poster !leading-[1.08] text-[clamp(33px,5.0vw,66px)] text-ink">Yeh <span className="text-sindoor">aap</span> ho sakte ho.</h2>
        <p className="mt-3 font-serif text-[clamp(18px,2.1vw,25px)] italic text-ink-soft">Kisan, redi-wala, ya mahila group. Jo bhi haath milaakar udhaar leta hai.</p>
      </Reveal>
      <div className="mt-7 grid gap-5 min-[600px]:grid-cols-2 lg:grid-cols-3">
        {people.map(([art, who, quote, text, cta, dark], i) => (
          <Reveal key={who} delay={i * 90} className="flex">
            <a href={APP} className={`group flex w-full flex-col overflow-hidden rounded-3xl border transition-all duration-300 hover:-translate-y-1 hover:shadow-lift ${dark ? "border-ink bg-ink text-paper" : "border-rule bg-card text-ink shadow-float"}`}>
              <div className="relative h-[200px] shrink-0 overflow-hidden">{ART[art]}</div>
              <div className="flex flex-1 flex-col gap-2 p-6">
                <p className={`label ${dark ? "!text-paper/70" : ""}`}>{who}</p>
                <p className="font-serif text-[22px] italic leading-tight">{quote}</p>
                <p className={`text-[14px] leading-relaxed ${dark ? "text-paper/75" : "text-ink-soft"}`}>{text}</p>
                <span className="mt-auto inline-flex items-center gap-2 pt-3 text-[15px] font-semibold">{cta} <ArrowRight size={16} className="transition-transform group-hover:translate-x-1" aria-hidden="true" /></span>
              </div>
            </a>
          </Reveal>
        ))}
      </div>
    </section>
  );
}

function FinalCta() {
  return (
    <section className="mx-auto max-w-[1360px] px-5 lg:px-10 pb-14">
      <Reveal>
        <div className="relative overflow-hidden rounded-[36px] bg-haldi p-5 text-ink shadow-lift lg:p-8">
          <div aria-hidden="true" className="lp-dots absolute inset-0 opacity-0" />
          <div className="relative flex flex-wrap items-center justify-between gap-8">
            <div className="max-w-[40rem]">
              <h2 className="poster text-[clamp(30px,5.0vw,63px)]">Every spoken deal should leave with a <span className="text-ledger">receipt.</span></h2>
              <p className="mt-4 font-serif text-[clamp(17px,2.1vw,24px)] italic leading-[1.1]">Akbar had Birbal. Now you have one in your ear.</p>
            </div>
            <MovingButton large light>Test Birbal now</MovingButton>
          </div>
        </div>
      </Reveal>
    </section>
  );
}

// Colours cycle through the bars: mostly pale, with haldi and rust accents.
const WAVE_TONES = ["rgba(230,176,75,.85)", "rgba(230,176,75,.4)", "rgba(243,238,227,.2)", "rgba(230,176,75,.62)", "rgba(185,66,58,.85)", "rgba(243,238,227,.14)"];

/** A live-looking sound wave: each bar swells and falls on its own beat, under a slow envelope. */
function SoundWave() {
  const n = 120;
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-0 flex h-[96px] items-center justify-between gap-[5px] overflow-hidden px-2">
      {Array.from({ length: n }, (_, i) => {
        const envelope = 0.45 + 0.55 * Math.abs(Math.sin(i * 0.19) * Math.cos(i * 0.047));
        const h = Math.round(14 + envelope * 64);
        return (
          <span key={i} className="lp-eq w-[5px] shrink-0 rounded-full"
            style={{
              height: `${h}px`, background: WAVE_TONES[(i * 5) % WAVE_TONES.length],
              animationDuration: `${2.2 + ((i * 37) % 90) / 100}s`, animationDelay: `${-((i * 131) % 3200)}ms`,
            }} />
        );
      })}
    </div>
  );
}

function Footer() {
  const link = "text-paper/75 transition-colors hover:text-paper";
  return (
    <footer id="footer" className="relative overflow-hidden bg-[#161B45] text-paper">
      <SoundWave />
      <div className="relative mx-auto max-w-[1360px] px-5 pb-8 pt-[104px] lg:px-10">
        <div className="flex flex-wrap justify-between gap-x-14 gap-y-10">
          <div className="flex max-w-[26rem] flex-col gap-3">
            <Wordmark className="text-[44px]" />
            <p className="font-serif text-[22px] italic leading-tight text-haldi">Kaan mein salah, deal ke waqt.</p>
            <p className="text-[14px] leading-relaxed text-paper/70">A voice coach that whispers the real cost of an informal loan, before you say haan. Hindi, Hinglish, English and Bengali, with eight more on an AI key.</p>
            <a href={APP} className="mt-2 inline-flex min-h-tap items-center gap-2 self-start rounded-full bg-haldi px-6 text-[15px] font-semibold text-ink transition-colors hover:bg-paper">
              Test Birbal <ArrowRight size={16} strokeWidth={2.4} aria-hidden="true" />
            </a>
          </div>
          <nav aria-label="Product" className="flex min-w-[140px] flex-col gap-3 text-[14px]">
            <span className="label !text-haldi">Product</span>
            {NAV.map(([h, l]) => <a key={h} href={h} className={link}>{l}</a>)}
            <a href={APP} className={link}>Open the app</a>
          </nav>
          <nav aria-label="Cheaper credit" className="flex min-w-[160px] flex-col gap-3 text-[14px]">
            <span className="label !text-haldi">Sasta karz, poochiye</span>
            {[["NABARD", "https://www.nabard.org"], ["PM SVANidhi", "https://pmsvanidhi.mohua.gov.in"], ["Reserve Bank of India", "https://www.rbi.org.in"]].map(([l, h]) => (
              <a key={l} href={h} target="_blank" rel="noopener noreferrer" className={link}>{l}</a>
            ))}
          </nav>
          <nav aria-label="Built for" className="flex min-w-[160px] flex-col gap-3 text-[14px]">
            <span className="label !text-haldi">Built for</span>
            <a href="https://www.scaler.com" target="_blank" rel="noopener noreferrer" className={link}>Scaler</a>
            <a href="https://wisprflow.ai" target="_blank" rel="noopener noreferrer" className={link}>Wispr Flow</a>
            <span className="text-paper/75">India Runs on Voice</span>
          </nav>
        </div>
        <div className="mt-9 flex flex-wrap justify-between gap-x-8 gap-y-2 border-t border-paper/15 pt-5 text-[13px] leading-relaxed text-paper/55">
          <span>© 2026 Birbal</span>
          <span className="max-w-[44rem]">Sources: RBI-funded NSSO 2012–13 study, RBI (13 Jan 2026), NAFIS 2021–22. Birbal gives information, not financial advice.</span>
        </div>
      </div>
    </footer>
  );
}

export default function Landing() {
  const root = useRef(null);
  useEffect(() => {
    document.title = "Birbal – a whisper in your ear before you say haan";
    document.documentElement.classList.add("is-landing"); // larger graph-paper squares on this page only
    return () => document.documentElement.classList.remove("is-landing");
  }, []);
  // One scroll listener feeds the progress bar and the parallax drift (--sy).
  useEffect(() => {
    if (reducedMotion()) return undefined;
    const bar = document.getElementById("lp-progress");
    let raf = 0;
    const on = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const y = window.scrollY, max = document.documentElement.scrollHeight - window.innerHeight;
        root.current?.style.setProperty("--sy", String(Math.round(y)));
        if (bar) bar.style.transform = `scaleX(${max > 0 ? y / max : 0})`;
      });
    };
    on(); window.addEventListener("scroll", on, { passive: true });
    return () => { cancelAnimationFrame(raf); window.removeEventListener("scroll", on); };
  }, []);
  return (
    <div id="top" ref={root} className="overflow-x-clip">
      <a href="#earbuds" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-ink focus:px-4 focus:py-2 focus:text-paper">Skip to content</a>
      <ScrollBar />
      <Nav />
      <main>
        <Hero />
        <Manifesto />
        <Stats />
        <EarbudsSection />
        <LanguageDetect />
        <Languages_ />
        <Bento />
        <Trust />
        <Who />
        <FinalCta />
      </main>
      <Footer />
    </div>
  );
}
