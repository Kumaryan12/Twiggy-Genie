"use client";
import { useEffect, useState } from "react";
import { api, type Details, money, label, date, explain } from "./api";
import { subscribe } from "./stream";
import { Pager, Loader, Bill, Dialog, Empty } from "./ui";
export function Orders({ session, id }: { session: string; id?: string }) {
  const [data, set] = useState<{ items: Details[]; has_more: boolean }>(),
    [error, fail] = useState(""),
    [page, go] = useState(1),
    [cancel, ask] = useState(false),
    [revision, refresh] = useState(0),
    [busy, lock] = useState(false);
  const [network, connection] = useState("");
  const path = "/orders/" + id;
  useEffect(() => {
    const ctrl = new AbortController();
    let live = true,
      timer: ReturnType<typeof setTimeout>,
      count = 0;
    function schedule() {
      if (live && ++count < 120) timer = setTimeout(load, 10000);
    }
    async function load() {
      if (document.hidden) {
        schedule();
        return;
      }
      try {
        const result = id
          ? { items: [await api<Details>(path, session)], has_more: false }
          : await api<{ items: Details[]; has_more: boolean }>(
              "/orders?page=" + page,
              session,
            );
        if (!live) return;
        set(result);
        if (id && !result.items[0].fulfilment.terminal) {
          async function sync() {
            const detail = await api<Details>(path, session);
            if (live) set({ items: [detail], has_more: false });
            if (detail.fulfilment.terminal) {
              connection("");
              ctrl.abort();
            }
            return detail.fulfilment.terminal;
          }
          await subscribe({
            path,
            session,
            after: result.items[0].fulfilment.timeline.at(-1)?.sequence || 0,
            signal: ctrl.signal,
            network: (message) => {
              if (live)
                connection(
                  message
                    ? "Live updates interrupted · checking order periodically"
                    : "Live updates connected",
                );
            },
            handle: async (n) => {
              if (n.type === "order.progress") await sync();
            },
            fallback: async () => (document.hidden ? false : sync()),
          });
          if (live) connection("");
        }
      } catch (e) {
        if (live) fail(explain(e));
      }
    }
    void load();
    return () => {
      live = false;
      ctrl.abort();
      clearTimeout(timer);
    };
  }, [path, page, session, id, revision]);
  async function confirm() {
    if (busy) return;
    lock(true);
    fail("");
    try {
      await api(path + "/cancel", session, {});
    } catch (e) {
      fail(explain(e));
    } finally {
      ask(false);
      lock(false);
      refresh((x) => x + 1);
    }
  }
  return (
    <section className="stack narrow">
      <span className="eyebrow">Simulated delivery</span>
      <div className="between">
        <h1>{id ? "Track order" : "Your orders"}</h1>
        <button
          onClick={() => {
            fail("");
            refresh(revision + 1);
          }}
        >
          Refresh
        </button>
      </div>
      {network && <small role="status">{network}</small>}
      {error && <p role="alert">{error}</p>}
      {!data && !error && <Loader />}
      {data && !data.items.length && (
        <Empty>Placed orders will appear here.</Empty>
      )}
      {data?.items.map(({ purchase: p, fulfilment: t }) => (
        <article key={t.order_id} className="panel stack">
          <div className="between">
            <strong>{t.reference}</strong>
            <span role="status" className="badge">
              {label(t.status)}
            </span>
          </div>
          <small>{date(t.placed_at)}</small>
          {!id ? (
            <>
              <h2>{p.restaurant_name}</h2>
              <p>
                {p.items.map((i) => i.quantity + " × " + i.name).join(", ")}
              </p>
              <div className="between">
                <b>{money(p.total_paise)}</b>
                <a
                  href={"/orders/" + encodeURIComponent(t.order_id)}
                  className="textlink"
                >
                  Track & view details →
                </a>
              </div>
            </>
          ) : (
            <>
              <p>
                Original ETA {t.original_eta_minutes} min · {t.simulation_speed}
                × simulation
              </p>
              {t.remaining_wall_seconds != null && (
                <p>
                  About {Math.ceil(t.remaining_wall_seconds / 60)} min remaining
                  at last update
                </p>
              )}
              <ol className="timeline">
                {t.timeline.map((event) => (
                  <li key={event.sequence}>
                    <strong>{label(event.status)}</strong>
                    <small>{date(event.effective_at)}</small>
                  </li>
                ))}
              </ol>
              {t.can_cancel ? (
                <button className="danger" onClick={() => ask(true)}>
                  Cancel order
                </button>
              ) : (
                <small>Cancellation unavailable</small>
              )}
              <h2>Original purchase</h2>
              <Bill s={p} />
            </>
          )}
        </article>
      ))}
      {!id && !!data?.items.length && (
        <Pager
          page={page}
          next={data.has_more}
          set={(p) => {
            set(undefined);
            go(p);
          }}
        />
      )}
      {cancel && (
        <Dialog title="Cancel this order?" close={() => ask(false)}>
          <p>
            Cancellation depends on the current preparation status. No real
            payment was taken.
          </p>
          <button
            className="danger"
            disabled={busy || !data?.items[0]?.fulfilment.can_cancel}
            onClick={confirm}
          >
            Confirm cancellation
          </button>
        </Dialog>
      )}
    </section>
  );
}
