import type { Client } from "../../api/team";

export type Summary = {
  id: string;
  created_at: string;
  name: string | null;
  age: number | null;
  gender: string | null;
  urgent: boolean;
  reviewed_at: string | null;
};

export type Observation = {
  kind:
    | "description"
    | "course"
    | "episode"
    | "trigger"
    | "impact"
    | "visit"
    | "test"
    | "treatment"
    | "response"
    | "recurrence"
    | "other";
  text: string;
  concern: string | null;
  treatment: string | null;
};

export type Report = Summary & {
  symptoms: {
    name: string;
    duration: string | null;
    severity: number | null;
    frequency: string | null;
    frequency_detail: string | null;
    notes: string | null;
  }[];
  observations?: Observation[];
  clarify?: string[];
  history: string | null;
  medications: string | null;
  lifestyle: string | null;
  urgent_reason: string | null;
};

export function reports(load: Client) {
  const route = (id: string) => "reports/" + encodeURIComponent(id);
  return {
    async list(signal: AbortSignal): Promise<Summary[]> {
      return (await load("reports", { signal })).json();
    },
    async get(id: string, signal: AbortSignal): Promise<Report> {
      return (await load(route(id), { signal })).json();
    },
    async review(id: string, signal: AbortSignal): Promise<Report> {
      return (
        await load(route(id) + "/review", { method: "POST", signal })
      ).json();
    },
    async pdf(id: string, signal: AbortSignal) {
      const response = await load(route(id) + "/pdf", { signal });
      if (
        !response.headers.get("content-type")?.startsWith("application/pdf")
      ) {
        throw new Error("Could not download the report.");
      }
      return response.blob();
    },
  };
}

export type Reports = ReturnType<typeof reports>;
