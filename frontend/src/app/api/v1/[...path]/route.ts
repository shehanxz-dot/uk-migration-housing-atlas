import { getCloudflareContext } from "@opennextjs/cloudflare";
import { handleApiRequest } from "../../../../../../cloudflare/api-worker";
import type { CloudflareApiEnv } from "../../../../../../cloudflare/d1-types";

export const dynamic = "force-dynamic";

async function proxyToLocalBackend(request: Request): Promise<Response> {
  const upstreamBase = (
    process.env.INTERNAL_API_URL || "http://127.0.0.1:8000"
  ).replace(/\/+$/, "");
  const incomingUrl = new URL(request.url);
  const targetUrl = `${upstreamBase}${incomingUrl.pathname}${incomingUrl.search}`;

  const forwardHeaders = new Headers();
  for (const key of ["accept", "content-type", "x-admin-token", "origin"]) {
    const val = request.headers.get(key);
    if (val) forwardHeaders.set(key, val);
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 8000);

  try {
    const init: RequestInit = {
      method: request.method,
      headers: forwardHeaders,
      signal: controller.signal,
    };
    if (request.method !== "GET" && request.method !== "HEAD") {
      const bodyText = await request.text();
      if (bodyText.length > 0) {
        init.body = bodyText;
      }
    }

    const upstreamRes = await fetch(targetUrl, init);
    const resHeaders = new Headers(upstreamRes.headers);
    resHeaders.delete("content-encoding");
    resHeaders.delete("transfer-encoding");

    return new Response(upstreamRes.body, {
      status: upstreamRes.status,
      statusText: upstreamRes.statusText,
      headers: resHeaders,
    });
  } catch {
    return new Response(
      JSON.stringify({
        detail: `No Cloudflare D1 binding detected and local FastAPI backend at ${upstreamBase} is unreachable.`,
      }),
      {
        status: 503,
        headers: {
          "content-type": "application/json; charset=utf-8",
          "cache-control": "no-store",
        },
      }
    );
  } finally {
    clearTimeout(timeoutId);
  }
}

async function routeApiRequest(request: Request): Promise<Response> {
  try {
    const ctx = await getCloudflareContext({ async: true });
    const env = ctx?.env as Partial<CloudflareApiEnv> | undefined;
    if (env?.DB) {
      return await handleApiRequest(request, env.DB, env);
    }
  } catch {
    // Running outside Cloudflare Workers runtime (e.g., local Next.js server)
  }

  return proxyToLocalBackend(request);
}

export async function GET(request: Request): Promise<Response> {
  return routeApiRequest(request);
}

export async function POST(request: Request): Promise<Response> {
  return routeApiRequest(request);
}

export async function OPTIONS(request: Request): Promise<Response> {
  return routeApiRequest(request);
}
