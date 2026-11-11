import { MotionGlobalConfig } from "motion/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import App from "./App.jsx";
import "./styles/app.css";
import "./styles/motion.css";
import "./styles/paper.css";
import "./styles/gallery.css";

// ?nomotion jumps every Motion animation to its end (automated screenshots, debugging layouts)
if (new URLSearchParams(location.search).has("nomotion")) MotionGlobalConfig.skipAnimations = true;

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
