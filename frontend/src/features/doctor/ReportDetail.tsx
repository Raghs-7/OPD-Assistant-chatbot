import { useEffect, useRef, useState } from "react";
import {
  Check,
  CircleCheck,
  Download,
  Printer,
  TriangleAlert,
} from "lucide-react";
import type { Observation, Report, Reports } from "./api";
import { timestamp } from "../team/timestamps";

const missing = <span className="missing">Not recorded</span>;

const labels: Record<Observation["kind"], string> = {
  description: "Concern",
  course: "Changes over time",
  episode: "Episode",
  trigger: "Trigger",
  impact: "Daily impact",
  visit: "Previous visit",
  test: "Test or scan",
  treatment: "Treatment tried",
  response: "Response",
  recurrence: "Recurrence",
  other: "Other details",
};

function PatientAccount({ items }: { items: Observation[] }) {
  return (
    <>
      <h3>In the patient’s words</h3>
      <dl className="report-facts">
        {items.map(({ kind, text, concern, treatment }, i) => {
          const context = [concern, treatment]
            .filter((detail) => detail && detail !== text)
            .join(" · ");
          return (
            <div key={i}>
              <dt>{labels[kind]}</dt>
              <dd>
                {context && <span className="observation-link">{context}</span>}
                <q>{text}</q>
              </dd>
            </div>
          );
        })}
      </dl>
    </>
  );
}

function Symptoms({ items }: { items: Report["symptoms"] }) {
  return (
    <>
      <h3>Symptoms</h3>
      {items.length ? (
        <table className="symptom-table">
          <thead>
            <tr>
              <th>Symptom</th>
              <th>Frequency</th>
              <th>Severity</th>
              <th>Duration</th>
            </tr>
          </thead>
          <tbody>
            {items.map((symptom, index) => (
              <tr key={index}>
                <th scope="row">{symptom.name}</th>
                <td data-label="Frequency">
                  {symptom.frequency || symptom.frequency_detail ? (
                    <>
                      {symptom.frequency_detail}
                      {symptom.frequency && (
                        <span className="block">{symptom.frequency}</span>
                      )}
                    </>
                  ) : (
                    missing
                  )}
                </td>
                <td data-label="Severity">
                  {symptom.severity == null ? (
                    missing
                  ) : (
                    <strong>{symptom.severity}/10</strong>
                  )}
                </td>
                <td data-label="Duration">{symptom.duration || missing}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="missing">No symptoms recorded before screening ended.</p>
      )}
      {items.some((item) => item.notes) && (
        <>
          <h3>Additional notes</h3>
          <dl className="report-facts">
            {items
              .filter((item) => item.notes)
              .map((item, index) => (
                <div key={index}>
                  <dt>{item.name}</dt>
                  <dd>{item.notes}</dd>
                </div>
              ))}
          </dl>
        </>
      )}
    </>
  );
}

type Props = { api: Reports; id: string; onReviewed: (report: Report) => void };

export function ReportDetail({ api, id, onReviewed }: Props) {
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"pdf" | "review">();
  const active = useRef<AbortController | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    active.current = controller;
    api
      .get(id, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setReport(data);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError(
            "Unable to load this report. Refresh the queue and try again.",
          );
      });
    return () => controller.abort();
  }, [api, id]);

  async function action(type: "pdf" | "review") {
    const signal = active.current?.signal;
    if (!signal || busy) return;
    setBusy(type);
    setError("");
    try {
      if (type === "review") {
        const updated = await api.review(id, signal);
        if (signal.aborted) return;
        setReport(updated);
        onReviewed(updated);
      } else {
        const file = await api.pdf(id, signal);
        if (signal.aborted) return;
        const link = document.createElement("a");
        link.href = URL.createObjectURL(file);
        link.download = "neurocare-report-" + id + ".pdf";
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      }
    } catch {
      if (!signal.aborted)
        setError(
          type === "review"
            ? "Couldn’t mark this report reviewed. Refresh the queue and try again."
            : "Couldn’t download the PDF. Please try again.",
        );
    } finally {
      if (!signal.aborted) setBusy(undefined);
    }
  }

  if (!report)
    return (
      <p className="panel empty-report" role={error ? "alert" : "status"}>
        {error || "Loading report…"}
      </p>
    );

  return (
    <article className="panel doctor-report" aria-label="Screening report">
      <div className="report-header">
        <div>
          <p className="eyebrow">Patient summary</p>
          <h2>{report.name || "Name not recorded"}</h2>
          <p className="report-meta">
            {report.age != null ? "Age " + report.age : "Age not recorded"} ·{" "}
            {report.gender || "Gender not recorded"}
          </p>
          <p className="report-meta">
            Screened{" "}
            <time dateTime={report.created_at}>
              {timestamp(report.created_at)}
            </time>
          </p>
        </div>
        <div className="review-action">
          {report.reviewed_at ? (
            <span className="reviewed-flag" role="status">
              <CircleCheck size={17} /> Reviewed {timestamp(report.reviewed_at)}
            </span>
          ) : (
            <button
              className="primary"
              onClick={() => action("review")}
              disabled={!!busy}
            >
              <Check size={18} />{" "}
              {busy === "review" ? "Saving…" : "Mark reviewed"}
            </button>
          )}
        </div>
      </div>
      {report.urgent && (
        <div role="alert" className="emergency">
          <TriangleAlert size={22} />
          <div>
            <strong>Urgent · Screening interrupted</strong>
            <p>{report.urgent_reason || "Reason not recorded"}</p>
          </div>
        </div>
      )}
      {(report.symptoms.length > 0 || !report.observations?.length) && (
        <Symptoms items={report.symptoms} />
      )}
      {!!report.observations?.length && (
        <PatientAccount items={report.observations} />
      )}
      {!!report.clarify?.length && (
        <section className="clarify" aria-label="Clarify with the patient">
          <h3>Clarify with the patient</h3>
          <ul>
            {report.clarify.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      )}
      <h3>Health history</h3>
      <dl className="report-facts">
        <div>
          <dt>Medical history</dt>
          <dd>{report.history || missing}</dd>
        </div>
        <div>
          <dt>Current medications</dt>
          <dd>{report.medications || missing}</dd>
        </div>
        <div>
          <dt>Lifestyle</dt>
          <dd>{report.lifestyle || missing}</dd>
        </div>
      </dl>
      {error && (
        <p className="error mt-3" role="alert">
          {error}
        </p>
      )}
      <footer>
        <p>Patient-reported information · Demo only</p>
        <div>
          <button className="text-btn" onClick={() => window.print()}>
            <Printer size={17} /> Print report
          </button>
          <button
            className="secondary"
            disabled={!!busy}
            onClick={() => action("pdf")}
          >
            <Download size={17} />{" "}
            {busy === "pdf" ? "Preparing…" : "Download PDF"}
          </button>
        </div>
      </footer>
    </article>
  );
}
