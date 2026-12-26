"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Mark } from "./brand";
import styles from "./kitchen-warmup.module.css";

const repositoryPublic = false;

export default function KitchenWarmup({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (open) {
      // Fragment targets only mount once the requested page is available.
      const anchor = window.location.hash.slice(1);
      if (anchor) document.getElementById(anchor)?.scrollIntoView();
      return;
    }
    const controller = new AbortController();
    const help = setTimeout(() => setSlow(true), 15000);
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
      clearTimeout(help);
    };
  }, [open]);

  if (open) return children;

  return (
    <main className={styles.splash} aria-labelledby="warmup-title">
      <p className={styles.event}>India AI Open 2026 · AI Engineer (Build)</p>
      <div className={styles.intro}>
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
        <div className={styles.status} role="status">
          Warming up the kitchen…
          <span className={styles.track} aria-hidden="true" />
        </div>
        {slow && (
          <p className={styles.help}>
            Still connecting.{" "}
            <button type="button" onClick={() => setOpen(true)}>
              Continue without waiting
            </button>
          </p>
        )}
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
