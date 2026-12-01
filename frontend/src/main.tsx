import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

// Figtree is served from this app. Nothing is fetched from a font CDN.
import "@fontsource/figtree/400.css";
import "@fontsource/figtree/600.css";
import "@fontsource/figtree/700.css";

// The order matters. tokens.candidate.css comes after tokens.css, so it can add to it or replace parts of it.
import "./styles/tokens.css";
import "./styles/tokens.candidate.css";
import "./styles/base.css";

// App comes after the stylesheets. A stylesheet that a component imports then loads after
// base.css, so it can replace parts of it.
import App from "./App";

const root = document.getElementById("root");
if (!root) throw new Error("#root missing from index.html");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
