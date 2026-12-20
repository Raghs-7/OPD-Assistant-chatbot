import { useCallback, useState } from "react";
import {
  CircleHelp,
  Info,
  PanelsTopLeft,
  Stethoscope,
  Users,
} from "lucide-react";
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
  const [team, setTeam] = useState(false);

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
              <button
                className="text-btn ml-2"
                aria-haspopup="dialog"
                onClick={() => setTeam(true)}
              >
                <Users size={17} />
                Team
              </button>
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
      {team && (
        <Modal title="Team sign-in" onClose={() => setTeam(false)}>
          <p className="muted">
            Choose your workspace for the Neurology OPD demo.
          </p>
          <nav className="grid gap-3 mt-5 font-semibold">
            <a href="/doctor" className="secondary">
              <Stethoscope size={18} />
              Doctor sign-in
            </a>
            <a href="/staff" className="secondary">
              <PanelsTopLeft size={18} />
              Staff and admin sign-in
            </a>
          </nav>
        </Modal>
      )}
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
              symptom recognition. Reports and feedback are kept for up to 24
              hours in this demo. Reports and comments are encrypted. The
              assigned doctor can read your completed or urgent report. Staff
              can see the number of ratings and the average score.
            </p>
            <h3>How to withdraw consent</h3>
            <p>
              End an unfinished screening to clear your answers. After a
              completed or urgent screening, choose Withdraw consent before
              clearing the chat to delete the report and feedback. Clearing the
              chat alone leaves submitted reports available. Audit logs keep a
              record of access and deletion without your answers.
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
