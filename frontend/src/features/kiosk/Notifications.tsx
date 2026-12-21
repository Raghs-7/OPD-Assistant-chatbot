import { useState, useEffect } from "react";
import { Mail, MessageCircle } from "lucide-react";
import type { Language } from "../../api/screening";
import { authorized } from "../../api/team";

type Channel = "email" | "whatsapp";
const labels = {
  en: {
    email: "Email demo inbox",
    whatsapp: "Notify demo WhatsApp",
    consent:
      "Optional. Each button sends a report-ready notice to a shared demo destination. No report or personal details are included.",
    accepted: "Request accepted",
    failed: "Delivery is unconfirmed. Ask staff before trying again.",
  },
  hi: {
    email: "डेमो ईमेल पर सूचना भेजें",
    whatsapp: "डेमो WhatsApp पर सूचना भेजें",
    consent:
      "वैकल्पिक। बटन दबाने पर साझा डेमो पते पर सिर्फ़ रिपोर्ट तैयार होने की सूचना भेजी जाएगी। इसमें रिपोर्ट या निजी जानकारी शामिल नहीं होगी।",
    accepted: "अनुरोध स्वीकार हुआ",
    failed: "सूचना भेजे जाने की पुष्टि नहीं हुई। फिर कोशिश करने से पहले स्टाफ़ से पूछें।",
  },
};
export function Notifications({
  token,
  language,
}: {
  token: string;
  language: Language;
}) {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [outcome, setOutcome] = useState<
    Partial<Record<Channel, "sending" | "accepted" | "failed">>
  >({});
  const t = labels[language];
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    authorized(token, () => {})("notifications", { signal })
      .then((r) => r.json())
      .then((data: { channels: string[] }) => {
        if (!signal.aborted)
          setChannels(
            (["email", "whatsapp"] as const).filter((channel) =>
              data.channels.includes(channel),
            ),
          );
      })
      .catch(() => {
        /* Notifications are optional. Screening works offline from providers. */
      });
    return () => controller.abort();
  }, [token]);
  async function send(channel: Channel) {
    if (outcome[channel]) return;
    setOutcome((old) => ({ ...old, [channel]: "sending" }));
    try {
      const response = await authorized(token, () => {})("notifications", {
        method: "POST",
        body: JSON.stringify({ channel, consent: true }),
      });
      const result = await response.json();
      if (response.status !== 202 || result.status !== "accepted")
        throw new Error("Unconfirmed");
      setOutcome((old) => ({ ...old, [channel]: "accepted" }));
    } catch {
      setOutcome((old) => ({ ...old, [channel]: "failed" }));
    }
  }
  if (!channels.length) return null;
  return (
    <div className="mb-3 max-h-[28dvh] overflow-auto">
      <p className="text-sm text-muted">{t.consent}</p>
      <div className="flex gap-3 mt-2 flex-wrap">
        {channels.map((channel) => (
          <div key={channel}>
            <button
              className="secondary text-sm min-h-11! px-3!"
              disabled={!!outcome[channel]}
              onClick={() => void send(channel)}
            >
              {channel === "email" ? (
                <Mail size={16} />
              ) : (
                <MessageCircle size={16} />
              )}{" "}
              {t[channel]}
            </button>
            {outcome[channel] === "accepted" && (
              <p role="status" className="rated">
                {t.accepted}
              </p>
            )}
            {outcome[channel] === "failed" && (
              <p className="error" role="alert">
                {t.failed}
              </p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
