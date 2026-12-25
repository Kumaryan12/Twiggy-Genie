"use client";
import { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { ArrowLeft, Eye, EyeOff, ShieldCheck } from "lucide-react";
import editorialSpread from "../public/images/editorial-spread.jpg";
import { type Profile, api, explain } from "./api";
import { Tags, Diet, Dialog } from "./ui";
import { Brand, Mark } from "./brand";

function profileData(f: FormData) {
  return {
    full_name: f.get("full_name") || null,
    address: f.get("address") || null,
    city: f.get("city"),
    diet: f.get("diet"),
    budget: Number(f.get("budget")),
    allergens: f.getAll("exclude_allergens"),
  };
}

function PasswordField({ signup }: { signup: boolean }) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="acct-pw-label">
      <label htmlFor="auth-password">
        Password
        {signup && (
          <small className="acct-hint"> · 15 characters minimum</small>
        )}
      </label>
      <div className="acct-pw-wrap">
        <input
          id="auth-password"
          name="password"
          type={visible ? "text" : "password"}
          autoComplete={signup ? "new-password" : "current-password"}
          minLength={signup ? 15 : 1}
          maxLength={128}
          required
        />
        <button
          type="button"
          className="acct-pw-toggle"
          aria-label={visible ? "Hide characters" : "Reveal characters"}
          title={visible ? "Hide password" : "Show password"}
          aria-pressed={visible}
          onClick={() => setVisible((v) => !v)}
        >
          {visible ? (
            <EyeOff size={17} strokeWidth={1.9} aria-hidden />
          ) : (
            <Eye size={17} strokeWidth={1.9} aria-hidden />
          )}
        </button>
      </div>
    </div>
  );
}

