import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Check,
  CircleAlert,
  ClipboardCheck,
  FolderOpen,
  LogOut,
  MessageSquareText,
  RotateCw,
  SendHorizontal,
  SquarePen,
  TriangleAlert,
  Volume2,
  Mic,
  Square,
} from "lucide-react";
import {
  ApiError,
  screening,
  type Answer,
  type Session,
  type Language,
} from "../../api/screening";
import { Modal } from "../../components/Modal";
import { copy } from "./copy";
import { LanguagePicker } from "./LanguagePicker";
import { useSpeech } from "./speech/useSpeech";
import { VoiceStatus } from "./speech/VoiceStatus";
import { Notifications } from "./Notifications";
import { Feedback } from "./Feedback";

interface Props {
  session: Session;
  helpOpen: boolean;
  onLanguage: (language: Language, urgent?: boolean) => void;
  onClear: (message?: string) => void;
}

interface Message {
  user: boolean;
  language: Language;
  text: string;
}

function stage(field: string, language: Language) {
  const t = copy[language];
  switch (field) {
    case "name":
    case "age":
    case "gender":
      return t.about;
    case "history":
    case "medications":
    case "lifestyle":
      return t.history;
    case "review":
    case "edit":
      return t.review;
    default:
      return t.symptoms;
  }
}

