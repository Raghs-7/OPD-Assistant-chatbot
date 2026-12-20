import { useState, useRef, type FormEvent } from "react";
import {
  ArrowRight,
  Clock3,
  LockKeyhole,
  MessageCircle,
  LoaderCircle,
} from "lucide-react";
import { screening, type Session } from "../../api/screening";

export function Welcome({
  onStart,
  notice,
}: {
  onStart: (session: Session) => void;
  notice: string;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const consent = useRef<HTMLInputElement>(null);

  async function start(event: FormEvent) {
    event.preventDefault();
    if (pending) return;
    if (!consent.current?.checked) {
      setError("Please give consent before starting.");
      consent.current?.focus();
      return;
    }
    setPending(true);
    setError("");
    try {
      onStart(await screening.start());
    } catch {
      setPending(false);
      setError(
        "Unable to start screening. Check your connection and try again.",
      );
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
          <p className="eyebrow">Pre-visit screening</p>
          <h1>
            Let’s get ready
            <br />
            for your visit.
          </h1>
          <p className="intro">
            I’ll ask a few questions about your symptoms and health history. You
            can review and change your answers before finishing.
          </p>
          <div className="facts">
            <span>
              <Clock3 size={19} />
              About 5 minutes
            </span>
            <span>
              <MessageCircle size={19} />
              Text chat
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
                I’ll use <strong>fictional details only</strong>. I agree to
                screening, sharing my completed or urgent report with the
                assigned doctor and storing my report and feedback for up to 24
                hours.
              </span>
            </label>
            {error && (
              <p role="alert" id="start-error" className="error">
                {error}
              </p>
            )}
            <button type="submit" className="primary w-full" disabled={pending}>
              {pending ? (
                <>
                  Starting… <LoaderCircle className="animate-spin" size={22} />
                </>
              ) : (
                <>
                  Start screening <ArrowRight size={22} />
                </>
              )}
            </button>
          </form>
          <p className="privacy">
            <LockKeyhole size={16} /> You can withdraw consent before clearing
            the chat.
          </p>
        </div>
      </section>
    </main>
  );
}
