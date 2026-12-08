// The phone-shaped frame used on laptops (900 px and wider); on a phone, no frame.

import { useEffect, useState } from "react";

/** On a laptop (900 px and wider) the app sits inside a phone-shaped frame, scaled to fit the window's
 *  height so the whole screen is always visible; on a phone it is the full screen, with no frame. The
 *  children get `framed` so they can size themselves to the frame rather than the window. */
export function Device({ children }) {
  const [framed, setFramed] = useState(() => window.matchMedia("(min-width: 900px)").matches);
  const [k, setK] = useState(1);
  useEffect(() => {
    const mq = window.matchMedia("(min-width: 900px)");
    const fit = () => { setFramed(mq.matches); setK(Math.min(1, Math.max(0.5, (window.innerHeight - 28) / 864))); };
    fit();
    window.addEventListener("resize", fit);
    mq.addEventListener("change", fit);
    return () => { window.removeEventListener("resize", fit); mq.removeEventListener("change", fit); };
  }, []);
  if (!framed) return children(false);
  return (
    <div className="dev-outer flex-none" style={{ width: 410 * k, height: 864 * k }}>
      <div className="dev-inner relative overflow-hidden rounded-[52px] border-[10px] border-[#12163A] shadow-[0_30px_80px_-20px_rgba(18,22,58,0.55)]"
        style={{ width: 410, height: 864, transform: `scale(${k})`, transformOrigin: "top left" }}>
        {/* The phone's camera island. */}
        <span aria-hidden="true" className="pointer-events-none absolute left-1/2 top-2 z-30 h-[24px] w-[88px] -translate-x-1/2 rounded-full bg-[#12163A]" />
        {children(true)}
      </div>
    </div>
  );
}
