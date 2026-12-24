import Image from "next/image";
import Link from "next/link";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  Compass,
  ShieldCheck,
  UtensilsCrossed,
  Wallet,
} from "lucide-react";
import heroThali from "../public/images/hero-thali.jpg";
import editorialSpread from "../public/images/editorial-spread.jpg";
import { Brand, Mark } from "./brand";
import Status from "./status";

const capabilities = [
  {
    icon: Compass,
    title: "Personalised recommendations",
    body: "Time-of-day and weather-aware suggestions ranked only from eligible dishes. Opt in to include patterns from your own delivered receipts.",
  },
  {
    icon: UtensilsCrossed,
    title: "Diet & allergen exclusions",
    body: "Vegetarian, Jain, eggetarian, and nonvegetarian rules applied alongside listed allergens. Missing allergen data is surfaced openly—never guessed safe.",
  },
  {
    icon: Wallet,
    title: "Budget-aware ordering",
    body: "Your saved spending limit and any tighter session cap stay visible as the basket updates, including simulated delivery and fees.",
  },
  {
    icon: ShieldCheck,
    title: "Order review & approval",
    body: "Nothing is placed from a chat reply. Every order requires a live review and separate approval click, with a second check on high-value totals.",
  },
];

const steps = [
  {
    num: "01",
    title: "Tell Genie what you want",
    body: "Ask naturally in English or Hinglish, dictate with your browser microphone, or start directly from Explore or a shared group order.",
  },
  {
    num: "02",
    title: "Discover suitable dishes",
    body: "Genie filters the supplied city catalogue against your diet, allergens, spice range, ETA, and spending limit before presenting options.",
  },
  {
    num: "03",
    title: "Review and approve",
    body: "Inspect the restaurant, line items, fees, and expiry timestamp. Place the simulated order with an explicit click, then follow live status updates.",
  },
];

const controls = [
  {
    label: "Dietary constraints",
    detail:
      "Shared backend validation runs on every search, basket change, group contribution, and checkout attempt—not only inside model prompts.",
  },
  {
    label: "Spending limits",
    detail:
      "Saved profile caps remain binding across standalone and group orders. Temporary session limits can only tighten unless you approve an update.",
  },
  {
    label: "Privacy & separation",
    detail:
      "Browser tokens remain in HttpOnly sessions. Group participants see eligibility status without revealing each other’s specific diets or allergens.",
  },
  {
    label: "Independent approval",
    detail:
      "Confirming a simulated order requires a separate user action against the live basket total and version. High-value orders require a second decision.",
  },
];

const footerLinks = [
  { href: "/genie", label: "Genie" },
  { href: "/explore", label: "Explore" },
  { href: "/groups", label: "Groups" },
  { href: "/orders", label: "Orders" },
  { href: "/settings", label: "Settings" },
  { href: "/developers", label: "Developers" },
  { href: "/login", label: "Log in" },
];

