export type Access = {
  access_token: string;
  expires_in: number;
  role: string;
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

export function authorized(token: string, onExpired: () => void) {
  return async function load(path: string, options: RequestInit) {
    try {
      return await request(path, {
        ...options,
        headers: {
          Authorization: "Bearer " + token,
          ...(options.body ? { "Content-Type": "application/json" } : {}),
        },
      });
    } catch (error) {
      if (error instanceof RequestError && error.status === 401) onExpired();
      throw error;
    }
  };
}

export type Client = ReturnType<typeof authorized>;
