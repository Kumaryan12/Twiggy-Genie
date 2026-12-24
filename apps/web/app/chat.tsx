"use client";
import { useState, useEffect, useRef } from "react";
import {
  ArrowUp,
  Flame,
  Leaf,
  Clock,
  ShoppingBag,
  Receipt,
  Flower2,
} from "lucide-react";
import { Mark } from "./brand";
import { type Message, type Cart, explain } from "./api";
import { Food } from "./catalogue";
import { type Change } from "./ui";
import { VoiceControls } from "./voice";

const prompts = [
  ["Find something spicy under ₹300", Flame],
  ["What should I eat now?", Clock],
  ["Suggest a vegetarian dinner", Leaf],
  ["Find Jain-friendly food", Flower2],
  ["Show food arriving within 30 minutes", Clock],
  ["What is in my cart?", ShoppingBag],
  ["Track my latest order", Receipt],
] as const;

export function ChatView({
  messages,
  busy,
  blocked,
  send,
  cart,
  change,
  evaluation,
}: {
  messages: Message[];
  busy: boolean;
  blocked: boolean;
  send: (s: string) => void;
  cart: Cart;
  change: Change;
  evaluation: boolean;
}) {
  const [text, set] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const latest = messages.at(-1);
  useEffect(() => {
    if (messages.length) bottom.current?.scrollIntoView({ block: "nearest" });
  }, [messages, busy]);
  return (
    <div className="chat">
      <div className="thread" role="log" aria-label="Conversation">
        {!messages.length && (
          <div className="welcome">
            <Mark />
            <h1>What are you craving?</h1>
            <p>
              Tell me your budget, dietary needs, or a dish you have in mind.
              English and Hinglish both work.
            </p>
            <div className="grid2">
              {prompts.map(([s, Icon]) => (
                <button
                  key={s}
                  onClick={() => {
                    set(s);
                    document.getElementById("message")?.focus();
                  }}
                >
                  <Icon />
                  <span>{s}</span>
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m) => (
          <article className="turn" key={m.client_message_id}>
            <p className="user">{m.message}</p>
            <div className="reply">
              <Mark />
              <div className="stack">
                <div className="reply-head">
                  <strong>
                    {m.status === "clarification" ? "One more detail" : "Genie"}
                  </strong>
                  {m.status === "clarification" && (
                    <span className="badge badge-amber">Needs detail</span>
                  )}
                </div>
                <p>
                  {m.execution === "running"
                    ? "Working on your request…"
                    : (m.assistant_message ??
                      "No reply recorded. Check the basket and orders before continuing.")}
                </p>
                {m.error_code && (
                  <p className="warn">{explain(m.error_code)}</p>
                )}
                {!!m.recommendations?.length && (
                  <div className="chat-dishes">
                    {m.recommendations.map((d) => (
                      <div className="chat-dish-row" key={d.dish_id}>
                        <Food d={d} change={change} cart={cart} />
                      </div>
                    ))}
                  </div>
                )}
                {!!m.tool_trace?.length && (
                  <details>
                    <summary className="tool-summary num">
                      {m.tool_trace.length} tool steps{" "}
                      {m.duration_ms != null &&
                        "· " + m.duration_ms + " ms total"}
                    </summary>
                    <div className="trace-list">
                      {m.tool_trace.map((t, i) => (
                        <small className="block num" key={i}>
                          {t.label} · {t.outcome}{" "}
                          {t.duration_ms != null &&
                            " · " + t.duration_ms + " ms"}{" "}
                          <code>{t.tool}</code>{" "}
                          {t.error_code && explain(t.error_code)}
                        </small>
                      ))}
                    </div>
                  </details>
                )}
              </div>
            </div>
          </article>
        ))}

        <div ref={bottom} />
      </div>
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim() && !busy && !blocked) {
            send(text.trim());
            set("");
          }
        }}
      >
        <div className="composer-dock">
          <div className="composer-row">
            <input
              id="message"
              placeholder="Ask Genie about food…"
              aria-label="Message"
              disabled={busy || blocked}
              maxLength={2000}
              value={text}
              onChange={(e) => set(e.target.value)}
            />
            <button
              className="btn"
              disabled={busy || blocked || !text.trim()}
            >
              <ArrowUp />
              Send
            </button>
          </div>
          <VoiceControls
            disabled={busy}
            finalReply={
              latest?.execution === "running" ? null : latest?.assistant_message
            }
            onTranscript={(transcript) => {
              set((draft) =>
                [draft.trimEnd(), transcript]
                  .filter(Boolean)
                  .join(" ")
                  .slice(0, 2000),
              );
              document.getElementById("message")?.focus();
            }}
          />
        </div>
        <small className="composer-disclaimer">
          {evaluation
            ? "Evaluation · Commands /cart, /preview, /add D0001 1 ·"
            : "Genie can make mistakes. Check restrictions and totals."}{" "}
          Chat may be sent to Groq.
        </small>
      </form>
    </div>
  );
}
