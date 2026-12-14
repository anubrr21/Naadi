export type ServiceStatus = {
  ok: boolean;
  latency_ms: number | null;
  detail: string;
};

export type HealthReport = {
  status: "ok" | "degraded";
  version: string;
  services: Record<string, ServiceStatus>;
};

export type HealthResult =
  | { kind: "ok"; report: HealthReport }
  | { kind: "error"; message: string };

function isServiceStatus(value: unknown): value is ServiceStatus {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.ok === "boolean" &&
    (v.latency_ms === null || typeof v.latency_ms === "number") &&
    typeof v.detail === "string"
  );
}

export function parseHealthReport(value: unknown): HealthReport | null {
  if (typeof value !== "object" || value === null) return null;
  const v = value as Record<string, unknown>;
  if (v.status !== "ok" && v.status !== "degraded") return null;
  if (typeof v.version !== "string") return null;
  if (typeof v.services !== "object" || v.services === null) return null;
  const services = v.services as Record<string, unknown>;
  if (!Object.values(services).every(isServiceStatus)) return null;
  return {
    status: v.status,
    version: v.version,
    services: services as Record<string, ServiceStatus>,
  };
}

export function apiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
}

export async function fetchHealth(
  baseUrl: string = apiBaseUrl(),
  timeoutMs = 5000,
  fetchImpl: typeof fetch = fetch,
): Promise<HealthResult> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetchImpl(`${baseUrl}/api/health`, {
      signal: controller.signal,
      cache: "no-store",
    });
    if (!res.ok) {
      return { kind: "error", message: `The API answered with HTTP ${res.status}.` };
    }
    const report = parseHealthReport(await res.json());
    if (!report) {
      return { kind: "error", message: "The API sent a health report in an unexpected format." };
    }
    return { kind: "ok", report };
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      return { kind: "error", message: `The API didn't answer within ${timeoutMs / 1000} s.` };
    }
    return { kind: "error", message: `Can't reach the API at ${baseUrl}. Is it running?` };
  } finally {
    clearTimeout(timer);
  }
}
