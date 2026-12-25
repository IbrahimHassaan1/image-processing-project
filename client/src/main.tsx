/**
 * Client entry point (app shell). Mounts the React tree into #root and pulls in the
 * design-system stylesheet (tokens + component classes) as a side-effect import.
 */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles.css";

const container = document.getElementById("root");
if (!container) {
  throw new Error("Puzzleforge: #root element not found in index.html");
}

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
