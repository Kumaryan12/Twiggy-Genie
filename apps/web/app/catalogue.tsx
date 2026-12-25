"use client";
import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowUpRight,
  Clock,
  Search,
  SlidersHorizontal,
  Star,
} from "lucide-react";
import Link from "next/link";
import {
  api,
  type Card,
  type Cart,
  type RecommendationReason,
  diets,
  explain,
  label,
  money,
} from "./api";
import { Diet, Tags, Loader, Empty, Pager, Quantity, type Change } from "./ui";

type Restaurant = {
  id: string;
  name: string;
  available: boolean;
  rating: number;
  cuisine: string;
  opening_time: string;
  closing_time: string;
};
type Dish = {
  id: string;
  name: string;
  veg_type: string;
  rating: number;
  spice_level: number;
  allergens_known: boolean;
  allergens: string[] | null;
  jain_friendly: boolean;
  price: { unit_paise: number };
  delivery: { eta_minutes: number };
  eligible: boolean;
  reasons: string[];
};
type Match = {
  restaurant: Restaurant;
  dish: Dish;
  recommendation_reason?: RecommendationReason | null;
};
type Results = {
  items: (Match | Dish)[];
  restaurant?: Restaurant;
  total: number;
  page_size: number;
};

function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
}

export function Food({
  d,
  cart,
  change,
  reasons = [],
  active = true,
  showVenue = true,
}: {
  d: Card;
  cart: Cart;
  change: Change;
  reasons?: string[];
  active?: boolean;
  showVenue?: boolean;
}) {
  const line = cart.items.find((l) => l.dish_id === d.dish_id);
  const dotClass =
    d.diet === "nonveg" ? "nonveg" : d.diet === "egg" ? "egg" : "";
  const allergenKnown = Boolean(d.allergens_known && d.allergens);
  return (
    <article className="food stack">
      <div className="between food-head">
        <strong className="food-title">{d.name}</strong>
        <b className="food-price num">{money(d.price_paise)}</b>
      </div>
      <div className="food-meta">
        <span>
          <i className={`diet-dot ${dotClass}`} aria-hidden />
          {Object.hasOwn(diets, d.diet) ? diets[d.diet] : "Diet unknown"}
          {d.jain_friendly ? " · Jain" : ""}
        </span>
        <span className="num">Spice {d.spice ?? "unknown"}/5</span>
        <span className="num">
          <Star aria-hidden /> {d.rating}
        </span>
        <span className="num">
          <Clock aria-hidden /> ~{d.eta_minutes} min
        </span>
      </div>
      <small
        className={allergenKnown ? "food-allergens" : "food-allergens unknown"}
      >
        {allergenKnown ? (
          "Listed allergens · " +
          (d.allergens!.map(label).join(", ") || "none listed")
        ) : (
          <span className="cat-unknown-inline">
            <AlertTriangle size={13} strokeWidth={2.1} aria-hidden />
            Allergen details unknown
          </span>
        )}
      </small>
      {active && d.recommendation_reason && (
        <span className="badge badge-brand" style={{ width: "fit-content" }}>
          {d.recommendation_reason === "ordered_before"
            ? "Ordered more than once in your delivered meals"
            : "Cuisine associated with multiple delivered meals"}
        </span>
      )}
      {!!reasons.length && (
        <small className="warn">{reasons.map(explain).join(" ")}</small>
      )}
      <div className="food-foot">
        {showVenue ? (
          <a
            href={"/restaurants/" + encodeURIComponent(d.restaurant_id)}
            className="textlink"
          >
            {d.restaurant} ↗
          </a>
        ) : (
          <span className="food-availability-note">
            {active ? "Eligible for your basket" : "Currently unavailable"}
          </span>
        )}
        {line && active ? (
          <Quantity line={line} change={change} />
        ) : (
          <button
            className="outline food-add"
            disabled={!active}
            onClick={() =>
              change("/items", "POST", { dish_id: d.dish_id, quantity: 1 })
            }
          >
            Add
          </button>
        )}
      </div>
      {active && cart.items.length > 0 && (
        <details className="food-swap">
          <summary>Replace a basket line</summary>
          <div className="food-swap-list">
            {cart.items
              .filter((l) => l.dish_id !== d.dish_id)
              .map((l) => (
                <button
                  key={l.item_id}
                  onClick={() =>
                    change("/swap", "POST", {
                      item_id: l.item_id,
                      replacement_dish_id: d.dish_id,
                      quantity: l.quantity,
                    })
                  }
                >
                  Swap all {l.quantity} × {l.name} for this
                </button>
              ))}
          </div>
        </details>
      )}
    </article>
  );
}

