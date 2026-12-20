export type Access = {
  access_token: string;
  expires_in: number;
  role: string;
};

export type Summary = {
  id: string;
  created_at: string;
  name: string | null;
  age: number | null;
  gender: string | null;
  urgent: boolean;
  reviewed_at: string | null;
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
  history: string | null;
  medications: string | null;
  lifestyle: string | null;
  urgent_reason: string | null;
};

export class RequestError extends Error {
  constructor(readonly status: number) {
    super("Unable to complete request.");
  }
}

async function request(path: string, options: RequestInit = {}) {
  const result = await fetch("/api/v1/" + path, {
    cache: "no-store",
    redirect: "error",
    ...options,
    signal: AbortSignal.any([
      AbortSignal.timeout(20_000),
      ...(options.signal ? [options.signal] : []),
    ]),
  });
  if (!result.ok) throw new RequestError(result.status);
  return result;
}

export async function login(
  username: string,
  password: string,
): Promise<Access> {
  const response = await request("auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  return response.json();
}

export function logout(token: string) {
  return request("auth/logout", {
    headers: { Authorization: "Bearer " + token },
    method: "POST",
    keepalive: true,
  });
}

export function reports(token: string, onExpired: () => void) {
  async function load(path: string, options: RequestInit) {
    try {
      return await request("reports" + path, {
        ...options,
        headers: { Authorization: "Bearer " + token },
      });
    } catch (error) {
      if (error instanceof RequestError && error.status === 401) onExpired();
      throw error;
    }
  }
  const route = (id: string) => "/" + encodeURIComponent(id);
  return {
    async list(signal: AbortSignal): Promise<Summary[]> {
      return (await load("", { signal })).json();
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
