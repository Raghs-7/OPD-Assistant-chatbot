import { useEffect, useState } from "react";
import {
  CircleCheck,
  ClipboardList,
  RefreshCw,
  Search,
  TriangleAlert,
} from "lucide-react";
import type { Reports, Summary } from "./api";
import { timestamp } from "../team/timestamps";
import { ReportDetail } from "./ReportDetail";

function priority(entry: Summary) {
  if (entry.reviewed_at) return 2;
  return entry.urgent ? 0 : 1;
}

function QueueButton({
  item,
  selected,
  select,
}: {
  item: Summary;
  selected: boolean;
  select: () => void;
}) {
  return (
    <button className="queue-patient" aria-pressed={selected} onClick={select}>
      <span className="queue-name">{item.name || "Name not recorded"}</span>
      <span className="queue-time">
        <time dateTime={item.created_at}>
          {timestamp(item.created_at, true)}
        </time>
        {item.urgent && (
          <span className="urgent-flag">
            <TriangleAlert size={14} /> Urgent
          </span>
        )}
        {item.reviewed_at && (
          <span className="reviewed-flag">
            <CircleCheck size={14} /> Reviewed
          </span>
        )}
      </span>
    </button>
  );
}

export function Dashboard({ api }: { api: Reports }) {
  const [queue, setQueue] = useState<Summary[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState<string>();
  const [query, setQuery] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    api
      .list(controller.signal)
      .then((entries) => {
        if (controller.signal.aborted) return;
        const sorted = entries.sort(
          (a, b) =>
            priority(a) - priority(b) ||
            Date.parse(b.created_at) - Date.parse(a.created_at),
        );
        setQueue(sorted);
        setSelected((previous) =>
          sorted.some((item) => item.id === previous)
            ? previous
            : sorted[0]?.id,
        );
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [api, revision]);

  function refresh() {
    setFailed(false);
    setQueue(null);
    setRevision((value) => value + 1);
  }

  function reviewed(entry: Summary) {
    setQueue(
      (prev) =>
        prev?.map((item) =>
          item.id === entry.id
            ? { ...item, reviewed_at: entry.reviewed_at }
            : item,
        ) ?? null,
    );
  }

  const pending = queue?.filter((item) => !item.reviewed_at) ?? [];
  const urgent = pending.filter((item) => item.urgent).length;
  const matches =
    queue?.filter((item) =>
      (item.name || "Name not recorded")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
    ) ?? [];
  const busy = !queue && !failed;
  return (
    <main className="doctor-workspace">
      <div className="workspace-title">
        <div>
          <h1>Screening reports</h1>
          {queue && (
            <p>
              {pending.length} awaiting review
              {urgent > 0 && <span> · {urgent} urgent</span>}
            </p>
          )}
        </div>
        <button
          className="secondary"
          disabled={busy}
          onClick={refresh}
          aria-label="Refresh queue"
        >
          <RefreshCw size={17} className={busy ? "animate-spin" : ""} />
          <span className="hidden sm:inline">Refresh queue</span>
        </button>
      </div>
      {busy ? (
        <p className="panel empty-report" role="status">
          Loading reports…
        </p>
      ) : failed ? (
        <div className="panel empty-report" role="alert">
          Unable to load reports. Refresh the queue to try again.
        </div>
      ) : !queue?.length ? (
        <div className="panel empty-report">
          <ClipboardList size={38} />
          <h2>No screenings yet</h2>
          <p>
            Completed screenings and urgent alerts will appear here. Refresh the
            queue after a demo visit.
          </p>
        </div>
      ) : (
        <div className="review-layout">
          <aside className="panel queue" aria-label="Patient queue">
            <h2>
              Patient queue <span>{queue.length}</span>
            </h2>
            <label className="patient-search">
              <Search size={17} />
              <input
                type="search"
                aria-label="Search patients"
                autoComplete="off"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Find a name"
              />
            </label>
            <div className="queue-list">
              {matches.map((entry) => (
                <QueueButton
                  key={entry.id}
                  item={entry}
                  selected={selected === entry.id}
                  select={() => setSelected(entry.id)}
                />
              ))}
              {!matches.length && (
                <p className="muted p-4">No matching patients.</p>
              )}
            </div>
          </aside>
          {selected && matches.some((item) => item.id === selected) ? (
            <ReportDetail
              api={api}
              key={selected}
              id={selected}
              onReviewed={reviewed}
            />
          ) : (
            <p className="panel empty-report">
              Select a patient in the queue to read their report.
            </p>
          )}
        </div>
      )}
    </main>
  );
}
