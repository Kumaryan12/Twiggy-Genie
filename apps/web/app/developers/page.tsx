"use client";
import { useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, Copy } from "lucide-react";
import { Brand } from "../brand";

const url = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

function CodeBlock({
  label,
  text,
}: {
  label?: string;
  text: string;
}) {
  const [state, setState] = useState<"idle" | "copied" | "fallback">("idle");
  return (
    <div className="dev-code">
      <div className="dev-code-head">
        <span>{label || "Example"}</span>
        <button
          type="button"
          className="dev-copy"
          onClick={() =>
            navigator.clipboard.writeText(text).then(
              () => {
                setState("copied");
                setTimeout(() => setState("idle"), 1800);
              },
              () => setState("fallback"),
            )
          }
        >
          {state === "copied" ? (
            <>
              <Check size={13} aria-hidden /> Copied
            </>
          ) : state === "fallback" ? (
            "Select manually"
          ) : (
            <>
              <Copy size={13} aria-hidden /> Copy
            </>
          )}
        </button>
      </div>
      <pre>
        <code>{text}</code>
      </pre>
    </div>
  );
}

const requiredTools = [
  {
    name: "search_restaurants",
    category: "discovery",
    hints: "read-only · idempotent",
    summary:
      "Find restaurants and qualifying dishes. Supports venue_name, dish_name, whole INR caps, ETA minutes, ratings, and spice 0–5.",
  },
  {
    name: "get_menu",
    category: "discovery",
    hints: "read-only · idempotent",
    summary:
      "Browse compatible dishes by restaurant_id (^R[0-9]{3}$). Closed entries under availability=all cannot be ordered.",
  },
  {
    name: "add_to_cart",
    category: "mutation",
    hints: "idempotency_key",
    summary:
      "Increment dish quantity (1–20) after persisting order restrictions. Pass a retry key; on conflict call view_cart.",
  },
  {
    name: "view_cart",
    category: "cart",
    hints: "read-only · idempotent",
    summary:
      "Read current prices in paise, active limits, and policy violations. Initializes an empty cart if absent.",
  },
  {
    name: "preview_order",
    category: "checkout",
    hints: "destructive",
    summary:
      "Revalidate cart, return total in paise and expiring confirmation. Supersedes previous previews.",
  },
  {
    name: "place_order",
    category: "checkout",
    hints: "destructive · idempotency_key",
    summary:
      "Submit only after explicit user approval of preview using confirmation_id. Above ₹2,000 returns a second challenge.",
  },
  {
    name: "track_order",
    category: "fulfilment",
    hints: "order_id UUID",
    summary:
      "Reconcile and read current simulated fulfilment status and cancellation eligibility by order UUID.",
  },
  {
    name: "cancel_order",
    category: "fulfilment",
    hints: "destructive · idempotent",
    summary:
      "Cancel an owned order before PREPARING. Safe to repeat; if cancellation_closed, call track_order instead.",
  },
];

const supportingTools = [
  {
    name: "get_dish",
    category: "discovery",
    hints: "read-only · idempotent",
    summary:
      "Check a single official dish_id against current eligibility and temporary filters.",
  },
  {
    name: "update_cart_item",
    category: "mutation",
    hints: "destructive · idempotent",
    summary:
      "Set absolute quantity (1–20) by item_id UUID and expected_version. Use remove_cart_item for deletion.",
  },
  {
    name: "remove_cart_item",
    category: "mutation",
    hints: "destructive · idempotent",
    summary:
      "Delete one cart line by item_id UUID. Refresh the cart with view_cart if missing.",
  },
  {
    name: "swap_cart_item",
    category: "mutation",
    hints: "destructive",
    summary:
      "Atomically replace a cart item with another dish and quantity. Policy failures preserve the original item.",
  },
  {
    name: "clear_cart",
    category: "mutation",
    hints: "destructive · idempotent",
    summary:
      "Remove all items from the cart. Check remaining cart constraints before adding again.",
  },
  {
    name: "update_cart_constraints",
    category: "mutation",
    hints: "destructive",
    summary:
      "Persist order restrictions before adding (whole INR, ETA minutes, spice 0–5, paired coordinates). Cannot relax saved rules.",
  },
  {
    name: "list_orders",
    category: "fulfilment",
    hints: "paginated",
    summary:
      "Find owned order UUIDs with reconciled fulfilment status, newest first.",
  },
  {
    name: "reorder_last",
    category: "mutation",
    hints: "idempotency_key",
    summary:
      "Copy the latest delivered basket or repeated dish into an empty cart under current prices and restrictions. Places no order.",
  },
];

