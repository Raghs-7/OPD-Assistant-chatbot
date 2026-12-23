export const languageNames = { en: "English", hi: "हिंदी" };
export type Language = keyof typeof languageNames;

export interface Prompt {
  language: Language;
  text: string;
  field: string;
  choices: string[];
  complete: boolean;
  urgent: boolean;
  interview?: boolean;
  preparation?: string[];
  limited?: boolean;
}

export interface Session {
  token: string;
  prompt: Prompt;
  session_ttl_seconds: number;
}

export interface Answer {
  text: string;
  turn_id: string;
}

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`Screening service responded with HTTP ${status}.`);
  }
}

async function request(
  path: string,
  payload?: object,
  token?: string,
): Promise<Response> {
  const closing = !payload;
  // A local model may need to load into memory on the first turn.
  const timeout = path === "turns" || path === "language" ? 55_000 : 20_000;
  const response = await fetch(`/api/v1/${path}`, {
    method: closing ? "DELETE" : "POST",
    headers: {
      ...(payload && { "Content-Type": "application/json" }),
      ...(token && { Authorization: `Bearer ${token}` }),
    },
    body: JSON.stringify(payload),
    cache: "no-store",
    redirect: "error",
    keepalive: closing,
    signal: AbortSignal.timeout(closing ? 5_000 : timeout),
  });
  if (!response.ok) throw new ApiError(response.status);
  return response;
}

export const screening = {
  start: async (language: Language, hostedConsent = false): Promise<Session> =>
    (
      await request("sessions", {
        consent: true,
        language,
        interview: true,
        ...(hostedConsent && { hosted_consent: true }),
      })
    ).json(),
  changeLanguage: async (token: string, language: Language): Promise<Prompt> =>
    (await request("language", { language }, token)).json(),
  respond: async (token: string, answer: Answer): Promise<Prompt> =>
    (await request("turns", answer, token)).json(),
  giveFeedback: (token: string, rating: number, comment: string) =>
    request("feedback", { rating, comment }, token),
  end: (token: string) => request("sessions", undefined, token),
  withdraw: (token: string) => request("consent", undefined, token),
};
