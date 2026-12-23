"use client";
import { useState } from "react";
import { Header } from "../brand";
const url = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");
function Example({ text }: { text: string }) {
  const [state, set] = useState("Copy");
  return (
    <div className="note">
      <pre>{text}</pre>
      <button
        className="outline"
        onClick={() =>
          navigator.clipboard.writeText(text).then(
            () => set("Copied"),
            () => set("Select and copy manually"),
          )
        }
      >
        {state}
      </button>
    </div>
  );
}
export default function Guide() {
  return (
    <div className="landing">
      <Header />
      <main className="guide stack">
        <span className="eyebrow">Developers & evaluators</span>
        <h1>Connect to Twiggy Genie</h1>
        <p>
          Model Context Protocol (MCP) lets an assistant use the same discovery,
          basket and simulated order services as this application. Use
          Streamable HTTP at the exact endpoint below. Loopback addresses only
          work locally.
        </p>
        <Example text={url + "/mcp"} />
        <p>
          When enabled, recommendation ranking groups city-level forecasts from{" "}
          <a href="https://open-meteo.com/">Open-Meteo</a> into simple weather
          categories. Forecast data is licensed under{" "}
          <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
        </p>
        <h2>1. Provision a fresh evaluation account</h2>
        <p>
          The response contains a private token. Use a secure client, keep it
          out of logs and never share it with a model. Each call creates a
          different shopper.
        </p>
        <Example
          text={
            "POST " +
            url +
            '/api/eval/token\nContent-Type: application/json\n\n{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
          }
        />
        <h2>2. Verify the connection</h2>
        <p>
          Open the official Inspector, select Streamable HTTP and add the bearer
          header on every request. Connect, list tools and run view_cart. Local
          verification used Inspector and the official Python SDK.
        </p>
        <Example
          text={
            "npx @modelcontextprotocol/inspector@2.20.0\nAuthorization: Bearer <evaluation-token>"
          }
        />
        <h3>Eight required tools</h3>
        <p>
          search_restaurants · get_menu · add_to_cart · view_cart ·
          preview_order · place_order · track_order · cancel_order
        </p>
        <h3>Eight supporting tools</h3>
        <p>
          get_dish · update_cart_item · remove_cart_item · swap_cart_item ·
          clear_cart · update_cart_constraints · list_orders · reorder_last
        </p>
        <h2>3. Require separate decisions</h2>
        <p>
          Search, inspect the menu and add a compatible dish. Refresh the
          basket, preview and display the exact total, items, restrictions,
          destination and expiry. Keep private confirmation material outside
          model context. The external host must collect independent approval
          before calling place_order with a unique retry key.
        </p>
        <p>
          For a total above ₹2,000, use a sufficiently funded profile. The first
          approved call returns a challenge with no order. Show the amount again
          and wait for a second decision. Submit the child with a new key before
          the original expiry. Only a PLACED receipt confirms creation.
          Reconcile a lost response with the same key.
        </p>
      </main>
    </div>
  );
}
