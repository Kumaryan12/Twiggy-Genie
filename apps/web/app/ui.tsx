"use client";
import {
  useLayoutEffect,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { X, ShoppingBag, Minus, Plus, Trash2 } from "lucide-react";
import {
  type Summary,
  type Cart,
  type Line,
  type Approval,
  money,
  date,
  diets,
  label,
  tags,
  explain,
} from "./api";

export function Dialog({
  title,
  close,
  children,
  drawer = false,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  drawer?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const d = ref.current!;
    const opener = document.activeElement;
    d.showModal();
    return () => {
      d.close();
      if (opener instanceof HTMLElement) opener.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={drawer ? "drawer" : ""}
      aria-label={title}
      onCancel={close}
    >
      <div className="between">
        <h2>{title}</h2>
        <button className="icon" onClick={close} aria-label="Close">
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}

export function Tags({ values = [] }: { values?: string[] }) {
  return (
    <fieldset>
      <legend>Exclude allergens</legend>
      <div className="row wrap chips">
        {Array.from(new Set([...tags, ...values])).map((x) => (
          <label key={x}>
            <input
              type="checkbox"
              name="exclude_allergens"
              value={x}
              defaultChecked={values.includes(x)}
            />
            {label(x)}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function Diet({
  value,
  optional = false,
}: {
  value?: string;
  optional?: boolean;
}) {
  return (
    <label>
      Diet
      <select name="diet" defaultValue={value}>
        {optional && <option value="">Saved diet</option>}
        {Object.keys(diets)
          .filter((k) => k !== "egg")
          .map((k) => (
            <option key={k} value={k}>
              {diets[k]}
            </option>
          ))}
      </select>
    </label>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <ShoppingBag />
      <p>{children}</p>
    </div>
  );
}

export function Loader() {
  return (
    <div role="status" className="skeleton">
      Loading…
    </div>
  );
}

export function Pager({
  page,
  next,
  set,
}: {
  page: number;
  next: boolean;
  set: (p: number) => void;
}) {
  return (
    <div className="row pages">
      <button
        className="pill"
        disabled={page === 1}
        onClick={() => set(page - 1)}
      >
        Previous
      </button>
      <small className="num">Page {page}</small>
      <button className="pill" disabled={!next} onClick={() => set(page + 1)}>
        Next
      </button>
    </div>
  );
}

export type Change = (path: string, method: string, data?: object) => void;

export function Quantity({ line: l, change }: { line: Line; change: Change }) {
  const path = "/items/" + l.item_id;
  function set(quantity: number) {
    change(path, "PATCH", { quantity });
  }
  return (
    <div className="row qty">
      <button
        aria-label={"Decrease " + l.name}
        disabled={l.quantity <= 1}
        onClick={() => set(l.quantity - 1)}
      >
        <Minus />
      </button>
      <select
        aria-label={"Quantity of " + l.name}
        value={l.quantity}
        onChange={(e) => set(Number(e.target.value))}
      >
        {Array.from({ length: 20 }, (_, i) => (
          <option key={i}>{i + 1}</option>
        ))}
      </select>
      <button
        aria-label={"Increase " + l.name}
        disabled={l.quantity >= 20}
        onClick={() => set(l.quantity + 1)}
      >
        <Plus />
      </button>
      <button
        className="danger"
        aria-label={"Remove " + l.name}
        onClick={() => change(path, "DELETE")}
      >
        <Trash2 />
      </button>
    </div>
  );
}

export function Bill({ s, change }: { s: Summary; change?: Change }) {
  return (
    <div className="bill">
      {s.restaurant_name && <h3>{s.restaurant_name}</h3>}
      {s.items?.map((l) => (
        <div key={l.item_id} className="line">
          <div className="between">
            <strong>{l.name}</strong>
            <span className="num">{money(l.subtotal_paise)}</span>
          </div>
          <small className="num">
            {l.quantity} × {money(l.unit_price_paise)} · {l.dish_id}
          </small>
          {l.reasons?.map((r) => (
            <p className="warn" key={r}>
              {explain(r)}
            </p>
          ))}
          {change && <Quantity line={l} change={change} />}
        </div>
      ))}
      {s.subtotal_paise != null && (
        <>
          <div className="bill-row">
            Subtotal<span>{money(s.subtotal_paise)}</span>
          </div>
          <div className="bill-row">
            Delivery<span>{money(s.delivery_paise)}</span>
          </div>
          <div className="bill-row">
            Other fees<span>{money(s.fees_paise)}</span>
          </div>
        </>
      )}
      <div className="between total">
        <span>Total</span>
        <b className="num">{money(s.total_paise)}</b>
      </div>
      {s.city && <small>{[s.address, s.city].filter(Boolean).join(", ")}</small>}
      {s.delivery && (
        <small className="num">
          Estimated {s.delivery.eta_minutes} min · simulated
        </small>
      )}
      {s.constraints && (
        <div className="note">
          {diets[s.effective_diet]} · Limit {money(s.effective_budget_paise)}
          <br />
          Excluding{" "}
          {s.effective_allergens.map(label).join(", ") || "no listed tags"}
          <br />
          Spice {s.constraints.min_spice ?? 0}–{s.constraints.max_spice ?? 5}
          {s.constraints.max_eta && " · Max " + s.constraints.max_eta + " min"}
        </div>
      )}
    </div>
  );
}

export function Basket({
  cart: c,
  budget,
  change,
  review,
  busy,
}: {
  cart: Cart;
  budget: number;
  change: Change;
  review: () => void;
  busy: boolean;
}) {
  const [clear, setClear] = useState(false);
  const ratio =
    c.effective_budget_paise > 0
      ? c.total_paise / c.effective_budget_paise
      : 0;
  return (
    <fieldset disabled={busy} className="stack">
      <div className="budget-meter">
        <div className="between">
          <strong>Order limit</strong>
          <span className="num">{money(c.effective_budget_paise)}</span>
        </div>
        <progress
          aria-label="Spending"
          className={ratio > 1 ? "over" : ratio >= 0.8 ? "warn-limit" : ""}
          max={c.effective_budget_paise}
          value={Math.min(c.total_paise, c.effective_budget_paise)}
        />
        <small className="num">
          {money(c.remaining_budget_paise)} left · Saved ₹{budget}
        </small>
      </div>
      {!c.items.length && (
        <div className="basket-empty">
          <ShoppingBag />
          <p>Your basket is empty. Add a dish or ask Genie for ideas.</p>
        </div>
      )}
      <Bill s={c} change={change} />
      {!c.valid && (
        <div className="warn">
          Needs attention · {c.reasons.map(explain).join(" ")}
        </div>
      )}
      {!!c.items.length && (
        <div className="stack">
          <button className="btn" disabled={!c.valid} onClick={review}>
            Review order
          </button>
          <button className="danger" onClick={() => setClear(true)}>
            Clear basket
          </button>
        </div>
      )}
      {clear && (
        <Dialog title="Clear basket?" close={() => setClear(false)}>
          <p>
            All items will be removed. Temporary restrictions stay in place.
          </p>
          <div className="approval-actions">
            <button className="outline" onClick={() => setClear(false)}>
              Cancel
            </button>
            <button
              className="danger"
              onClick={() => {
                setClear(false);
                change("", "DELETE");
              }}
            >
              Remove all items
            </button>
          </div>
        </Dialog>
      )}
    </fieldset>
  );
}

export function Review({
  a,
  busy,
  decide,
  close,
  cart,
}: {
  a: Approval;
  busy: boolean;
  decide: (yes: boolean) => void;
  close: () => void;
  cart: Cart;
}) {
  const [now, set] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => set(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const s = a.summary,
    second = a.kind === "additional",
    recover = a.state !== "pending",
    expired = now >= Date.parse(a.expires_at),
    stale =
      s.cart_id &&
      (s.cart_id !== cart.cart_id ||
        (s.cart_version ?? s.version) !== cart.version);
  return (
    <Dialog
      title={
        recover
          ? "Check previous decision"
          : second
            ? "Second decision required"
            : {
                purchase: "Review your order",
                additional: "Additional approval",
                clear: "Clear basket?",
                cancel: "Cancel order?",
                preference: "Change this limit?",
              }[a.kind]
      }
      close={close}
    >
      {second && (
        <p className="warn">
          Above ₹2,000. The first approval created no order. Check the amount
          again.
        </p>
      )}
      {a.kind === "preference" ? (
        <p className="num">
          {
            (
              {
                max_total: "Budget (₹)",
                max_eta: "ETA (min)",
                min_spice: "Minimum spice",
                max_spice: "Maximum spice",
              } as Record<string, string>
            )[s.field]
          }{" "}
          · {s.previous} → {s.proposed}
        </p>
      ) : a.kind === "cancel" ? (
        <p className="num">
          {s.reference} · {s.status}
        </p>
      ) : (
        <Bill s={s} />
      )}
      <div className="approval-meta">
        <span>Expires {date(a.expires_at)}</span>
        <span className="badge badge-neutral">Simulated</span>
      </div>
      {recover ? (
        <p>
          Outcome unknown. Reconcile the same approved request before taking
          another action.
        </p>
      ) : (
        (expired || stale) && (
          <p className="warn">
            {expired ? "Expired" : "Basket changed"}. Request a fresh review.
          </p>
        )
      )}
      <div className="approval-actions">
        {!recover && (
          <button
            disabled={busy}
            className="outline"
            onClick={() => decide(false)}
          >
            Reject
          </button>
        )}
        <button
          className="btn"
          disabled={busy || (!recover && !!(expired || stale))}
          onClick={() => decide(true)}
        >
          {recover
            ? "Reconcile decision"
            : second
              ? "Approve high-value order"
              : "Approve"}
        </button>
      </div>
    </Dialog>
  );
}
