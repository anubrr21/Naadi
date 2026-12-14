import { describe, expect, it } from "vitest";
import { fetchHealth, parseHealthReport } from "./health";

const valid = {
  status: "degraded",
  version: "0.1.0",
  services: {
    postgis: { ok: false, latency_ms: null, detail: "Can't reach PostGIS: OperationalError" },
    redis: { ok: true, latency_ms: 1.2, detail: "Redis 7.4.1" },
  },
};

function respond(body: unknown, status = 200): typeof fetch {
  return async () => new Response(JSON.stringify(body), { status });
}

describe("parseHealthReport", () => {
  it("accepts a report matching the API contract", () => {
    expect(parseHealthReport(valid)).toEqual(valid);
  });

  it.each([
    ["null", null],
    ["unknown status", { ...valid, status: "fine" }],
    ["missing version", { status: "ok", services: {} }],
    ["bad service", { ...valid, services: { redis: { ok: "yes", detail: "x" } } }],
  ])("rejects %s", (_label, input) => {
    expect(parseHealthReport(input)).toBeNull();
  });
});

describe("fetchHealth", () => {
  it("returns the parsed report", async () => {
    const result = await fetchHealth("http://api", 1000, respond(valid));
    expect(result).toEqual({ kind: "ok", report: valid });
  });

  it("reports HTTP errors in plain language", async () => {
    const result = await fetchHealth("http://api", 1000, respond({}, 503));
    expect(result).toEqual({ kind: "error", message: "The API answered with HTTP 503." });
  });

  it("reports malformed payloads instead of showing them", async () => {
    const result = await fetchHealth("http://api", 1000, respond({ status: "ok" }));
    expect(result.kind).toBe("error");
  });

  it("reports an unreachable API", async () => {
    const failing: typeof fetch = async () => {
      throw new TypeError("fetch failed");
    };
    const result = await fetchHealth("http://api", 1000, failing);
    expect(result).toEqual({
      kind: "error",
      message: "Can't reach the API at http://api. Is it running?",
    });
  });

  it("times out", async () => {
    const hanging: typeof fetch = (_input, init) =>
      new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () =>
          reject(new DOMException("aborted", "AbortError")),
        );
      });
    const result = await fetchHealth("http://api", 20, hanging);
    expect(result).toEqual({ kind: "error", message: "The API didn't answer within 0.02 s." });
  });
});
