import { NextRequest, NextResponse } from "next/server";
import { createHash } from "node:crypto";
const target = process.env.TWIGGY_API_URL || "http://127.0.0.1:8000";
const cookie = "twiggy_session";
const rules: Record<string, RegExp> = {
  GET: /^(auth\/me|profile|preferences|cart|catalogue\/filters|restaurants\/(search|R\d{3}\/menu)|orders(\/[\da-f-]{36}(\/events)?)?|groups(\/[\da-f-]{36})?|genie\/conversations(\/[\da-f-]{36}(\/turns\/[\da-f-]{36}(\/events)?)?)?)$/,
  POST: /^(auth\/(login|signup|logout)|eval\/token|cart\/(items|swap)|orders\/[\da-f-]{36}\/cancel|groups(\/(join|[\da-f-]{36}\/(items|invite\/(rotate|revoke)|finalize|reopen|cancel|review|approvals\/[\da-f-]{36}\/decision)))?|genie\/conversations(\/[\da-f-]{36}\/(turns|messages|approvals\/[\da-f-]{36}\/decision))?)$/,
  DELETE: /^(cart(\/items\/[\da-f-]{36})?|groups\/[\da-f-]{36}\/items\/[\da-f-]{36})$/,
  PATCH: /^(profile|preferences|cart\/items\/[\da-f-]{36}|groups\/[\da-f-]{36}\/items\/[\da-f-]{36})$/,
};
const session = (token: string) =>
  createHash("sha256").update(token).digest("hex").slice(0, 32);
async function route(req: NextRequest) {
  const path = req.nextUrl.pathname.slice(5),
    method = req.method;
  const origin = process.env.TWIGGY_WEB_ORIGIN || req.nextUrl.origin;
  const respond = (data: unknown, status = 200) =>
    NextResponse.json(data, {
      status,
      headers: { "Cache-Control": "private, no-store" },
    });
  const error = (code: string, status: number) =>
    respond({ error: { code, status } }, status);
  if (!rules[method]?.test(path)) return error("not_found", 404);
  if (
    req.headers.get("x-twiggy") !== "web" ||
    (method !== "GET" && req.headers.get("origin") !== origin) ||
    (req.headers.has("sec-fetch-site") &&
      req.headers.get("sec-fetch-site") !== "same-origin")
  )
    return error("untrusted_origin", 403);
  const token = req.cookies.get(cookie)?.value;
  const login = ["auth/login", "auth/signup", "eval/token"].includes(path);
  if (
    !login &&
    (!token ||
      (path !== "auth/me" && session(token) !== req.headers.get("x-session")))
  )
    return error("expired", 401);
  if (path === "auth/logout") {
    const out = respond({});
    out.cookies.delete(cookie);
    return out;
  }
  const headers = new Headers();
  if (!login) headers.set("Authorization", "Bearer " + token);
  const stream = path.endsWith("/events");
  const cursor = req.headers.get("last-event-id");
  if (stream && cursor) headers.set("Last-Event-ID", cursor);
  const key = req.headers.get("idempotency-key");
  if (key) headers.set("Idempotency-Key", key);
  try {
    let body: Uint8Array<ArrayBuffer> | undefined;
    if (method === "POST" || method === "PATCH") {
      if (!req.headers.get("content-type")?.startsWith("application/json"))
        return error("invalid_input", 415);
      const reader = req.body?.getReader();
      if (!reader) return error("invalid_input", 422);
      const buffer = new Uint8Array(16384);
      let n = 0;
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        if (value.length + n > buffer.length) {
          await reader.cancel();
          return error("too_large", 413);
        }
        buffer.set(value, n);
        n += value.length;
      }
      body = buffer.slice(0, n);
      headers.set("content-type", "application/json");
    }
    const response = await fetch(target + "/api/" + path + req.nextUrl.search, {
      method,
      headers,
      body,
      redirect: "error",
      cache: "no-store",
      signal: AbortSignal.any([req.signal, AbortSignal.timeout(70000)]),
    });
    if (stream && response.ok) {
      if (
        !response.headers.get("content-type")?.startsWith("text/event-stream")
      )
        return error("invalid_stream", 502);
      return new Response(response.body, {
        headers: {
          "Content-Type": "text/event-stream; charset=utf-8",
          "Cache-Control": "private, no-store, no-transform",
          "X-Accel-Buffering": "no",
        },
      });
    }
    const data = await response.json();
    if (!response.ok)
      return error(data.error?.code || "service_error", response.status);
    if (login) {
      if (!data.token) return error("service_error", 502);
      const out = respond({ signed_in: true });
      out.cookies.set(cookie, data.token, {
        httpOnly: true,
        sameSite: "strict",
        secure: origin.startsWith("https:"),
        path: "/",
      });
      return out;
    }
    if (path === "auth/me" && token) data.session = session(token);
    return respond(data, response.status);
  } catch {
    return error("connection_interrupted", 502);
  }
}
export { route as GET, route as POST, route as PATCH, route as DELETE };
