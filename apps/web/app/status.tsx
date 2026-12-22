"use client";
import { useEffect, useState } from "react";

const api = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export default function Status() {
  const [status, setStatus] = useState("Checking API");
  useEffect(() => {
    const controller = new AbortController();
    fetch(api.replace(/\/$/, "") + "/api/v1/health", {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]),
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok || (await response.json()).status !== "ok")
          throw Error();
        setStatus("API online");
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus("API unavailable");
      });
    return () => controller.abort();
  }, []);
  return (
    <span role="status" className="flex items-center gap-2 text-sm">
      <span
        className={`size-2 rounded-full ${status === "API online" ? "bg-green-700" : "bg-amber-600"}`}
      />
      {status}
    </span>
  );
}
