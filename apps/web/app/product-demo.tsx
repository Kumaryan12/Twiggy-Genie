"use client";
import { useState, type KeyboardEvent } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  Minus,
  Plus,
  ShieldCheck,
} from "lucide-react";

type StageId = "request" | "dishes" | "review";

type DemoDish = {
  id: string;
  name: string;
  restaurant: string;
  pricePaise: number;
  diet: "veg" | "jain";
  dietLabel: string;
  allergensKnown: boolean;
  allergens: string[];
  reason: string;
  eligibility: "eligible" | "check";
};

const DEMO_CAP_PAISE = 30000;
const DEMO_DELIVERY_PAISE = 3000;
const DEMO_FEES_PAISE = 1500;

const DEMO_DISHES: DemoDish[] = [
  {
    id: "sample-1",
    name: "Steamed Idli & Sambar",
    restaurant: "Example South Indian Kitchen",
    pricePaise: 12000,
    diet: "veg",
    dietLabel: "Vegetarian",
    allergensKnown: true,
    allergens: [],
    reason: "Light evening option, well within your ₹300 limit.",
    eligibility: "eligible",
  },
  {
    id: "sample-2",
    name: "Dal Khichdi (Small)",
    restaurant: "Example Home-Style Kitchen",
    pricePaise: 11000,
    diet: "jain",
    dietLabel: "Vegetarian · Jain",
    allergensKnown: true,
    allergens: ["dairy"],
    reason: "Mild, comforting staple compatible with peanut-free exclusions.",
    eligibility: "eligible",
  },
  {
    id: "sample-3",
    name: "Masala Dosa",
    restaurant: "Example Tiffin Room",
    pricePaise: 16500,
    diet: "veg",
    dietLabel: "Vegetarian",
    allergensKnown: false,
    allergens: [],
    reason: "Fits diet and budget; allergen details are missing and flagged.",
    eligibility: "check",
  },
];

const STAGES: { id: StageId; step: string; label: string }[] = [
  { id: "request", step: "01", label: "The request" },
  { id: "dishes", step: "02", label: "Eligible dishes" },
  { id: "review", step: "03", label: "Basket review" },
];

function rupees(paise: number) {
  const sign = paise < 0 ? "−" : "";
  return `${sign}₹${(Math.abs(paise) / 100).toFixed(2)}`;
}

