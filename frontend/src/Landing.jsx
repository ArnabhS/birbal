// The home page. "Try our product" goes to the app at #/app (see main.jsx).
// Look: the pitch deck's poster (cream grid paper, navy condensed type, rust full stop,
// haldi bars), built from shadcn-style surfaces and Aceternity-style effects in plain
// React + Tailwind + CSS, so no extra dependency.

import {
  ArrowRight, Calculator, Check, CircleHelp, Ear, Globe, Headphones, Languages, Lock, Mic, ReceiptText, Scale,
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
      <span className={`inline-flex items-center gap-3 rounded-full font-body font-semibold transition-colors duration-200 ${large ? "min-h-[52px] px-8 text-[17px]" : "min-h-tap px-7 text-[16px]"} ${light ? "bg-paper text-ink group-hover:bg-haldi" : "bg-ink text-paper group-hover:bg-ledger"}`}>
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

const Wordmark = ({ className = "text-[24px]" }) => (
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
  const [solid, setSolid] = useState(false);
  useEffect(() => {
    const on = () => setSolid(window.scrollY > 24);
    on(); window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  // At the top: a full-width bar. After a scroll: it narrows into a floating navy pill.
  return (
    <header className="fixed inset-x-0 top-0 z-40 flex justify-center">
      <div
        style={{ maxWidth: solid ? 1100 : "100%", marginTop: solid ? 12 : 0, ...(solid ? {} : { paddingLeft: "max(20px, calc((100% - 1280px) / 2))", paddingRight: "max(12px, calc((100% - 1280px) / 2))" }) }}
        className={`flex w-full items-center justify-between gap-3 py-2 pr-2 transition-[max-width,margin,border-radius,background-color,box-shadow,padding] duration-500 ease-out ${solid ? "backdrop-blur-xl" : ""} ${solid
          ? "mx-3 rounded-full border border-rule bg-card/90 pl-5 shadow-float lg:pl-8"
          : "rounded-none border-b border-transparent bg-transparent"}`}>
        <a href="#top" aria-label="Birbal, back to top" className={`text-ink`}><Wordmark /></a>
        <div className={solid ? "contents" : "flex items-center gap-3 lg:gap-6"}>
        <nav aria-label="Sections" className="hidden items-center gap-1 lg:flex">
          {NAV.map(([href, label]) => (
            <a key={href} href={href} className={`rounded-full px-4 py-2 text-[15px] font-semibold transition-colors duration-300 text-ink-soft hover:bg-ink/5 hover:text-ink`}>{label}</a>
          ))}
        </nav>
        <a href={APP} className={`btn !min-h-[44px] border-2 transition-colors duration-300 border-ink bg-ink text-paper hover:border-ledger hover:bg-ledger`}>
          Try our product <ArrowRight size={16} strokeWidth={2.4} aria-hidden="true" />
        </a>
        </div>
      </div>
    </header>
  );
}

// --- hero --------------------------------------------------------------------------------------

function Hero() {
  const ref = useRef(null);
  const move = (e) => {
    const r = ref.current.getBoundingClientRect();
    ref.current.style.setProperty("--mx", `${e.clientX - r.left}px`);
    ref.current.style.setProperty("--my", `${e.clientY - r.top}px`);
  };
  return (
    <section ref={ref} onMouseMove={move} className="relative overflow-hidden">
      {/* Spotlight: a warm haldi light that follows the pointer (static on touch). */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0"
        style={{ background: "radial-gradient(520px circle at var(--mx, 70%) var(--my, 20%), rgba(230,176,75,.20), transparent 62%)" }} />
      <div className="relative mx-auto grid max-w-[1360px] items-center gap-10 px-5 lg:px-10 pb-8 pt-[88px] lg:grid-cols-[1.15fr_1fr] lg:gap-24 xl:gap-32 lg:pb-10 lg:pt-[92px]">
        <div>
          <p className="lp-pop mb-6 inline-flex items-center gap-2 rounded-full border border-rule bg-card/80 py-1.5 pl-2 pr-4 font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-soft shadow-soft">
            <span className="grid h-6 w-6 place-items-center rounded-full bg-ink text-paper"><Ear size={14} aria-hidden="true" /></span>
            A voice coach in your earbuds
          </p>
          <p className="font-serif text-[clamp(22px,3.4vw,36px)] italic leading-none text-ink">akbar had birbal.</p>
          <h1 className="poster mt-1 flex items-end text-[clamp(67px,14.3vw,167px)] text-ink">Birbal<span className="stop mb-[0.07em]" /></h1>
          <p className="font-serif text-[clamp(22px,3.1vw,33px)] italic leading-[1.05] text-sindoor">now you have one in your ear.</p>
          <p className="mt-5 max-w-[34rem] text-[17px] leading-relaxed text-ink-soft">
            Crores of Indians borrow on a spoken promise and nobody tells them what it really costs. Birbal hears the deal, in whichever language you speak, and <strong className="font-semibold text-ink">whispers the real cost into your earbuds</strong> before you say haan.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-4">
            <MovingButton large>Test our product</MovingButton>
            <a href="#earbuds" className="btn-quiet !min-h-[52px] px-6 text-[16px] hover:bg-ink hover:text-paper">See how it whispers</a>
          </div>
          <ul className="mt-5 flex flex-wrap gap-x-6 gap-y-3 text-[14px] font-semibold text-ink-soft">
            {[[Ear, "Whispers in your earbuds"], [Languages, "Detects your language"], [WifiOff, "Works with no key"]].map(([I, t]) => (
              <li key={t} className="inline-flex items-center gap-2"><I size={17} className="text-sindoor" aria-hidden="true" />{t}</li>
            ))}
          </ul>
        </div>

        {/* the whisper, arriving */}
        <div className="relative mx-auto w-full max-w-[400px] xl:max-w-[480px]">
          <div aria-hidden="true" className="absolute inset-[6%] rounded-full bg-haldi/35 blur-2xl" />
          <div aria-hidden="true" className="absolute inset-[10%] rounded-full border-2 border-dashed border-ink/20" />
          <Earbuds className="relative w-full" />
          <SpotCard className="pinned lp-pop absolute -bottom-2 left-0 w-[220px] -rotate-2 p-4 shadow-lift">
            <p className="label !text-[10px]">The lender says</p>
            <p className="font-serif text-[19px] italic leading-tight text-ink">“teen rupaye sainkda.”</p>
            <div className="mt-2 flex items-end gap-2">
              <span className="poster text-[41px] leading-[.85] text-sindoor">36%</span>
              <span className="pb-1 text-[13px] leading-tight text-ink-soft">a year. ₹7,200 on ₹20,000.</span>
            </div>
          </SpotCard>
          <div className="lp-pop absolute right-0 top-2 flex rotate-2 items-center gap-2 rounded-full bg-ink py-2 pl-2 pr-4 text-paper shadow-lift" style={{ animationDelay: "250ms" }}>
            <span className="grid h-8 w-8 place-items-center rounded-full bg-haldi text-ink"><Headphones size={16} aria-hidden="true" /></span>
            <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.12em]">Only you hear it</span>
          </div>
          <div className="lp-pop absolute bottom-[34%] right-0 rounded-xl bg-haldi px-4 py-2 font-body text-[14px] font-semibold text-ink shadow-lift" style={{ animationDelay: "420ms" }}>
            Bolo: 2 rupaye sainkda
          </div>
        </div>
      </div>
    </section>
  );
}

// --- marquee ------------------------------------------------------------------------------------

const PHRASES = [
  "teen rupaye sainkda", "মাসে দুই টাকা সুদ", "बीस हज़ार, महीने का तीन रुपये सैकड़ा", "three percent a month", "deal pakki",
  "কত বাকি আছে?", "kitna baaki hai?", "रसीद सुनाओ", "mahine ka ya saal ka?", "receipt sunao",
];

function Marquee() {
  const row = PHRASES.map((p) => (
    <span key={p} className="flex items-center gap-5 pr-8 font-serif text-[22px] italic text-paper">
      {p}<span className="inline-block h-2 w-2 bg-haldi" aria-hidden="true" />
    </span>
  ));
  return (
    <section aria-label="Phrases Birbal understands" className="lp-marquee-wrap overflow-hidden border-y border-ink bg-ink py-3">
      <div className="lp-marquee" aria-hidden="true">{row}{row}</div>
      <p className="sr-only">Birbal understands phrases like {PHRASES.join(", ")}.</p>
    </section>
  );
}

// --- the earbuds, properly ----------------------------------------------------------------------

function EarbudsSection() {
  const steps = [
    ["01", "The lender speaks", "“Bees hazaar, teen rupaye sainkda.”", "text-paper"],
    ["02", "Birbal does the maths", "Fixed code, never a guess. 3 per ₹100 a month is 36% a year.", "text-paper"],
    ["03", "A whisper reaches only you", "“Yeh saal ka 36% hai. Bolo: 2 rupaye sainkda.”", "text-haldi"],
  ];
  return (
    <section id="earbuds" className="relative overflow-hidden bg-ink text-paper">
      <div aria-hidden="true" className="lp-dots absolute inset-0" />
      <div aria-hidden="true" className="absolute -right-24 -top-24 h-[420px] w-[420px] rounded-full bg-haldi/20 blur-3xl" />
      <div className="relative mx-auto grid max-w-[1360px] items-center gap-9 px-5 lg:px-10 py-10 lg:py-14 lg:grid-cols-2 lg:gap-24">
        <Reveal className="relative order-2 mx-auto w-full max-w-[440px] xl:max-w-[520px] lg:order-1">
          <div className="relative aspect-square">
            <div aria-hidden="true" className="absolute inset-[4%] rounded-full bg-paper" />
            <div aria-hidden="true" className="absolute inset-[4%] rounded-full border-[3px] border-haldi/70" />
            <Earbuds className="absolute inset-0 m-auto w-[92%]" />
            <div className="absolute left-[6%] top-[8%] h-20 w-20 overflow-hidden rounded-full border-[3px] border-ink bg-haldi shadow-lift sm:h-24 sm:w-24">
              <BirbalAvatar state="speaking" wave={false} />
            </div>
            <div className="pinned absolute bottom-[2%] right-0 w-[205px] rotate-2 p-4 !text-ink shadow-lift">
              <p className="label !text-[10px]">Birbal, in your ear</p>
              <p className="mt-1 font-serif text-[18px] italic leading-tight text-ink">“Yeh saal ka 36% hai.”</p>
              <div className="mt-3 flex h-6 items-end gap-[3px]" aria-hidden="true">
                {Array.from({ length: 22 }, (_, i) => (
                  <span key={i} className="lp-eq w-[4px] rounded-full bg-sindoor" style={{ height: `${8 + ((i * 7) % 16)}px`, animationDelay: `${-(i * 83) % 1100}ms` }} />
                ))}
              </div>
            </div>
          </div>
        </Reveal>

        <div className="order-1 lg:order-2">
          <Reveal>
            <Eyebrow n="01" light>The earbuds</Eyebrow>
            <h2 className="poster !leading-[1.1] text-[clamp(40px,6.2vw,78px)]">A <span className="bar !text-ink">whisper</span><br />only you hear.</h2>
            <p className="mt-6 max-w-[34rem] text-[17px] leading-relaxed text-paper/80">
              No screen to stare at while the other person waits. Put in your earbuds, press start once, and keep your phone in your pocket. Birbal speaks the real cost quietly, in your language, while the deal is still being made.
            </p>
          </Reveal>
          <ol className="mt-6 space-y-3">
            {steps.map(([n, title, line, tone], i) => (
              <Reveal as="li" key={n} delay={i * 110}>
                <SpotCard dark className="flex gap-4 rounded-2xl border border-paper/15 bg-paper/[0.05] p-5">
                  <span className="poster text-[31px] leading-none text-haldi" aria-hidden="true">{n}</span>
                  <div>
                    <p className="text-[16px] font-semibold">{title}</p>
                    <p className={`mt-1 font-serif text-[19px] italic leading-snug ${tone}`}>{line}</p>
                  </div>
                </SpotCard>
              </Reveal>
            ))}
          </ol>
          <p className="mt-6 flex items-start gap-3 text-[14px] text-paper/70">
            <Headphones size={20} className="mt-0.5 shrink-0 text-haldi" aria-hidden="true" />
            Plays through whatever earbuds your phone is connected to, wired or Bluetooth. Listening starts only when you press start.
          </p>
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
    <section id="language" className="mx-auto max-w-[1360px] px-5 lg:px-10 py-10 lg:py-14">
      <Reveal className="max-w-[46rem]">
        <Eyebrow n="02">Auto language detection</Eyebrow>
        <h2 className="poster !leading-[1.08] text-[clamp(40px,6.2vw,78px)] text-ink">Just <span className="bar">speak.</span></h2>
        <p className="mt-5 font-serif text-[clamp(20px,2.6vw,29px)] italic leading-[1.1] text-sindoor">Birbal works out the language from every phrase.</p>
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
              <span className="block text-[19px] font-semibold leading-tight">{x.native}</span>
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
            <p className="mt-2 min-h-[2.6em] font-serif text-[clamp(20px,2.6vw,27px)] italic leading-[1.15] text-ink" lang={s.id === "hi" ? "hi" : s.id === "bn" ? "bn" : "en"}>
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
                <span className="poster text-[clamp(49px,6.9vw,69px)] leading-[.85]">{FIGURES[s.id]}</span>
                <span className="pb-1 font-serif text-[22px] italic text-haldi">{s.unit}</span>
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
      <div className="mx-auto max-w-[1360px] px-5 lg:px-10 py-10 lg:py-14">
        <Reveal className="grid items-end gap-5 lg:grid-cols-[1.2fr_1fr] lg:gap-20">
          <div>
            <Eyebrow n="03">Multilingual</Eyebrow>
            <h2 className="poster !leading-[1.22] text-[clamp(40px,6.2vw,78px)] text-ink">One voice,<br /><span className="text-sindoor">every</span> <span className="bar">language.</span></h2>
          </div>
          <p className="max-w-[28rem] text-[16px] leading-relaxed text-ink-soft">
            Loans in India are spoken in dozens of languages, often mixed in one sentence. Birbal handles number words like <em className="font-serif text-[18px]">dedh, dhai, saade teen</em> and the Hindi, Bengali and Latin-script spellings of each.
          </p>
        </Reveal>

        <div className="mt-7 grid gap-4 min-[600px]:grid-cols-2 lg:grid-cols-4">
          {TIER1.map(([native, name, note], i) => (
            <Reveal key={name} delay={i * 90}>
              <SpotCard className="surface h-full p-5 transition-transform duration-300 hover:-translate-y-1">
                <p className="label flex items-center gap-1.5 !text-bank"><WifiOff size={13} aria-hidden="true" /> Works with no key</p>
                <p className="mt-6 text-[clamp(31px,3.9vw,40px)] font-semibold leading-none text-ink" style={{ fontFamily: '"Baloo 2","Baloo Da 2",Anton,sans-serif' }}>{native}</p>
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
                <p className="mt-3 text-[19px] font-semibold leading-snug">Tamil to Urdu, when an AI key is set.</p>
                <p className="mt-2 text-[14px] leading-relaxed text-paper/70">Without a key these show “AI key not set” with a one-tap switch back to a supported language. Never a wrong number.</p>
              </div>
              <ul className="flex flex-wrap gap-3">
                {TIER2.map(([native, name]) => (
                  <li key={name} className="rounded-full border border-paper/20 bg-paper/[0.07] py-2 pl-5 pr-4 transition-colors hover:border-haldi hover:bg-paper/10">
                    <span className="text-[19px] font-semibold leading-none" lang={name === "Urdu" ? "ur" : undefined}>{native}</span>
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
    <section id="how" className="mx-auto max-w-[1360px] px-5 lg:px-10 py-10 lg:py-14">
      <Reveal>
        <Eyebrow n="04">What it does</Eyebrow>
        <h2 className="poster !leading-[1.08] text-[clamp(40px,6.2vw,78px)] text-ink">A whisper <span className="bar">during.</span></h2>
        <p className="mt-4 font-serif text-[clamp(20px,2.6vw,29px)] italic leading-[1.1] text-sindoor">A record after.</p>
      </Reveal>

      <div className="mt-7 grid gap-4 lg:grid-cols-6">
        <Reveal className="flex lg:col-span-4">
          <SpotCard className={`${card} !p-5`}>
            <p className="label"><Calculator size={13} className="mr-1.5 inline" aria-hidden="true" />Whisper the real cost</p>
            <p className="mt-3 max-w-[30rem] font-serif text-[clamp(20px,2.3vw,26px)] italic leading-[1.1]">“Teen rupaye sainkda” becomes 36% a year, said in your language.</p>
            <div className="mt-5 space-y-4">
              {[["Moneylender", "36%", "₹7,200", 100, "bg-sindoor", "text-sindoor"], ["Bank (KCC)", "7%", "₹1,400", 19.5, "bg-bank", "text-bank"]].map(([who, r, amt, w, bg, tx]) => (
                <div key={who} className="flex items-center gap-4">
                  <div className="w-[110px] shrink-0"><p className="font-semibold">{who}</p><p className="text-[13px] text-ink-soft">{r} a year</p></div>
                  <div className="flex min-w-0 flex-1 items-center gap-3">
                    <div className="h-9 min-w-0 flex-1"><span className={`block h-full rounded-lg ${bg} origin-left motion-safe:animate-bar-grow`} style={{ width: `${w}%` }} /></div>
                    <span className={`poster w-[96px] shrink-0 text-[24px] ${tx}`}>{amt}</span>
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
            <p className="poster mt-5 text-[clamp(29px,3.4vw,40px)] text-ink">Mahine ka ya saal ka?</p>
            <p className="mt-4 text-[14px] leading-snug text-ink">If a term is missing or unclear, Birbal gives you a question to ask the lender. It never guesses a number.</p>
          </SpotCard>
        </Reveal>

        <Reveal className="flex lg:col-span-2" delay={60}>
          <SpotCard className={card}>
            <p className="label"><Scale size={13} className="mr-1.5 inline" aria-hidden="true" />Facts, not advice</p>
            <p className="mt-4 font-serif text-[22px] italic leading-tight">“Bolo: 2 rupaye sainkda.”</p>
            <p className="mt-3 text-[14px] leading-snug text-ink-soft">A fair line to say back, and cheaper options to ask about. Birbal never says accept or reject.</p>
          </SpotCard>
        </Reveal>

        <Reveal className="flex lg:col-span-2" delay={120}>
          <SpotCard className={card}>
            <p className="label"><ReceiptText size={13} className="mr-1.5 inline" aria-hidden="true" />Spoken receipt</p>
            <p className="mt-4 font-serif text-[19px] italic leading-snug">“Tay hua: 20,000, 2 rupaye sainkda mahina, 10 mahine.”</p>
            <span className="stamp mt-4 text-[19px]">Aap: haan</span>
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
          <h2 className="font-serif text-[clamp(26px,3.6vw,42px)] italic leading-[1.04]">Nobody protects the borrower at the moment of the deal. <span className="text-haldi">Birbal does.</span></h2>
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
        <h2 className="poster !leading-[1.08] text-[clamp(36px,5.4vw,72px)] text-ink">Yeh <span className="text-sindoor">aap</span> ho sakte ho.</h2>
        <p className="mt-3 font-serif text-[clamp(20px,2.3vw,27px)] italic text-ink-soft">Kisan, redi-wala, ya mahila group. Jo bhi haath milaakar udhaar leta hai.</p>
      </Reveal>
      <div className="mt-7 grid gap-5 min-[600px]:grid-cols-2 lg:grid-cols-3">
        {people.map(([art, who, quote, text, cta, dark], i) => (
          <Reveal key={who} delay={i * 90} className="flex">
            <a href={APP} className={`group flex w-full flex-col overflow-hidden rounded-3xl border transition-all duration-300 hover:-translate-y-1 hover:shadow-lift ${dark ? "border-ink bg-ink text-paper" : "border-rule bg-card text-ink shadow-float"}`}>
              <div className="relative h-[200px] shrink-0 overflow-hidden">{ART[art]}</div>
              <div className="flex flex-1 flex-col gap-2 p-6">
                <p className={`label ${dark ? "!text-paper/70" : ""}`}>{who}</p>
                <p className="font-serif text-[23px] italic leading-tight">{quote}</p>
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
              <h2 className="poster text-[clamp(33px,5.4vw,69px)]">Every spoken deal should leave with a <span className="text-ledger">receipt.</span></h2>
              <p className="mt-4 font-serif text-[clamp(18px,2.3vw,26px)] italic leading-[1.1]">Akbar had Birbal. Now you have one in your ear.</p>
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
            <Wordmark className="text-[48px]" />
            <p className="font-serif text-[23px] italic leading-tight text-haldi">Kaan mein salah, deal ke waqt.</p>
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
          <span>© 2026 Team Tudum · Kolkata</span>
          <span className="max-w-[44rem]">Sources: RBI-funded NSSO 2012–13 study, RBI (13 Jan 2026), NAFIS 2021–22. Birbal gives information, not financial advice.</span>
        </div>
      </div>
    </footer>
  );
}

export default function Landing() {
  useEffect(() => { document.title = "Birbal – a whisper in your ear before you say haan"; }, []);
  return (
    <div id="top" className="overflow-x-clip">
      <a href="#earbuds" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-ink focus:px-4 focus:py-2 focus:text-paper">Skip to content</a>
      <Nav />
      <main>
        <Hero />
        <Marquee />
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
