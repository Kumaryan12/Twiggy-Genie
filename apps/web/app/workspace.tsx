"use client";
import { useState, useRef, useEffect } from "react";
import { subscribe, type Notice } from "./stream";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Menu,
  ShoppingBag,
  Settings2,
  Compass,
  Users,
  MessagesSquare,
  Package,
  Plus,
  LogOut,
  RefreshCw,
  X,
} from "lucide-react";
import {
  type Details,
  type Profile,
  type Identity,
  type Cart,
  type Chat,
  type Reply,
  type Decision,
  api,
  chats,
  date,
  explain,
  money,
  diets,
} from "./api";
import { Auth, Settings } from "./account";
import { ChatView } from "./chat";
import { Brand } from "./brand";
import { Bill, Basket, Review, Dialog, Loader, type Change } from "./ui";
import { Catalogue } from "./catalogue";
import { Groups } from "./groups";
import { Orders } from "./orders";

export default function Workspace() {
  const path = usePathname();
  if (path === "/signup" || path === "/login")
    return <Auth signup={path === "/signup"} />;
  if (
    !/^\/(genie|explore|groups(\/(join|[a-f0-9-]{36}))?|orders(\/[a-f0-9-]{36})?|restaurants\/R\d{3}|settings)$/.test(
      path,
    )
  )
    return (
      <main className="narrow panel">
        Page unavailable. <Link href="/">Return home</Link>
      </main>
    );
  return <Private key={path} path={path} />;
}
type Turn = { message: string; client_message_id: string };
function Purchase({ id, session }: { id: string; session: string }) {
  const [details, set] = useState<Details>();
  useEffect(() => {
    let active = true;
    api<Details>("/orders/" + id, session)
      .then((d) => {
        if (active) set(d);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [id, session]);
  return details ? (
    <details>
      <summary>{details.purchase.restaurant_name} · Purchase summary</summary>
      <Bill s={details.purchase} />
    </details>
  ) : null;
}
function description(n?: Notice) {
  if (!n) return "Connecting to Genie…";
  const p = n.payload;
  if (n.type.startsWith("tool."))
    return (
      p.label +
      " · " +
      (n.type === "tool.started"
        ? "Running"
        : n.type === "tool.failed"
          ? "Failed"
          : "Completed") +
      (p.duration_ms != null ? " · " + p.duration_ms + " ms" : "")
    );
  return (
    (
      {
        "model.started": "Understanding your request",
        "model.retry":
          p.delay_ms === 0
            ? "Rechecking tool arguments"
            : "Provider busy · retrying",
        "model.finished": "Model request finished",
        "approval.required": "Waiting for your approval",
        "cart.updated": "Refreshing basket",
        "turn.completed": "Loading response",
        "turn.failed": "Checking completed steps",
      } as Record<string, string>
    )[n.type] || "Genie is working"
  );
}
function Private({ path }: { path: string }) {
  const chatPage = path === "/genie",
    id = path.split("/")[2];
  const [owner, identify] = useState<Identity | null>(),
    [expired, end] = useState(false),
    [profile, save] = useState<Profile>(),
    [cart, update] = useState<Cart>();
  const [all, list] = useState<Chat[]>([]),
    [chat, select] = useState<Chat>(),
    [receipt, result] = useState<Decision>(),
    [retry, retain] = useState<Turn>();
  const [working, lock] = useState(false),
    [error, fail] = useState(""),
    [toast, notify] = useState(""),
    [drawer, open] = useState(""),
    [review, show] = useState(false);
  useEffect(() => {
    if (chat?.conversation_id)
      sessionStorage.setItem("twiggy.chat", chat.conversation_id);
  }, [chat]);
  const [network, connection] = useState("");
  const [steps, trace] = useState<Notice[]>([]);
  const last = chat?.messages.at(-1);
  const liveId = last?.execution === "running" ? last.turn_id : undefined;
  const liveChat = chat?.conversation_id;
  const busy = working || !!liveId;
  const mutex = useRef(false);
  const session = owner?.session || "",
    a = chat?.pending_approval;
  useEffect(() => {
    let active = true;
    const expire = () => {
      if (active) {
        identify(null);
        end(true);
      }
    };
    const logout = new BroadcastChannel("twiggy.logout");
    logout.onmessage = expire;
    window.addEventListener("expired", expire);
    async function init() {
      let me: Identity;
      try {
        me = await api<Identity>("/auth/me");
      } catch (e) {
        if (active) {
          if (
            e instanceof Error &&
            ["expired", "invalid_token", "unauthorized"].includes(e.message)
          )
            identify(null);
          else fail(explain(e));
        }
        return;
      }
      const s = me.session;
      const [p, c, l] = await Promise.all([
        api<Profile>("/profile", s),
        api<Cart>("/cart", s),
        api<{ items: Chat[] }>(chats, s),
      ]);
      const remembered = sessionStorage.getItem("twiggy.chat");
      const current =
        l.items.find((i) => i.conversation_id === remembered) || l.items[0];
      const manual =
        sessionStorage.getItem("twiggy.review") === path &&
        remembered === current?.conversation_id;
      const last =
        (chatPage || manual) && current
          ? await api<Chat>(chats + "/" + current.conversation_id, s)
          : undefined;
      if (active) {
        identify(me);
        save(p);
        update(c);
        list(l.items);
        select(last);
        result(last?.last_decision);
      }
    }
    init().catch((e) => {
      if (active) fail(explain(e));
    });
    const back = (e: PageTransitionEvent) => {
      if (e.persisted) location.reload();
    };
    window.addEventListener("pageshow", back);
    return () => {
      active = false;
      logout.close();
      window.removeEventListener("expired", expire);
      window.removeEventListener("pageshow", back);
    };
  }, [chatPage, path]);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => notify(""), 4000);
    return () => clearTimeout(t);
  }, [toast]);
  useEffect(() => {
    if (!session) return;
    let active = true;
    const focus = () => {
      if (!mutex.current)
        api<Cart>("/cart", session)
          .then((c) => {
            if (active && !mutex.current) update(c);
          })
          .catch((e) => fail(explain(e)));
    };
    window.addEventListener("focus", focus);
    return () => {
      active = false;
      window.removeEventListener("focus", focus);
    };
  }, [session]);
  useEffect(() => {
    if (!session || !liveId || !liveChat) return;
    const ctrl = new AbortController();
    const path = chats + "/" + liveChat,
      target = path + "/turns/" + liveId;
    async function reload() {
      const [detail, basket, rows] = await Promise.all([
        api<Chat>(path, session),
        api<Cart>("/cart", session),
        api<{ items: Chat[] }>(chats, session),
      ]);
      if (ctrl.signal.aborted) return;
      select(detail);
      update(basket);
      list(rows.items);
      trace([]);
      connection("");
      const message = detail.messages.find((m) => m.turn_id === liveId);
      if (message?.execution === "interrupted")
        fail(
          "Execution interrupted. Check your basket and orders before making another request.",
        );
      else if (detail.pending_approval) show(true);
      else if (!chatPage)
        fail(message?.assistant_message || "Review unavailable");
    }
    async function watch() {
      await subscribe({
        path: target,
        session,
        after: 0,
        signal: ctrl.signal,
        network: connection,
        fallback: async () =>
          (await api<{ state: string }>(target, session)).state !== "running",
        handle: async (n) => {
          trace((prev) =>
            prev.some((x) => x.id === n.id) ? prev : [...prev, n],
          );
          if (n.type === "cart.updated") {
            const c = await api<Cart>("/cart", session);
            if (!ctrl.signal.aborted) update(c);
          }
        },
      });
      if (!ctrl.signal.aborted) await reload();
    }
    watch().catch((e) => {
      if (!ctrl.signal.aborted) {
        fail(explain(e));
        connection("Refresh to recover");
      }
    });
    return () => ctrl.abort();
  }, [liveId, liveChat, session, chatPage]);
  if (owner === null) return <Auth expired={expired} destination={path} />;
  if (!owner || !profile || !cart)
    return (
      <main className="narrow">
        {error ? (
          <p role="alert">
            {error} <button onClick={() => location.reload()}>Retry</button>
          </p>
        ) : (
          <Loader />
        )}
      </main>
    );
  const c = cart,
    evaluation = owner.account_type === "evaluation",
    cid = chat?.conversation_id;
  async function run(action: () => Promise<void>) {
    if (mutex.current) return;
    mutex.current = true;
    lock(true);
    fail("");
    notify("");
    try {
      await action();
    } catch (e) {
      fail(explain(e));
    } finally {
      mutex.current = false;
      lock(false);
    }
  }
  async function refresh() {
    update(await api<Cart>("/cart", session));
  }
  async function history() {
    list((await api<{ items: Chat[] }>(chats, session)).items);
  }
  async function resume(key: string) {
    const detail = await api<Chat>(chats + "/" + key, session);
    select(detail);
    result(detail.last_decision);
    show(false);
    open("");
    await refresh();
  }
  async function create() {
    const row = await api<Chat>(chats, session, {});
    const next = { ...row, messages: [], pending_approval: null };
    select(next);
    list((old) => [next, ...old].slice(0, 50));
    result(undefined);
    open("");
    return next;
  }
  const change: Change = (suffix, method, data) =>
    run(async () => {
      const del = method === "DELETE";
      try {
        const fresh = await api<Cart>(
          "/cart" + suffix + (del ? "?expected_version=" + c.version : ""),
          session,
          del ? undefined : { ...data, expected_version: c.version },
          method,
          crypto.randomUUID(),
        );
        update(fresh);
        notify("Basket updated");
        show(false);
      } catch (e) {
        await refresh();
        throw e;
      }
    });
  function send(turn: Turn) {
    run(async () => {
      open("");
      result(undefined);
      const current = chat || (await create());
      if (!chatPage) {
        sessionStorage.setItem("twiggy.chat", current.conversation_id);
        sessionStorage.setItem("twiggy.review", path);
      }
      retain(turn);
      try {
        const r = await api<Reply & { turn_id?: string; state?: string }>(
          chats + "/" + current.conversation_id + "/turns",
          session,
          turn,
        );
        retain(undefined);
        if (r.turn_id) {
          trace([]);
          connection("");
          select({
            ...current,
            pending_approval: null,
            messages: [
              ...current.messages.filter(
                (m) => m.client_message_id !== turn.client_message_id,
              ),
              {
                ...turn,
                assistant_message: null,
                execution: "running",
                turn_id: r.turn_id,
              },
            ].slice(-20),
          });
          return;
        }
        if (r.replayed) {
          await resume(current.conversation_id);
          return;
        }
        select({
          ...current,
          messages: [
            ...current.messages,
            {
              ...turn,
              assistant_message: r.assistant_message,
              tool_trace: r.tool_trace,
              status: r.status,
              error_code: r.error_code,
              recommendations: r.recommendations,
              duration_ms: r.metrics?.duration_ms,
            },
          ].slice(-20),
          pending_approval: r.pending_approval,
        });
        show(!!r.pending_approval);
        if (!chatPage && !r.pending_approval)
          fail(r.assistant_message || "Review unavailable");
      } catch (e) {
        if (e instanceof Error && e.message !== "connection_interrupted")
          retain(undefined);
        throw e;
      } finally {
        if (!chatPage) await history();
      }
    });
  }
  function submit(message: string, manual = false) {
    if (!evaluation && message.startsWith("/") && !manual) {
      fail("Commands are for evaluation mode. Try a food request.");
      return;
    }
    send({ message, client_message_id: crypto.randomUUID() });
  }
  function decide(yes: boolean) {
    if (!a || !chat) return;
    run(async () => {
      try {
        const d = await api<Decision>(
          chats +
            "/" +
            chat.conversation_id +
            "/approvals/" +
            a.approval_id +
            "/decision",
          session,
          { decision: yes ? "approve" : "reject" },
        );
        if (!d.pending_approval) sessionStorage.removeItem("twiggy.review");
        result(d);
        select({ ...chat, pending_approval: d.pending_approval || null });
        show(
          !!d.pending_approval &&
            d.pending_approval.approval_id !== a.approval_id,
        );
        if (d.status === "cancelled" && path.startsWith("/orders"))
          location.reload();
      } catch (e) {
        show(false);
        await resume(chat.conversation_id);
        throw e;
      } finally {
        await refresh();
      }
    });
  }
  const nav = (
    <div className="rail">
      <Brand />
      <nav>
        {[
          ["/genie", "Genie", MessagesSquare],
          ["/explore", "Explore", Compass],
          ["/groups", "Groups", Users],
          ["/orders", "Orders", Package],
          ["/settings", "Settings", Settings2],
        ].map(([url, text, Icon]) => (
          <a
            className="row"
            key={String(url)}
            aria-current={path.startsWith(String(url)) ? "page" : undefined}
            href={String(url)}
          >
            <Icon />
            {String(text)}
          </a>
        ))}
      </nav>
      {chatPage && (
        <>
          <button
            className="outline rail-new"
            disabled={busy || !!retry}
            onClick={() =>
              run(async () => {
                await create();
              })
            }
          >
            <Plus />
            New conversation
          </button>
          <span className="rail-section-label">Recent conversations</span>
          <div className="history">
            {all.map((v, i) => (
              <button
                className={cid === v.conversation_id ? "selected" : ""}
                disabled={busy || !!retry}
                key={v.conversation_id}
                onClick={() => run(() => resume(v.conversation_id))}
              >
                Chat {all.length - i} · {date(v.updated_at)}
              </button>
            ))}
          </div>
        </>
      )}
      <div className="railfoot">
        <Link href="/developers">Developer guide</Link>
        <button
          className="row"
          disabled={busy}
          onClick={() =>
            run(async () => {
              await api("/auth/logout", session, {});
              const channel = new BroadcastChannel("twiggy.logout");
              channel.postMessage("logout");
              channel.close();
              location.replace("/");
            })
          }
        >
          <LogOut />
          Sign out
        </button>
      </div>
    </div>
  );
  const basket = (
    <Basket
      cart={c}
      budget={profile.budget}
      busy={busy}
      change={change}
      review={() => {
        open("");
        if (a) show(true);
        else if (!retry) submit("Review my basket for checkout", true);
      }}
    />
  );
  return (
    <div className="workspace">
      <aside className="left">{nav}</aside>
      <main className={chatPage ? "central talking" : "central"}>
        <header className="bar between">
          <button
            className="mobileNav icon"
            aria-label="Menu"
            onClick={() => open("nav")}
          >
            <Menu />
          </button>
          <div className="bar-title">
            <strong>{profile.city}</strong>
            <small>
              {evaluation ? "Evaluation · " : ""}
              {diets[c.effective_diet]} · Simulation
            </small>
          </div>
          <div className="row">
            <button
              className="icon"
              disabled={working || (!!liveId && !network)}
              aria-label="Refresh conversation and basket"
              onClick={() =>
                run(async () => {
                  if (cid) await resume(cid);
                  else await refresh();
                  await history();
                })
              }
            >
              <RefreshCw />
            </button>
            <button
              className="mobileCart pill"
              aria-label={"Basket " + c.items.length}
              onClick={() => open("basket")}
            >
              <ShoppingBag />
              <span className="num">{c.items.length}</span>
            </button>
          </div>
        </header>
        {liveId && (
          <div className="live note" role="status">
            {network || description(steps.at(-1))}
            {steps.length > 0 && (
              <details>
                <summary>Live activity</summary>
                {steps.map((n) => (
                  <small key={n.id} className="block">
                    {description(n)} {n.payload.tool}
                  </small>
                ))}
              </details>
            )}
          </div>
        )}
        {(last?.execution === "interrupted" ||
          error ||
          (retry && !busy) ||
          a ||
          receipt) && (
          <div className="status-banners">
            {last?.execution === "interrupted" && (
              <p role="alert">
                Interrupted turn. Check the basket and orders before continuing.
              </p>
            )}
            {error && (
              <div className="warn between" role="alert">
                <span>{error}</span>
                <button
                  className="icon"
                  aria-label="Dismiss error"
                  onClick={() => fail("")}
                >
                  <X />
                </button>
              </div>
            )}
            {retry && !busy && (
              <div className="note row wrap">
                <span>Delivery unclear. Check the basket and conversation.</span>
                <button className="pill" onClick={() => send(retry)}>
                  Retry same message
                </button>
                <button className="pill" onClick={() => retain(undefined)}>
                  Dismiss retry
                </button>
              </div>
            )}
            {a && (
              <div className="decision-banner">
                <span>A decision is waiting for your review.</span>
                <button
                  className="btn"
                  disabled={busy}
                  onClick={() => show(true)}
                >
                  Review pending decision
                </button>
              </div>
            )}
            {receipt && (
              <div className="note" role="status">
                {receipt.assistant_message}{" "}
                {receipt.status === "order_placed" && receipt.order && (
                  <>
                    <strong className="num">
                      {receipt.order.replayed ? "Existing receipt" : "Placed"} ·{" "}
                      {receipt.order.reference} ·{" "}
                      {money(receipt.order.total_paise)}
                    </strong>{" "}
                    <a
                      className="textlink"
                      href={
                        "/orders/" + encodeURIComponent(receipt.order.order_id)
                      }
                    >
                      Track order
                    </a>
                    <Purchase
                      key={receipt.order.order_id}
                      id={receipt.order.order_id}
                      session={session}
                    />
                  </>
                )}
              </div>
            )}
          </div>
        )}
        {toast && (
          <div role="status" className="toast">
            {toast}
          </div>
        )}
        {chatPage && (
          <div className="shortcut-row">
            <button
              className="pill"
              disabled={busy || !!retry || !!a}
              onClick={() => submit("Recommend food for me")}
            >
              Recommend for me
            </button>
            <button
              className="pill"
              disabled={busy || !!retry || !!a}
              onClick={() => submit("Reorder my last meal")}
            >
              Reorder last delivered meal
            </button>
          </div>
        )}
        {chatPage ? (
          <ChatView
            key={cid}
            messages={chat?.messages || []}
            busy={busy}
            blocked={!!retry || !!a}
            send={submit}
            cart={cart}
            change={change}
            evaluation={evaluation}
          />
        ) : (
          <fieldset disabled={busy} className="content">
            {path === "/settings" ? (
              <Settings
                p={profile}
                session={session}
                save={(data) =>
                  run(async () => {
                    save(
                      await api<Profile>("/profile", session, data, "PATCH"),
                    );
                    await refresh();
                    notify("Preferences saved. Review your basket.");
                  })
                }
              />
            ) : path.startsWith("/orders") ? (
              <Orders id={id} session={session} />
            ) : path.startsWith("/groups") ? (
              <Groups path={path} session={session} />
            ) : (
              <Catalogue
                id={id}
                session={session}
                cart={cart}
                change={change}
              />
            )}
          </fieldset>
        )}
      </main>
      <aside className="right">
        <div className="right-head">
          <h2>
            <ShoppingBag /> Your basket
          </h2>
          {c.items.length > 0 && (
            <span className="badge badge-brand num">{c.items.length}</span>
          )}
        </div>
        {basket}
      </aside>
      {drawer && (
        <Dialog
          drawer
          title={drawer === "nav" ? "Navigation" : "Your basket"}
          close={() => open("")}
        >
          {drawer === "nav" ? (
            nav
          ) : (
            <>
              {error && <p role="alert">{error}</p>}
              {basket}
            </>
          )}
        </Dialog>
      )}
      {review && a && (
        <Review
          key={a.approval_id}
          a={a}
          cart={cart}
          busy={busy}
          decide={decide}
          close={() => show(false)}
        />
      )}
    </div>
  );
}
