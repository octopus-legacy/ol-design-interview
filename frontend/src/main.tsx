import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";

// Figtree is served from this app. Nothing is fetched from a font CDN.
import "@fontsource/figtree/400.css";
import "@fontsource/figtree/600.css";
import "@fontsource/figtree/700.css";

// The order matters. tokens.candidate.css comes after tokens.css, so it can add to it or replace parts of it.
import "./styles/tokens.css";
import "./styles/tokens.candidate.css";
import "./styles/base.css";

const root = document.getElementById("root");
if (!root) throw new Error("#root missing from index.html");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
