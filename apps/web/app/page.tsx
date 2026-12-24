import Image from "next/image";
import Link from "next/link";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import heroThali from "../public/images/hero-thali.jpg";
import editorialSpread from "../public/images/editorial-spread.jpg";
import { Brand, Mark } from "./brand";
import ProductDemo from "./product-demo";
import Status from "./status";

const discoveryLenses = [
  {
    label: "Vegetarian & Jain",
    detail: "Filtered at the dish level before recommendations are ranked.",
  },
  {
    label: "Allergen exclusions",
    detail: "Listed allergens excluded; missing tags stay flagged openly.",
  },
  {
    label: "Total-aware budget",
    detail: "Includes simulated delivery and fees alongside your spending cap.",
  },
  {
    label: "Cravings & spice",
    detail: "Comforting, spicy, light, or quick options in English or Hinglish.",
  },
  {
    label: "Indian categories",
    detail: "Tiffins, thalis, biryanis, curries, breads, and regional sweets.",
  },
];

const safeguards = [
  {
    index: "01",
    title: "Dietary & allergen rules",
    body: "Shared backend checks run on search, basket edits, group items, and checkout—never relying only on prompt instructions.",
  },
  {
    index: "02",
    title: "Unknown tags stay visible",
    body: "Dish names and missing allergen fields are never treated as proof of safety. Unknown allergen information is surfaced openly.",
  },
  {
    index: "03",
    title: "Binding spending limits",
    body: "Saved profile caps apply to standalone and group baskets. Temporary session limits tighten freely and require approval to raise.",
  },
  {
    index: "04",
    title: "Group participant privacy",
    body: "Participants join with unguessable invite links and see eligibility results without exposing each other’s diets or allergens.",
  },
  {
    index: "05",
    title: "Independent approval",
    body: "Nothing is placed from a model reply. Every order requires a separate user click against the live total, version, and expiry.",
  },
  {
    index: "06",
    title: "High-value second check",
    body: "Orders above ₹2,000 return an incomplete challenge and require a second explicit decision before a receipt can be confirmed.",
  },
];

const journey = [
  {
    step: "Request",
    caption: "English, Hinglish, or browser voice input.",
  },
  {
    step: "Policy check",
    caption: "Diet, allergens, and caps enforced in backend code.",
  },
  {
    step: "Eligible dishes",
    caption: "Ranked options with explicit allergen notes.",
  },
  {
    step: "Basket review",
    caption: "Live total, fees, remaining budget, and expiry.",
  },
  {
    step: "Your decision",
    caption: "Independent approval click and live tracking.",
  },
];

const coreTools = [
  "search_restaurants",
  "get_menu",
  "add_to_cart",
  "view_cart",
  "preview_order",
  "place_order",
  "track_order",
  "cancel_order",
];