export default function Home() {
  return (
    <div className="lp-page">
      <header className="lp-header">
        <div className="lp-container lp-nav">
          <Brand />
          <nav aria-label="Primary navigation">
            <Link href="/explore">Explore</Link>
            <a className="lp-nav-optional" href="#how-it-works">
              How it works
            </a>
            <Link href="/developers">Developers</Link>
            <Link className="lp-nav-login" href="/login">
              Log in
            </Link>
          </nav>
        </div>
      </header>

      <main>
        {/* B. Asymmetrical Editorial Hero */}
        <section className="lp-hero-band" aria-labelledby="hero-heading">
          <div className="lp-container">
            <div className="lp-masthead">
              <span>Editorial Food Commerce · English &amp; Hinglish</span>
              <span>Simulated Ordering Environment</span>
            </div>

            <div className="lp-hero-grid">
              <div className="lp-hero-copy">
                <p className="lp-kicker">Twiggy Genie</p>
                <h1 id="hero-heading">
                  <em>Dinner, decided</em>
                  <span>with every limit respected.</span>
                </h1>
                <p className="lp-hero-lead">
                  Tell Genie what you feel like eating, what you need to avoid,
                  and what you want to spend. Browse eligible dishes, order
                  alone or with a group, and approve every order yourself.
                </p>

                <div className="lp-hero-actions">
                  <Link className="lp-cta" href="/genie">
                    Start ordering <ArrowRight size={17} strokeWidth={2} />
                  </Link>
                  <Link className="lp-link-quiet" href="/explore">
                    Explore catalogue <ArrowUpRight size={15} strokeWidth={2} />
                  </Link>
                </div>

                <dl className="lp-hero-notes">
                  <div>
                    <dt>Languages</dt>
                    <dd>English &amp; Hinglish</dd>
                  </div>
                  <div>
                    <dt>Guardrails</dt>
                    <dd>Diet, allergen &amp; cap checks</dd>
                  </div>
                  <div>
                    <dt>Checkout</dt>
                    <dd>Explicit human approval</dd>
                  </div>
                </dl>
              </div>

              <figure className="lp-hero-figure">
                <div className="lp-photo-frame lp-photo-tall">
                  <Image
                    src={heroThali}
                    alt="Overhead view of a vegetarian Indian thali with flatbread, curries, basmati rice, papad, raita, pickle, and gulab jamun on a warm wooden table"
                    priority
                    sizes="(max-width: 900px) 92vw, 38vw"
                    className="lp-photo"
                  />
                </div>
                <figcaption>
                  Editorial photograph · Vegetarian thali by Gursher Gill via
                  Pexels. Not a catalogue listing.
                </figcaption>
              </figure>
            </div>
          </div>
        </section>

        {/* C. Product Introduction */}
        <section className="lp-band lp-band-tinted" aria-labelledby="intro-heading">
          <div className="lp-container lp-split-intro">
            <div className="lp-section-lead">
              <p className="lp-kicker">The product</p>
              <h2 id="intro-heading">
                Built around the rules you actually eat by.
              </h2>
              <p>
                Most assistants optimize for the fastest reply. Twiggy Genie
                checks dietary fit, allergen clarity, and budget before
                suggesting a single dish.
              </p>
            </div>

            <div className="lp-cap-grid">
              {capabilities.map(({ icon: Icon, title, body }) => (
                <article className="lp-cap-item" key={title}>
                  <Icon size={18} strokeWidth={1.8} aria-hidden />
                  <h3>{title}</h3>
                  <p>{body}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* D. How It Works */}
        <section
          id="how-it-works"
          className="lp-band"
          aria-labelledby="steps-heading"
        >
          <div className="lp-container">
            <div className="lp-section-head">
              <p className="lp-kicker">How it works</p>
              <h2 id="steps-heading">
                Three calm steps from craving to confirmation.
              </h2>
            </div>

            <ol className="lp-steps-grid">
              {steps.map((step) => (
                <li className="lp-step-item" key={step.num}>
                  <span className="lp-step-num" aria-hidden>
                    {step.num}
                  </span>
                  <h3>{step.title}</h3>
                  <p>{step.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* E. Honest Product Showcase */}
        <section
          className="lp-band lp-band-tinted"
          aria-labelledby="showcase-heading"
        >
          <div className="lp-container lp-showcase-grid">
            <div className="lp-showcase-copy">
              <p className="lp-kicker">Inside the workspace</p>
              <h2 id="showcase-heading">
                A conversation grounded in live policy, not guesswork.
              </h2>
              <p>
                Every reply shows the eligible options that passed your active
                filters, surfaces unknown allergen tags openly, and keeps your
                basket total beside the thread—whether you are ordering solo or
                coordinating a shared group session.
              </p>

              <figure className="lp-spread-figure">
                <div className="lp-photo-frame lp-photo-wide">
                  <Image
                    src={editorialSpread}
                    alt="Warm close-up of a traditional Indian thali meal with flatbread, rice, and curries served in metal bowls on dark wood"
                    sizes="(max-width: 900px) 92vw, 44vw"
                    className="lp-photo"
                  />
                </div>
                <figcaption>
                  Editorial photograph · Indian thali via Pexels (Eyes2Soul /
                  George Mathew).
                </figcaption>
              </figure>
            </div>

            <div className="lp-preview-column">
              <div
                className="lp-workflow"
                aria-label="Representative workflow diagram of a Genie turn and review step"
              >
                <div className="lp-workflow-bar">
                  <span>Workflow preview</span>
                  <span>Representative sample</span>
                </div>

                <div className="lp-wf-prompt">
                  <span className="lp-wf-label">You ask</span>
                  <p>
                    “Kuch light vegetarian dinner dikhao, peanut-free and under
                    my limit.”
                  </p>
                </div>

                <div className="lp-wf-checks">
                  <span className="lp-wf-label">Shared checks applied</span>
                  <ul>
                    <li>
                      <Check size={14} strokeWidth={2.4} aria-hidden />
                      <span>Active diet &amp; excluded allergens enforced</span>
                    </li>
                    <li>
                      <Check size={14} strokeWidth={2.4} aria-hidden />
                      <span>Unknown allergen tags surfaced explicitly</span>
                    </li>
                    <li>
                      <Check size={14} strokeWidth={2.4} aria-hidden />
                      <span>Delivery, fees &amp; spending cap verified</span>
                    </li>
                  </ul>
                </div>

                <div className="lp-wf-review">
                  <div className="lp-wf-review-head">
                    <strong>Order review</strong>
                    <span className="lp-wf-tag">Simulated</span>
                  </div>
                  <div className="lp-wf-line">
                    <span>Selected restaurant &amp; eligible dishes</span>
                    <span className="num">Live total</span>
                  </div>
                  <div className="lp-wf-line lp-wf-line-muted">
                    <span>Expires automatically before stale confirmation</span>
                    <span>Version-bound</span>
                  </div>
                  <div className="lp-wf-actions" aria-hidden>
                    <span className="lp-wf-btn">Reject</span>
                    <span className="lp-wf-btn lp-wf-btn-primary">Approve</span>
                  </div>
                </div>
              </div>

              <div className="lp-showcase-foot">
                <p>
                  Includes shared group ordering with unguessable invite links,
                  participant restriction checks, and live SSE order tracking.
                </p>
                <Link className="lp-link-quiet" href="/genie">
                  Open Genie workspace{" "}
                  <ArrowRight size={15} strokeWidth={2} />
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* F. Trust & Control */}
        <section className="lp-band" aria-labelledby="trust-heading">
          <div className="lp-container lp-trust-grid">
            <div className="lp-section-lead">
              <p className="lp-kicker">Trust &amp; control</p>
              <h2 id="trust-heading">
                Guardrails live in code, never just in prose.
              </h2>
              <p>
                Natural-language messages and tool responses can suggest an
                option—they can never override your saved rules or approve a
                checkout.
              </p>
            </div>

            <dl className="lp-control-list">
              {controls.map((item) => (
                <div className="lp-control-row" key={item.label}>
                  <dt>{item.label}</dt>
                  <dd>{item.detail}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        {/* G. Developer / MCP Section */}
        <section className="lp-dev-band" aria-labelledby="dev-heading">
          <div className="lp-container lp-dev-grid">
            <div className="lp-dev-copy">
              <p className="lp-dev-kicker">For developers</p>
              <h2 id="dev-heading">
                Connect your own assistant over authenticated MCP.
              </h2>
              <p>
                Twiggy Genie exposes a Streamable HTTP endpoint at{" "}
                <code>/mcp</code> with 16 typed, static-schema tools covering
                discovery, basket edits, and simulated order tracking. Placement
                remains behind independent human approval.
              </p>
              <Link className="lp-dev-link" href="/developers">
                Read developer documentation{" "}
                <ArrowUpRight size={16} strokeWidth={2} />
              </Link>
            </div>

            <div className="lp-dev-spec" aria-label="MCP endpoint summary">
              <div className="lp-dev-spec-row">
                <span>Endpoint</span>
                <code>/mcp</code>
              </div>
              <div className="lp-dev-spec-row">
                <span>Transport</span>
                <code>Streamable HTTP</code>
              </div>
              <div className="lp-dev-spec-row">
                <span>Tool contracts</span>
                <code className="num">16 typed tools</code>
              </div>
              <div className="lp-dev-spec-row">
                <span>Authorization</span>
                <code>Per-request subject</code>
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* H. Editorial Footer */}
      <footer className="lp-footer">
        <div className="lp-container">
          <div className="lp-footer-top">
            <div className="lp-footer-brand">
              <Link className="lp-wordmark" href="/">
                <Mark />
                Twiggy Genie
              </Link>
              <p>
                Editorial food discovery and constraint-checked ordering built
                on a local-first simulation catalogue.
              </p>
            </div>

            <nav className="lp-footer-nav" aria-label="Footer navigation">
              {footerLinks.map((link) => (
                <Link key={link.href} href={link.href}>
                  {link.label}
                </Link>
              ))}
            </nav>

            <p className="lp-footer-note">
              Editorial photography bundled locally under the{" "}
              <a
                href="https://www.pexels.com/license/"
                rel="noreferrer"
                target="_blank"
              >
                Pexels License
              </a>
              . Images do not represent catalogue listings.
            </p>
          </div>

          <div className="lp-footer-bottom">
            <Status />
            <span>
              Simulation only. Ordering is unavailable for real delivery or
              payment.
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
