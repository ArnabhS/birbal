// First-visit onboarding: a short, skippable walk-through that ends on the live screen.
// It only explains and asks for permissions the user chooses to give; nothing is heard
// until they press Start on the live screen. Hinglish first, English underneath.

import { useState } from "react";
import { ArrowUp, Check, ChevronLeft, ChevronRight, Mic, MicOff, Play } from "lucide-react";

import { BirbalAvatar } from "./BirbalAvatar.jsx";
import { cx } from "../lib/text.js";

const PICKABLE = ["auto", "hi-Latn", "hi", "bn", "en"];
const LANG_NOTE = { auto: ["Auto", "Har baat ki bhasha khud pehchaanega", "Detects each phrase's language"],
  "hi-Latn": ["Hinglish", "Hindi in English letters"], hi: ["हिंदी", "Hindi"], bn: ["বাংলা", "Bengali"], en: ["English", "English"] };

const Title = ({ children, en }) => (
  <>
    <h2 className="poster m-0 text-[30px] leading-[0.98] text-ink">{children}</h2>
    {en && <p className="m-0 mt-1.5 text-[12px] font-semibold leading-tight text-ink-soft">{en}</p>}
  </>
);
const Sub = ({ children, en }) => (
  <p className="m-0 mt-2 font-serif text-[16px] italic leading-snug text-ink-soft">
    {children}
    {en && <span className="mt-0.5 block font-body text-[11px] not-italic">{en}</span>}
  </p>
);

function Primary({ onClick, children, small, tone = "ink" }) {
  return (
    <button type="button" onClick={onClick}
      className={cx("w-full rounded-full px-5 py-3 text-center font-body font-semibold text-paper shadow-edge-ink transition active:scale-[0.98]",
        tone === "green" ? "bg-bank" : tone === "red" ? "bg-sindoor" : "bg-ink")}>
      <span className="block text-[15px] leading-tight">{children}</span>
      {small && <span className="block text-[11px] font-normal leading-tight opacity-70">{small}</span>}
    </button>
  );
}

function Ghost({ onClick, children, small }) {
  return (
    <button type="button" onClick={onClick}
      className="w-full rounded-full border-[1.5px] border-ink bg-card/70 px-5 py-2.5 text-center font-body font-semibold text-ink transition active:scale-[0.98]">
      <span className="block text-[14px] leading-tight">{children}</span>
      {small && <span className="block text-[11px] font-normal leading-tight text-ink-soft">{small}</span>}
    </button>
  );
}

const Card = ({ children, className }) => (
  <div className={cx("rounded-[16px] border border-rule/60 bg-card px-3.5 py-3 shadow-edge", className)}>{children}</div>
);

