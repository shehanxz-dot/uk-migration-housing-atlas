import type {
  BeforeAfterResponse,
  ChoroplethMetricParam,
  CompareResponse,
  CouncilDossierResponse,
  CouncilSearchResponse,
  CouncilsPageParams,
  CouncilsPageResponse,
  HealthResponse,
  MapChoroplethResponse,
  OverviewResponse,
  SourcesResponse,
} from "./types";

export function getApiBaseUrl(): string {
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    if (host !== "localhost" && host !== "127.0.0.1" && host !== "[::1]") {
      return "";
    }
  }
  const raw = process.env.NEXT_PUBLIC_API_URL;
  if (raw !== undefined) {
    const trimmed = raw.trim();
    if (trimmed === "" || trimmed === "same-origin" || trimmed === "/") {
      return "";
    }
    return trimmed.replace(/\/+$/, "");
  }
  return "http://localhost:8000";
}

export const API_BASE_URL = getApiBaseUrl();

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(`API Error ${status}: ${detail}`);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

const DEFAULT_REQUEST_TIMEOUT_MS = 8000;

async function fetchJson<T>(
  path: string,
  signal?: AbortSignal,
  timeoutMs = DEFAULT_REQUEST_TIMEOUT_MS
): Promise<T> {
  const baseUrl = getApiBaseUrl();
  const url = `${baseUrl}${path}`;
  const controller = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => {
    controller.abort(signal?.reason);
  };

  if (signal) {
    if (signal.aborted) {
      controller.abort(signal.reason);
    } else {
      signal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }

  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  let response: Response;
  try {
    response = await fetch(url, {
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal: controller.signal,
    });
  } catch (err) {
    if (timedOut) {
      throw new ApiError(
        408,
        `Request to Atlas API timed out after ${timeoutMs}ms (${baseUrl || "same-origin"}${path}).`
      );
    }
    if (
      signal?.aborted ||
      (err instanceof DOMException && err.name === "AbortError")
    ) {
      throw err;
    }
    throw new ApiError(
      0,
      `Unable to reach the Atlas API at ${baseUrl || "same-origin (/api/v1)"}. Ensure the backend is running.`
    );
  } finally {
    clearTimeout(timeoutId);
    if (signal) {
      signal.removeEventListener("abort", onExternalAbort);
    }
  }

  if (!response.ok) {
    let detail = response.statusText || "Request failed";
    try {
      const body = await response.json();
      if (body && typeof body.detail === "string") {
        detail = body.detail;
      }
    } catch {
      // keep statusText
    }
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}

export function getExportUrl(
  dataset: string,
  format: "csv" | "json" = "csv"
): string {
  const baseUrl = getApiBaseUrl();
  return `${baseUrl}/api/v1/export/${encodeURIComponent(
    dataset
  )}?format=${format}`;
}

export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return fetchJson<HealthResponse>("/api/v1/health", signal);
}

export async function getSources(
  signal?: AbortSignal
): Promise<SourcesResponse> {
  return fetchJson<SourcesResponse>("/api/v1/sources", signal);
}

export async function getOverview(
  signal?: AbortSignal
): Promise<OverviewResponse> {
  return fetchJson<OverviewResponse>("/api/v1/overview", signal);
}

export async function searchCouncils(
  query: string,
  signal?: AbortSignal
): Promise<CouncilSearchResponse> {
  const params = new URLSearchParams();
  if (query.trim().length > 0) {
    params.set("q", query.trim());
  }
  const qs = params.toString();
  return fetchJson<CouncilSearchResponse>(
    `/api/v1/councils/search${qs ? `?${qs}` : ""}`,
    signal
  );
}

export async function getCouncilDossier(
  ladCode: string,
  signal?: AbortSignal
): Promise<CouncilDossierResponse> {
  return fetchJson<CouncilDossierResponse>(
    `/api/v1/councils/${encodeURIComponent(ladCode)}`,
    signal
  );
}

export async function getCouncilBeforeAfter(
  ladCode: string,
  anchorQuarter: string,
  windowMonths = 12,
  signal?: AbortSignal
): Promise<BeforeAfterResponse> {
  const params = new URLSearchParams({
    anchor_quarter: anchorQuarter,
    window_months: String(windowMonths),
  });
  return fetchJson<BeforeAfterResponse>(
    `/api/v1/councils/${encodeURIComponent(
      ladCode
    )}/before-after?${params.toString()}`,
    signal
  );
}

export async function compareCouncils(
  ladCodes: string[],
  signal?: AbortSignal
): Promise<CompareResponse> {
  const params = new URLSearchParams({
    lads: ladCodes.join(","),
  });
  return fetchJson<CompareResponse>(
    `/api/v1/compare?${params.toString()}`,
    signal
  );
}

export async function getMapChoropleth(
  metric: ChoroplethMetricParam = "asylum_per_1000",
  signal?: AbortSignal
): Promise<MapChoroplethResponse> {
  const params = new URLSearchParams({ metric });
  return fetchJson<MapChoroplethResponse>(
    `/api/v1/map/choropleth?${params.toString()}`,
    signal
  );
}

export async function getCouncilsPage(
  queryParams: CouncilsPageParams = {},
  signal?: AbortSignal
): Promise<CouncilsPageResponse> {
  const params = new URLSearchParams();
  if (queryParams.limit !== undefined)
    params.set("limit", String(queryParams.limit));
  if (queryParams.offset !== undefined)
    params.set("offset", String(queryParams.offset));
  if (queryParams.nation && queryParams.nation !== "ALL")
    params.set("nation", queryParams.nation);
  if (queryParams.region && queryParams.region !== "ALL")
    params.set("region", queryParams.region);
  if (queryParams.q && queryParams.q.trim().length > 0)
    params.set("q", queryParams.q.trim());
  if (queryParams.sort_by) params.set("sort_by", queryParams.sort_by);
  if (queryParams.sort_dir) params.set("sort_dir", queryParams.sort_dir);
  const qs = params.toString();
  return fetchJson<CouncilsPageResponse>(
    `/api/v1/councils${qs ? `?${qs}` : ""}`,
    signal
  );
}
