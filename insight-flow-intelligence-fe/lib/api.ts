import type { CopilotResponse, DashboardResponse, MetaResponse } from "./types";


const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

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

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...options?.headers,
      },
    });
  } catch {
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
  copilot: (prompt: string) =>
    request<CopilotResponse>("/api/copilot/query", {
      method: "POST",
      body: JSON.stringify({ prompt }),
    }),
};
