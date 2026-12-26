// Keep the probe independent of browser credentials and the session gateway.
const api = process.env.TWIGGY_API_URL || "http://127.0.0.1:8000";

export async function GET(request: Request) {
  const headers = { "Cache-Control": "no-store" };
  try {
    const response = await fetch(new URL("/ready", api), {
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(12000)]),
    });
    if (response.ok && (await response.json()).status === "ready") {
      return Response.json({ status: "ready" }, { headers });
    }
  } catch {
    // Cold starts can briefly return a gateway error or time out.
  }
  return Response.json({ status: "unready" }, { status: 503, headers });
}
