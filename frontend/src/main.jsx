import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

import App from "./App.jsx";
import Landing from "./Landing.jsx";
import "./index.css";
import { trace } from "./lib/debug.js";

globalThis.__birbalTrace = trace;

// "/" is the home page; "#/app" is the product. Hash routing keeps FastAPI serving one
// static page, and the browser's back button returns from the app to the home page.
const inApp = () => window.location.hash === "#/app";

function Root() {
  const [app, setApp] = useState(inApp);
  useEffect(() => {
    const on = () => { setApp(inApp()); if (inApp()) window.scrollTo(0, 0); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return app ? <App /> : <Landing />;
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