export function Screening({ helpOpen, session, onClear, onLanguage }: Props) {
  const [prompt, setPrompt] = useState(session.prompt);
  const [switching, setSwitching] = useState(false);
  const { language } = prompt;
  const t = copy[language];
  const expired = t.expired;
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
  const canReview =
    prompt.interview &&
    !answer &&
    !done &&
    !["symptoms", "review", "edit"].includes(prompt.field) &&
    !prompt.choices.includes(t.reviewNow);
  const toBring =
    !prompt.urgent && (prompt.field === "review" || prompt.complete)
      ? prompt.preparation
      : undefined;
  const speech = useSpeech(
    token,
    prompt,
    onClear,
    helpOpen || !!modal || closing || !!answer || switching,
    setDraft,
  );
  const dictating = !!speech.stage;
  const disableShortcut =
    switching || dictating || closing || (prompt.interview && !!draft.trim());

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
  }, [token, session_ttl_seconds, onClear, prompt, expired]);

  useEffect(() => {
    if (!done && !answer) input.current?.focus({ preventScroll: true });
    const chat = log.current;
    if (!chat || opening) return;
    function reveal(container: HTMLDivElement) {
      const latest = container.lastElementChild;
      if (latest && latest.clientHeight > container.clientHeight - 48) {
        container.scrollTop +=
          latest.getBoundingClientRect().top -
          container.getBoundingClientRect().top;
      } else {
        container.scrollTop = container.scrollHeight;
      }
    }
    reveal(chat);
    // A mobile keyboard or rotation can shrink the transcript after a reply.
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => reveal(chat));
    observer.observe(chat);
    return () => observer.disconnect();
  }, [prompt, done, answer, error, opening]);

  async function end() {
    setClosing(true);
    try {
      await screening.end(token);
      onClear();
    } catch (e) {
      onClear(e instanceof ApiError && e.status === 401 ? "" : t.unconfirmed);
    }
  }

  async function withdraw() {
    if (closing) return;
    setClosing(true);
    setWithdrawError(false);
    try {
      await screening.withdraw(token);
      onClear(t.withdrawn);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onClear(t.withdrawalExpired);
      } else {
        setWithdrawError(true);
        setClosing(false);
      }
    }
  }

  async function changeLanguage(next: Language) {
    if (
      next === language ||
      dictating ||
      switching ||
      done ||
      closing ||
      answer
    )
      return;
    speech.clearNotice();
    setSwitching(true);
    setError("");
    try {
      const localized = await screening.changeLanguage(token, next);
      setPrompt(localized);
      onLanguage(localized.language);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return onClear(expired);
      setError(t.switchFailed);
    } finally {
      setSwitching(false);
    }
  }

  async function respond(turn: Answer) {
    if (busy || done || closing || switching || dictating) return;
    speech.clearNotice();
    setDraft("");
    setAnswer(turn);
    setError("");
    try {
      const next = await screening.respond(token, turn);
      setMessages((previous) => [
        ...previous,
        { user: false, text: prompt.text, language },
        { user: true, text: turn.text, language: next.language },
      ]);
      speech.clearAlert();
      setPrompt(next);
      onLanguage(next.language, next.urgent);
      setAnswer(null);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return onClear(expired);
      if (e instanceof ApiError && e.status === 422) {
        setDraft(turn.text);
        setAnswer(null);
        setError(t.invalid);
      } else {
        setError(t.failed);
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
    ? t.urgent
    : prompt.complete
      ? t.complete
      : prompt.interview && ["symptoms", "followup"].includes(prompt.field)
        ? t.story
        : stage(prompt.field, language);

  return (
    <main className="screening panel">
      <div className="screening-header">
        <h1>{title}</h1>
        <div className="flex gap-1 items-center">
          {!done && (
            <LanguagePicker
              language={language}
              onChange={changeLanguage}
              disabled={!!answer || switching || closing || dictating}
            />
          )}
          <button
            className="text-btn read-aloud"
            aria-label={t.readAloud}
            title={t.readAloud}
            aria-pressed={speech.reading}
            disabled={dictating || !!answer || switching || closing}
            onClick={speech.toggleSpeaker}
          >
            <Volume2 size={19} />
            <span className="hidden md:inline">{t.readAloud}</span>
          </button>
          {!prompt.urgent &&
            (rated ? (
              <span role="status" className="rated">
                <Check size={17} /> {t.thanks}
              </span>
            ) : (
              <button
                className="text-btn"
                aria-label={t.feedback}
                onClick={() => setModal("feedback")}
              >
                <MessageSquareText size={19} />
                <span className="hidden sm:inline">{t.feedback}</span>
              </button>
            ))}
          {!done && (
            <button
              className="text-btn exit"
              aria-label={t.end}
              onClick={() => {
                setWithdrawError(false);
                setModal("end");
              }}
            >
              <LogOut size={18} />{" "}
              <span className="hidden sm:inline">{t.end}</span>
            </button>
          )}
        </div>
      </div>
      {speech.alert && (
        <div
          className="emergency voice-alert"
          role="alert"
          lang={speech.alert.language}
        >
          <TriangleAlert size={23} />
          <p>{speech.alert.text}</p>
        </div>
      )}
      <div
        className="transcript"
        ref={log}
        role="log"
        aria-label={t.conversation}
        aria-live="polite"
      >
        {messages.map((message, index) => (
          <Bubble key={index} {...message} />
        ))}
        {opening ? (
          <div className="opening">
            <img src="/brand.svg" alt="" width="54" height="54" />
            <h2>{prompt.text}</h2>
            <p>{prompt.interview ? t.inYourWords : t.describe}</p>
            {!prompt.interview && (
              <button
                className="text-btn sample"
                disabled={disableShortcut || !!draft}
                onClick={() => {
                  setDraft(t.sample);
                  input.current?.focus();
                }}
              >
                <SquarePen size={17} /> {t.fill}
              </button>
            )}
          </div>
        ) : prompt.urgent ? (
          <div role="alert" className="emergency">
            <TriangleAlert size={26} />
            <p>{prompt.text}</p>
          </div>
        ) : (
          <div className="current-turn">
            <Bubble language={language} user={false} text={prompt.text} />
            {prompt.limited && !done && (
              <p className="limited-note">{t.limited}</p>
            )}
            {canReview && (
              <button
                className="text-btn review-now"
                disabled={disableShortcut}
                onClick={() => send(t.reviewNow)}
              >
                <ClipboardCheck size={17} /> {t.reviewNow}
              </button>
            )}
            {!!toBring?.length && (
              <section className="visit-prep" aria-label={t.bring}>
                <h2>
                  <FolderOpen size={21} /> {t.bring}
                </h2>
                <ul>
                  {toBring.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        )}
        {answer && <Bubble language={language} user text={answer.text} />}
        {busy && (
          <span className="pending" role="status">
            {t.pending}
          </span>
        )}
      </div>
      <div className="chat-controls">
        <VoiceStatus
          language={language}
          stage={speech.stage}
          notice={speech.notice}
          onCancel={speech.interrupt}
        />
        {error && (
          <div role="alert" className="retry">
            <CircleAlert size={18} />
            <p>{error}</p>
            {answer && (
              <button
                className="text-btn ml-auto"
                onClick={() => respond(answer)}
              >
                <RotateCw size={17} /> {t.retry}
              </button>
            )}
          </div>
        )}
        {done && !prompt.urgent && (
          <Notifications token={token} language={language} />
        )}
        {done ? (
          <div className="flex flex-col gap-1 sm:flex-row-reverse sm:gap-4">
            <button className="primary flex-1" disabled={closing} onClick={end}>
              {t.finish}
            </button>
            <button
              className="text-btn"
              disabled={closing}
              onClick={() => {
                setWithdrawError(false);
                setModal("withdraw");
              }}
            >
              {t.withdraw}
            </button>
          </div>
        ) : (
          <>
            {!answer && prompt.choices.length > 0 && (
              <div className={"choices " + prompt.field}>
                {prompt.choices.map((option) => (
                  <button
                    disabled={disableShortcut}
                    key={option}
                    onClick={() => send(option)}
                  >
                    {option}
                  </button>
                ))}
              </div>
            )}
            <form className="composer" onSubmit={submit}>
              <textarea
                ref={input}
                aria-label={t.answer}
                placeholder={t.placeholder}
                value={draft}
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => {
                  speech.clearNotice();
                  setDraft(e.target.value);
                }}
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
                readOnly={!!answer || dictating}
              />
              {(!dictating || speech.stage === "recording") && (
                <button
                  type="button"
                  className={"icon-btn mic" + (dictating ? " recording" : "")}
                  disabled={!!draft.trim() || !!answer || switching || closing}
                  aria-label={dictating ? t.stop : t.record}
                  title={dictating ? t.stop : t.record}
                  onClick={dictating ? speech.finish : speech.dictate}
                >
                  {dictating ? (
                    <Square size={18} fill="currentColor" />
                  ) : (
                    <Mic size={22} />
                  )}
                </button>
              )}
              <button
                type="submit"
                className="send"
                disabled={!draft.trim() || !!answer || switching || dictating}
                aria-label={t.send}
              >
                <SendHorizontal size={22} />
              </button>
            </form>
          </>
        )}
      </div>
      {(modal === "end" || modal === "withdraw") && (
        <Modal
          closeLabel={t.close}
          title={modal === "end" ? t.endTitle : t.withdrawTitle}
          onClose={() => {
            if (!closing) setModal(null);
          }}
        >
          <p className="muted">
            {modal === "end" ? t.endBody : t.withdrawBody}
          </p>
          {withdrawError && (
            <p className="error mt-3" role="alert">
              {t.deleteFailed}
            </p>
          )}
          <div className="dialog-actions">
            <button
              className="secondary"
              disabled={closing}
              onClick={() => setModal(null)}
            >
              {modal === "end" ? t.keep : t.cancel}
            </button>
            <button className="primary" disabled={closing} onClick={withdraw}>
              {closing ? t.deleting : modal === "end" ? t.clear : t.delete}
            </button>
          </div>
        </Modal>
      )}
      {modal === "feedback" && (
        <Feedback
          language={language}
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

function Bubble({ user, text, language }: Message) {
  return (
    <div lang={language} className={user ? "bubble user" : "bubble"}>
      <span className="sr-only">
        {user ? copy[language].you : "NeuroCare"}:{" "}
      </span>
      {!user && <img alt="" src="/brand.svg" width="34" height="34" />}
      <p>{text}</p>
    </div>
  );
}
