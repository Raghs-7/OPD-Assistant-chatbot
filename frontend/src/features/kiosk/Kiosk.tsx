import { useCallback, useState } from "react";
import { CircleHelp, Info, Stethoscope } from "lucide-react";
import { Modal } from "../../components/Modal";
import { type Session } from "../../api/screening";
import { Screening } from "./Screening";
import { Welcome } from "./Welcome";

export function Kiosk() {
  const [{ session, notice }, setVisit] = useState<{
    session: Session | null;
    notice: string;
  }>({ session: null, notice: "" });
  const [help, setHelp] = useState(false);

  const clear = useCallback(
    (message = "") => {
      // A late response for a previous visitor must never clear a new chat.
      setVisit((visit) =>
        visit.session === session ? { session: null, notice: message } : visit,
      );
      setHelp(false);
    },
    [session],
  );

  return (
    <div className={session ? "app chatting" : "app"}>
      <header className="masthead">
        <div className="masthead-inner">
          <div className="brand">
            <img alt="" src="/brand.svg" width="42" height="42" />
            NeuroCare
          </div>
          <span className="department">Neurology OPD</span>
          <div className="ml-auto flex items-center">
            <span className={session ? "demo" : "demo max-sm:hidden!"}>
              Demo mode
            </span>
            {!session && (
              <a
                href="/doctor"
                className="text-btn ml-2 font-semibold max-sm:px-1! max-sm:gap-1! max-sm:text-xs!"
              >
                <Stethoscope size={17} className="max-sm:hidden" />
                Doctor sign-in
              </a>
            )}
            <button
              className="text-btn help"
              onClick={() => setHelp(true)}
              aria-label="Help"
            >
              <CircleHelp size={20} />
              <span>Help</span>
            </button>
          </div>
        </div>
      </header>
      {session ? (
        <Screening session={session} onClear={clear} />
      ) : (
        <Welcome
          notice={notice}
          onStart={(session) => setVisit({ session, notice: "" })}
        />
      )}
      <footer className="disclaimer">
        <Info size={17} />
        <span>
          This assistant cannot diagnose or prescribe. For emergencies, seek
          immediate medical care.
        </span>
      </footer>
      {help && (
        <Modal title="How screening works" onClose={() => setHelp(false)}>
          <div className="help-body">
            <h3>This is a demonstration</h3>
            <p>
              Use fictional details only. No doctor is monitoring this chat. In
              an emergency, seek immediate medical care.
            </p>
            <h3>Describe your symptoms</h3>
            <p>
              Type your answers in English or use the quick replies. Try “I have
              frequent headaches and dizziness.” You can skip follow-up
              questions and review your answers at the end.
            </p>
            <h3>How your answers are used</h3>
            <p>
              The screening service processes your answers to ask follow-up
              questions and prepare a summary. It may use a local AI model for
              symptom recognition. Ending a session or leaving it idle clears
              the chat. Completed and urgent reports remain in memory for up to
              one hour, accessible only to the demo doctor.
            </p>
          </div>
          <button
            className="primary w-full mt-6"
            onClick={() => setHelp(false)}
          >
            Got it
          </button>
        </Modal>
      )}
    </div>
  );
}
