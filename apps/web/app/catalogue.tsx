"use client";
import { useEffect, useState } from "react";
import { Star, Clock, Utensils, SlidersHorizontal } from "lucide-react";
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
export function Food({
  d,
  cart,
  change,
  reasons = [],
  active = true,
}: {
  d: Card;
  cart: Cart;
  change: Change;
  reasons?: string[];
  active?: boolean;
}) {
  const line = cart.items.find((l) => l.dish_id === d.dish_id);
  const dotClass =
    d.diet === "nonveg" ? "nonveg" : d.diet === "egg" ? "egg" : "";
  const allergenKnown = Boolean(d.allergens_known && d.allergens);
  return (
    <article className="food stack">
      <div className="between">
        <strong className="food-title">{d.name}</strong>
        <b className="num">{money(d.price_paise)}</b>
      </div>
      <div className="food-meta">
        <span>
          <i className={`diet-dot ${dotClass}`} aria-hidden />
          {Object.hasOwn(diets, d.diet) ? diets[d.diet] : "Diet unknown"}
          {d.jain_friendly ? " · Jain" : ""}
        </span>
        <span className="num">Spice {d.spice ?? "unknown"}/5</span>
        <span className="num">
          <Star /> {d.rating}
        </span>
        <span className="num">
          <Clock /> ~{d.eta_minutes} min
        </span>
      </div>
      <small className={allergenKnown ? "food-allergens" : "food-allergens unknown"}>
        {allergenKnown
          ? "Listed allergens · " +
            (d.allergens!.map(label).join(", ") || "none listed")
          : "Allergen details unknown"}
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
        <a
          href={"/restaurants/" + encodeURIComponent(d.restaurant_id)}
          className="textlink"
        >
          {d.restaurant} ↗
        </a>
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
  return (
    <section className="stack">
      <div>
        <span className="eyebrow">{id ? "Restaurant menu" : "Discover"}</span>
        <h1>{id ? venue?.name || "Menu" : "Explore food"}</h1>
      </div>
      {venue && (
        <p>
          {venue.cuisine} · ★ {venue.rating} ·{" "}
          {venue.available ? "Open" : "Closed"} ·{" "}
          {venue.opening_time.slice(0, 5)}–{venue.closing_time.slice(0, 5)} IST
        </p>
      )}
      <p>
        Saved and basket restrictions always apply. Delivery times are
        simulated.
      </p>
      <form
        className="stack filters"
        onSubmit={(e) => e.preventDefault()}
        onChange={(e) => {
          const params = new URLSearchParams();
          new FormData(e.currentTarget).forEach((v, k) => {
            if (k === "sort" && v === "for-you")
              params.set("personalized", "true");
            else if (String(v).trim()) params.append(k, String(v).trim());
          });
          set(params.toString());
          go(1);
        }}
        onReset={() => {
          set(id ? "availability=all" : "");
          go(1);
        }}
      >
        <div className="row wrap">
          <input
            type="search"
            aria-label="Search food"
            name="q"
            placeholder="Find food"
            maxLength={120}
          />
          <select name="sort" aria-label="Sort">
            <option value="">Top rated</option>
            {!id && <option value="for-you">Recommended for you</option>}
            <option value="fastest">Fastest</option>
            <option value="price">Lowest price</option>
          </select>
        </div>
        <details>
          <summary>
            <SlidersHorizontal size={18} /> Filters
          </summary>
          <div className="grid2">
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
            {[
              ["max_price", "Max price ₹"],
              ["max_total", "Max total ₹"],
              ["min_restaurant_rating", "Restaurant rating"],
              ["min_dish_rating", "Dish rating"],
              ["min_spice", "Min spice"],
              ["max_spice", "Max spice"],
              ["max_eta", "Max ETA (min)"],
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
          <label className="row">
            <input type="checkbox" name="jain_friendly" value="true" />
            Jain friendly
          </label>
          <Tags />
        </details>
        <div className="between">
          <small>
            {Array.from(new URLSearchParams(query))
              .map(([k, v]) => label(k) + " · " + v)
              .join(" / ") || "No extra filters"}
          </small>
          <button type="reset">Reset filters</button>
        </div>
      </form>
      {error ? (
        <p role="alert">
          {error} <button onClick={() => refresh(retry + 1)}>Retry</button>
        </p>
      ) : !data ? (
        <Loader />
      ) : !data.items.length ? (
        <Empty>
          {venue && !venue.available ? "Closed now. " : ""}No compatible
          results. Try adjusting browsing filters.
        </Empty>
      ) : (
        <>
          <h2>
            {data.total} {id ? "dishes" : "restaurants"}
          </h2>
          <div className="cards">
            {data.items.map((x) => {
              const r = "restaurant" in x ? x.restaurant : venue!,
                d = "dish" in x ? x.dish : x;
              return (
                <div className="panel" key={d.id}>
                  {!id && (
                    <a
                      className="venue"
                      href={"/restaurants/" + encodeURIComponent(r.id)}
                    >
                      <Utensils />
                      <div>
                        <h3>{r.name}</h3>
                        <small>
                          {r.cuisine} · ★ {r.rating} ·{" "}
                          {r.available ? "Open" : "Closed"}
                        </small>
                      </div>
                    </a>
                  )}
                  <Food
                    cart={cart}
                    change={change}
                    active={r.available && d.eligible}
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
        </>
      )}
    </section>
  );
}
