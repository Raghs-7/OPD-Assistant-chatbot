import { useEffect, useState } from "react";
import { CalendarDays, CheckCircle2, Clock3 } from "lucide-react";
import type { Language } from "../../api/screening";
import { RequestError, type Client } from "../../api/team";
import { desk } from "./copy";
import "./reception.css";

type Appointment = {
  id: string;
  reference: string;
  starts_at: string;
  confirmed: boolean;
};
type Schedule = { appointments: Appointment[]; slots: string[] };
type PatientSchedule = { appointment: Appointment | null; slots: string[] };
type Change = {
  action: "reserve" | "reschedule" | "confirm";
  starts_at: string;
};

function slotLabel(iso: string, language: Language) {
  return (
    new Intl.DateTimeFormat(language === "hi" ? "hi-IN" : "en-IN", {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
      timeZone: "Asia/Kolkata",
    }).format(new Date(iso)) + " IST"
  );
}

function Booking({
  item,
  slots,
  language,
  pending,
  save,
}: {
  item: Appointment | null;
  slots: string[];
  language: Language;
  pending: boolean;
  save: (change: Change) => void;
}) {
  const t = desk[language];
  const [moving, setMoving] = useState(false);
  const [chosen, setChosen] = useState("");
  const options = slots.filter(
    (iso) => !item || Date.parse(iso) !== Date.parse(item.starts_at),
  );
  return (
    <div className="booking">
      {item && (
        <>
          <div className="booking-id">
            {t.reference} <strong>{item.reference}</strong>
          </div>
          <time dateTime={item.starts_at} className="booking-time">
            <CalendarDays size={19} />
            {slotLabel(item.starts_at, language)}
          </time>
          <p
            className={
              item.confirmed ? "booking-result confirmed" : "booking-result"
            }
          >
            {item.confirmed ? <CheckCircle2 size={16} /> : <Clock3 size={16} />}
            {item.confirmed ? t.confirmed : t.pending}
          </p>
        </>
      )}
      {item && !moving ? (
        <div className="booking-actions">
          {!item.confirmed && (
            <button
              className="primary"
              disabled={pending}
              onClick={() =>
                save({ action: "confirm", starts_at: item.starts_at })
              }
            >
              {t.confirm}
            </button>
          )}
          <button
            className="secondary"
            disabled={pending}
            onClick={() => setMoving(true)}
          >
            {t.reschedule}
          </button>
        </div>
      ) : (
        <>
          {options.length ? (
            <label className="booking-options">
              {t.times}
              <select
                disabled={pending}
                value={chosen}
                onChange={(e) => setChosen(e.target.value)}
              >
                <option value="" disabled>
                  {t.times}
                </option>
                {options.map((slot) => (
                  <option key={slot} value={slot}>
                    {slotLabel(slot, language)}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <p className="muted">{t.full}</p>
          )}
          {moving && options.length > 0 && <p className="muted">{t.explain}</p>}
          <div className="booking-actions">
            {options.length > 0 && (
              <button
                className="primary"
                disabled={pending || !options.includes(chosen)}
                onClick={() =>
                  save({
                    action: item ? "reschedule" : "reserve",
                    starts_at: chosen,
                  })
                }
              >
                {item ? t.save : t.reserve}
              </button>
            )}
            {moving && (
              <button
                className="text-btn"
                disabled={pending}
                onClick={() => setMoving(false)}
              >
                {t.cancel}
              </button>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function normalize(data: Schedule | PatientSchedule): Schedule {
  return "appointments" in data
    ? data
    : {
        appointments: data.appointment ? [data.appointment] : [],
        slots: data.slots,
      };
}

export function Appointments({
  api,
  language = "en",
  staff = false,
}: {
  api: Client;
  language?: Language;
  staff?: boolean;
}) {
  const t = desk[language];
  const path = staff ? "operations/appointments" : "appointments";
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState(false);
  const [message, setMessage] = useState("");
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    api(path, { signal })
      .then((r) => r.json())
      .then((data: Schedule | PatientSchedule) => {
        if (!signal.aborted) setSchedule(normalize(data));
      })
      .catch(() => {
        if (!signal.aborted) setFailure(true);
      });
    return () => controller.abort();
  }, [api, path, revision]);
  function reload() {
    setFailure(false);
    setSchedule(null);
    setRevision((r) => r + 1);
  }
  async function change(
    item: Appointment | null,
    { action, starts_at }: Change,
  ) {
    if (pending) return;
    setPending(true);
    setMessage("");
    const url =
      path +
      (staff && item ? "/" + encodeURIComponent(item.id) : "") +
      (action === "reserve" ? "" : "/" + action);
    try {
      const response = await api(url, {
        method: "POST",
        body: JSON.stringify({
          starts_at,
          ...(action === "reschedule" && item
            ? { previous: item.starts_at }
            : {}),
        }),
      });
      const data: Schedule | PatientSchedule = await response.json();
      setSchedule(normalize(data));
      setMessage(t.updated);
    } catch (error) {
      setMessage(
        error instanceof RequestError && error.status === 409
          ? t.conflict
          : t.failedSave,
      );
      reload();
    } finally {
      setPending(false);
    }
  }
  const rows: (Appointment | null)[] =
    schedule?.appointments.length || staff
      ? (schedule?.appointments ?? [])
      : [null];
  return (
    <section
      className="booking-list"
      aria-label={staff ? t.schedule : t.appointment}
    >
      {staff ? (
        <p className="muted">{t.scheduleHint}</p>
      ) : (
        <h3 className="desk-title">
          <CalendarDays size={18} />
          {t.appointment}
        </h3>
      )}
      {message && (
        <p
          role={message === t.updated ? "status" : "alert"}
          className="booking-message"
        >
          {message}
        </p>
      )}
      {failure ? (
        <p role="alert" className="error">
          {t.failed}
          <button className="text-btn" onClick={reload}>
            {t.retry}
          </button>
        </p>
      ) : !schedule ? (
        <p role="status" className="muted">
          {t.loading}
        </p>
      ) : !rows.length ? (
        <p className="muted">{t.empty}</p>
      ) : (
        rows.map((item) => (
          <Booking
            key={item ? item.id + item.starts_at : "new"}
            item={item}
            slots={schedule.slots}
            language={language}
            pending={pending}
            save={(changeData) => void change(item, changeData)}
          />
        ))
      )}
      {!staff && schedule?.appointments.length ? (
        <p className="muted text-sm!">{t.visitHelp}</p>
      ) : null}
    </section>
  );
}
