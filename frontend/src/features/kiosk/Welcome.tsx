import { useState, useRef, type FormEvent } from "react";
import {
  ArrowRight,
  Clock3,
  LockKeyhole,
  MessageCircle,
  LoaderCircle,
} from "lucide-react";
import { copy } from "./copy";
import { LanguagePicker } from "./LanguagePicker";
import { screening, type Session, type Language } from "../../api/screening";

export function Welcome({
  onStart,
  language,
  onLanguage,
  notice,
}: {
  language: Language;
  onLanguage: (language: Language) => void;
  onStart: (session: Session) => void;
  notice: string;
}) {
  const t = copy[language];
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const hosted = useRef<HTMLInputElement>(null);
  const consent = useRef<HTMLInputElement>(null);

  async function start(event: FormEvent) {
    event.preventDefault();
    if (pending) return;
    if (!consent.current?.checked) {
      setError(t.consentRequired);
      consent.current?.focus();
      return;
    }
    setPending(true);
    setError("");
    try {
      onStart(await screening.start(language, hosted.current?.checked));
    } catch {
      setPending(false);
      setError(t.unavailable);
    }
  }

  return (
    <main className="welcome">
      {notice && (
        <p role="status" className="notice">
          {notice}
        </p>
      )}
      <section className="welcome-panel panel">
        <div className="hero-art" aria-hidden="true" />
        <div className="welcome-form">
          <div className="flex items-center gap-2 justify-between flex-wrap">
            <p className="eyebrow">{t.eyebrow}</p>
            <LanguagePicker
              language={language}
              onChange={onLanguage}
              disabled={pending}
            />
          </div>
          <h1>
            {t.title[0]}
            <br />
            {t.title[1]}
          </h1>
          <p className="intro">{t.intro}</p>
          <div className="facts">
            <span>
              <Clock3 size={19} />
              {t.time}
            </span>
            <span>
              <MessageCircle size={19} />
              {t.chat}
            </span>
          </div>
          <form onSubmit={start} noValidate>
            <label className="consent">
              <input
                ref={consent}
                type="checkbox"
                required
                disabled={pending}
                onChange={() => setError("")}
                aria-describedby={error ? "start-error" : undefined}
              />
              <span>
                <strong>{t.fictional}</strong> {t.consent}
              </span>
            </label>
            {import.meta.env.VITE_OPD_PROVIDER === "hosted" && (
              <label className="consent mt-3">
                <input type="checkbox" ref={hosted} disabled={pending} />
                <span>
                  {language === "hi"
                    ? "वैकल्पिक। मैं अपने स्वास्थ्य संबंधी जवाब बाहरी एआई सेवा को एक-एक करके भेजने के लिए सहमत हूँ। इनमें निजी जानकारी हो सकती है। इसके बिना भी जाँच जारी रहेगी।"
                    : "Optional. Allow an external AI provider to process my health answers one at a time. Each answer may include sensitive details. You can continue without sharing."}
                </span>
              </label>
            )}
            {error && (
              <p role="alert" id="start-error" className="error">
                {error}
              </p>
            )}
            <button type="submit" className="primary w-full" disabled={pending}>
              {pending ? (
                <>
                  {t.starting}{" "}
                  <LoaderCircle className="animate-spin" size={22} />
                </>
              ) : (
                <>
                  {t.start} <ArrowRight size={22} />
                </>
              )}
            </button>
          </form>
          <p className="privacy">
            <LockKeyhole size={16} /> {t.privacy}
          </p>
        </div>
      </section>
    </main>
  );
}
