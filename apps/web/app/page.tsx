import Link from "next/link";
import { ArrowRight, Leaf, Wallet, PackageCheck, CodeXml } from "lucide-react";
import Status from "./status";
import Bowl from "./bowl";
import { Header } from "./brand";
export default function Home() {
  return (
    <div className="landing">
      <Header />
      <main>
        <section className="hero">
          <div>
            <span className="eyebrow">Your AI food assistant</span>
            <h1>
              Your wish.
              <br />
              <em>Your food.</em>
            </h1>
            <p>
              Tell Genie what you’re craving, what to avoid and how much to
              spend. Find a match and review every order before it’s placed.
            </p>
            <div className="row wrap">
              <Link className="btn" href="/genie">
                Start ordering <ArrowRight />
              </Link>
              <Link className="textlink" href="/developers">
                <CodeXml /> Connect via MCP
              </Link>
            </div>
          </div>
          <Bowl />
        </section>
        <section className="benefits">
          {[
            [
              Leaf,
              "Food that fits",
              "Filter the supplied catalogue by diet and listed allergens.",
            ],
            [
              Wallet,
              "Stay on budget",
              "See your total and spending limit as you shop.",
            ],
            [
              PackageCheck,
              "You’re in control",
              "Approve each order and track simulated delivery.",
            ],
          ].map(([Icon, name, copy]) => (
            <article key={String(name)}>
              <Icon />
              <div>
                <h2>{String(name)}</h2>
                <p>{String(copy)}</p>
              </div>
            </article>
          ))}
        </section>
      </main>
      <footer>
        <Status />
        <span>
          Simulation only. Ordering is unavailable for real delivery or payment.
        </span>
      </footer>
    </div>
  );
}
