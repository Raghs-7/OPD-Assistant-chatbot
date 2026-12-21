import { useEffect, useState, type FormEvent } from "react";
import {
  ClipboardList,
  CalendarDays,
  ListChecks,
  MessageSquareText,
  RefreshCw,
  Star,
  Trash2,
} from "lucide-react";
import { RequestError, type Client } from "../../api/team";
import { Appointments } from "../reception/Appointments";
import { Modal } from "../../components/Modal";
import { timestamp } from "../team/timestamps";
import "./operations.css";

type Usage = {
  screenings: number;
  reviews: number;
  ratings: number;
  average_rating: number | null;
};

type AuditEvent = {
  id: string;
  at: string;
  actor_id: string | null;
  role: string;
  action: string;
  record_id: string | null;
  outcome: string;
};

function Metrics({ usage }: { usage: Usage }) {
  const entries = [
    { label: "Screenings", value: usage.screenings, Icon: ClipboardList },
    { label: "Doctor reviews", value: usage.reviews, Icon: ListChecks },
    { label: "Ratings", value: usage.ratings, Icon: MessageSquareText },
    {
      label: "Average rating",
      value:
        usage.average_rating == null
          ? "—"
          : usage.average_rating.toFixed(1) + " / 5",
      Icon: Star,
    },
  ];
  return (
    <dl className="metrics">
      {entries.map(({ label, value, Icon }) => (
        <div className="panel" key={label}>
          <dt>
            <Icon size={19} />
            {label}
          </dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Audit({ events }: { events: AuditEvent[] }) {
  return (
    <section className="panel audit">
      <h2>Audit log</h2>
      <p className="muted">Up to 200 recent events, newest first.</p>
      {!events.length ? (
        <p className="muted">No activity recorded.</p>
      ) : (
        <div
          className="audit-scroll"
          role="region"
          aria-label="Audit entries"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Record ID</th>
                <th>Outcome</th>
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.id}>
                  <td data-label="Time">
                    <time dateTime={event.at}>{timestamp(event.at)}</time>
                  </td>
                  <td data-label="Actor">
                    <span>{event.role}</span>
                    {event.actor_id && <code>{event.actor_id}</code>}
                  </td>
                  <td data-label="Action">{event.action}</td>
                  <td data-label="Record ID">
                    {event.record_id ? <code>{event.record_id}</code> : "—"}
                  </td>
                  <td data-label="Outcome">
                    <strong data-outcome={event.outcome}>
                      {event.outcome}
                    </strong>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

const validId =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function DeleteReport({ api, refresh }: { api: Client; refresh: () => void }) {
  const [id, setId] = useState("");
  const [target, setTarget] = useState("");
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  function confirm(event: FormEvent) {
    event.preventDefault();
    setNotice("");
    if (!validId.test(id.trim())) {
      setError("Enter a complete report ID in UUID format.");
      return;
    }
    setError("");
    setTarget(id.trim());
  }
  async function remove() {
    if (pending || !validId.test(target)) return;
    setPending(true);
    try {
      await api("operations/reports/" + target, { method: "DELETE" });
      setNotice("Report deleted.");
      setId("");
      refresh();
    } catch (e) {
      setError(
        e instanceof RequestError && e.status === 404
          ? "Report not found. Verify the ID and try again."
          : "We couldn’t confirm deletion. Refresh the audit log before retrying.",
      );
    } finally {
      setTarget("");
      setPending(false);
    }
  }
  const cancel = () => {
    if (!pending) setTarget("");
  };

  return (
    <section className="panel delete-report">
      <h2>Delete a report</h2>
      <p className="muted">
        Verify the report ID in the audit log. Deletion is permanent.
      </p>
      <form onSubmit={confirm}>
        <label>
          Report ID
          <input
            value={id}
            disabled={pending}
            onChange={(e) => {
              setNotice("");
              setError("");
              setId(e.target.value);
            }}
            autoComplete="off"
            spellCheck={false}
            required
            placeholder="Paste the report UUID"
          />
        </label>
        <button
          type="submit"
          className="secondary"
          disabled={pending || !id.trim()}
        >
          <Trash2 size={16} />
          Delete report
        </button>
      </form>
      {notice && (
        <p className="rated justify-start! mt-3" role="status">
          {notice}
        </p>
      )}
      {error && (
        <p className="error mt-3" role="alert">
          {error}
        </p>
      )}
      {target && (
        <Modal title="Delete this report?" onClose={cancel}>
          <p>
            Confirm the ID below to permanently delete the report, consent and
            feedback. Access logs and any downloaded copies remain.
          </p>
          <code className="block my-3 text-sm wrap-anywhere">{target}</code>
          <div className="dialog-actions">
            <button className="secondary" disabled={pending} onClick={cancel}>
              Cancel
            </button>
            <button
              className="primary bg-red-800! hover:bg-red-900!"
              disabled={pending}
              onClick={remove}
            >
              {pending ? "Deleting…" : "Confirm deletion"}
            </button>
          </div>
        </Modal>
      )}
    </section>
  );
}

export function Operations({ api, admin }: { api: Client; admin: boolean }) {
  const [showSchedule, setShowSchedule] = useState(false);
  const [stats, setStats] = useState<{
    usage: Usage;
    events: AuditEvent[];
  } | null>(null);
  const [failed, setFailed] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    async function load() {
      const usage: Usage = await (
        await api("operations/usage", { signal })
      ).json();
      const events: AuditEvent[] = admin
        ? await (await api("operations/audit", { signal })).json()
        : [];
      if (!signal.aborted)
        setStats({
          usage,
          events: events.sort((a, b) => Date.parse(b.at) - Date.parse(a.at)),
        });
    }
    load().catch(() => {
      if (!signal.aborted) setFailed(true);
    });
    return () => controller.abort();
  }, [revision, admin, api]);
  function refresh() {
    setFailed(false);
    setStats(null);
    setRevision((r) => r + 1);
  }
  return (
    <main className="doctor-workspace operations">
      <div className="workspace-title">
        <div>
          <h1>{admin ? "Admin" : "Staff"} dashboard</h1>
          <p>Neurology OPD · Active demo records from the past 24 hours</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            className="primary"
            onClick={() => setShowSchedule(true)}
            aria-haspopup="dialog"
          >
            <CalendarDays size={17} /> Appointments
          </button>
          <button
            className="secondary"
            onClick={refresh}
            disabled={!stats && !failed}
            aria-label="Refresh activity"
          >
            <RefreshCw size={17} />
            <span className="hidden sm:inline">Refresh activity</span>
          </button>
        </div>
      </div>
      {showSchedule && (
        <Modal title="Appointments" onClose={() => setShowSchedule(false)}>
          <Appointments api={api} staff />
        </Modal>
      )}
      {failed ? (
        <p className="panel empty-report" role="alert">
          Unable to load activity. Refresh to try again.
        </p>
      ) : stats ? (
        <>
          <Metrics usage={stats.usage} />
          {admin && <Audit events={stats.events} />}
        </>
      ) : (
        <p className="panel empty-report" role="status">
          Loading activity…
        </p>
      )}
      {admin && <DeleteReport api={api} refresh={refresh} />}
    </main>
  );
}
