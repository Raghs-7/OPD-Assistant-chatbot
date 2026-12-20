import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/dm-sans/wght.css";
import "@fontsource-variable/noto-sans-devanagari/wght.css";
import "./style.css";
import { Kiosk } from "./features/kiosk/Kiosk";
import { Portal } from "./features/team/Portal";

const path = window.location.pathname.replace(/\/$/, "");
const area = path === "/doctor" ? "doctor" : path === "/staff" ? "staff" : null;
if (area)
  document.title =
    area === "doctor"
      ? "NeuroCare · Doctor dashboard"
      : "NeuroCare · Staff dashboard";

createRoot(document.getElementById("root")!).render(
  <StrictMode>{area ? <Portal area={area} /> : <Kiosk />}</StrictMode>,
);
