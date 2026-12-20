import { useEffect, useState } from "react";
import type { Language } from "../../../api/screening";
import { copy } from "../copy";
import type { Stage, Notice } from "./useSpeech";

function Elapsed() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = setInterval(
      () => setSeconds((value) => Math.min(value + 1, 30)),
      1000,
    );
    return () => clearInterval(timer);
  }, []);
  return (
    <span className="tabular-nums" aria-hidden>
      0:{String(seconds).padStart(2, "0")} / 0:30
    </span>
  );
}

export function VoiceStatus({
  language,
  stage,
  notice,
  onCancel,
}: {
  language: Language;
  stage: Stage | null;
  notice: Notice | null;
  onCancel: () => void;
}) {
  const t = copy[language];
  if (stage)
    return (
      <div className="voice-status">
        <span role="status">{t[stage]}</span>
        {stage === "recording" && <Elapsed />}
        <button className="text-btn ml-auto" onClick={onCancel}>
          {t.cancel}
        </button>
      </div>
    );
  if (!notice) return null;
  const failure = notice !== "reviewVoice";
  return (
    <div className="voice-status" role={failure ? "alert" : "status"}>
      {t[notice]}
    </div>
  );
}
