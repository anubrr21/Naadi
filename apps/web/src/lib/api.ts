import { apiBaseUrl } from "./health";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request(path: string, timeoutMs: number, signal?: AbortSignal): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const onAbort = () => controller.abort();
  signal?.addEventListener("abort", onAbort);
  try {
    const res = await fetch(`${apiBaseUrl()}${path}`, { signal: controller.signal });
    if (!res.ok) {
      let detail = `The API answered with HTTP ${res.status}.`;
      try {
        const body: unknown = await res.json();
        if (typeof body === "object" && body && "detail" in body && typeof body.detail === "string") {
          detail = body.detail;
        }
      } catch {}
      throw new ApiError(detail, res.status);
    }
    return res;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(
        signal?.aborted ? "Loading was cancelled." : "The API took too long to answer.",
        null,
      );
    }
    throw new ApiError(`Can't reach the API at ${apiBaseUrl()}. Is it running?`, null);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

export async function getJson(path: string, signal?: AbortSignal): Promise<unknown> {
  const res = await request(path, 15_000, signal);
  return res.json();
}

export async function getBinary(path: string, signal?: AbortSignal): Promise<ArrayBuffer> {
  const res = await request(path, 60_000, signal);
  return res.arrayBuffer();
}

export function fileUrl(domain: string, filename: string): string {
  return `${apiBaseUrl()}/api/domains/${domain}/files/${filename}`;
}
