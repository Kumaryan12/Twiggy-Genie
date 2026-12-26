"use client";

import { useEffect, useState, type ReactNode } from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { Mark } from "./brand";
import styles from "./kitchen-warmup.module.css";

const repositoryPublic = false;

const features = [
  {
    title: "Order in your own words",
    text: "Try “Kuch spicy veg dikhao under ₹300.” Genie understands English, Hindi and Hinglish.",
  },
  {
    title: "Set your food rules",
    text: "Save your diet, allergens and budget. Genie checks each dish against all three before suggesting it.",
  },
  {
    title: "Share a basket",
    text: "Invite friends to a group order. Everyone can add dishes, and shared items must fit everyone’s restrictions.",
  },
  {
    title: "See the bill first",
    text: "Review every item and fee before you approve. Orders above ₹2,000 need a second confirmation.",
  },
  {
    title: "Follow your order",
    text: "Watch a simulated order move from the kitchen to your door with live updates on the Orders page.",
  },
];

function FeatureTour() {
  const [index, setIndex] = useState(0);
  const feature = features[index];
  return (
    <section className={styles.tour} aria-label="Feature tour">
      <div className={styles.controls}>
        <button
          type="button"
          aria-label="Previous feature"
          onClick={() =>
            setIndex((index + features.length - 1) % features.length)
          }
        >
          <ArrowLeft size={18} aria-hidden="true" />
        </button>
        <span>
          While you wait · {index + 1} / {features.length}
        </span>
        <button
          type="button"
          aria-label="Next feature"
          onClick={() => setIndex((index + 1) % features.length)}
        >
          <ArrowRight size={18} aria-hidden="true" />
        </button>
      </div>
      <div aria-live="polite" aria-atomic="true">
        <h2>{feature.title}</h2>
        <p>{feature.text}</p>
      </div>
    </section>
  );
}

export default function KitchenWarmup({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (open) {
      // Fragment targets only mount once the requested page is available.
      const anchor = window.location.hash.slice(1);
      const target = anchor && document.getElementById(anchor);
      if (target) target.scrollIntoView();
      else window.scrollTo(0, 0);
      return;
    }
    const controller = new AbortController();
    const started = performance.now();
    const timer = setInterval(() => {
      setSeconds(Math.floor((performance.now() - started) / 1000));
    }, 1000);
    let retry: ReturnType<typeof setTimeout>;
    let delay = 1000;

    async function check() {
      try {
        const response = await fetch("/ready", {
          cache: "no-store",
          credentials: "omit",
          signal: AbortSignal.any([
            controller.signal,
            AbortSignal.timeout(15000),
          ]),
        });
        if (response.ok && (await response.json()).status === "ready") {
          setOpen(true);
          return;
        }
      } catch {
        // Retry transient transport failures just like an unready response.
      }
      if (controller.signal.aborted) return;
      retry = setTimeout(check, delay);
      delay = Math.min(delay * 2, 5000);
    }

    void check();
    return () => {
      controller.abort();
      clearTimeout(retry);
      clearInterval(timer);
    };
  }, [open]);

  if (open) return children;

  return (
    <main className={styles.splash} aria-labelledby="warmup-title">
      <p className={styles.event}>India AI Open 2026 · AI Engineer (Build)</p>
      <div className={styles.intro}>
        <div className={styles.brand}>
          <div className={styles.emblem} aria-hidden="true">
            <Mark />
          </div>
          <h1 id="warmup-title">
            Twiggy <em>Genie</em>
          </h1>
          <p className={styles.tagline}>
            You crave. Genie takes care of the rest.
          </p>
          <p className={styles.description}>
            Your AI food agent searches menus for dishes that fit your diet and
            budget, then builds a basket for you to approve.
          </p>
          <dl className={styles.metrics}>
            <div>
              <dt>Restaurants</dt>
              <dd>120</dd>
            </div>
            <div>
              <dt>Dishes</dt>
              <dd>3,000</dd>
            </div>
            <div>
              <dt>MCP tools</dt>
              <dd>16</dd>
            </div>
          </dl>
        </div>
        <div className={styles.wait}>
          <div className={styles.status}>
            <span role="status">Warming up the kitchen…</span>
            <span role="timer" className={styles.timer}>
              {seconds}s elapsed
            </span>
          </div>
          <span className={styles.track} aria-hidden="true" />
          <p className={styles.explanation}>
            Our backend runs on Render and can take a minute or two to wake up
            after inactivity. Please wait here. Your page will open
            automatically.
          </p>
          <FeatureTour />
          {seconds >= 120 && (
            <p className={styles.help}>
              Still connecting.{" "}
              <button type="button" onClick={() => setOpen(true)}>
                Continue without waiting
              </button>
            </p>
          )}
        </div>
      </div>
      <footer className={styles.credit}>
        Designed &amp; Developed by <strong>Aryan Satyendra Kumar</strong>
        {repositoryPublic && (
          <a href="https://github.com/Kumaryan12/Twiggy-Genie">GitHub</a>
        )}
      </footer>
    </main>
  );
}