export function Onboarding({ lang, onLang, earbudSupported, onArmEarbuds, onDemo, onDone }) {
  const [i, setI] = useState(0);
  const [mic, setMic] = useState("idle"); // idle | asking | denied | granted
  const [pickedEarbuds, setPickedEarbuds] = useState(false);

  // Steps are built once the mic answer is known: the "mic is off" help appears only after a refusal.
  const steps = ["welcome", "language", "how", "honest", "mic", ...(mic === "denied" ? ["blocked"] : []), ...(earbudSupported ? ["earbuds"] : []), "ready"];
  const step = steps[Math.min(i, steps.length - 1)];
  const next = () => setI((n) => Math.min(n + 1, steps.length - 1));

  const askMic = async () => {
    setMic("asking");
    try {
      // Only to get the browser's permission: the stream is closed at once, nothing is recorded.
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((track) => track.stop());
      setMic("granted");
      setI(steps.indexOf("mic") + 1);
    } catch {
      setMic("denied");
      setI(steps.indexOf("mic") + 1);
    }
  };

  let body;
  let foot;
  if (step === "welcome") {
    body = (
      <div className="flex flex-1 flex-col items-center justify-center text-center">
        <div className="relative grid h-[190px] w-[190px] place-items-center rounded-full border-[1.5px] border-dashed border-sindoor">
          <div className="grid h-[82%] w-[82%] place-items-center rounded-full bg-sindoor/[0.12]">
            <span className="relative block h-[78%] w-[78%] overflow-hidden rounded-full bg-gradient-to-b from-haldi/50 to-card ring-4 ring-sindoor">
              <BirbalAvatar state="idle" />
            </span>
          </div>
          <span className="absolute -left-3 top-3 max-w-[120px] -rotate-3 rounded-lg border border-rule bg-card px-2 py-1 text-left font-serif text-[12px] italic leading-tight shadow-edge">
            <span className="label block !text-[8px]">They say</span>“3 rupees per hundred”
          </span>
          <span className="absolute -right-4 bottom-4 max-w-[110px] rotate-2 rounded-lg bg-ink px-2 py-1 text-left font-serif text-[12px] italic leading-tight text-paper shadow-edge-ink">
            <span className="label block !text-[8px] !text-haldi">Birbal, in your ear</span>“That’s 36% a year.”
          </span>
        </div>
        <p className="m-0 mt-6 font-serif text-[14px] italic text-sindoor">akbar had birbal.</p>
        <h1 className="poster m-0 mt-1 text-[36px] leading-[0.95] text-ink">Now you have one in your ear.</h1>
        <p className="m-0 mt-3 max-w-[290px] text-[13px] leading-snug text-ink-soft">
          While a loan is being discussed, Birbal listens and quietly tells you the real cost.
        </p>
      </div>
    );
    foot = (<>
      <Primary onClick={next} small="Takes about a minute">Get started</Primary>
      <Ghost onClick={() => { onDemo(); onDone(); }} small="No microphone needed">Hear a demo first</Ghost>
    </>);
  } else if (step === "language") {
    body = (
      <>
        <Title en="Which language do you speak?">Aap kis bhasha mein baat karte hain?</Title>
        <Sub en="Birbal listens in that language and answers in it.">Birbal wahi bhasha sunega aur usi mein bolega.</Sub>
        <ul className="m-0 mt-4 grid min-w-0 list-none grid-cols-[minmax(0,1fr)] gap-2 p-0">
          {PICKABLE.map((code) => {
            const on = lang === code;
            const [name, hint, hintEn] = LANG_NOTE[code];
            return (
              <li key={code} className="min-w-0">
                <button type="button" onClick={() => onLang(code)} aria-pressed={on}
                  className={cx("flex w-full items-center justify-between gap-3 rounded-[14px] border px-3.5 py-2.5 text-left transition",
                    on ? "border-ink bg-haldi/25 shadow-edge" : "border-rule/70 bg-card")}>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[15px] font-semibold text-ink">{name}</span>
                    <span className="block truncate text-[11px] text-ink-soft">{hint}{hintEn ? ` · ${hintEn}` : ""}</span>
                  </span>
                  <span className={cx("grid h-5 w-5 flex-none place-items-center rounded-full border", on ? "border-ink bg-ink text-paper" : "border-rule")}>
                    {on && <Check size={12} strokeWidth={3} />}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        <p className="m-0 mt-3 text-[11px] text-ink-soft">Aur bhashayein AI key ke saath: Tamil, Telugu, Marathi… <span className="block">More languages with an AI key.</span></p>
      </>
    );
    foot = null;
  } else if (step === "how") {
    body = (
      <>
        <Title en="How Birbal helps">Birbal kaise madad karta hai</Title>
        <Sub en="One real deal, in three moments.">Ek asli deal, 3 pal mein.</Sub>
        <div className="mt-4 grid gap-3">
          <Card>
            <p className="label m-0">Woh bolta hai · They say</p>
            <p className="m-0 mt-1 font-serif text-[17px] italic leading-snug">“Bees hazaar le lo, <mark className="bg-haldi px-1 text-ink">teen rupaye sainkda</mark>.”</p>
            <p className="m-0 mt-0.5 text-[11px] text-ink-soft">Take twenty thousand, three rupees per hundred.</p>
          </Card>
          <div className="rounded-[16px] bg-ink px-3.5 py-3 text-paper shadow-edge-ink">
            <p className="label m-0 !text-haldi">Birbal, in your ear only</p>
            <p className="poster m-0 mt-1 flex items-baseline gap-2 text-[40px] leading-none text-[#F1A9A1]">36%
              <span className="font-serif text-[15px] italic normal-case text-paper/80">saal ka · ₹7,200 byaaj</span></p>
            <p className="m-0 mt-1 text-[11px] text-paper/70">That is 36% a year, ₹7,200 interest.</p>
          </div>
          <Card>
            <p className="label m-0">Aap ye keh sakte hain · You can ask</p>
            <p className="poster m-0 mt-1 inline-block bg-haldi px-2 text-[20px] text-ink">Bolo: 2 rupaye sainkda</p>
          </Card>
        </div>
      </>
    );
    foot = null;
  } else if (step === "honest") {
    const rows = [
      ["Awaaz kabhi save nahi hoti", "Sirf text banane ke liye speech service ko jaati hai.", "Audio is never saved. It goes to the speech service only to become text."],
      ["Sirf aap dabayenge tab sunega", "Mic aapke dabane par hi khulta hai.", "It listens only when you press the button."],
      ["Hisaab code karta hai, AI nahi", "Har number calculator se aata hai.", "Every number comes from the calculator, with its formula."],
      ["Deals hamare server par", "Aapke browser se juda hua.", "Deals are stored on our server, tied to this browser."],
      ["Birbal salah nahi deta, sach batata hai", "Asli kharcha aur poochne wale sawaal.", "Facts and questions to ask, never advice."],
    ];
    body = (
      <>
        <Title en="Plain facts: what goes where">Seedhi baat: kya kahan jaata hai</Title>
        <Sub en="Trust comes from telling, not hiding.">Bharosa chupaane se nahi, batane se banta hai.</Sub>
        <ul className="m-0 mt-3 grid list-none grid-cols-[minmax(0,1fr)] gap-1.5 p-0">
          {rows.map(([head, text, gloss]) => (
            <li key={head} className="flex gap-2.5 rounded-[14px] border border-rule/60 bg-card px-3 py-2 shadow-edge">
              <span className="mt-0.5 grid h-5 w-5 flex-none place-items-center rounded-full bg-bank text-paper"><Check size={12} strokeWidth={3} /></span>
              <span className="min-w-0"><span className="block text-[13px] font-semibold leading-tight text-ink">{head}</span>
                <span className="block text-[11px] leading-snug text-ink-soft">{text}</span>
                <span className="block text-[10px] italic leading-snug text-ink-soft/80">{gloss}</span></span>
            </li>
          ))}
        </ul>
      </>
    );
    foot = null;
  } else if (step === "mic") {
    body = (
      <div className="flex flex-1 flex-col items-center justify-center text-center">
        <div className="grid h-[150px] w-[150px] place-items-center rounded-full bg-sindoor/[0.12]">
          <span className="grid h-[96px] w-[96px] place-items-center rounded-full bg-sindoor text-paper shadow-[0_10px_30px_rgba(184,66,58,0.4)]"><Mic size={40} aria-hidden="true" /></span>
        </div>
        <h2 className="poster m-0 mt-6 text-[30px] leading-[0.98] text-ink">Birbal ko sunne dijiye</h2>
        <p className="m-0 mt-1.5 text-[12px] font-semibold text-ink-soft">Let Birbal listen</p>
        <Sub en="A popup will appear. Tap “Allow”.">Agla popup aayega. Usme “Allow” dabaiye.</Sub>
        <p className="m-0 mt-3 flex items-center gap-1 text-[12px] text-ink-soft"><ArrowUp size={14} className="text-sindoor" aria-hidden="true" />Mic tabhi khulega jab aap button dabayenge.</p>
        <p className="m-0 mt-0.5 text-[11px] text-ink-soft">The mic opens only when you press the button.</p>
      </div>
    );
    foot = (<>
      <Primary tone="red" onClick={askMic} small="Allow microphone">{mic === "asking" ? "…" : "Mic chalu karein"}</Primary>
      <button type="button" onClick={() => setI(steps.indexOf("mic") + 1)} className="py-1 text-[12px] text-ink-soft underline underline-offset-4">Abhi nahi, pehle demo · Not now</button>
    </>);
  } else if (step === "blocked") {
    body = (
      <>
        <div className="grid h-14 w-14 place-items-center rounded-full border-[1.5px] border-dashed border-haldi bg-haldi/20 text-ink"><MicOff size={26} aria-hidden="true" /></div>
        <h2 className="poster m-0 mt-4 text-[32px] leading-[0.98] text-ink">Mic band hai</h2>
        <Sub en="The mic is off. No problem, it takes 3 steps.">Koi baat nahi. 3 kadam mein chalu ho jayega.</Sub>
        <ol className="m-0 mt-4 grid list-none gap-2 p-0">
          {[["Address bar mein tala (lock) ya settings icon pe tap kariye", "Tap the icon left of the address"],
            ["Microphone ko Allow kariye", "Set Microphone to Allow"], ["Page reload kariye", "Reload the page"]].map(([a, b], n) => (
            <li key={a} className="flex gap-2.5 rounded-[14px] border border-rule/60 bg-card px-3 py-2.5 shadow-edge">
              <span className="grid h-5 w-5 flex-none place-items-center rounded-full bg-ink font-poster text-[11px] text-paper">{n + 1}</span>
              <span><span className="block text-[13px] font-semibold leading-tight text-ink">{a}</span><span className="block text-[11px] text-ink-soft">{b}</span></span>
            </li>
          ))}
        </ol>
        <button type="button" onClick={() => { onDemo(); onDone(); }}
          className="mt-3 flex items-center gap-3 rounded-[14px] border border-rule/60 bg-card px-3 py-2.5 text-left shadow-edge">
          <span className="grid h-8 w-8 flex-none place-items-center rounded-full bg-sindoor text-paper"><Play size={14} aria-hidden="true" /></span>
          <span><span className="block text-[13px] font-semibold text-ink">Tab tak demo suniye</span><span className="block text-[11px] text-ink-soft">Demo works without a mic</span></span>
        </button>
      </>
    );
    foot = <Primary onClick={askMic} small="Try again">Dobara koshish karein</Primary>;
  } else if (step === "earbuds") {
    body = (
      <div className="flex flex-1 flex-col">
        <div className="mx-auto mt-2 grid h-[120px] w-[120px] place-items-center rounded-full border-[1.5px] border-dashed border-haldi bg-haldi/15 text-[11px]">
          <svg viewBox="0 0 64 64" className="h-16 w-16 text-ink" aria-hidden="true"><path fill="currentColor" d="M20 8c-6 0-10 5-10 11 0 5 3 9 7 10v19a3 3 0 0 0 6 0V29c4-1 7-5 7-10 0-6-4-11-10-11Zm24 0c-6 0-10 5-10 11 0 5 3 9 7 10v19a3 3 0 0 0 6 0V29c4-1 7-5 7-10 0-6-4-11-10-11Z" /></svg>
        </div>
        <h2 className="poster m-0 mt-4 text-center text-[28px] leading-[0.98] text-ink">Earbuds lagaiye, phone jeb mein</h2>
        <p className="m-0 mt-1 text-center text-[12px] font-semibold text-ink-soft">Wear your earbuds, phone in your pocket</p>
        <p className="m-0 mt-2 text-center font-serif text-[15px] italic text-ink-soft">Saamne wale ko screen nahi dikhegi. Sirf aap sunenge.<span className="block font-body text-[11px] not-italic">The other person can’t see a screen. Only you hear.</span></p>
        <div className="mt-4 grid grid-cols-2 gap-2.5">
          {[["2 TAP", "Start / stop listening", 2], ["3 TAP", "Say “yes” on the receipt", 3]].map(([h, s, dots]) => (
            <Card key={h} className="text-center">
              <span className="mb-1 flex justify-center gap-1">{Array.from({ length: dots }, (_, d) => <span key={d} className="h-2 w-2 rounded-full bg-sindoor" />)}</span>
              <span className="block text-[14px] font-bold text-ink">{h}</span><span className="block text-[11px] text-ink-soft">{s}</span>
            </Card>
          ))}
        </div>
        <p className="m-0 mt-3 text-center text-[11px] text-ink-soft">Wired ya Bluetooth, koi bhi chalega. Optional. · Wired or Bluetooth, both work.</p>
      </div>
    );
    foot = (<>
      <Primary onClick={() => { onArmEarbuds(); setPickedEarbuds(true); next(); }} small="Turn on earbud control">Earbud control chalu karein</Primary>
      <button type="button" onClick={next} className="py-1 text-[12px] text-ink-soft underline underline-offset-4">Abhi nahi, screen use karunga · Not now</button>
    </>);
  } else {
    body = (
      <div className="flex flex-1 flex-col items-center justify-center text-center">
        <span className="grid h-[88px] w-[88px] place-items-center rounded-full bg-bank text-paper shadow-edge"><Check size={44} strokeWidth={3} aria-hidden="true" /></span>
        <h2 className="poster m-0 mt-5 text-[34px] leading-[0.98] text-ink">Taiyaar!</h2>
        <p className="m-0 mt-1 text-[12px] font-semibold text-ink-soft">You’re ready</p>
        <Sub en="Say it once to try.">Ek baar bolkar dekhiye.</Sub>
        <Card className="mt-5 w-full text-left">
          <p className="label m-0">Bolkar dekhiye</p>
          <p className="m-0 mt-1 font-serif text-[18px] italic leading-snug">“Bees hazaar le lo, <mark className="bg-haldi px-1 text-ink">teen rupaye sainkda</mark> mahina.”</p>
          <p className="m-0 mt-0.5 text-[11px] text-ink-soft">Take twenty thousand, three rupees per hundred a month.</p>
        </Card>
        {pickedEarbuds && <p className="m-0 mt-3 text-[12px] text-ink-soft">Earbud control chalu hai: 2 tap se sunna shuru.</p>}
      </div>
    );
    foot = <Primary tone="green" onClick={onDone} small="You're ready · Start your first deal">Pehli deal shuru karein</Primary>;
  }

  return (
    <div role="dialog" aria-modal="true" aria-label="Birbal intro" className="absolute inset-0 z-40 flex flex-col overflow-hidden bg-paper app-bg px-5 pb-5 pt-10">
      <div className="flex items-center gap-3">
        {step === "welcome" ? (
          <span className="poster text-[22px] leading-none text-ink">Birbal<span aria-hidden="true" className="stop" /></span>
        ) : (
          <div className="flex flex-1 gap-1.5" role="progressbar" aria-valuemin={1} aria-valuemax={steps.length} aria-valuenow={steps.indexOf(step) + 1}>
            {steps.map((s, n) => (
              <span key={s} className={cx("h-[3px] flex-1 rounded-full", n < steps.indexOf(step) ? "bg-ink" : n === steps.indexOf(step) ? "bg-sindoor" : "bg-rule")} />
            ))}
          </div>
        )}
        {step !== "ready" && (
          <button type="button" onClick={onDone} className={cx("font-mono text-[11px] uppercase tracking-[0.14em] text-ink-soft underline underline-offset-4", step === "welcome" && "ml-auto")}>Skip</button>
        )}
      </div>
      <div className="mt-4 flex min-h-0 min-w-0 flex-1 flex-col overflow-y-auto overflow-x-hidden">{body}</div>
      <div className="mt-3 grid flex-none gap-2 text-center">{foot}</div>
      {step !== "welcome" && (
        <div className="mt-2 grid flex-none grid-cols-2 gap-2">
          <button type="button" onClick={() => setI((n) => Math.max(n - 1, 0))}
            className="flex items-center justify-center gap-1 rounded-full border border-rule bg-card px-4 py-2 text-[13px] font-semibold text-ink">
            <ChevronLeft size={16} aria-hidden="true" />Previous
          </button>
          <button type="button" onClick={next} disabled={step === "ready"}
            className={cx("flex items-center justify-center gap-1 rounded-full border px-4 py-2 text-[13px] font-semibold disabled:opacity-40",
              foot ? "border-rule bg-card text-ink" : "border-ink bg-ink py-3 text-paper shadow-edge-ink")}>
            Next<ChevronRight size={16} aria-hidden="true" />
          </button>
        </div>
      )}
    </div>
  );
}
