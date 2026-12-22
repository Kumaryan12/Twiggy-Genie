"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { type Profile, api, explain } from "./api";
import { Tags, Diet, Dialog } from "./ui";
import { Header } from "./brand";
function Fields({ profile: p }: { profile?: Profile }) {
  return (
    <>
      <label>
        Name
        <input
          name="full_name"
          autoComplete="name"
          maxLength={120}
          defaultValue={p?.full_name || ""}
        />
      </label>
      <label>
        City
        <input
          name="city"
          maxLength={120}
          required
          defaultValue={p?.city || "Bengaluru"}
        />
      </label>
      <label>
        Delivery address
        <input
          name="address"
          maxLength={500}
          autoComplete="street-address"
          defaultValue={p?.address || ""}
        />
      </label>
      <Diet value={p?.diet} />
      <Tags values={p?.allergens} />
      <label>
        Saved spending limit (₹)
        <input
          name="budget"
          type="number"
          min="1"
          max="21474836"
          required
          defaultValue={p?.budget ?? 500}
        />
      </label>
    </>
  );
}
function profile(f: FormData) {
  return {
    full_name: f.get("full_name") || null,
    address: f.get("address") || null,
    city: f.get("city"),
    diet: f.get("diet"),
    budget: Number(f.get("budget")),
    allergens: f.getAll("exclude_allergens"),
  };
}
export function Settings({
  p,
  session,
  save,
}: {
  p: Profile;
  session: string;
  save: (x: object) => void;
}) {
  const [patch, set] = useState<object | null>(null);
  return (
    <section className="narrow stack">
      <h1>Preferences</h1>
      <PurchasePreferences session={session} />
      <p>
        Changes apply to future checks. Review your basket and request a fresh
        preview after saving.
      </p>
      <form
        method="post"
        className="panel stack"
        onSubmit={(e) => {
          e.preventDefault();
          set(profile(new FormData(e.currentTarget)));
        }}
      >
        <Fields profile={p} />
        <button className="btn">Save changes</button>
      </form>
      {patch && (
        <Dialog title="Update saved restrictions?" close={() => set(null)}>
          <p>
            Check your diet and all excluded allergens before confirming.
            Changing these can make a basket or approval invalid.
          </p>
          <button
            className="btn"
            onClick={() => {
              save(patch);
              set(null);
            }}
          >
            Confirm profile update
          </button>
        </Dialog>
      )}
    </section>
  );
}
type PurchaseHistory = {
  enabled: boolean;
  eligible_order_count: number;
  frequent_dishes: string[];
  favourite_cuisines: string[];
};

function PurchasePreferences({ session }: { session: string }) {
  const [history, setHistory] = useState<PurchaseHistory>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    api<PurchaseHistory>("/preferences", session)
      .then((data) => {
        if (current) setHistory(data);
      })
      .catch(() => {
        if (current) setError("Could not load purchase personalization.");
      });
    return () => {
      current = false;
    };
  }, [session]);

  async function change(enabled: boolean) {
    setPending(true);
    setError("");
    try {
      await api("/preferences", session, { enabled }, "PATCH");
      setHistory(await api<PurchaseHistory>("/preferences", session));
    } catch {
      setError(
        "Could not refresh personalization. Reload to check your setting.",
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="panel stack" aria-labelledby="purchase-settings">
      <h2 id="purchase-settings">Purchase-history personalization</h2>
      <p>
        Use delivered meals to rank eligible recommendations. You can turn this
        off at any time. Your order history stays available.
      </p>
      {history && (
        <>
          <label>
            <input
              type="checkbox"
              checked={history.enabled}
              disabled={pending}
              onChange={(e) => void change(e.currentTarget.checked)}
            />
            Use delivered purchases for recommendations
          </label>
          {history.enabled &&
            (history.eligible_order_count < 2 ? (
              <p role="status">
                Personalized ranking starts after two delivered meals. For now,
                recommendations use the regular ranking.
              </p>
            ) : (
              <p role="status">
                Based on {history.eligible_order_count} delivered meals.{" "}
                {history.favourite_cuisines.length > 0 &&
                  "Cuisines from those restaurants: " +
                    history.favourite_cuisines.join(", ") +
                    "."}
              </p>
            ))}
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

export function Auth({
  signup = false,
  expired = false,
  destination = "/genie",
}: {
  signup?: boolean;
  expired?: boolean;
  destination?: string;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function enter(path: string, data: object) {
    if (busy) return;
    setBusy(true);
    try {
      await api(path, "", data);
      location.assign(destination);
    } catch (e) {
      setError(explain(e));
      setBusy(false);
    }
  }
  return (
    <div className="landing">
      <Header />
      <main className="narrow panel stack auth">
        <span className="eyebrow">Twiggy Genie</span>
        <h1>{signup ? "Create account" : "Welcome back"}</h1>
        {expired && <p role="alert">Session ended. Sign in again.</p>}
        <form
          method="post"
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            enter(signup ? "/auth/signup" : "/auth/login", {
              email: f.get("email"),
              password: f.get("password"),
              ...(signup ? profile(f) : {}),
            });
          }}
        >
          <label>
            Email
            <input name="email" autoComplete="email" type="email" required />
          </label>
          <label>
            Password{signup && " · 15 characters minimum"}
            <input
              name="password"
              type="password"
              autoComplete={signup ? "new-password" : "current-password"}
              minLength={signup ? 15 : 1}
              maxLength={128}
              required
            />
          </label>
          {signup && <Fields />}
          {error && <p role="alert">{error}</p>}
          <button disabled={busy} className="btn">
            {signup ? "Create account" : "Log in"}
          </button>
        </form>
        <Link className="textlink" href={signup ? "/login" : "/signup"}>
          {signup
            ? "Already registered? Log in"
            : "New here? Create an account"}
        </Link>
        {!signup && (
          <div className="note stack">
            <strong>Evaluation mode</strong>
            <small>
              Fresh demo account · Bengaluru · Vegetarian · Excludes peanut ·
              ₹5,000 limit. Signing out loses access.
            </small>
            <button
              className="outline"
              disabled={busy}
              onClick={() =>
                enter("/eval/token", {
                  diet: "veg",
                  allergens: ["peanut"],
                  budget: 5000,
                  city: "Bengaluru",
                })
              }
            >
              Start evaluation
            </button>
          </div>
        )}
      </main>
    </div>
  );
}