export default function ProductDemo() {
  const [stage, setStage] = useState<StageId>("request");
  const [quantities, setQuantities] = useState<Record<string, number>>({
    "sample-1": 1,
    "sample-2": 1,
    "sample-3": 0,
  });
  const [decisionNote, setDecisionNote] = useState<
    null | "approved" | "rejected"
  >(null);

  const selected = DEMO_DISHES.filter((d) => (quantities[d.id] ?? 0) > 0);
  const itemCount = selected.reduce((sum, d) => sum + (quantities[d.id] ?? 0), 0);
  const subtotalPaise = selected.reduce(
    (sum, d) => sum + d.pricePaise * (quantities[d.id] ?? 0),
    0,
  );
  const deliveryPaise = itemCount > 0 ? DEMO_DELIVERY_PAISE : 0;
  const feesPaise = itemCount > 0 ? DEMO_FEES_PAISE : 0;
  const totalPaise = subtotalPaise + deliveryPaise + feesPaise;
  const remainingPaise = DEMO_CAP_PAISE - totalPaise;
  const overBudget = remainingPaise < 0;
  const nearLimit = !overBudget && totalPaise >= DEMO_CAP_PAISE * 0.85;
  const hasUnknownAllergen = selected.some((d) => !d.allergensKnown);

  function toggleDish(id: string) {
    setDecisionNote(null);
    setQuantities((prev) => ({
      ...prev,
      [id]: (prev[id] ?? 0) > 0 ? 0 : 1,
    }));
  }

  function stepQty(id: string, delta: number) {
    setDecisionNote(null);
    setQuantities((prev) => ({
      ...prev,
      [id]: Math.max(0, Math.min(5, (prev[id] ?? 0) + delta)),
    }));
  }

  function onTabKeyDown(e: KeyboardEvent<HTMLButtonElement>, index: number) {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      const next = STAGES[(index + 1) % STAGES.length];
      setStage(next.id);
      document.getElementById(`demo-tab-${next.id}`)?.focus();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      const prev = STAGES[(index - 1 + STAGES.length) % STAGES.length];
      setStage(prev.id);
      document.getElementById(`demo-tab-${prev.id}`)?.focus();
    } else if (e.key === "Home") {
      e.preventDefault();
      setStage(STAGES[0].id);
      document.getElementById(`demo-tab-${STAGES[0].id}`)?.focus();
    } else if (e.key === "End") {
      e.preventDefault();
      const last = STAGES[STAGES.length - 1];
      setStage(last.id);
      document.getElementById(`demo-tab-${last.id}`)?.focus();
    }
  }

  return (
    <div className="pd-wrap">
      <div className="pd-tablist" role="tablist" aria-label="Product walkthrough steps">
        {STAGES.map((item, idx) => {
          const active = stage === item.id;
          return (
            <button
              key={item.id}
              id={`demo-tab-${item.id}`}
              type="button"
              role="tab"
              aria-selected={active}
              aria-controls={`demo-panel-${item.id}`}
              tabIndex={active ? 0 : -1}
              className={`pd-tab${active ? " pd-tab-active" : ""}`}
              onClick={() => setStage(item.id)}
              onKeyDown={(e) => onTabKeyDown(e, idx)}
            >
              <span className="pd-tab-num num">{item.step}</span>
              <span className="pd-tab-label">{item.label}</span>
            </button>
          );
        })}
      </div>

      <div className="pd-stage">
        <div className="pd-chrome">
          <span className="pd-chrome-title">Twiggy Genie · Interactive walkthrough</span>
          <span className="pd-chrome-tag">Illustrative sample · No live order</span>
        </div>

        {/* STATE 1 — The request */}
        <div
          id="demo-panel-request"
          role="tabpanel"
          aria-labelledby="demo-tab-request"
          hidden={stage !== "request"}
          className="pd-panel"
        >
          <div className="pd-request-grid">
            <div className="pd-request-left">
              <p className="pd-eyebrow">Natural-language prompt (Hinglish)</p>
              <blockquote className="pd-quote">
                “Kuch light vegetarian dinner dikhao, peanut-free aur ₹300 ke andar.”
              </blockquote>
              <p className="pd-note-copy">
                English, Hinglish, and browser voice dictation feed the same
                backend search and restriction checks. A message can narrow your
                limits—it cannot loosen saved health rules or place an order.
              </p>
            </div>

            <div className="pd-constraints" aria-label="Active constraints applied">
              <p className="pd-eyebrow">Active rules before search</p>
              <dl className="pd-rule-list">
                <div>
                  <dt>Dietary rule</dt>
                  <dd>
                    <span className="pd-dot-veg" aria-hidden />
                    Vegetarian
                  </dd>
                </div>
                <div>
                  <dt>Excluded allergen</dt>
                  <dd>Peanut</dd>
                </div>
                <div>
                  <dt>Spending limit</dt>
                  <dd className="num">₹300.00 session cap</dd>
                </div>
                <div>
                  <dt>Saved profile cap</dt>
                  <dd className="num">₹500.00 (remains binding)</dd>
                </div>
              </dl>
            </div>
          </div>

          <div className="pd-footer-bar">
            <span className="pd-meta-copy">
              Step 1 of 3 · Constraints are verified before dishes are ranked.
            </span>
            <button
              type="button"
              className="btn pd-next"
              onClick={() => setStage("dishes")}
            >
              See eligible dishes <ArrowRight size={16} strokeWidth={2} />
            </button>
          </div>
        </div>

        {/* STATE 2 — Eligible recommendations */}
        <div
          id="demo-panel-dishes"
          role="tabpanel"
          aria-labelledby="demo-tab-dishes"
          hidden={stage !== "dishes"}
          className="pd-panel"
        >
          <div className="pd-filter-summary">
            <span>Vegetarian</span>
            <span>Excluding peanut</span>
            <span className="num">Cap ₹300.00</span>
            <span className="pd-muted-inline">3 representative dishes</span>
          </div>

          <ul className="pd-dish-list">
            {DEMO_DISHES.map((dish) => {
              const qty = quantities[dish.id] ?? 0;
              const picked = qty > 0;
              return (
                <li className="pd-dish-row" key={dish.id}>
                  <div className="pd-dish-main">
                    <div className="pd-dish-top">
                      <div>
                        <h3>{dish.name}</h3>
                        <p className="pd-restaurant">{dish.restaurant}</p>
                      </div>
                      <span className="pd-price num">
                        {rupees(dish.pricePaise)}
                      </span>
                    </div>

                    <div className="pd-dish-meta">
                      <span className="pd-diet">
                        <span className="pd-dot-veg" aria-hidden />
                        {dish.dietLabel}
                      </span>
                      {dish.allergensKnown ? (
                        <span className="pd-allergen">
                          Listed allergens:{" "}
                          {dish.allergens.length
                            ? dish.allergens.join(", ")
                            : "none listed"}
                        </span>
                      ) : (
                        <span className="pd-allergen pd-allergen-unknown">
                          <AlertTriangle size={13} strokeWidth={2.1} aria-hidden />
                          Allergen details unknown
                        </span>
                      )}
                    </div>

                    <p className="pd-reason">{dish.reason}</p>
                  </div>

                  <div className="pd-dish-side">
                    {dish.eligibility === "eligible" ? (
                      <span className="badge badge-leaf">
                        <Check size={12} strokeWidth={2.5} aria-hidden />
                        Eligible
                      </span>
                    ) : (
                      <span className="badge badge-amber">
                        <AlertTriangle size={12} strokeWidth={2.2} aria-hidden />
                        Check allergens
                      </span>
                    )}
                    <button
                      type="button"
                      className={`pd-select-btn${picked ? " pd-select-active" : ""}`}
                      aria-pressed={picked}
                      onClick={() => toggleDish(dish.id)}
                    >
                      {picked ? "Selected" : "Select"}
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>

          <p className="pd-caveat">
            Listed allergen labels are never treated as an absolute guarantee.
            Missing allergen tags stay explicitly flagged rather than guessed
            safe.
          </p>

          <div className="pd-footer-bar">
            <button
              type="button"
              className="pd-back"
              onClick={() => setStage("request")}
            >
              <ArrowLeft size={15} strokeWidth={2} /> Back
            </button>
            <button
              type="button"
              className="btn pd-next"
              onClick={() => setStage("review")}
            >
              Review basket ({itemCount}){" "}
              <ArrowRight size={16} strokeWidth={2} />
            </button>
          </div>
        </div>

        {/* STATE 3 — Basket review */}
        <div
          id="demo-panel-review"
          role="tabpanel"
          aria-labelledby="demo-tab-review"
          hidden={stage !== "review"}
          className="pd-panel"
        >
          <div className="pd-review-grid">
            <div className="pd-bill-col">
              <div className="pd-bill-head">
                <h3>Basket summary</h3>
                <span className="pd-muted-inline">Illustrative sample</span>
              </div>

              {selected.length === 0 ? (
                <p className="pd-empty-note">
                  No sample dishes selected. Go back to Step 2 to pick an
                  example dish.
                </p>
              ) : (
                <ul className="pd-basket-lines">
                  {selected.map((dish) => {
                    const qty = quantities[dish.id] ?? 0;
                    return (
                      <li className="pd-basket-line" key={dish.id}>
                        <div>
                          <strong>{dish.name}</strong>
                          <small className="block num">
                            {qty} × {rupees(dish.pricePaise)}
                            {!dish.allergensKnown && " · Allergens unknown"}
                          </small>
                        </div>
                        <div className="pd-qty-wrap">
                          <div className="pd-stepper" aria-label={`Quantity for ${dish.name}`}>
                            <button
                              type="button"
                              aria-label={`Decrease ${dish.name}`}
                              onClick={() => stepQty(dish.id, -1)}
                            >
                              <Minus size={13} />
                            </button>
                            <span className="num">{qty}</span>
                            <button
                              type="button"
                              aria-label={`Increase ${dish.name}`}
                              onClick={() => stepQty(dish.id, 1)}
                            >
                              <Plus size={13} />
                            </button>
                          </div>
                          <span className="pd-line-total num">
                            {rupees(dish.pricePaise * qty)}
                          </span>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}

              <div className="pd-totals num">
                <div>
                  <span>Subtotal</span>
                  <span>{rupees(subtotalPaise)}</span>
                </div>
                <div>
                  <span>Delivery (illustrative)</span>
                  <span>{rupees(deliveryPaise)}</span>
                </div>
                <div>
                  <span>Taxes &amp; fees (illustrative)</span>
                  <span>{rupees(feesPaise)}</span>
                </div>
                <div className="pd-total-row">
                  <strong>Total</strong>
                  <strong>{rupees(totalPaise)}</strong>
                </div>
              </div>
            </div>

            <div className="pd-guard-col">
              <div className="pd-budget-box">
                <div className="pd-budget-head">
                  <span>Spending limit</span>
                  <strong className="num">{rupees(DEMO_CAP_PAISE)}</strong>
                </div>
                <progress
                  className={
                    overBudget ? "over" : nearLimit ? "warn-limit" : ""
                  }
                  value={Math.min(totalPaise, DEMO_CAP_PAISE)}
                  max={DEMO_CAP_PAISE}
                  aria-label="Illustrative budget usage"
                />
                <p
                  className={`pd-budget-note num${overBudget ? " pd-over-text" : ""}`}
                >
                  {overBudget
                    ? `${rupees(Math.abs(remainingPaise))} over your ₹300.00 session limit`
                    : `${rupees(remainingPaise)} remaining before cap`}
                </p>
              </div>

              {hasUnknownAllergen && (
                <p className="pd-unknown-banner">
                  <AlertTriangle size={15} strokeWidth={2} aria-hidden />
                  <span>
                    One selected dish has unknown allergen details. Review
                    carefully before confirming in the live workspace.
                  </span>
                </p>
              )}

              <dl className="pd-review-meta">
                <div>
                  <dt>Confirmation</dt>
                  <dd>Expires automatically before stale checkout</dd>
                </div>
                <div>
                  <dt>Cart integrity</dt>
                  <dd>Bound to live total &amp; cart version</dd>
                </div>
                <div>
                  <dt>High-value orders</dt>
                  <dd>Totals over ₹2,000 require a second decision</dd>
                </div>
                <div>
                  <dt>Environment</dt>
                  <dd>Simulated preview · No real payment or delivery</dd>
                </div>
              </dl>

              <div className="pd-decision-box">
                <div className="pd-decision-buttons">
                  <button
                    type="button"
                    className="pd-reject-btn"
                    onClick={() => setDecisionNote("rejected")}
                  >
                    Reject
                  </button>
                  <button
                    type="button"
                    className="btn pd-approve-btn"
                    disabled={selected.length === 0 || overBudget}
                    onClick={() => setDecisionNote("approved")}
                  >
                    <ShieldCheck size={16} strokeWidth={2} aria-hidden />
                    Approve (demo)
                  </button>
                </div>
                {decisionNote && (
                  <p className="pd-decision-feedback" role="status">
                    {decisionNote === "approved"
                      ? "Preview only — no order was placed. In Twiggy Genie, this separate click submits a version-bound approval."
                      : "Preview rejected — basket remains editable and no order is placed."}
                  </p>
                )}
              </div>
            </div>
          </div>

          <div className="pd-footer-bar">
            <button
              type="button"
              className="pd-back"
              onClick={() => setStage("dishes")}
            >
              <ArrowLeft size={15} strokeWidth={2} /> Edit selection
            </button>
            <span className="pd-meta-copy">
              Step 3 of 3 · Sample interaction only — zero backend calls made.
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
