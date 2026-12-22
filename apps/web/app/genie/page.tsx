"use client";

import { useRef, useState } from "react";

const base = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");
const button =
  "rounded-full bg-[#244632] px-5 py-3 text-white font-medium disabled:opacity-50 cursor-pointer";
type Pending = {
  approval_id: string;
  kind: "purchase" | "additional" | "preference" | "cancel" | "clear";
  expires_at: string;
  state: string;
  summary: {
    total_paise?: number;
    restaurant_name?: string;
    items?: {
      item_id: string;
      name: string;
      quantity: number;
      subtotal_paise: number;
    }[];
    delivery_paise?: number;
    fees_paise?: number;
    address?: string;
    city?: string;
    effective_diet?: string;
    effective_allergens?: string[];
    effective_budget_paise?: number;
    delivery?: { eta_minutes: number };
    field?: string;
    previous?: number;
    proposed?: number;
    reference?: string;
    status?: string;
  };
};
type Session = { token: string; path: string };
const titles = {
  purchase: "Review your order",
  additional: "Second decision required above ₹2,000",
  preference: "Change this cart limit?",
  cancel: "Cancel this order?",
  clear: "Remove all cart items?",
};

async function request(path: string, token = "", body?: object) {
  const response = await fetch(base + path, {
    method: body ? "POST" : "GET",
    headers: {
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
    redirect: "error",
    cache: "no-store",
  });
  if (!response.ok) throw new Error();
  return response.json();
}

function Summary({ summary: s, kind }: Pending) {
  const money = (value: number) => "₹" + (value / 100).toFixed(2);
  if (kind === "preference") {
    const labels: Record<string, string> = {
      max_total: "Budget (₹)",
      max_eta: "ETA (min)",
      min_spice: "Minimum spice",
      max_spice: "Maximum spice",
    };
    return (
      <p>
        {labels[s.field || ""]} · {s.previous} → {s.proposed}
      </p>
    );
  }
  if (kind === "cancel")
    return (
      <p>
        {s.reference} · {s.status}
      </p>
    );
  return (
    <div className="space-y-3">
      <p className="text-lg font-semibold break-words">{s.restaurant_name}</p>
      <ul className="divide-y divide-black/10">
        {s.items?.map((i) => (
          <li key={i.item_id} className="flex gap-4 justify-between py-2">
            <span className="break-words">
              {i.quantity} × {i.name}
            </span>
            <span>{money(i.subtotal_paise)}</span>
          </li>
        ))}
      </ul>
      {s.delivery_paise !== undefined && s.fees_paise !== undefined && (
        <p>
          Delivery {money(s.delivery_paise)} · Fees {money(s.fees_paise)}
        </p>
      )}
      {s.total_paise !== undefined && (
        <strong className="block text-2xl">{money(s.total_paise)}</strong>
      )}
      <p>
        {[s.address, s.city].filter(Boolean).join(", ")}{" "}
        {s.delivery && "· About " + s.delivery.eta_minutes + " min"}
      </p>
      {s.effective_budget_paise !== undefined && (
        <p className="text-sm">
          {s.effective_diet} · Budget {money(s.effective_budget_paise)} ·
          Excludes {s.effective_allergens?.join(", ") || "no listed tags"}
        </p>
      )}
    </div>
  );
}

export default function Genie() {
  const [session, setSession] = useState<Session>();
  const retry = useRef<{ text: string; id: string } | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [messages, setMessages] = useState<string[]>([]);
  const [pending, setPending] = useState<Pending | null>(null);
  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError(false);
    try {
      await action();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  async function start() {
    const { token } = await request("/api/eval/token", "", {
      city: "Bengaluru",
      diet: "veg",
      allergens: ["peanut"],
      budget: 5000,
    });
    const path = "/api/genie/conversations";
    const { conversation_id } = await request(path, token, {});
    setSession({ token, path: path + "/" + conversation_id });
  }
  async function send() {
    if (!session || pending || !text.trim()) return;
    if (retry.current?.text !== text)
      retry.current = { text, id: crypto.randomUUID() };
    const result = await request(session.path + "/messages", session.token, {
      message: text,
      client_message_id: retry.current.id,
    });
    retry.current = null;
    if (result.replayed) {
      setText("");
      await refresh();
      return;
    }
    setMessages([
      ...messages,
      "You · " + text,
      "Genie · " + result.assistant_message,
    ]);
    setText("");
    setPending(result.pending_approval);
  }
  async function decide(decision: "approve" | "reject") {
    if (!session || !pending) return;
    const result = await request(
      session.path + "/approvals/" + pending.approval_id + "/decision",
      session.token,
      { decision },
    );
    setMessages([...messages, "Decision · " + result.assistant_message]);
    setPending(result.pending_approval);
  }
  async function refresh() {
    if (!session) return;
    const result = await request(session.path, session.token);
    setMessages([
      ...result.messages.flatMap(
        (m: { message: string; assistant_message: string }) => [
          "You · " + m.message,
          "Genie · " + (m.assistant_message || "Check current state."),
        ],
      ),
      ...(result.last_decision
        ? ["Last decision · " + result.last_decision.assistant_message]
        : []),
    ]);
    setPending(result.pending_approval);
  }
  return (
    <main className="mx-auto max-w-2xl px-5 py-12 space-y-6">
      <p className="uppercase text-xs tracking-widest font-bold">
        Twiggy · Local simulation
      </p>
      <h1 className="text-5xl">Genie</h1>
      <p>
        Bengaluru · Vegetarian · Excludes peanut · ₹5,000 limit. No payments.
        This temporary session ends on reload.
      </p>
      {!session ? (
        <button className={button} disabled={busy} onClick={() => run(start)}>
          Start evaluation
        </button>
      ) : (
        <>
          <p className="text-sm">
            Ask for a meal, or try <code>/add D0001 1</code>, <code>/cart</code>{" "}
            and <code>/preview</code> without inference.
          </p>
          <div className="space-y-3" aria-live="polite">
            {messages.map((line, i) => (
              <p
                className="rounded-xl bg-white p-4 whitespace-pre-wrap break-words"
                key={i}
              >
                {line}
              </p>
            ))}
          </div>
          {pending ? (
            <section
              key={pending.approval_id}
              className="rounded-2xl border-2 border-[#244632] p-5 space-y-4"
            >
              <h2 className="font-semibold text-xl">{titles[pending.kind]}</h2>
              <Summary {...pending} />
              <p>Expires {new Date(pending.expires_at).toLocaleString()}</p>
              <div className="flex gap-3 flex-wrap">
                <button
                  disabled={busy}
                  className={button}
                  onClick={() => run(() => decide("approve"))}
                >
                  {pending.state !== "pending"
                    ? "Reconcile decision"
                    : pending.kind === "additional"
                      ? "Approve high-value order"
                      : "Approve"}
                </button>
                {pending.state === "pending" && (
                  <button
                    disabled={busy}
                    className="border rounded-full px-5 py-3 cursor-pointer"
                    onClick={() => run(() => decide("reject"))}
                  >
                    Reject
                  </button>
                )}
              </div>
            </section>
          ) : (
            <form
              className="flex gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                void run(send);
              }}
            >
              <input
                className="rounded-xl border px-4 min-w-0 flex-1"
                aria-label="Message"
                maxLength={2000}
                value={text}
                onChange={(e) => setText(e.target.value)}
                disabled={busy}
              />
              <button className={button} disabled={busy || !text.trim()}>
                Send
              </button>
            </form>
          )}
          <button
            className="underline"
            disabled={busy}
            onClick={() => run(refresh)}
          >
            Refresh conversation
          </button>
        </>
      )}
      {busy && <p role="status">Checking with the server…</p>}
      {error && (
        <p role="alert">
          Request interrupted. Refresh the conversation and verify current state
          before trying again.
        </p>
      )}
    </main>
  );
}
