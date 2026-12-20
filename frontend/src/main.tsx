import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/dm-sans/wght.css";
import "./style.css";
import { Kiosk } from "./features/kiosk/Kiosk";
import { Doctor } from "./features/doctor/Doctor";

const isDoctor = /^\/doctor\/?$/.test(window.location.pathname);
if (isDoctor) document.title = "NeuroCare · Doctor dashboard";

createRoot(document.getElementById("root")!).render(
  <StrictMode>{isDoctor ? <Doctor /> : <Kiosk />}</StrictMode>,
);
