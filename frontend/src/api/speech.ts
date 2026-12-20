import { ApiError, type Language } from "./screening";

export interface Transcript {
  text: string;
  language: Language;
  confidence: number;
  repeat: boolean;
  urgent_message: string | null;
}

async function request(
  endpoint: "transcribe" | "synthesize",
  token: string,
  signal: AbortSignal,
  body?: ArrayBuffer,
) {
  const response = await fetch("/api/v1/speech/" + endpoint, {
    method: "POST",
    headers: {
      Authorization: "Bearer " + token,
      ...(body && { "Content-Type": "audio/wav" }),
    },
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.any([signal, AbortSignal.timeout(60_000)]),
    body,
  });
  if (!response.ok) throw new ApiError(response.status);
  return response;
}

export async function transcribe(
  token: string,
  signal: AbortSignal,
  wav: ArrayBuffer,
): Promise<Transcript> {
  return (await request("transcribe", token, signal, wav)).json();
}

export async function synthesize(token: string, signal: AbortSignal) {
  const response = await request("synthesize", token, signal);
  if (!response.headers.get("content-type")?.startsWith("audio/wav"))
    throw new Error("Unexpected audio format");
  return response.arrayBuffer();
}
