import { lazy, Suspense, StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles.css";

import { StoreProvider } from "./store";

const english = new URLSearchParams(location.search).get("lang") === "en" && !location.hash.startsWith("#/record");
if (english) {
  document.documentElement.lang = "en";
  document.title = "StudyMate | Study dashboard";
}
const English = lazy(() => import("./english/Overview").then(({Overview}) => ({default: Overview})));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Suspense fallback={<p>Loading…</p>}>{english ? <StoreProvider><English /></StoreProvider> : <App />}</Suspense>
  </StrictMode>,
);
