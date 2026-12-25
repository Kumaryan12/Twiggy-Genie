"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { api, type Details, money, label, date, explain } from "./api";
import { subscribe } from "./stream";
import { Pager, Loader, Bill, Dialog, Empty } from "./ui";

function statusTone(status: string) {
  const s = status.toLowerCase();
  if (s === "delivered") return "badge-leaf";
  if (s === "cancelled" || s === "canceled" || s === "failed")
    return "badge-neutral";
  return "badge-brand";
}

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
    <section className="ord-page">
      <header className="ord-head">
        <div>
          {id && (
            <Link className="grp-back" href="/orders">
              <ArrowLeft size={14} strokeWidth={2} aria-hidden /> Back to orders
            </Link>
          )}
          <span className="ord-kicker">Simulated delivery</span>
          <h1 className="ord-title">{id ? "Track order" : "Your orders"}</h1>
          <p className="ord-lead">
            {id
              ? "Verified order status updates appear in chronological order alongside simulated delivery estimates."
              : "Chronological history of your simulated orders and immutable purchase receipts."}
          </p>
        </div>
        <button
          type="button"
          className="outline"
          onClick={() => {
            fail("");
            refresh(revision + 1);
          }}
        >
          <RefreshCw size={15} aria-hidden /> Refresh
        </button>
      </header>

      {network && (
        <p role="status" className="ord-live-bar">
          <span
            className={`ord-live-dot${network.includes("connected") ? " is-live" : ""}`}
            aria-hidden
          />
          {network}
        </p>
      )}
      {error && (
        <p role="alert" className="warn grp-alert">
          {error}
        </p>
      )}
      {!data && !error && <Loader />}
      {data && !data.items.length && (
        <Empty>Placed orders will appear here.</Empty>
      )}

      {data && data.items.length > 0 && !id && (
        <div className="ord-ledger">
          {data.items.map(({ purchase: p, fulfilment: t }) => (
            <article key={t.order_id} className="ord-row">
              <div className="ord-row-top">
                <div>
                  <span className="ord-ref num">{t.reference}</span>
                  <h2>{p.restaurant_name}</h2>
                </div>
                <span role="status" className={`badge ${statusTone(t.status)}`}>
                  {label(t.status)}
                </span>
              </div>
              <p className="ord-items">
                {p.items.map((i) => i.quantity + " × " + i.name).join(", ")}
              </p>
              <div className="ord-row-foot">
                <small className="ord-date num">{date(t.placed_at)}</small>
                <div className="ord-foot-right">
                  <b className="num">{money(p.total_paise)}</b>
                  <a
                    href={"/orders/" + encodeURIComponent(t.order_id)}
                    className="ord-detail-link"
                  >
                    Track &amp; view details →
                  </a>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      {data &&
        data.items.length > 0 &&
        id &&
        data.items.map(({ purchase: p, fulfilment: t }) => (
          <article key={t.order_id} className="ord-detail">
            <div className="ord-detail-top">
              <div>
                <span className="ord-ref num">{t.reference}</span>
                <h2>{p.restaurant_name}</h2>
                <small className="ord-date num">Placed {date(t.placed_at)}</small>
              </div>
              <span role="status" className={`badge ${statusTone(t.status)}`}>
                {label(t.status)}
              </span>
            </div>

            <div className="ord-detail-grid">
              <section className="ord-timeline-col" aria-label="Order activity">
                <h3>Verified status timeline</h3>
                <ol className="timeline ord-timeline">
                  {t.timeline.map((event) => (
                    <li key={event.sequence}>
                      <strong>{label(event.status)}</strong>
                      <small className="num">{date(event.effective_at)}</small>
                    </li>
                  ))}
                </ol>

                <div className="ord-estimate-box">
                  <p className="ord-est-kicker">Simulated estimate</p>
                  <p className="num">
                    Original ETA {t.original_eta_minutes} min ·{" "}
                    {t.simulation_speed}× simulation
                  </p>
                  {t.remaining_wall_seconds != null && (
                    <small className="num">
                      About {Math.ceil(t.remaining_wall_seconds / 60)} min
                      remaining at last update
                    </small>
                  )}
                </div>

                <div className="ord-cancel-row">
                  {t.can_cancel ? (
                    <button
                      type="button"
                      className="danger"
                      onClick={() => ask(true)}
                    >
                      Cancel order
                    </button>
                  ) : (
                    <small className="grp-muted-copy">
                      Cancellation unavailable
                    </small>
                  )}
                </div>
              </section>

              <section className="ord-receipt-col" aria-label="Purchase receipt">
                <h3>Original purchase</h3>
                <Bill s={p} />
              </section>
            </div>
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
          <div className="approval-actions">
            <button
              type="button"
              className="outline"
              onClick={() => ask(false)}
            >
              Keep order
            </button>
            <button
              type="button"
              className="danger"
              disabled={busy || !data?.items[0]?.fulfilment.can_cancel}
              onClick={confirm}
            >
              Confirm cancellation
            </button>
          </div>
        </Dialog>
      )}
    </section>
  );
}
