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
      <span className={`inline-flex items-center gap-3 rounded-full font-body font-semibold transition-colors duration-200 ${large ? "min-h-[60px] px-9 text-[20px]" : "min-h-tap px-7 text-[17px]"} ${light ? "bg-paper text-ink group-hover:bg-haldi" : "bg-ink text-paper group-hover:bg-ledger"}`}>
        {children}
        <ArrowRight size={large ? 22 : 18} strokeWidth={2.4} className="transition-transform duration-200 group-hover:translate-x-1" aria-hidden="true" />
      </span>
    </a>
  );
}

function Eyebrow({ n, children, light = false }) {
  return (
    <p className={`label mb-7 flex items-center gap-3 ${light ? "!text-haldi" : "!text-sindoor"}`}>
      <span className="inline-block h-[2px] w-8 bg-current" aria-hidden="true" />{n} · {children}
    </p>
  );
}

const Wordmark = ({ className = "text-[28px]" }) => (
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
    const on = () => setSolid(window.scrollY > 12);
    on(); window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  return (
    <header className="sticky top-3 z-40 mx-auto mt-3 max-w-[1180px] px-3 lg:px-5">
      <div className={`flex items-center justify-between gap-3 rounded-full border py-2 pl-5 pr-2 backdrop-blur-xl transition-all duration-300 ${solid ? "border-rule bg-card/85 shadow-float" : "border-transparent bg-transparent"}`}>
        <a href="#top" aria-label="Birbal, back to top" className="text-ink"><Wordmark /></a>
        <nav aria-label="Sections" className="hidden items-center gap-1 lg:flex">
          {NAV.map(([href, label]) => (
            <a key={href} href={href} className="rounded-full px-4 py-2 text-[15px] font-semibold text-ink-soft transition-colors hover:bg-ink/5 hover:text-ink">{label}</a>
          ))}
        </nav>
        <a href={APP} className="btn-primary !min-h-[44px] hover:!bg-ledger hover:!border-ledger">
          Try our product <ArrowRight size={16} strokeWidth={2.4} aria-hidden="true" />
        </a>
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
      <div className="relative mx-auto grid max-w-[1180px] items-center gap-10 px-5 pb-20 pt-12 lg:grid-cols-[1.15fr_1fr] lg:pb-28 lg:pt-16">
        <div>
          <p className="lp-pop mb-6 inline-flex items-center gap-2 rounded-full border border-rule bg-card/80 py-1.5 pl-2 pr-4 font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-soft shadow-soft">
            <span className="grid h-6 w-6 place-items-center rounded-full bg-ink text-paper"><Ear size={14} aria-hidden="true" /></span>
            A voice coach in your earbuds
          </p>
          <p className="font-serif text-[clamp(30px,4.4vw,48px)] italic leading-none text-ink">akbar had birbal.</p>
          <h1 className="poster mt-1 flex items-end text-[clamp(88px,18.5vw,222px)] text-ink">Birbal<span className="stop mb-[0.07em]" /></h1>
          <p className="font-serif text-[clamp(28px,4vw,44px)] italic leading-[1.05] text-sindoor">now you have one in your ear.</p>
          <p className="mt-7 max-w-[34rem] text-[19px] leading-relaxed text-ink-soft">
            Crores of Indians borrow on a spoken promise and nobody tells them what it really costs. Birbal hears the deal, in whichever language you speak, and <strong className="font-semibold text-ink">whispers the real cost into your earbuds</strong> before you say haan.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-4">
            <MovingButton large>Test our product</MovingButton>
            <a href="#earbuds" className="btn-quiet !min-h-[60px] px-7 text-[17px] hover:bg-ink hover:text-paper">See how it whispers</a>
          </div>
          <ul className="mt-9 flex flex-wrap gap-x-6 gap-y-3 text-[14px] font-semibold text-ink-soft">
            {[[Ear, "Whispers in your earbuds"], [Languages, "Detects your language"], [WifiOff, "Works with no key"]].map(([I, t]) => (
              <li key={t} className="inline-flex items-center gap-2"><I size={17} className="text-sindoor" aria-hidden="true" />{t}</li>
            ))}
          </ul>
        </div>

        {/* the whisper, arriving */}
        <div className="relative mx-auto w-full max-w-[470px]">
          <div aria-hidden="true" className="absolute inset-[6%] rounded-full bg-haldi/35 blur-2xl" />
          <div aria-hidden="true" className="absolute inset-[10%] rounded-full border-2 border-dashed border-ink/20" />
          <Earbuds className="relative w-full" />
          <SpotCard className="pinned lp-pop absolute -bottom-2 left-0 w-[250px] -rotate-2 p-4 shadow-lift">
            <p className="label !text-[10px]">The lender says</p>
            <p className="font-serif text-[22px] italic leading-tight text-ink">“teen rupaye sainkda.”</p>
            <div className="mt-2 flex items-end gap-2">
              <span className="poster text-[52px] leading-[.85] text-sindoor">36%</span>
              <span className="pb-1 text-[13px] leading-tight text-ink-soft">a year. ₹7,200 on ₹20,000.</span>
            </div>
          </SpotCard>
          <div className="lp-pop absolute right-0 top-2 flex rotate-2 items-center gap-2 rounded-full bg-ink py-2 pl-2 pr-4 text-paper shadow-lift" style={{ animationDelay: "250ms" }}>
            <span className="grid h-8 w-8 place-items-center rounded-full bg-haldi text-ink"><Headphones size={16} aria-hidden="true" /></span>
            <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.12em]">Only you hear it</span>
          </div>
          <div className="lp-pop absolute bottom-[34%] right-0 rounded-xl bg-haldi px-4 py-2 font-body text-[15px] font-semibold text-ink shadow-lift" style={{ animationDelay: "420ms" }}>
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
    <span key={p} className="flex items-center gap-8 pr-8 font-serif text-[26px] italic text-paper">
      {p}<span className="inline-block h-2 w-2 bg-haldi" aria-hidden="true" />
    </span>
  ));
  return (
    <section aria-label="Phrases Birbal understands" className="lp-marquee-wrap overflow-hidden border-y border-ink bg-ink py-4">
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
      <div className="relative mx-auto grid max-w-[1180px] items-center gap-12 px-5 py-24 lg:grid-cols-2">
        <Reveal className="relative order-2 mx-auto w-full max-w-[520px] lg:order-1">
          <div className="relative aspect-square">
            <div aria-hidden="true" className="absolute inset-[4%] rounded-full bg-paper" />
            <div aria-hidden="true" className="absolute inset-[4%] rounded-full border-[3px] border-haldi/70" />
            <Earbuds className="absolute inset-0 m-auto w-[92%]" />
            <div className="absolute left-[6%] top-[8%] h-20 w-20 overflow-hidden rounded-full border-[3px] border-ink bg-haldi shadow-lift sm:h-24 sm:w-24">
              <BirbalAvatar state="speaking" wave={false} />
            </div>
            <div className="pinned absolute bottom-[2%] right-0 w-[230px] rotate-2 p-4 !text-ink shadow-lift">
              <p className="label !text-[10px]">Birbal, in your ear</p>
              <p className="mt-1 font-serif text-[21px] italic leading-tight text-ink">“Yeh saal ka 36% hai.”</p>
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
            <h2 className="poster !leading-[1.1] text-[clamp(52px,8vw,104px)]">A <span className="bar !text-ink">whisper</span><br />only you hear.</h2>
            <p className="mt-6 max-w-[34rem] text-[19px] leading-relaxed text-paper/80">
              No screen to stare at while the other person waits. Put in your earbuds, press start once, and keep your phone in your pocket. Birbal speaks the real cost quietly, in your language, while the deal is still being made.
            </p>
          </Reveal>
          <ol className="mt-9 space-y-3">
            {steps.map(([n, title, line, tone], i) => (
              <Reveal as="li" key={n} delay={i * 110}>
                <SpotCard dark className="flex gap-4 rounded-2xl border border-paper/15 bg-paper/[0.05] p-5">
                  <span className="poster text-[40px] leading-none text-haldi" aria-hidden="true">{n}</span>
                  <div>
                    <p className="text-[18px] font-semibold">{title}</p>
                    <p className={`mt-1 font-serif text-[22px] italic leading-snug ${tone}`}>{line}</p>
                  </div>
                </SpotCard>
              </Reveal>
            ))}
          </ol>
          <p className="mt-6 flex items-start gap-3 text-[15px] text-paper/70">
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
    <section id="language" className="mx-auto max-w-[1180px] px-5 py-24">
      <Reveal className="max-w-[46rem]">
        <Eyebrow n="02">Auto language detection</Eyebrow>
        <h2 className="poster !leading-[1.08] text-[clamp(52px,8vw,104px)] text-ink">Just <span className="bar">speak.</span></h2>
        <p className="mt-5 font-serif text-[clamp(26px,3.4vw,38px)] italic leading-[1.1] text-sindoor">Birbal works out the language from every phrase.</p>
        <p className="mt-5 max-w-[36rem] text-[18px] leading-relaxed text-ink-soft">
          There is no menu to fiddle with mid-deal. The picker starts on <strong className="font-semibold text-ink">Auto</strong>: Birbal reads the script and the words of each phrase, then replies, and speaks, in that same language. Switch from Hindi to English halfway and it follows.
        </p>
      </Reveal>

      <Reveal className="mt-10 grid gap-5 lg:grid-cols-[320px_1fr]">
        <div role="tablist" aria-label="Try a language" className="flex gap-3 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible lg:pb-0">
          {SAMPLES.map((x, k) => (
            <button key={x.id} role="tab" aria-selected={k === i} type="button"
              onClick={() => { setI(k); setAuto(false); }}
              className={`group min-h-[72px] min-w-[200px] shrink-0 rounded-2xl border px-5 py-3 text-left transition-all duration-200 lg:min-w-0 ${k === i ? "border-ink bg-ink text-paper shadow-lift" : "border-rule bg-card text-ink shadow-soft hover:border-ink/40 hover:shadow-float"}`}>
              <span className="block text-[22px] font-semibold leading-tight">{x.native}</span>
              <span className={`label mt-1 block !text-[10px] ${k === i ? "!text-haldi" : ""}`}>{x.script} script</span>
            </button>
          ))}
          <button type="button" onClick={() => setAuto((a) => !a)} className="btn-quiet !min-h-[44px] shrink-0 text-[14px] hover:bg-ink hover:text-paper lg:mt-1">
            {auto ? "Pause the demo" : "Play the demo"}
          </button>
        </div>

        <div className="surface relative overflow-hidden p-6 shadow-lift lg:p-8" aria-live="polite">
          <div aria-hidden="true" className="absolute right-0 top-0 h-40 w-40 rounded-bl-full bg-haldi/25" />
          <div key={s.id} className="lp-pop relative">
            <p className="label flex items-center gap-2"><Mic size={14} aria-hidden="true" /> Heard</p>
            <p className="mt-2 min-h-[2.6em] font-serif text-[clamp(26px,3.4vw,36px)] italic leading-[1.15] text-ink" lang={s.id === "hi" ? "hi" : s.id === "bn" ? "bn" : "en"}>
              “<Typed text={s.heard} />”
            </p>

            <div className="mt-6 grid gap-3 min-[600px]:grid-cols-3">
              {[["Script", s.script], ["Language", s.lang], ["Replying in", `${s.native} · ${s.voice}`]].map(([k, v], j) => (
                <div key={k} className="lp-pop rounded-xl border border-rule bg-paper p-3" style={{ animationDelay: `${200 + j * 140}ms` }}>
                  <p className="label !text-[10px]">{k}</p>
                  <p className="mt-1 flex items-center gap-2 text-[17px] font-semibold text-ink">
                    {j === 1 && <Check size={16} className="text-bank" strokeWidth={3} aria-hidden="true" />}{v}
                  </p>
                </div>
              ))}
            </div>

            <div className="lp-pop mt-6 rounded-2xl bg-ink p-5 text-paper" style={{ animationDelay: "600ms" }}>
              <p className="label !text-haldi">Whisper</p>
              <div className="mt-2 flex flex-wrap items-end gap-x-4 gap-y-1">
                <span className="poster text-[clamp(64px,9vw,92px)] leading-[.85]">{FIGURES[s.id]}</span>
                <span className="pb-1 font-serif text-[26px] italic text-haldi">{s.unit}</span>
              </div>
              <p className="mt-3 text-[18px] leading-snug text-paper/90">{s.whisper}</p>
              <p className="mt-4 inline-block rounded-full bg-haldi px-4 py-2 text-[16px] font-semibold text-ink">{s.say}</p>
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
      <div className="mx-auto max-w-[1180px] px-5 py-24">
        <Reveal className="grid items-end gap-6 lg:grid-cols-[1.2fr_1fr]">
          <div>
            <Eyebrow n="03">Multilingual</Eyebrow>
            <h2 className="poster !leading-[1.1] text-[clamp(52px,8vw,104px)] text-ink">One voice,<br /><span className="text-sindoor">every</span> <span className="bar">language.</span></h2>
          </div>
          <p className="max-w-[28rem] text-[18px] leading-relaxed text-ink-soft">
            Loans in India are spoken in dozens of languages, often mixed in one sentence. Birbal handles number words like <em className="font-serif text-[21px]">dedh, dhai, saade teen</em> and the Hindi, Bengali and Latin-script spellings of each.
          </p>
        </Reveal>

        <div className="mt-12 grid gap-4 min-[600px]:grid-cols-2 lg:grid-cols-4">
          {TIER1.map(([native, name, note], i) => (
            <Reveal key={name} delay={i * 90}>
              <SpotCard className="surface h-full p-6 transition-transform duration-300 hover:-translate-y-1">
                <p className="label flex items-center gap-1.5 !text-bank"><WifiOff size={13} aria-hidden="true" /> Works with no key</p>
                <p className="mt-6 text-[clamp(40px,5vw,54px)] font-semibold leading-none text-ink" style={{ fontFamily: '"Baloo 2","Baloo Da 2",Anton,sans-serif' }}>{native}</p>
                <p className="mt-3 text-[18px] font-semibold text-ink">{name}</p>
                <p className="text-[14px] text-ink-soft">{note}</p>
              </SpotCard>
            </Reveal>
          ))}
        </div>

        <Reveal className="mt-5" delay={120}>
          <SpotCard className="relative overflow-hidden rounded-3xl bg-ink p-7 text-paper shadow-lift" dark>
            <div aria-hidden="true" className="lp-dots absolute inset-0 opacity-70" />
            <div className="relative grid items-center gap-6 lg:grid-cols-[320px_1fr]">
              <div>
                <p className="label flex items-center gap-2 !text-haldi"><Globe size={14} aria-hidden="true" /> And eight more</p>
                <p className="mt-3 text-[22px] font-semibold leading-snug">Tamil to Urdu, when an AI key is set.</p>
                <p className="mt-2 text-[14px] leading-relaxed text-paper/70">Without a key these show “AI key not set” with a one-tap switch back to a supported language. Never a wrong number.</p>
              </div>
              <ul className="flex flex-wrap gap-3">
                {TIER2.map(([native, name]) => (
                  <li key={name} className="rounded-full border border-paper/20 bg-paper/[0.07] py-2 pl-5 pr-4 transition-colors hover:border-haldi hover:bg-paper/10">
                    <span className="text-[22px] font-semibold leading-none" lang={name === "Urdu" ? "ur" : undefined}>{native}</span>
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
  const card = "surface h-full p-6 transition-transform duration-300 hover:-translate-y-1";
  return (
    <section id="how" className="mx-auto max-w-[1180px] px-5 py-24">
      <Reveal>
        <Eyebrow n="04">What it does</Eyebrow>
        <h2 className="poster !leading-[1.08] text-[clamp(52px,8vw,104px)] text-ink">A whisper <span className="bar">during.</span></h2>
        <p className="mt-4 font-serif text-[clamp(26px,3.4vw,38px)] italic leading-[1.1] text-sindoor">A record after.</p>
      </Reveal>

      <div className="mt-12 grid gap-4 lg:grid-cols-6">
        <Reveal className="lg:col-span-4">
          <SpotCard className={`${card} !p-7`}>
            <p className="label"><Calculator size={13} className="mr-1.5 inline" aria-hidden="true" />Whisper the real cost</p>
            <p className="mt-3 max-w-[30rem] font-serif text-[clamp(26px,3vw,34px)] italic leading-[1.1]">“Teen rupaye sainkda” becomes 36% a year, said in your language.</p>
            <div className="mt-7 space-y-4">
              {[["Moneylender", "36%", "₹7,200", 100, "bg-sindoor", "text-sindoor"], ["Bank (KCC)", "7%", "₹1,400", 19.5, "bg-bank", "text-bank"]].map(([who, r, amt, w, bg, tx]) => (
                <div key={who} className="flex items-center gap-4">
                  <div className="w-[110px] shrink-0"><p className="font-semibold">{who}</p><p className="text-[13px] text-ink-soft">{r} a year</p></div>
                  <div className="flex min-w-0 flex-1 items-center gap-3">
                    <div className="h-9 min-w-0 flex-1"><span className={`block h-full rounded-lg ${bg} origin-left motion-safe:animate-bar-grow`} style={{ width: `${w}%` }} /></div>
                    <span className={`poster w-[96px] shrink-0 text-[30px] ${tx}`}>{amt}</span>
                  </div>
                </div>
              ))}
            </div>
            <p className="mt-5 text-[12px] text-ink-soft">Interest on ₹20,000 for one year, simple interest. Reference rates: 36% is the common small-farmer rate (RBI-funded NSSO study, 2012–13); KCC 7% (RBI).</p>
          </SpotCard>
        </Reveal>

        <Reveal className="lg:col-span-2" delay={80}>
          <SpotCard className={`${card} !bg-haldi`}>
            <p className="label !text-ink"><CircleHelp size={13} className="mr-1.5 inline" aria-hidden="true" />Ask when unsure</p>
            <p className="poster mt-5 text-[clamp(38px,4.4vw,52px)] text-ink">Mahine ka ya saal ka?</p>
            <p className="mt-4 text-[15px] leading-snug text-ink">If a term is missing or unclear, Birbal gives you a question to ask the lender. It never guesses a number.</p>
          </SpotCard>
        </Reveal>

        <Reveal className="lg:col-span-2" delay={60}>
          <SpotCard className={card}>
            <p className="label"><Scale size={13} className="mr-1.5 inline" aria-hidden="true" />Facts, not advice</p>
            <p className="mt-4 font-serif text-[26px] italic leading-tight">“Bolo: 2 rupaye sainkda.”</p>
            <p className="mt-3 text-[15px] leading-snug text-ink-soft">A fair line to say back, and cheaper options to ask about. Birbal never says accept or reject.</p>
          </SpotCard>
        </Reveal>

        <Reveal className="lg:col-span-2" delay={120}>
          <SpotCard className={card}>
            <p className="label"><ReceiptText size={13} className="mr-1.5 inline" aria-hidden="true" />Spoken receipt</p>
            <p className="mt-4 font-serif text-[22px] italic leading-snug">“Tay hua: 20,000, 2 rupaye sainkda mahina, 10 mahine.”</p>
            <span className="stamp mt-4 text-[22px]">Aap: haan</span>
            <p className="mt-3 text-[13px] text-ink-soft">Read back aloud, confirmed by your “haan”. Not a legal contract.</p>
          </SpotCard>
        </Reveal>

        <Reveal className="lg:col-span-2" delay={180}>
          <SpotCard className={card}>
            <p className="label"><Check size={13} className="mr-1.5 inline" aria-hidden="true" />Your repayment record</p>
            <ul className="mt-4 space-y-2.5">
              {[["12 Nov", "₹600", true], ["29 Oct", "₹600", true], ["15 Oct", "₹600", false]].map(([d, a, ok]) => (
                <li key={d} className="flex items-center justify-between border-b border-dashed border-rule pb-2 text-[15px]">
                  <span className="font-mono text-[13px] text-ink-soft">{d}</span><span className="font-semibold">{a}</span>
                  <span className={`label !text-[10px] ${ok ? "!text-bank" : ""}`}>{ok ? "Lender confirmed" : "You logged"}</span>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[14px] text-ink-soft">Ask <em className="font-serif text-[18px]">“Kitna baaki hai?”</em> and hear the balance.</p>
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
    <section id="trust" className="mx-auto max-w-[1180px] px-5 pb-8">
      <div className="relative overflow-hidden rounded-[32px] bg-ink p-8 text-paper shadow-lift lg:p-12">
        <div aria-hidden="true" className="absolute -right-20 -top-20 h-72 w-72 rounded-full bg-haldi/30 blur-3xl" />
        <Reveal className="relative max-w-[40rem]">
          <Eyebrow n="05" light>Safe by design</Eyebrow>
          <h2 className="font-serif text-[clamp(34px,4.6vw,56px)] italic leading-[1.04]">Nobody protects the borrower at the moment of the deal. <span className="text-haldi">Birbal does.</span></h2>
        </Reveal>
        <div className="relative mt-10 grid gap-4 min-[600px]:grid-cols-2 lg:grid-cols-4">
          {items.map(([I, t, d], i) => (
            <Reveal key={t} delay={i * 80}>
              <SpotCard dark className="h-full rounded-2xl border border-paper/15 bg-paper/[0.05] p-5">
                <span className="grid h-10 w-10 place-items-center rounded-xl bg-haldi text-ink"><I size={20} aria-hidden="true" /></span>
                <p className="mt-4 text-[18px] font-semibold">{t}</p>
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

function Who() {
  const people = [
    ["Kisan", "“Fasal se pehle paise chahiye the.”", "A loan for seed and fertiliser. Birbal says what it costs, and that KCC lends cheaper."],
    ["Redi-wala", "“Subah maal, shaam ko hisaab.”", "Daily stock on credit. Ask about PM SVANidhi, and what the daily rate adds up to."],
    ["Mahila group", "“Sab ne suna, sab ne haan kaha.”", "Hear the deal together and keep a spoken receipt everyone agreed to."],
  ];
  return (
    <section className="mx-auto max-w-[1180px] px-5 py-24">
      <Reveal>
        <Eyebrow n="06">Who it is for</Eyebrow>
        <h2 className="poster text-[clamp(48px,7vw,92px)] text-ink">Yeh <span className="text-sindoor">aap</span> ho sakte ho.</h2>
        <p className="mt-3 font-serif text-[clamp(24px,2.8vw,34px)] italic text-ink-soft">Anyone who borrows on a handshake.</p>
      </Reveal>
      <div className="mt-10 grid gap-4 lg:grid-cols-3">
        {people.map(([who, quote, text], i) => (
          <Reveal key={who} delay={i * 90}>
            <a href={APP} className="surface group block h-full p-6 transition-all duration-300 hover:-translate-y-1 hover:border-ink/40 hover:shadow-lift">
              <p className="label">{who}</p>
              <p className="mt-3 font-serif text-[27px] italic leading-tight text-ink">{quote}</p>
              <p className="mt-3 text-[15px] leading-relaxed text-ink-soft">{text}</p>
              <span className="mt-5 inline-flex items-center gap-2 text-[15px] font-semibold text-ink">Try a deal like this <ArrowRight size={16} className="transition-transform group-hover:translate-x-1" aria-hidden="true" /></span>
            </a>
          </Reveal>
        ))}
      </div>
    </section>
  );
}

function FinalCta() {
  return (
    <section className="mx-auto max-w-[1180px] px-5 pb-20">
      <Reveal>
        <div className="relative overflow-hidden rounded-[36px] bg-haldi p-8 text-ink shadow-lift lg:p-14">
          <div aria-hidden="true" className="lp-dots absolute inset-0 opacity-0" />
          <div className="relative flex flex-wrap items-center justify-between gap-8">
            <div className="max-w-[40rem]">
              <h2 className="poster text-[clamp(44px,7vw,92px)]">Every spoken deal should leave with a <span className="text-ledger">receipt.</span></h2>
              <p className="mt-4 font-serif text-[clamp(24px,3vw,34px)] italic leading-[1.1]">Akbar had Birbal. Now you have one in your ear.</p>
            </div>
            <MovingButton large light>Test Birbal now</MovingButton>
          </div>
        </div>
      </Reveal>
    </section>
  );
}

function Footer() {
  return (
    <footer className="bg-[#161B45] text-paper">
      <div className="mx-auto max-w-[1180px] px-5 pb-8 pt-16">
        <div className="flex flex-wrap justify-between gap-10">
          <div className="max-w-[24rem]">
            <Wordmark className="text-[54px]" />
            <p className="mt-3 font-serif text-[26px] italic leading-tight text-haldi">Kaan mein salah, deal ke waqt.</p>
            <p className="mt-3 text-[15px] leading-relaxed text-paper/70">A voice coach that whispers the real cost of an informal loan before you say haan. Hindi, Hinglish, English and Bengali, with eight more on an AI key.</p>
          </div>
          <nav aria-label="Product" className="flex flex-col gap-3 text-[15px]">
            <span className="label !text-haldi">Product</span>
            {NAV.map(([h, l]) => <a key={h} href={h} className="text-paper/75 hover:text-paper">{l}</a>)}
            <a href={APP} className="font-semibold text-paper hover:text-haldi">Open the app</a>
          </nav>
          <nav aria-label="Cheaper credit" className="flex flex-col gap-3 text-[15px]">
            <span className="label !text-haldi">Sasta karz, poochiye</span>
            {[["NABARD", "https://www.nabard.org"], ["PM SVANidhi", "https://pmsvanidhi.mohua.gov.in"], ["Reserve Bank of India", "https://www.rbi.org.in"]].map(([l, h]) => (
              <a key={l} href={h} target="_blank" rel="noopener noreferrer" className="text-paper/75 hover:text-paper">{l}</a>
            ))}
          </nav>
        </div>
        <div className="mt-12 flex flex-wrap justify-between gap-3 border-t border-paper/15 pt-5 text-[13px] text-paper/55">
          <span>© 2026 Team Tudum · Kolkata · Built for India Runs on Voice</span>
          <span>Birbal gives information, not financial advice.</span>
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
