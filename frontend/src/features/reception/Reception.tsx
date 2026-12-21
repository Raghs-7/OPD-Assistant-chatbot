import { useEffect, useMemo, useState } from "react";
import { ChevronDown, MapPinned } from "lucide-react";
import type { Language } from "../../api/screening";
import { authorized } from "../../api/team";
import { Modal } from "../../components/Modal";
import { Appointments } from "./Appointments";
import { desk } from "./copy";

type Item = { id: string; question: string; answer: string };
export function Reception({
  language,
  token,
  onClose,
  onExpired,
}: {
  language: Language;
  token?: string;
  onClose: () => void;
  onExpired: (message?: string) => void;
}) {
  const t = desk[language];
  const [items, setItems] = useState<Item[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [revision, setRevision] = useState(0);
  const api = useMemo(
    () => (token ? authorized(token, onExpired) : null),
    [token, onExpired],
  );
  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    async function load() {
      const response = await fetch("/api/v1/reception?language=" + language, {
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.any([signal, AbortSignal.timeout(10_000)]),
      });
      if (!response.ok) throw new Error("Could not load reception");
      const data: { items: Item[] } = await response.json();
      if (!signal.aborted) setItems(data.items);
    }
    load().catch(() => {
      if (!signal.aborted) setFailed(true);
    });
    return () => controller.abort();
  }, [language, revision]);
  return (
    <Modal title={t.reception} closeLabel={t.close} onClose={onClose}>
      <div className="reception">
        <p className="muted">{t.demo}</p>
        {api ? (
          <Appointments language={language} api={api} />
        ) : (
          <p className="desk-hint">{t.publicHelp}</p>
        )}
        <h3 className="desk-title">
          <MapPinned size={18} />
          {t.guide}
        </h3>
        {failed ? (
          <p className="error" role="alert">
            {t.failed}
            <button
              className="text-btn"
              onClick={() => {
                setFailed(false);
                setRevision((r) => r + 1);
              }}
            >
              {t.retry}
            </button>
          </p>
        ) : !items ? (
          <p role="status" className="muted">
            {t.loading}
          </p>
        ) : (
          items.map((item) => (
            <details key={item.id}>
              <summary>
                {item.question}
                <ChevronDown size={18} />
              </summary>
              <p className="muted">{item.answer}</p>
            </details>
          ))
        )}
      </div>
    </Modal>
  );
}
