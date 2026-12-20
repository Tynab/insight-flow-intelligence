import { afterEach, describe, expect, it, vi } from "vitest";

import { api, COPILOT_TIMEOUT_MS, RequestCancelledError } from "../lib/api";


afterEach(() => {
  vi.unstubAllGlobals();
});


describe("api", () => {
  it("posts the prompt as JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ title: "t", widgets: [] }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await api.copilot("top genres");

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("http://localhost:8000/api/copilot/query");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ prompt: "top genres" });
  });

  it("surfaces the API's error message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Bad query" }), { status: 422 })));
    await expect(api.overview()).rejects.toThrow("Bad query");
  });

  it("explains validation errors that come back as a list", async () => {
    const body = { detail: [{ loc: ["body", "prompt"], msg: "String should have at least 3 characters" }] };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 422 })));
    await expect(api.copilot("a")).rejects.toThrow("String should have at least 3 characters");
  });

  it("falls back to the status code when the body is not JSON", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("oops", { status: 502 })));
    await expect(api.meta()).rejects.toThrow("Request failed with status 502");
  });

  it("reports when the API cannot be reached", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api.meta()).rejects.toThrow("Cannot reach the InsightFlow API");
  });
});


describe("cancelling and timeouts", () => {
  it("reports a cancelled request as cancelled, not as an outage", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
        }),
      ),
    );
    const controller = new AbortController();
    const pending = api.copilot("top genres", controller.signal);
    controller.abort();
    await expect(pending).rejects.toBeInstanceOf(RequestCancelledError);
  });

  it("gives up after the timeout with a clear message", async () => {
    const timeoutSpy = vi.spyOn(AbortSignal, "timeout");
    try {
      timeoutSpy.mockReturnValue(AbortSignal.abort(new DOMException("Timeout", "TimeoutError")));
      vi.stubGlobal(
        "fetch",
        vi.fn((_url: string, init: RequestInit) =>
          init.signal?.aborted ? Promise.reject(new DOMException("Timeout", "TimeoutError")) : new Promise(() => {}),
        ),
      );
      await expect(api.copilot("top genres")).rejects.toThrow("took too long");
      expect(timeoutSpy).toHaveBeenCalledWith(COPILOT_TIMEOUT_MS);
    } finally {
      timeoutSpy.mockRestore();
    }
  });
});
