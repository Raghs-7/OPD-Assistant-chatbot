import { useCallback, useEffect, useState } from "react";
import {
  CircleHelp,
  CalendarDays,
  Info,
  PanelsTopLeft,
  Stethoscope,
  Users,
} from "lucide-react";
import { Modal } from "../../components/Modal";
import type { Language, Session } from "../../api/screening";
import { Screening } from "./Screening";
import { Welcome } from "./Welcome";
import { Reception } from "../reception/Reception";
import { desk } from "../reception/copy";
import { copy } from "./copy";

export function Kiosk() {
  const [{ session, notice, language, urgent }, setVisit] = useState<{
    session: Session | null;
    notice: string;
    urgent?: boolean;
    language: Language;
  }>({ session: null, notice: "", language: "en" });
  const [help, setHelp] = useState(false);
  const [reception, setReception] = useState(false);
  const [team, setTeam] = useState(false);
  const t = copy[language];

  useEffect(() => {
    document.documentElement.lang = language;
    document.title = "NeuroCare · " + t.eyebrow;
    return () => {
      document.documentElement.lang = "en";
    };
  }, [language, t]);

  const clear = useCallback(
    (message = "") => {
      // A late response for a previous visitor must never clear a new chat.
      setVisit((visit) =>
        visit.session === session
          ? { ...visit, session: null, notice: message, urgent: false }
          : visit,
      );
      setHelp(false);
      setReception(false);
    },
    [session],
  );

  const expired = useCallback(() => clear(t.expired), [clear, t]);

  function choose(language: Language, urgent = false) {
    if (urgent) setReception(false);
    setVisit((visit) =>
      visit.session === session
        ? { ...visit, language, notice: "", urgent }
        : visit,
    );
  }

  return (
    <div className={session ? "app chatting" : "app"}>
      <header className="masthead">
        <div className="masthead-inner">
          <div className="brand" lang="en">
            <img alt="" src="/brand.svg" width="42" height="42" />
            NeuroCare
          </div>
          <span className="department">{t.department}</span>
          <div className="ml-auto flex items-center">
            <span className="demo max-sm:hidden!">{t.demo}</span>
            {!urgent && (
              <button
                className="text-btn desk-button"
                aria-haspopup="dialog"
                onClick={() => setReception(true)}
              >
                <CalendarDays size={18} />
                {desk[language].reception}
              </button>
            )}
            {!session && (
              <button
                className="text-btn team-button"
                aria-label={t.team}
                title={t.team}
                aria-haspopup="dialog"
                onClick={() => setTeam(true)}
              >
                <Users size={17} />
                <span>{t.team}</span>
              </button>
            )}
            <button
              className="text-btn help"
              onClick={() => setHelp(true)}
              aria-label={t.help}
            >
              <CircleHelp size={20} />
              <span>{t.help}</span>
            </button>
          </div>
        </div>
      </header>
      {session ? (
        <Screening
          helpOpen={help || reception}
          session={session}
          onClear={clear}
          onLanguage={choose}
        />
      ) : (
        <Welcome
          key={language}
          language={language}
          onLanguage={choose}
          notice={notice}
          onStart={(session) =>
            setVisit({ session, language: session.prompt.language, notice: "" })
          }
        />
      )}
      <footer className="disclaimer">
        <Info size={17} />
        <span>{t.disclaimer}</span>
      </footer>
      {reception && (
        <Reception
          key={language}
          language={language}
          token={session?.token}
          onClose={() => setReception(false)}
          onExpired={expired}
        />
      )}
      {team && (
        <Modal
          title={t.teamTitle}
          closeLabel={t.close}
          onClose={() => setTeam(false)}
        >
          <p className="muted">{t.workspace}</p>
          <nav className="grid gap-3 mt-5 font-semibold">
            <a href="/doctor" className="secondary">
              <Stethoscope size={18} />
              {t.doctor}
            </a>
            <a href="/staff" className="secondary">
              <PanelsTopLeft size={18} />
              {t.staff}
            </a>
          </nav>
        </Modal>
      )}
      {help && (
        <Modal
          title={t.helpTitle}
          closeLabel={t.close}
          onClose={() => setHelp(false)}
        >
          <div className="help-body">
            {t.sections.map(([heading, detail]) => (
              <section key={heading}>
                <h3>{heading}</h3>
                <p>{detail}</p>
              </section>
            ))}
          </div>
          <button
            className="primary w-full mt-6"
            onClick={() => setHelp(false)}
          >
            {t.gotIt}
          </button>
        </Modal>
      )}
    </div>
  );
}