const supportingTools = [
  "get_dish",
  "update_cart_item",
  "remove_cart_item",
  "swap_cart_item",
  "clear_cart",
  "update_cart_constraints",
  "list_orders",
  "reorder_last",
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
            <a className="lp-nav-optional" href="#demo">
              Walkthrough
            </a>
            <Link href="/explore">Explore</Link>
            <Link href="/developers">Developers</Link>
            <Link className="lp-nav-login" href="/login">
              Log in
            </Link>
          </nav>
        </div>
      </header>

      <main>
        {/* A. Asymmetric Editorial Hero */}
        <section className="lp-hero-band" aria-labelledby="hero-heading">
          <div className="lp-container">
            <div className="lp-masthead">
              <span>Editorial Food Commerce · English &amp; Hinglish</span>
              <span>Simulated Ordering · No Real Payments</span>
            </div>

            <div className="lp-hero-grid">
              <div className="lp-hero-copy">
                <p className="lp-kicker">Twiggy Genie</p>
                <h1 id="hero-heading">
                  <em>Order in plain words,</em>
                  <span>keep every rule intact.</span>
                </h1>
                <p className="lp-hero-lead">
                  Describe what you want to eat in English or Hinglish. Your
                  diet, listed allergen exclusions, and spending limit shape
                  every suggestion—and nothing is placed without your explicit
                  approval.
                </p>

                <div className="lp-hero-actions">
                  <Link className="lp-cta" href="/genie">
                    Start ordering <ArrowRight size={17} strokeWidth={2} />
                  </Link>
                  <a className="lp-link-quiet" href="#demo">
                    Try the walkthrough{" "}
                    <ArrowRight size={15} strokeWidth={2} />
                  </a>
                </div>

                <dl className="lp-hero-notes">
                  <div>
                    <dt>Speak or type</dt>
                    <dd>English, Hinglish &amp; voice</dd>
                  </div>
                  <div>
                    <dt>Filter first</dt>
                    <dd>Diet, listed allergens &amp; caps</dd>
                  </div>
                  <div>
                    <dt>Approve last</dt>
                    <dd>Explicit human decision</dd>
                  </div>
                </dl>

                <p className="lp-hero-disclosure">
                  Simulated evaluation catalogue only. Missing allergen tags are
                  flagged openly and are never treated as a safety guarantee.
                </p>
              </div>

              <figure className="lp-hero-figure">
                <div className="lp-photo-frame lp-photo-tall">
                  <Image
                    src={heroThali}
                    alt="Overhead view of a vegetarian Indian thali with flatbread, curries, basmati rice, papad, raita, pickle, and gulab jamun on a warm wooden table"
                    priority
                    sizes="(max-width: 960px) 92vw, 39vw"
                    className="lp-photo"
                  />
                </div>
                <figcaption>
                  Editorial photograph · Vegetarian thali by Gursher Gill via
                  Pexels. Not a catalogue dish.
                </figcaption>
              </figure>
            </div>
          </div>
        </section>

        {/* B. Interactive 3-State Product Demonstration */}
        <section
          id="demo"
          className="lp-band lp-band-tinted"
          aria-labelledby="demo-heading"
        >
          <div className="lp-container">
            <div className="lp-demo-head">
              <div>
                <p className="lp-kicker">Product walkthrough</p>
                <h2 id="demo-heading">
                  From craving to review, in three connected states.
                </h2>
              </div>
              <p>
                Switch steps, toggle illustrative dishes, or adjust quantities
                to see how dietary notes, fees, and spending limits behave
                before approval. Runs locally with zero live API calls.
              </p>
            </div>

            <ProductDemo />
          </div>
        </section>

        {/* C. Food Discovery Editorial Composition */}
        <section className="lp-band" aria-labelledby="discovery-heading">
          <div className="lp-container">
            <div className="lp-discovery-head">
              <div>
                <p className="lp-kicker">Food discovery</p>
                <h2 id="discovery-heading">
                  Food comes first. Filters stay quietly in control.
                </h2>
              </div>
              <Link className="lp-link-quiet" href="/explore">
                Open Explore catalogue{" "}
                <ArrowUpRight size={15} strokeWidth={2} />
              </Link>
            </div>

            <div className="lp-discovery-composition">
              <figure className="lp-disc-primary">
                <div className="lp-photo-frame lp-photo-wide">
                  <Image
                    src={editorialSpread}
                    alt="Warm side-lit traditional Indian thali meal with flatbread, rice, and curries on a dark wooden table"
                    sizes="(max-width: 960px) 92vw, 56vw"
                    className="lp-photo"
                  />
                </div>
                <figcaption>
                  Editorial photography for atmosphere only · Indian thali by
                  Eyes2Soul / George Mathew via Pexels. Images do not represent
                  actual catalogue dishes.
                </figcaption>
              </figure>

              <div className="lp-disc-side">
                <div className="lp-photo-frame lp-photo-detail">
                  <Image
                    src={heroThali}
                    alt="Close-up editorial detail crop of warm naan, crispy papad, and vegetable curries on a traditional steel thali"
                    sizes="(max-width: 960px) 92vw, 32vw"
                    className="lp-photo lp-photo-crop-detail"
                  />
                </div>

                <dl className="lp-lens-list">
                  {discoveryLenses.map((lens) => (
                    <div key={lens.label}>
                      <dt>{lens.label}</dt>
                      <dd>{lens.detail}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            </div>
          </div>
        </section>

        {/* D. Trust & User Control — Statement + Open 3x2 Rule Grid */}
        <section
          className="lp-band lp-band-tinted"
          aria-labelledby="trust-heading"
        >
          <div className="lp-container">
            <div className="lp-trust-statement">
              <p className="lp-kicker">Trust &amp; user control</p>
              <h2 id="trust-heading">
                Built so an assistant can suggest—never overrule.
              </h2>
              <p>
                Every safeguard below runs in shared backend code across the web
                app, group ordering sessions, and the authenticated MCP server.
              </p>
            </div>

            <div className="lp-safeguard-grid">
              {safeguards.map((item) => (
                <article className="lp-safeguard-item" key={item.index}>
                  <span className="lp-safeguard-num num" aria-hidden>
                    {item.index}
                  </span>
                  <h3>{item.title}</h3>
                  <p>{item.body}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* E. Connected Visual Journey Strip */}
        <section
          id="how-it-works"
          className="lp-band"
          aria-labelledby="journey-heading"
        >
          <div className="lp-container">
            <div className="lp-journey-head">
              <p className="lp-kicker">How it connects</p>
              <h2 id="journey-heading">
                One verifiable path from prompt to simulated receipt.
              </h2>
            </div>

            <ol className="lp-journey-track">
              {journey.map((node, idx) => (
                <li className="lp-journey-node" key={node.step}>
                  <div className="lp-journey-marker">
                    <span className="lp-journey-dot num">{idx + 1}</span>
                    {idx < journey.length - 1 && (
                      <ArrowRight
                        className="lp-journey-arrow"
                        size={16}
                        strokeWidth={1.7}
                        aria-hidden
                      />
                    )}
                  </div>
                  <h3>{node.step}</h3>
                  <p>{node.caption}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* F. Product-Oriented Developer & MCP Showcase */}
        <section className="lp-dev-band" aria-labelledby="dev-heading">
          <div className="lp-container">
            <div className="lp-dev-top">
              <div className="lp-dev-copy">
                <p className="lp-dev-kicker">Developer &amp; MCP experience</p>
                <h2 id="dev-heading">
                  The same commerce guardrails, exposed over authenticated MCP.
                </h2>
                <p>
                  Connect external assistants over Streamable HTTP at{" "}
                  <code>/mcp</code> with a per-request bearer subject. Clients
                  preview exact totals, collect independent human approval, and
                  handle the second challenge above ₹2,000 before{" "}
                  <code>place_order</code> confirms a simulated receipt.
                </p>
                <Link className="lp-dev-link" href="/developers">
                  Read MCP developer guide{" "}
                  <ArrowUpRight size={16} strokeWidth={2} />
                </Link>
              </div>

              <dl className="lp-dev-facts" aria-label="MCP transport facts">
                <div>
                  <dt>Endpoint</dt>
                  <dd>
                    <code>/mcp</code>
                  </dd>
                </div>
                <div>
                  <dt>Transport</dt>
                  <dd>Streamable HTTP</dd>
                </div>
                <div>
                  <dt>Tool contracts</dt>
                  <dd className="num">16 typed tools</dd>
                </div>
                <div>
                  <dt>Approval boundary</dt>
                  <dd>Independent decision</dd>
                </div>
              </dl>
            </div>

            <div className="lp-tool-groups">
              <div>
                <p className="lp-tool-group-label">8 core tools</p>
                <ul className="lp-tool-list">
                  {coreTools.map((tool) => (
                    <li key={tool}>
                      <code>{tool}</code>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="lp-tool-group-label">8 supporting tools</p>
                <ul className="lp-tool-list">
                  {supportingTools.map((tool) => (
                    <li key={tool}>
                      <code>{tool}</code>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* G. Compact Editorial Footer */}
      <footer className="lp-footer">
        <div className="lp-container">
          <div className="lp-footer-top">
            <div className="lp-footer-brand">
              <Link className="lp-wordmark" href="/">
                <Mark />
                Twiggy Genie
              </Link>
              <p>
                Food discovery and constraint-checked ordering built on a
                simulated evaluation catalogue.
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
              . Images do not depict actual catalogue dishes.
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
