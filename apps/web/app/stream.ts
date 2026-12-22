// Fetch carries the same session-binding headers as every other private request.
export type Notice = {
  type: string;
  resource_id: string;
  id: string;
  sequence: number;
  timestamp: string;
  payload: {
    label?: string;
    tool?: string;
    duration_ms?: number;
    delay_ms?: number;
    status?: string;
  };
};
type Options = {
  path: string;
  session: string;
  signal: AbortSignal;
  after: number;
  handle: (n: Notice) => Promise<void>;
  network: (s: string) => void;
  fallback: () => Promise<boolean>;
};
export async function subscribe({
  path,
  session,
  signal,
  after,
  handle,
  network,
  fallback,
}: Options) {
  const id = path.split("/").at(-1);
  let failures = 0;
  for (let attempt = 0; attempt < 120 && !signal.aborted; attempt++) {
    const cancel = new AbortController();
    try {
      const response = await fetch("/api" + path + "/events?after=" + after, {
        signal: AbortSignal.any([
          signal,
          cancel.signal,
          AbortSignal.timeout(54000),
        ]),
        cache: "no-store",
        redirect: "error",
        headers: {
          "X-Session": session,
          "X-Twiggy": "web",
          Accept: "text/event-stream",
        },
      });
      if (response.status === 401) {
        window.dispatchEvent(new Event("expired"));
        return;
      }
      if (
        !response.ok ||
        !response.body ||
        !response.headers.get("content-type")?.startsWith("text/event-stream")
      )
        throw Error();
      const reader = response.body
        .pipeThrough(new TextDecoderStream())
        .getReader();
      let buffer = "";
      while (!signal.aborted) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += value.replaceAll("\r", "");
        const records = buffer.split("\n\n");
        buffer = records.pop()!;
        if (buffer.length > 4096) throw Error();
        for (const record of records) {
          if (signal.aborted) return;
          if (record.startsWith(":")) {
            network("");
            continue;
          }
          if (record.startsWith("event: end\n")) return;
          if (record.startsWith("event: reset\n")) throw Error();
          const lines = record.split("\n");
          const notice: Notice = JSON.parse(
            lines.find((l) => l.startsWith("data: "))!.slice(6),
          );
          if (
            notice.resource_id !== id ||
            notice.id !== id + ":" + notice.sequence ||
            !lines.includes("id: " + notice.id) ||
            !lines.includes("event: " + notice.type)
          )
            throw Error();
          if (notice.sequence <= after) continue;
          if (notice.sequence !== after + 1) throw Error();
          await handle(notice);
          after = notice.sequence;
          failures = 0;
        }
      }
    } catch {
      failures++;
    } finally {
      cancel.abort();
    }
    if (signal.aborted) return;
    network("Live connection interrupted · reconnecting");
    try {
      if (await fallback()) return;
    } catch {
      failures++;
    }
    await new Promise((resolve) =>
      setTimeout(resolve, Math.min(10000, 500 * 2 ** Math.min(failures, 5))),
    );
  }
  if (!signal.aborted) throw Error("connection_interrupted");
}