export function Catalogue({
  id,
  session,
  cart,
  change,
}: {
  id?: string;
  session: string;
  cart: Cart;
  change: Change;
}) {
  const formRef = useRef<HTMLFormElement>(null);
  const [query, set] = useState(id ? "availability=all" : ""),
    [page, go] = useState(1),
    [cuisines, choices] = useState<string[]>([]),
    [data, show] = useState<Results>(),
    [error, fail] = useState(""),
    [retry, refresh] = useState(0);

  useEffect(() => {
    let live = true;
    api<{ cuisines: string[] }>("/catalogue/filters", session)
      .then((x) => {
        if (live) choices(x.cuisines);
      })
      .catch((e) => fail(explain(e)));
    return () => {
      live = false;
    };
  }, [session]);

  const exclusions = cart.effective_allergens.join(",");
  useEffect(() => {
    let live = true;
    const timer = setTimeout(
      () => {
        show(undefined);
        fail("");
        api<Results>(
          (id ? "/restaurants/" + id + "/menu" : "/restaurants/search") +
            "?page_size=9&page=" +
            page +
            "&" +
            query,
          session,
        )
          .then((x) => {
            if (live) show(x);
          })
          .catch((e) => {
            if (live) fail(explain(e));
          });
      },
      new URLSearchParams(query).has("q") ? 250 : 0,
    );
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [
    id,
    session,
    query,
    page,
    retry,
    cart.effective_budget_paise,
    cart.effective_diet,
    cart.constraints.max_eta,
    cart.constraints.max_spice,
    cart.constraints.min_spice,
    exclusions,
  ]);

  const venue = data?.restaurant;
  const activeParams = Array.from(new URLSearchParams(query));
  const selectedCuisine = new URLSearchParams(query).get("cuisine") || "";
  const extraFilterCount = activeParams.filter(
    ([k, v]) =>
      k !== "q" &&
      k !== "sort" &&
      k !== "personalized" &&
      !(id && k === "availability" && v === "all"),
  ).length;
  const dietLabel = Object.hasOwn(diets, cart.effective_diet)
    ? diets[cart.effective_diet]
    : cart.effective_diet;
  const budgetLeft = cart.remaining_budget_paise;
  const overBudget = budgetLeft < 0;
  const nearBudget =
    !overBudget &&
    cart.effective_budget_paise > 0 &&
    budgetLeft <= cart.effective_budget_paise * 0.15;

  function applyForm(form: HTMLFormElement) {
    const params = new URLSearchParams();
    new FormData(form).forEach((v, k) => {
      if (k === "sort" && v === "for-you") params.set("personalized", "true");
      else if (String(v).trim()) params.append(k, String(v).trim());
    });
    set(params.toString());
    go(1);
  }

  function pickCuisine(cuisine: string) {
    const form = formRef.current;
    if (!form) return;
    const select = form.elements.namedItem("cuisine") as HTMLSelectElement | null;
    if (!select) return;
    select.value = selectedCuisine === cuisine ? "" : cuisine;
    applyForm(form);
  }

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <section className="cat-page">
      {/* A. Editorial Masthead & Live Context */}
      <header className="cat-masthead">
        {id && (
          <Link className="cat-back" href="/explore">
            <ArrowLeft size={14} strokeWidth={2} aria-hidden />
            Back to Explore
          </Link>
        )}

        <div className="cat-head-row">
          <div className="cat-title-block">
            <span className="cat-kicker">
              {id ? "Restaurant menu" : "Discover"}
            </span>
            <h1 className="cat-title">
              {id ? venue?.name || "Menu" : "Explore food"}
            </h1>
            {venue ? (
              <div className="cat-venue-meta">
                <span>{venue.cuisine}</span>
                <span className="num">
                  <Star size={14} aria-hidden /> {venue.rating}
                </span>
                <span
                  className={`cat-status-text${venue.available ? " is-open" : " is-closed"}`}
                >
                  {venue.available ? "Open now" : "Closed"}
                </span>
                <span className="num">
                  {venue.opening_time.slice(0, 5)}–
                  {venue.closing_time.slice(0, 5)} IST
                </span>
              </div>
            ) : (
              <p className="cat-subtitle">
                Saved and basket restrictions always apply. Delivery times are
                simulated.
              </p>
            )}
          </div>

          {venue && (
            <p className="cat-menu-note">
              Saved and basket restrictions always apply. Delivery times are
              simulated.
            </p>
          )}
        </div>

        <dl className="cat-context-strip" aria-label="Active basket restrictions">
          <div>
            <dt>Diet</dt>
            <dd>
              <i
                className={`diet-dot ${cart.effective_diet === "nonveg" ? "nonveg" : cart.effective_diet === "egg" ? "egg" : ""}`}
                aria-hidden
              />
              {dietLabel}
            </dd>
          </div>
          <div>
            <dt>Excluded allergens</dt>
            <dd>
              {cart.effective_allergens.length
                ? cart.effective_allergens.map(label).join(", ")
                : "None saved"}
            </dd>
          </div>
          <div>
            <dt>Spending limit</dt>
            <dd className="num">
              {money(cart.effective_budget_paise)}
              <span
                className={`cat-budget-rem${overBudget ? " is-over" : nearBudget ? " is-near" : ""}`}
              >
                {overBudget
                  ? ` · ${money(Math.abs(budgetLeft))} over`
                  : ` · ${money(budgetLeft)} left`}
              </span>
            </dd>
          </div>
          {cart.restaurant_name && (
            <div>
              <dt>Active basket</dt>
              <dd>{cart.restaurant_name}</dd>
            </div>
          )}
        </dl>
      </header>

      {/* B. Search, Sort & Filter Controls */}
      <form
        ref={formRef}
        className="stack filters cat-filters"
        onSubmit={(e) => e.preventDefault()}
        onChange={(e) => applyForm(e.currentTarget)}
        onReset={() => {
          set(id ? "availability=all" : "");
          go(1);
        }}
      >
        <div className="cat-search-bar">
          <div className="cat-search-field">
            <Search size={17} strokeWidth={2} aria-hidden />
            <input
              type="search"
              aria-label="Search food"
              name="q"
              placeholder={
                id ? "Search dishes on this menu" : "Search restaurants or dishes"
              }
              maxLength={120}
            />
          </div>
          <div className="cat-sort-wrap">
            <select name="sort" aria-label="Sort">
              <option value="">Top rated</option>
              {!id && <option value="for-you">Recommended for you</option>}
              <option value="fastest">Fastest</option>
              <option value="price">Lowest price</option>
            </select>
          </div>
        </div>

        {!id && cuisines.length > 0 && (
          <div className="cat-cuisine-rail" role="group" aria-label="Quick cuisine filter">
            <button
              type="button"
              className={`cat-cuisine-tab${selectedCuisine === "" ? " is-active" : ""}`}
              aria-pressed={selectedCuisine === ""}
              onClick={() => pickCuisine("")}
            >
              All cuisines
            </button>
            {cuisines.map((c) => (
              <button
                type="button"
                key={c}
                className={`cat-cuisine-tab${selectedCuisine === c ? " is-active" : ""}`}
                aria-pressed={selectedCuisine === c}
                onClick={() => pickCuisine(c)}
              >
                {c}
              </button>
            ))}
          </div>
        )}

        <details className="cat-filter-panel">
          <summary>
            <SlidersHorizontal size={16} strokeWidth={2} aria-hidden />
            <span>Filters</span>
            {extraFilterCount > 0 && (
              <span className="cat-filter-count num">{extraFilterCount}</span>
            )}
          </summary>

          <div className="cat-filter-body">
            <div className="cat-filter-section">
              <p className="cat-filter-label">Kitchen &amp; diet</p>
              <div className="cat-filter-grid">
                <label>
                  Cuisine
                  <select name="cuisine">
                    <option value="">All cuisines</option>
                    {cuisines.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </label>
                <Diet optional />
                <label>
                  Availability
                  <select name="availability" defaultValue={id ? "all" : ""}>
                    <option value="">Open now</option>
                    <option value="all">Include closed</option>
                  </select>
                </label>
              </div>
              <label className="row cat-jain-check">
                <input type="checkbox" name="jain_friendly" value="true" />
                Jain friendly
              </label>
            </div>

            <div className="cat-filter-section">
              <p className="cat-filter-label">Price, ratings &amp; spice</p>
              <div className="cat-filter-grid">
                {[
                  ["max_price", "Max price ₹"],
                  ["max_total", "Max total ₹"],
                  ["max_eta", "Max ETA (min)"],
                  ["min_restaurant_rating", "Restaurant rating"],
                  ["min_dish_rating", "Dish rating"],
                  ["min_spice", "Min spice"],
                  ["max_spice", "Max spice"],
                ].map(([name, title]) => (
                  <label key={name}>
                    {title}
                    <input
                      name={name}
                      type="number"
                      min={/spice|rating/.test(name) ? 0 : 1}
                      max={/spice|rating/.test(name) ? 5 : undefined}
                      step={name.includes("rating") ? 0.1 : 1}
                    />
                  </label>
                ))}
              </div>
            </div>

            <div className="cat-filter-section">
              <Tags />
            </div>
          </div>
        </details>

        <div className="cat-filter-status">
          <small>
            {activeParams
              .map(([k, v]) => label(k) + " · " + v)
              .join(" / ") || "No extra filters"}
          </small>
          <button type="reset" className="cat-reset-btn">
            Reset filters
          </button>
        </div>
      </form>

      {/* C. Results Ledger */}
      {error ? (
        <div className="cat-alert" role="alert">
          <p>{error}</p>
          <button className="outline" onClick={() => refresh(retry + 1)}>
            Retry
          </button>
        </div>
      ) : !data ? (
        <div className="cat-loading">
          <Loader />
        </div>
      ) : !data.items.length ? (
        <div className="cat-empty">
          <Empty>
            {venue && !venue.available ? "Closed now. " : ""}No compatible
            results. Try adjusting browsing filters.
          </Empty>
        </div>
      ) : (
        <div className="cat-results-wrap">
          <div className="cat-results-head">
            <h2 className="num">
              {data.total} {id ? "dishes" : "restaurants"}
            </h2>
            <span className="num">
              Page {page} of {totalPages}
            </span>
          </div>

          <div className={`cards ${id ? "cat-menu-list" : "cat-discover-grid"}`}>
            {data.items.map((x) => {
              const r = "restaurant" in x ? x.restaurant : venue!,
                d = "dish" in x ? x.dish : x;
              return (
                <div className="panel cat-entry" key={d.id}>
                  {!id && (
                    <a
                      className="venue cat-venue"
                      href={"/restaurants/" + encodeURIComponent(r.id)}
                    >
                      <span className="cat-monogram" aria-hidden>
                        {initials(r.name)}
                      </span>
                      <div className="cat-venue-copy">
                        <h3>{r.name}</h3>
                        <small className="cat-venue-sub">
                          <span>{r.cuisine}</span>
                          <span className="num">★ {r.rating}</span>
                          <span
                            className={`cat-dot-state${r.available ? " is-open" : " is-closed"}`}
                          >
                            {r.available ? "Open" : "Closed"}
                          </span>
                        </small>
                      </div>
                      <ArrowUpRight
                        className="cat-venue-arrow"
                        size={16}
                        strokeWidth={1.8}
                        aria-hidden
                      />
                    </a>
                  )}
                  <Food
                    cart={cart}
                    change={change}
                    active={r.available && d.eligible}
                    showVenue={false}
                    reasons={d.reasons}
                    d={{
                      ...d,
                      dish_id: d.id,
                      recommendation_reason:
                        "dish" in x ? x.recommendation_reason : null,
                      restaurant: r.name,
                      restaurant_id: r.id,
                      price_paise: d.price.unit_paise,
                      eta_minutes: d.delivery.eta_minutes,
                      diet: d.veg_type,
                      spice: d.spice_level,
                    }}
                  />
                </div>
              );
            })}
          </div>

          <Pager
            page={page}
            next={page * data.page_size < data.total}
            set={go}
          />
        </div>
      )}
    </section>
  );
}