const errors = [
  ["invalid_input", "Strict JSON schema validation failed on tool arguments."],
  [
    "confirmation_required",
    "place_order was called without a valid confirmation_id.",
  ],
  ["invalid_token", "Bearer subject missing, inactive, or unauthorized (401)."],
  [
    "cancellation_closed",
    "Order is already PREPARING or past the cancellation window; call track_order.",
  ],
  ["unknown_tool", "Tool name is not in the 16-tool allowlist (JSON-RPC -32602)."],
  [
    "internal_error",
    "Unexpected server failure with internal exception and SQL details suppressed.",
  ],
];

const toc = [
  ["#overview", "Overview & endpoint"],
  ["#auth", "Authentication"],
  ["#connect", "Verify connection"],
  ["#tools", "16 MCP tools"],
  ["#schemas", "Examples & envelopes"],
  ["#approval", "Approval & safety"],
  ["#errors", "Error handling"],
];

export default function Guide() {
  return (
    <div className="dev-page">
      <header className="lp-header">
        <div className="lp-container lp-nav">
          <Brand />
          <nav aria-label="Primary navigation">
            <Link href="/explore">Explore</Link>
            <Link href="/genie">Genie</Link>
            <Link className="lp-nav-login" href="/login">
              Log in
            </Link>
          </nav>
        </div>
      </header>

      <div className="lp-container dev-shell">
        <aside className="dev-toc" aria-label="Documentation sections">
          <p className="dev-toc-label">On this page</p>
          <nav>
            {toc.map(([href, text]) => (
              <a key={href} href={href}>
                {text}
              </a>
            ))}
          </nav>
          <div className="dev-toc-cta">
            <Link className="lp-link-quiet" href="/genie">
              Open workspace <ArrowRight size={14} aria-hidden />
            </Link>
          </div>
        </aside>

        <main className="dev-main">
          <section id="overview" className="dev-section">
            <span className="acct-kicker">Developers &amp; evaluators</span>
            <h1 className="dev-h1">Connect to Twiggy Genie</h1>
            <p className="dev-lead">
              Model Context Protocol (MCP) connects external assistants to the
              exact same discovery, basket, constraint, and simulated order
              services used by the web application—over authenticated Streamable
              HTTP at the endpoint below.
            </p>
            <CodeBlock label="MCP Streamable HTTP endpoint" text={url + "/mcp"} />
            <dl className="dev-facts">
              <div>
                <dt>Transport</dt>
                <dd>Streamable HTTP</dd>
              </div>
              <div>
                <dt>Tool surface</dt>
                <dd className="num">16 allowlisted tools</dd>
              </div>
              <div>
                <dt>Validation</dt>
                <dd>Strict JSON schema</dd>
              </div>
              <div>
                <dt>Auth boundary</dt>
                <dd>Per-request bearer subject</dd>
              </div>
            </dl>
            <p className="dev-note">
              Loopback addresses only work locally. When enabled, weather-aware
              ranking groups city-level forecasts from{" "}
              <a href="https://open-meteo.com/">Open-Meteo</a> into simple
              weather categories under{" "}
              <a href="https://creativecommons.org/licenses/by/4.0/">
                CC BY 4.0
              </a>
              .
            </p>
          </section>

          <section id="auth" className="dev-section">
            <h2>1. Provision a fresh evaluation account</h2>
            <p>
              Each call creates a separate passwordless evaluation shopper and
              returns a private bearer token. Keep tokens out of logs, chat
              transcripts, and model context.
            </p>
            <CodeBlock
              label="HTTP request · evaluation token"
              text={
                "POST " +
                url +
                '/api/eval/token\nContent-Type: application/json\n\n{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
              }
            />
          </section>

          <section id="connect" className="dev-section">
            <h2>2. Verify the connection</h2>
            <p>
              Open the official MCP Inspector, select Streamable HTTP, and pass
              the bearer header on every request. List tools and call{" "}
              <code>view_cart</code> to confirm connectivity. Local verification
              used Inspector and the official Python SDK.
            </p>
            <CodeBlock
              label="CLI · MCP Inspector"
              text={
                "npx @modelcontextprotocol/inspector@2.20.0\nAuthorization: Bearer <evaluation-token>"
              }
            />
          </section>

          <section id="tools" className="dev-section">
            <h2>3. Tool reference (16 typed tools)</h2>
            <p>
              Every tool derives identity from the active verified subject and
              executes through allowlisted domain services with fresh database
              sessions. Tool descriptions remain static and schemas are closed.
            </p>

            <h3>Eight required tools</h3>
            <div className="dev-tool-table">
              {requiredTools.map((t) => (
                <article className="dev-tool-row" key={t.name}>
                  <div className="dev-tool-name">
                    <code>{t.name}</code>
                    <span className="dev-tool-cat">{t.category}</span>
                  </div>
                  <div className="dev-tool-desc">
                    <p>{t.summary}</p>
                    <small>{t.hints}</small>
                  </div>
                </article>
              ))}
            </div>

            <h3>Eight supporting tools</h3>
            <div className="dev-tool-table">
              {supportingTools.map((t) => (
                <article className="dev-tool-row" key={t.name}>
                  <div className="dev-tool-name">
                    <code>{t.name}</code>
                    <span className="dev-tool-cat">{t.category}</span>
                  </div>
                  <div className="dev-tool-desc">
                    <p>{t.summary}</p>
                    <small>{t.hints}</small>
                  </div>
                </article>
              ))}
            </div>
          </section>

          <section id="schemas" className="dev-section">
            <h2>4. Example request &amp; response envelope</h2>
            <p>
              Mutations accept an optional <code>idempotency_key</code> (pattern{" "}
              <code>^[A-Za-z0-9._:-]&#123;1,128&#125;$</code>) for safe retries
              of the exact same operation. All tools return structured JSON in{" "}
              <code>structured_content</code> with a consistent{" "}
              <code>outcome</code> and <code>replayed</code> flag.
            </p>
            <CodeBlock
              label="Tool call · place_order (after explicit user approval)"
              text={JSON.stringify(
                {
                  name: "place_order",
                  arguments: {
                    confirmation_id: "<opaque-id-outside-model-context>",
                    idempotency_key: "order-retry-key-001",
                  },
                },
                null,
                2,
              )}
            />
            <CodeBlock
              label="Envelope · error & checkout fields"
              text={JSON.stringify(
                {
                  outcome: "error",
                  error: { code: "confirmation_required" },
                },
                null,
                2,
              )}
            />
            <p className="dev-note">
              Checkout tools additionally include <code>order_created</code>{" "}
              (boolean) so clients never mistake a replayed receipt or a
              high-value challenge for a newly placed order.
            </p>
          </section>

          <section id="approval" className="dev-section">
            <h2>5. Approval &amp; safety architecture</h2>
            <div className="dev-rules">
              <div>
                <strong>Separate user decisions</strong>
                <p>
                  Search, inspect the menu, and add compatible dishes. Refresh
                  with <code>view_cart</code>, call <code>preview_order</code>,
                  and display the exact total, items, restrictions, destination,
                  and expiry. Wait for independent user approval before calling{" "}
                  <code>place_order</code>.
                </p>
              </div>
              <div>
                <strong>High-value orders (above ₹2,000)</strong>
                <p>
                  The first approved call returns an incomplete challenge with
                  no order created. Present the total again and await a separate
                  second decision, then submit the continuation with a new{" "}
                  <code>idempotency_key</code> before original expiry. Only a{" "}
                  <code>PLACED</code> receipt confirms creation.
                </p>
              </div>
              <div>
                <strong>Retry safety &amp; private secrets</strong>
                <p>
                  Keep <code>confirmation_id</code> outside model context.
                  Reconcile a lost response by repeating with the exact same{" "}
                  <code>idempotency_key</code>. Never relax saved profile
                  restrictions via temporary filters.
                </p>
              </div>
            </div>
          </section>

          <section id="errors" className="dev-section">
            <h2>6. Error handling</h2>
            <dl className="dev-error-list">
              {errors.map(([code, detail]) => (
                <div key={code}>
                  <dt>
                    <code>{code}</code>
                  </dt>
                  <dd>{detail}</dd>
                </div>
              ))}
            </dl>
          </section>
        </main>
      </div>
    </div>
  );
}
