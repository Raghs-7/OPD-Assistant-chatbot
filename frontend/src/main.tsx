import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/dm-sans/wght.css";
import "./style.css";
import { Kiosk } from "./features/kiosk/Kiosk";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Kiosk />
  </StrictMode>,
);