function ProfileFields({
  profile: p,
  sectioned = false,
}: {
  profile?: Profile;
  sectioned?: boolean;
}) {
  const details = (
    <div className="acct-field-grid">
      <label>
        Name
        <input
          name="full_name"
          autoComplete="name"
          maxLength={120}
          placeholder="Your name"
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
      <label className="acct-span-2">
        Delivery address
        <input
          name="address"
          maxLength={500}
          autoComplete="street-address"
          placeholder="Street, area, landmark (simulated)"
          defaultValue={p?.address || ""}
        />
      </label>
    </div>
  );

  const restrictions = (
    <div className="acct-restrictions">
      <div className="acct-field-grid">
        <Diet value={p?.diet} />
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
      </div>
      <div className="acct-allergens-block">
        <Tags values={p?.allergens} />
        <small className="acct-meta-note">
          Excluded allergens apply across searches, basket updates, and group
          checks. Missing allergen tags stay surfaced openly—never assumed safe.
        </small>
      </div>
    </div>
  );

  if (!sectioned) {
    return (
      <div className="stack">
        {details}
        {restrictions}
      </div>
    );
  }

  return (
    <>
      <section className="acct-band" aria-labelledby="acct-profile-head">
        <div className="acct-band-head">
          <h2 id="acct-profile-head">Delivery profile</h2>
          <p>Used for city catalogue filtering and simulated order previews.</p>
        </div>
        {details}
      </section>

      <section className="acct-band" aria-labelledby="acct-rules-head">
        <div className="acct-band-head">
          <h2 id="acct-rules-head">Diet, allergens &amp; spending limit</h2>
          <p>
            Saved rules remain binding on every check until you explicitly
            confirm an update.
          </p>
        </div>
        {restrictions}
      </section>
    </>
  );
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
    <section className="acct-settings">
      <header className="acct-page-head">
        <span className="acct-kicker">Account &amp; rules</span>
        <h1>Preferences</h1>
        <p>
          Changes apply to future checks. Review your basket and request a fresh
          preview after saving.
        </p>
      </header>

      <PurchasePreferences session={session} />

      <form
        method="post"
        className="acct-settings-form"
        onSubmit={(e) => {
          e.preventDefault();
          set(profileData(new FormData(e.currentTarget)));
        }}
      >
        <ProfileFields profile={p} sectioned />
        <div className="acct-submit-bar">
          <small>
            You will be asked to confirm restriction changes before saving.
          </small>
          <button className="btn">Save changes</button>
        </div>
      </form>

      {patch && (
        <Dialog title="Update saved restrictions?" close={() => set(null)}>
          <p>
            Check your diet and all excluded allergens before confirming.
            Changing these can make a basket or approval invalid.
          </p>
          <div className="approval-actions">
            <button
              type="button"
              className="outline"
              onClick={() => set(null)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                save(patch);
                set(null);
              }}
            >
              Confirm profile update
            </button>
          </div>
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
    <section className="acct-band" aria-labelledby="purchase-settings">
      <div className="acct-band-head">
        <h2 id="purchase-settings">Purchase-history personalization</h2>
        <p>
          Use delivered meals to rank eligible recommendations. You can turn this
          off at any time. Your order history stays available.
        </p>
      </div>
      {history && (
        <div className="acct-pref-control">
          <label className="acct-check-row">
            <input
              type="checkbox"
              checked={history.enabled}
              disabled={pending}
              onChange={(e) => void change(e.currentTarget.checked)}
            />
            <span>Use delivered purchases for recommendations</span>
          </label>
          {history.enabled &&
            (history.eligible_order_count < 2 ? (
              <p role="status" className="acct-status-note">
                Personalized ranking starts after two delivered meals. For now,
                recommendations use the regular ranking.
              </p>
            ) : (
              <p role="status" className="acct-status-note">
                Based on {history.eligible_order_count} delivered meals.{" "}
                {history.favourite_cuisines.length > 0 &&
                  "Cuisines from those restaurants: " +
                    history.favourite_cuisines.join(", ") +
                    "."}
              </p>
            ))}
        </div>
      )}
      {error && (
        <p role="alert" className="warn">
          {error}
        </p>
      )}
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
    setError("");
    try {
      await api(path, "", data);
      location.assign(destination);
    } catch (e) {
      setError(explain(e));
      setBusy(false);
    }
  }
  return (
    <div className="auth-shell">
      <aside className="auth-visual" aria-label="Twiggy Genie editorial image">
        <Image
          src={editorialSpread}
          alt="Traditional Indian thali meal with flatbread, rice, and curries served on a dark wooden table"
          priority
          sizes="(max-width: 900px) 0px, 44vw"
          className="auth-visual-img"
        />
        <div className="auth-visual-scrim" aria-hidden />
        <div className="auth-visual-top">
          <Link className="auth-visual-wordmark" href="/">
            <Mark />
            <span>Twiggy Genie</span>
          </Link>
        </div>
        <div className="auth-visual-bottom">
          <p className="auth-visual-quote">
            Every preference saved once, checked on every meal.
          </p>
          <p className="auth-visual-meta">
            Simulated ordering environment · Editorial photograph via Pexels
            (Eyes2Soul / George Mathew).
          </p>
        </div>
      </aside>

      <div className="auth-main">
        <div className="auth-topbar">
          <div className="auth-mobile-brand">
            <Brand />
          </div>
          <Link className="acct-back-link" href="/">
            <ArrowLeft size={14} strokeWidth={2} aria-hidden />
            Back home
          </Link>
        </div>

        <main className={`auth-form-wrap${signup ? " is-wide" : ""}`}>
          <span className="acct-kicker">
            {signup ? "New account" : "Twiggy Genie"}
          </span>
          <h1 className="auth-heading">
            {signup ? "Create account" : "Welcome back"}
          </h1>
          <p className="auth-lead">
            {signup
              ? "Save your city, diet, allergen exclusions, and spending limit once. Every recommendation and basket check enforces them."
              : "Sign in to your HttpOnly session to continue ordering, manage groups, or review preferences."}
          </p>

          {expired && (
            <p role="alert" className="warn auth-banner">
              Session ended. Sign in again.
            </p>
          )}

          <form
            method="post"
            className="auth-form stack"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              enter(signup ? "/auth/signup" : "/auth/login", {
                email: f.get("email"),
                password: f.get("password"),
                ...(signup ? profileData(f) : {}),
              });
            }}
          >
            <label>
              Email
              <input
                name="email"
                autoComplete="email"
                type="email"
                placeholder="you@example.com"
                required
              />
            </label>
            <PasswordField signup={signup} />
            {signup && (
              <div className="auth-signup-fields">
                <ProfileFields />
              </div>
            )}
            {error && (
              <p role="alert" className="warn">
                {error}
              </p>
            )}
            <button disabled={busy} className="btn auth-submit">
              {busy
                ? signup
                  ? "Creating account…"
                  : "Signing in…"
                : signup
                  ? "Create account"
                  : "Log in"}
            </button>
          </form>

          <p className="auth-switch">
            <Link className="textlink" href={signup ? "/login" : "/signup"}>
              {signup
                ? "Already registered? Log in"
                : "New here? Create an account"}
            </Link>
          </p>

          {!signup && (
            <section className="auth-eval" aria-label="Evaluation mode">
              <div className="auth-eval-head">
                <ShieldCheck size={16} strokeWidth={2} aria-hidden />
                <strong>Evaluation mode</strong>
              </div>
              <p>
                Fresh demo account · Bengaluru · Vegetarian · Excludes peanut ·
                ₹5,000 limit. Signing out loses access.
              </p>
              <button
                type="button"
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
                {busy ? "Starting…" : "Start evaluation"}
              </button>
            </section>
          )}
        </main>
      </div>
    </div>
  );
}
