import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Check,
  CircleAlert,
  LogOut,
  MessageSquareText,
  RotateCw,
  SendHorizontal,
  SquarePen,
  TriangleAlert,
} from "lucide-react";
import {
  ApiError,
  screening,
  type Answer,
  type Session,
} from "../../api/screening";
import { Modal } from "../../components/Modal";
import { Feedback } from "./Feedback";

interface Props {
  session: Session;
  onClear: (message?: string) => void;
}

interface Message {
  user: boolean;
  text: string;
}

const expired =
  "Your session expired. To protect your privacy, this screen has been cleared.";

function stage(field: string) {
  switch (field) {
    case "name":
    case "age":
    case "gender":
      return "About you";
    case "history":
    case "medications":
    case "lifestyle":
      return "Health history";
    case "review":
    case "edit":
      return "Review answers";
    default:
      return "Symptoms";
  }
}

export function Screening({ session, onClear }: Props) {
  const [prompt, setPrompt] = useState(session.prompt);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState("");
  const [modal, setModal] = useState<"end" | "feedback" | "withdraw" | null>(
    null,
  );
  const [withdrawError, setWithdrawError] = useState(false);
  const [rated, setRated] = useState(false);
  const [closing, setClosing] = useState(false);
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const busy = !!answer && !error;
  const done = prompt.complete || prompt.urgent;
  const { token, session_ttl_seconds } = session;
  const opening = !messages.length && !answer && !done;

  useEffect(() => {
    const idleLimit = (session_ttl_seconds ?? 900) * 1000;
    const expiresAt = Date.now() + idleLimit;
    const clear = () => {
      void screening.end(token).catch(() => {});
      onClear(expired);
    };
    const checkExpiry = () => {
      if (Date.now() >= expiresAt) clear();
    };
    const timeout = window.setTimeout(clear, idleLimit);
    window.addEventListener("pagehide", clear);
    document.addEventListener("visibilitychange", checkExpiry);
    return () => {
      window.clearTimeout(timeout);
      window.removeEventListener("pagehide", clear);
      document.removeEventListener("visibilitychange", checkExpiry);
    };
  }, [token, session_ttl_seconds, onClear, prompt]);

  useEffect(() => {
    if (log.current) {
      const chat = log.current;
      const latest = chat.lastElementChild;
      if (latest && latest.clientHeight > chat.clientHeight - 48) {
        latest.scrollIntoView?.({ block: "start" });
      } else if (!opening) {
        chat.scrollTop = chat.scrollHeight;
      }
    }
    if (!done && !answer) input.current?.focus({ preventScroll: true });
  }, [prompt, done, answer, error, opening]);

  async function end() {
    setClosing(true);
    try {
      await screening.end(token);
      onClear();
    } catch (e) {
      onClear(
        e instanceof ApiError && e.status === 401
          ? ""
          : "This screen has been cleared. We couldn’t confirm that the session ended on the server. Inactive sessions expire automatically.",
      );
    }
  }

  async function withdraw() {
    if (closing) return;
    setClosing(true);
    setWithdrawError(false);
    try {
      await screening.withdraw(token);
      onClear(
        "Consent withdrawn. Your screening and feedback have been deleted.",
      );
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onClear(
          "Your session ended. We couldn’t confirm deletion. Please contact staff.",
        );
      } else {
        setWithdrawError(true);
        setClosing(false);
      }
    }
  }

  async function respond(turn: Answer) {
    if (busy || done || closing) return;
    setDraft("");
    setAnswer(turn);
    setError("");
    try {
      const next = await screening.respond(token, turn);
      setMessages((previous) => [
        ...previous,
        { user: false, text: prompt.text },
        { user: true, text: turn.text },
      ]);
      setPrompt(next);
      setAnswer(null);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return onClear(expired);
      if (e instanceof ApiError && e.status === 422) {
        setDraft(turn.text);
        setAnswer(null);
        setError("Please check your answer and try again.");
      } else {
        setError("We couldn’t confirm your answer. Please retry.");
      }
    }
  }

  function send(text: string) {
    if (!text.trim() || answer) return;
    void respond({ text: text.trim(), turn_id: crypto.randomUUID() });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send(draft);
  }

  const title = prompt.urgent
    ? "Urgent assistance"
    : prompt.complete
      ? "Screening complete"
      : stage(prompt.field);

  return (
    <main className="screening panel">
      <div className="screening-header">
        <h1>{title}</h1>
        <div className="flex gap-1 items-center">
          {!prompt.urgent &&
            (rated ? (
              <span role="status" className="rated">
                <Check size={17} /> Thanks for your feedback
              </span>
            ) : (
              <button
                className="text-btn"
                aria-label="Feedback"
                onClick={() => setModal("feedback")}
              >
                <MessageSquareText size={19} />
                <span className="hidden sm:inline">Feedback</span>
              </button>
            ))}
          {!done && (
            <button
              className="text-btn exit"
              onClick={() => {
                setWithdrawError(false);
                setModal("end");
              }}
            >
              <LogOut size={18} /> End chat
            </button>
          )}
        </div>
      </div>
      <div
        className="transcript"
        ref={log}
        role="log"
        aria-label="Conversation"
        aria-live="polite"
      >
        {messages.map((message, index) => (
          <Bubble key={index} {...message} />
        ))}
        {opening ? (
          <div className="opening">
            <img src="/brand.svg" alt="" width="54" height="54" />
            <h2>{prompt.text}</h2>
            <p>
              Describe how you feel in your own words. You can mention more than
              one symptom.
            </p>
            <button
              className="text-btn sample"
              disabled={!!draft}
              onClick={() => {
                setDraft(
                  "I have been having frequent headaches and dizziness.",
                );
                input.current?.focus();
              }}
            >
              <SquarePen size={17} /> Fill in a sample answer
            </button>
          </div>
        ) : prompt.urgent ? (
          <div role="alert" className="emergency">
            <TriangleAlert size={26} />
            <p>{prompt.text}</p>
          </div>
        ) : (
          <Bubble user={false} text={prompt.text} />
        )}
        {answer && <Bubble user text={answer.text} />}
        {busy && (
          <span className="pending" role="status">
            Preparing your next question…
          </span>
        )}
      </div>
      <div className="chat-controls">
        {error && (
          <div role="alert" className="retry">
            <CircleAlert size={18} />
            <p>{error}</p>
            {answer && (
              <button
                className="text-btn ml-auto"
                onClick={() => respond(answer)}
              >
                <RotateCw size={17} /> Retry
              </button>
            )}
          </div>
        )}
        {done ? (
          <div className="flex flex-col gap-1 sm:flex-row-reverse sm:gap-4">
            <button className="primary flex-1" disabled={closing} onClick={end}>
              Finish and clear chat
            </button>
            <button
              className="text-btn"
              disabled={closing}
              onClick={() => {
                setWithdrawError(false);
                setModal("withdraw");
              }}
            >
              Withdraw consent
            </button>
          </div>
        ) : (
          <>
            {!answer && prompt.choices.length > 0 && (
              <div className={"choices " + prompt.field}>
                {prompt.choices.map((option) => (
                  <button key={option} onClick={() => send(option)}>
                    {option}
                  </button>
                ))}
              </div>
            )}
            <form className="composer" onSubmit={submit}>
              <textarea
                ref={input}
                aria-label="Your answer"
                placeholder="Type your answer…"
                value={draft}
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(event) => {
                  if (
                    event.key === "Enter" &&
                    !event.shiftKey &&
                    !event.nativeEvent.isComposing
                  ) {
                    event.preventDefault();
                    send(draft);
                  }
                }}
                rows={1}
                maxLength={1000}
                readOnly={!!answer}
              />
              <button
                type="submit"
                className="send"
                disabled={!draft.trim() || !!answer}
                aria-label="Send answer"
              >
                <SendHorizontal size={22} />
              </button>
            </form>
          </>
        )}
      </div>
      {(modal === "end" || modal === "withdraw") && (
        <Modal
          title={modal === "end" ? "End this screening?" : "Withdraw consent?"}
          onClose={() => {
            if (!closing) setModal(null);
          }}
        >
          <p className="muted">
            {modal === "end"
              ? "This withdraws your consent and clears your screening and feedback. You’ll need to start again if you return."
              : "This deletes your screening, report and feedback from the demo and clears your chat. Access logs and any previously downloaded copies remain."}
          </p>
          {withdrawError && (
            <p className="error mt-3" role="alert">
              We couldn’t confirm deletion. Please retry or contact staff.
            </p>
          )}
          <div className="dialog-actions">
            <button
              className="secondary"
              disabled={closing}
              onClick={() => setModal(null)}
            >
              {modal === "end" ? "Keep chatting" : "Cancel"}
            </button>
            <button className="primary" disabled={closing} onClick={withdraw}>
              {closing
                ? "Deleting…"
                : modal === "end"
                  ? "End and clear"
                  : "Withdraw and delete"}
            </button>
          </div>
        </Modal>
      )}
      {modal === "feedback" && (
        <Feedback
          token={token}
          onClose={() => setModal(null)}
          onSuccess={() => {
            setRated(true);
            setModal(null);
          }}
          onExpired={() => onClear(expired)}
        />
      )}
    </main>
  );
}

function Bubble({ user, text }: Message) {
  return (
    <div className={user ? "bubble user" : "bubble"}>
      <span className="sr-only">{user ? "You" : "NeuroCare"}: </span>
      {!user && <img alt="" src="/brand.svg" width="34" height="34" />}
      <p>{text}</p>
    </div>
  );
}
