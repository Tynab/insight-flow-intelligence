import type { CopilotResponse, DashboardResponse, MetaResponse } from "./types";


const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

/** A little longer than the API's own Copilot budget, so the API's message wins. */
export const COPILOT_TIMEOUT_MS = 120_000;
const DEFAULT_TIMEOUT_MS = 30_000;

/** Thrown when the caller cancelled the request, e.g. by pressing Reset. */
export class RequestCancelledError extends Error {
  constructor() {
    super("Request cancelled");
    this.name = "RequestCancelledError";
  }
}

function errorMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string" && detail) return detail;
  // FastAPI validation errors arrive as a list of { loc, msg }.
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item && typeof item === "object" && "msg" in item ? String(item.msg) : null))
      .filter(Boolean);
    if (messages.length) return messages.join("; ");
  }
  return `Request failed with status ${status}`;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  timeoutMs = DEFAULT_TIMEOUT_MS,
): Promise<T> {
  const timeout = AbortSignal.timeout(timeoutMs);
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      signal,
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
      },
    });
  } catch {
    if (options.signal?.aborted) throw new RequestCancelledError();
    if (timeout.aborted) throw new Error("The InsightFlow API took too long to answer. Please try again.");
    throw new Error(`Cannot reach the InsightFlow API at ${API_URL}. Check that the backend is running.`);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(errorMessage(body, response.status));
  }
  return response.json() as Promise<T>;
}

export const api = {
  overview: () => request<DashboardResponse>("/api/dashboard/overview"),
  meta: () => request<MetaResponse>("/api/meta"),
  copilot: (prompt: string, signal?: AbortSignal) =>
    request<CopilotResponse>(
      "/api/copilot/query",
      { method: "POST", body: JSON.stringify({ prompt }), signal },
      COPILOT_TIMEOUT_MS,
    ),
};
