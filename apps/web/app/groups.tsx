"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowUpRight,
  Clock,
  Copy,
  Link2,
  Minus,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  Star,
  Trash2,
  Users,
} from "lucide-react";
import { api, date, diets, explain, label, money } from "./api";
import { Dialog, Empty, Loader } from "./ui";

type GroupStatus = "open" | "locked" | "ordered" | "cancelled";
type GroupSummary = {
  group_id: string;
  status: GroupStatus;
  version: number;
  city: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  is_host: boolean;
  participant_count: number;
  item_count: number;
  total_paise: number;
  order_id: string | null;
  order_reference: string | null;
  updated_at: string;
};
type Participant = {
  display_name: string;
  role: "host" | "member";
  is_you: boolean;
  diet: string | null;
  allergens: string[] | null;
};
type GroupLine = {
  item_id: string;
  dish_id: string;
  name: string;
  quantity: number;
  shared: boolean;
  unit_price_paise: number;
  subtotal_paise: number;
  owner_display_name: string;
  is_owner: boolean;
  eligible: boolean;
  reasons: string[];
  blocked_by: string[];
};
type ParticipantTotal = {
  display_name: string;
  role: "host" | "member";
  is_you: boolean;
  item_count: number;
  subtotal_paise: number;
};
type GroupApproval = {
  approval_id: string;
  kind: "purchase" | "additional";
  state: string;
  expires_at: string;
  summary: {
    restaurant_name: string;
    subtotal_paise: number;
    delivery_paise: number;
    fees_paise: number;
    total_paise: number;
    requires_additional_confirmation: boolean;
    items: { name: string; quantity: number; subtotal_paise: number }[];
  };
};
type GroupView = {
  group_id: string;
  status: GroupStatus;
  version: number;
  city: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  is_host: boolean;
  invite_active: boolean;
  invite_expires_at: string;
  participants: Participant[];
  items: GroupLine[];
  participant_totals: ParticipantTotal[];
  has_shared_restrictions: boolean;
  subtotal_paise: number;
  delivery_paise: number;
  fees_paise: number;
  total_paise: number;
  effective_budget_paise: number | null;
  remaining_budget_paise: number | null;
  requires_additional_confirmation: boolean;
  delivery?: { eta_minutes: number } | null;
  valid: boolean;
  reasons: string[];
  order_id: string | null;
  order_reference: string | null;
  pending_approval: GroupApproval | null;
};
type GroupCreated = GroupView & { invite_token: string; invite_path: string };
type GroupInvite = {
  group_id: string;
  version: number;
  invite_active: boolean;
  invite_expires_at: string;
  invite_token: string | null;
  invite_path: string | null;
};
type GroupDecision = {
  status:
    | "order_placed"
    | "awaiting_additional_approval"
    | "rejected"
    | "expired"
    | "failed";
  message: string;
  error_code: string | null;
  order_id: string | null;
  order_reference: string | null;
  total_paise: number | null;
  pending_approval: GroupApproval | null;
};
type Dish = {
  id: string;
  name: string;
  veg_type: string;
  rating: number;
  spice_level: number;
  allergens_known: boolean;
  allergens: string[] | null;
  jain_friendly: boolean;
  price: { unit_paise: number };
  delivery: { eta_minutes: number };
  eligible: boolean;
  reasons: string[];
};
type Restaurant = {
  id: string;
  name: string;
  cuisine: string;
  available: boolean;
};
type SearchResult = {
  items: ({ restaurant: Restaurant; dish: Dish } | Dish)[];
  restaurant?: Restaurant;
};

const statusLabel: Record<GroupStatus, string> = {
  open: "Open",
  locked: "Ready for approval",
  ordered: "Ordered",
  cancelled: "Cancelled",
};

const statusBadgeClass: Record<GroupStatus, string> = {
  open: "badge-leaf",
  locked: "badge-amber",
  ordered: "badge-brand",
  cancelled: "badge-neutral",
};

function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0])
    .join("")
    .toUpperCase();
}

function extractToken(raw: string): string {
  const trimmed = raw.trim();
  const hashIdx = trimmed.indexOf("#token=");
  if (hashIdx >= 0) return trimmed.slice(hashIdx + 7).split("&")[0].trim();
  const queryIdx = trimmed.indexOf("token=");
  if (queryIdx >= 0) return trimmed.slice(queryIdx + 6).split("&")[0].trim();
  return trimmed;
}

export function Groups({ path, session }: { path: string; session: string }) {
  const segment = path.split("/")[2];
  if (segment === "join") return <JoinGroup session={session} />;
  if (segment) return <GroupDetail id={segment} session={session} />;
  return <GroupList session={session} />;
}

function GroupList({ session }: { session: string }) {
  const router = useRouter();
  const [items, setItems] = useState<GroupSummary[]>();
  const [created, setCreated] = useState<GroupCreated>();
  const [inviteInput, setInviteInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  async function load() {
    setItems(await api<GroupSummary[]>("/groups", session));
  }

  useEffect(() => {
    let active = true;
    api<GroupSummary[]>("/groups", session)
      .then((rows) => {
        if (active) setItems(rows);
      })
      .catch((e) => {
        if (active) setError(explain(e));
      });
    return () => {
      active = false;
    };
  }, [session]);

  async function create() {
    setBusy(true);
    setError("");
    setNote("");
    try {
      const g = await api<GroupCreated>("/groups", session, {});
      setCreated(g);
      await load();
    } catch (e) {
      setError(explain(e));
    } finally {
      setBusy(false);
    }
  }

  async function join(e: React.FormEvent) {
    e.preventDefault();
    const token = extractToken(inviteInput);
    if (!token) {
      setError("Enter an invite link or token.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const g = await api<GroupView>("/groups/join", session, { token });
      router.push("/groups/" + encodeURIComponent(g.group_id));
    } catch (err) {
      setError(explain(err));
    } finally {
      setBusy(false);
    }
  }

  const shareUrl =
    created && typeof window !== "undefined"
      ? window.location.origin + created.invite_path
      : "";

  return (
    <section className="grp-page">
      <header className="grp-head">
        <div>
          <span className="grp-kicker">Shared ordering</span>
          <h1 className="grp-title">Group orders</h1>
          <p className="grp-lead">
            Invite others to add dishes to one shared order. Only the host
            approves and places checkout. No split payments or group chat.
          </p>
        </div>
        <button className="btn grp-create-btn" disabled={busy} onClick={create}>
          <Users size={16} strokeWidth={2} aria-hidden />
          {busy ? "Creating…" : "Create group order"}
        </button>
      </header>

      {error && (
        <p role="alert" className="warn grp-alert">
          {error}
        </p>
      )}
      {note && (
        <p role="status" className="note">
          {note}
        </p>
      )}

      {created && (
        <section className="grp-invite-ready" aria-label="Created invite link">
          <div className="grp-invite-head">
            <h2>Invite link ready</h2>
            <span className="badge badge-leaf">Shown once</span>
          </div>
          <p className="grp-muted-copy">
            Share this link only with people joining this order. It expires{" "}
            {date(created.invite_expires_at)}.
          </p>
          <input
            aria-label="Shareable invite link"
            readOnly
            value={shareUrl}
            onFocus={(e) => e.currentTarget.select()}
          />
          <div className="row wrap">
            <button
              type="button"
              className="outline"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(shareUrl);
                  setNote("Invite link copied.");
                } catch {
                  setNote("Select and copy the invite link manually.");
                }
              }}
            >
              <Copy size={15} aria-hidden /> Copy link
            </button>
            <a
              className="btn"
              href={"/groups/" + encodeURIComponent(created.group_id)}
            >
              Open group order
            </a>
          </div>
        </section>
      )}

      <form className="grp-join-bar" onSubmit={join}>
        <div className="grp-join-copy">
          <h2>Join a group order</h2>
          <p>Paste an invitation link or token from a host.</p>
        </div>
        <div className="grp-join-controls">
          <label className="grp-join-field">
            <span className="sr-only">Invite link or token</span>
            <input
              type="text"
              aria-label="Invite link or token"
              value={inviteInput}
              onChange={(e) => setInviteInput(e.target.value)}
              placeholder="Paste invitation link or token"
              required
            />
          </label>
          <button className="outline" type="submit" disabled={busy}>
            <Link2 size={15} aria-hidden /> Join group
          </button>
        </div>
      </form>

      <section className="grp-list-section">
        <div className="grp-section-head">
          <h2>Your group orders</h2>
          {items && (
            <span className="num grp-muted-copy">
              {items.length} session{items.length === 1 ? "" : "s"}
            </span>
          )}
        </div>

        {!items ? (
          <Loader />
        ) : !items.length ? (
          <Empty>
            No group orders yet. Create one or join with an invite link.
          </Empty>
        ) : (
          <div className="grp-ledger">
            {items.map((g) => (
              <a
                key={g.group_id}
                href={"/groups/" + encodeURIComponent(g.group_id)}
                className="grp-row"
              >
                <span className="grp-monogram" aria-hidden>
                  {initials(g.restaurant_name || "GO")}
                </span>
                <div className="grp-row-main">
                  <div className="grp-row-top">
                    <strong>{g.restaurant_name || "New group order"}</strong>
                    <span className={`badge ${statusBadgeClass[g.status]}`}>
                      {statusLabel[g.status]}
                    </span>
                  </div>
                  <small className="grp-row-meta num">
                    {g.is_host ? "Host" : "Participant"} · {g.city} ·{" "}
                    {g.participant_count} joined · {g.item_count} item
                    {g.item_count === 1 ? "" : "s"} · Updated{" "}
                    {date(g.updated_at)}
                  </small>
                </div>
                <div className="grp-row-right">
                  <b className="num">{money(g.total_paise)}</b>
                  <ArrowUpRight size={16} strokeWidth={1.8} aria-hidden />
                </div>
              </a>
            ))}
          </div>
        )}
      </section>
    </section>
  );
}

function JoinGroup({ session }: { session: string }) {
  const router = useRouter();
  const [token, setToken] = useState(() =>
    typeof window !== "undefined" && window.location.hash.includes("token=")
      ? extractToken(window.location.hash)
      : "",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (window.location.hash.includes("token=")) {
      history.replaceState(null, "", "/groups/join");
    }
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const cleaned = extractToken(token);
    if (!cleaned) {
      setError("Missing invite token.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const g = await api<GroupView>("/groups/join", session, {
        token: cleaned,
      });
      router.replace("/groups/" + encodeURIComponent(g.group_id));
    } catch (err) {
      setError(explain(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="grp-join-page">
      <Link className="grp-back" href="/groups">
        <ArrowLeft size={14} strokeWidth={2} aria-hidden /> Back to groups
      </Link>
      <span className="grp-kicker">Group invitation</span>
      <h1 className="grp-title">Join group order</h1>
      <p className="grp-lead">
        Joining shares your display name. Your diet and listed allergen
        exclusions are checked privately on the server and are not shown to
        other participants.
      </p>
      {error && (
        <p role="alert" className="warn grp-alert">
          {error}
        </p>
      )}
      <form className="grp-join-form stack" onSubmit={submit}>
        <label>
          Invite token
          <input
            type="text"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Paste invitation token"
            required
          />
        </label>
        <div className="row wrap">
          <button className="btn" type="submit" disabled={busy}>
            <Link2 size={15} aria-hidden /> Join group
          </button>
          <Link className="outline" href="/groups">
            Back to groups
          </Link>
        </div>
      </form>
    </section>
  );
}

function GroupDetail({ id, session }: { id: string; session: string }) {
  const [group, setGroup] = useState<GroupView>();
  const [inviteUrl, setInviteUrl] = useState("");
  const [dishes, setDishes] = useState<SearchResult>();
  const [query, setQuery] = useState("");
  const [shared, setShared] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [reviewOpen, setReviewOpen] = useState(false);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [decisionNote, setDecisionNote] = useState<GroupDecision>();
  const base = "/groups/" + encodeURIComponent(id);

  async function refresh() {
    setGroup(await api<GroupView>(base, session));
  }

  useEffect(() => {
    let active = true;
    api<GroupView>(base, session)
      .then((g) => {
        if (active) setGroup(g);
      })
      .catch((e) => {
        if (active) setError(explain(e));
      });
    return () => {
      active = false;
    };
  }, [base, session]);

  const groupStatus = group?.status;
  const groupRestaurantId = group?.restaurant_id;

  useEffect(() => {
    if (groupStatus !== "open") return;
    let active = true;
    const params = new URLSearchParams({ page_size: "6" });
    if (query.trim()) params.set("q", query.trim());
    const url = groupRestaurantId
      ? "/restaurants/" +
        encodeURIComponent(groupRestaurantId) +
        "/menu?" +
        params.toString()
      : "/restaurants/search?" + params.toString();
    api<SearchResult>(url, session)
      .then((r) => {
        if (active) setDishes(r);
      })
      .catch((e) => {
        if (active) setError(explain(e));
      });
    return () => {
      active = false;
    };
  }, [groupStatus, groupRestaurantId, query, session]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setToast("");
    try {
      await action();
    } catch (e) {
      setError(explain(e));
      await refresh().catch(() => {});
    } finally {
      setBusy(false);
    }
  }

  if (!group) {
    return error ? (
      <section className="grp-join-page">
        <p role="alert" className="warn grp-alert">
          {error}
        </p>
        <Link className="outline" href="/groups">
          Back to groups
        </Link>
      </section>
    ) : (
      <Loader />
    );
  }

  const pending = group.pending_approval;
  const stepIndex =
    group.status === "open" ? 0 : group.status === "locked" ? 1 : 2;
  const overBudget =
    group.remaining_budget_paise !== null && group.remaining_budget_paise < 0;

  return (
    <section className="grp-page">
      <header className="grp-head">
        <div>
          <Link className="grp-back" href="/groups">
            <ArrowLeft size={14} strokeWidth={2} aria-hidden /> Back to groups
          </Link>
          <span className="grp-kicker">Group order · {group.city}</span>
          <h1 className="grp-title">
            {group.restaurant_name || "Choose a restaurant"}
          </h1>
        </div>
        <div className="row wrap">
          <span className={`badge ${statusBadgeClass[group.status]}`}>
            {statusLabel[group.status]}
          </span>
          <button
            type="button"
            className="icon"
            disabled={busy}
            aria-label="Refresh group order"
            onClick={() => run(refresh)}
          >
            <RefreshCw size={17} aria-hidden />
          </button>
        </div>
      </header>

      {group.status !== "cancelled" && (
        <ol className="grp-steps" aria-label="Group order status">
          {["Open for items", "Ready for approval", "Order placed"].map(
            (labelText, idx) => (
              <li
                key={labelText}
                className={
                  idx < stepIndex
                    ? "is-done"
                    : idx === stepIndex
                      ? "is-active"
                      : ""
                }
              >
                <span className="num">0{idx + 1}</span>
                <span>{labelText}</span>
              </li>
            ),
          )}
        </ol>
      )}

      {error && (
        <p role="alert" className="warn grp-alert">
          {error}
        </p>
      )}
      {toast && (
        <p role="status" className="note">
          {toast}
        </p>
      )}
      {decisionNote && (
        <div className="note stack" role="status">
          <strong>{decisionNote.message}</strong>
          {decisionNote.order_id && (
            <a
              className="textlink"
              href={"/orders/" + encodeURIComponent(decisionNote.order_id)}
            >
              Track order {decisionNote.order_reference}
            </a>
          )}
        </div>
      )}

      {group.status === "ordered" && group.order_id && (
        <section className="grp-ordered-banner">
          <div>
            <h2>Order placed</h2>
            <p className="num">
              Reference <strong>{group.order_reference}</strong> · Combined
              total <strong>{money(group.total_paise)}</strong>
            </p>
          </div>
          <a
            className="btn"
            href={"/orders/" + encodeURIComponent(group.order_id)}
          >
            Track delivery
          </a>
        </section>
      )}

      <div className="grp-detail-grid">
        {/* Left: Shared basket, invite controls, dish browser */}
        <div className="grp-main-col">
          {group.is_host && group.status === "open" && (
            <section className="grp-band" aria-label="Invitation controls">
              <div className="between">
                <h2>Invitation link</h2>
                <span
                  className={`badge ${group.invite_active ? "badge-leaf" : "badge-neutral"}`}
                >
                  {group.invite_active ? "Active" : "Revoked / expired"}
                </span>
              </div>
              <small className="grp-muted-copy">
                Expires {date(group.invite_expires_at)}. Rotating issues a new
                link and immediately disables any previous link.
              </small>
              {inviteUrl && (
                <input
                  aria-label="New invite link"
                  readOnly
                  value={inviteUrl}
                  onFocus={(e) => e.currentTarget.select()}
                />
              )}
              <div className="row wrap">
                <button
                  type="button"
                  className="outline"
                  disabled={busy}
                  onClick={() =>
                    run(async () => {
                      const inv = await api<GroupInvite>(
                        base + "/invite/rotate",
                        session,
                        {},
                      );
                      if (inv.invite_path) {
                        const url = window.location.origin + inv.invite_path;
                        setInviteUrl(url);
                        setToast("New invite link created.");
                      }
                      await refresh();
                    })
                  }
                >
                  <Link2 size={15} aria-hidden />{" "}
                  {group.invite_active ? "Rotate link" : "Create new link"}
                </button>
                {inviteUrl && (
                  <button
                    type="button"
                    className="outline"
                    disabled={busy}
                    onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(inviteUrl);
                        setToast("Invite link copied.");
                      } catch {
                        setToast("Select and copy the invite link manually.");
                      }
                    }}
                  >
                    <Copy size={15} aria-hidden /> Copy
                  </button>
                )}
                {group.invite_active && (
                  <button
                    type="button"
                    className="danger"
                    disabled={busy}
                    onClick={() =>
                      run(async () => {
                        await api<GroupInvite>(
                          base + "/invite/revoke",
                          session,
                          {},
                        );
                        setInviteUrl("");
                        setToast("Invite link revoked.");
                        await refresh();
                      })
                    }
                  >
                    Revoke link
                  </button>
                )}
              </div>
            </section>
          )}

          <section className="grp-band" aria-label="Combined order basket">
            <div className="between">
              <h2>Combined order</h2>
              <strong className="grp-total-figure num">
                {money(group.total_paise)}
              </strong>
            </div>

            {group.is_host && group.effective_budget_paise !== null && (
              <div className="grp-budget">
                <progress
                  className={overBudget ? "over" : ""}
                  aria-label="Group spending against host limit"
                  max={group.effective_budget_paise}
                  value={Math.min(
                    group.total_paise,
                    group.effective_budget_paise,
                  )}
                />
                <small className={`num${overBudget ? " warn" : " grp-muted-copy"}`}>
                  Host limit {money(group.effective_budget_paise)} ·{" "}
                  {overBudget
                    ? `${money(Math.abs(group.remaining_budget_paise ?? 0))} over`
                    : `${money(group.remaining_budget_paise ?? 0)} remaining`}
                </small>
              </div>
            )}

            {!group.items.length ? (
              <Empty>No dishes added yet.</Empty>
            ) : (
              <div className="grp-items bill">
                {group.items.map((item) => (
                  <div key={item.item_id} className="grp-line">
                    <div className="between">
                      <strong>
                        {item.name} · {item.shared ? "Shared" : "Individual"}
                      </strong>
                      <b className="num">{money(item.subtotal_paise)}</b>
                    </div>
                    <small className="num grp-muted-copy">
                      {item.owner_display_name}
                      {item.is_owner ? " (You)" : ""} · {item.quantity} ×{" "}
                      {money(item.unit_price_paise)} · {item.dish_id}
                    </small>
                    {!item.eligible && (
                      <p className="warn grp-line-warn">
                        <ShieldAlert size={15} aria-hidden />
                        <span>
                          {item.reasons.map(explain).join(" ")}{" "}
                          {item.blocked_by.length > 0 &&
                            `(blocked by: ${item.blocked_by.join(", ")})`}
                        </span>
                      </p>
                    )}
                    {item.is_owner && group.status === "open" && (
                      <div className="row wrap grp-item-actions">
                        <div className="row qty">
                          <button
                            type="button"
                            disabled={busy || item.quantity <= 1}
                            aria-label={"Decrease " + item.name}
                            onClick={() =>
                              run(async () => {
                                setGroup(
                                  await api<GroupView>(
                                    base + "/items/" + item.item_id,
                                    session,
                                    {
                                      quantity: item.quantity - 1,
                                      expected_version: group.version,
                                    },
                                    "PATCH",
                                  ),
                                );
                              })
                            }
                          >
                            <Minus size={14} aria-hidden />
                          </button>
                          <span className="num">{item.quantity}</span>
                          <button
                            type="button"
                            disabled={busy || item.quantity >= 20}
                            aria-label={"Increase " + item.name}
                            onClick={() =>
                              run(async () => {
                                setGroup(
                                  await api<GroupView>(
                                    base + "/items/" + item.item_id,
                                    session,
                                    {
                                      quantity: item.quantity + 1,
                                      expected_version: group.version,
                                    },
                                    "PATCH",
                                  ),
                                );
                              })
                            }
                          >
                            <Plus size={14} aria-hidden />
                          </button>
                        </div>
                        <button
                          type="button"
                          className="outline"
                          disabled={busy}
                          onClick={() =>
                            run(async () => {
                              setGroup(
                                await api<GroupView>(
                                  base + "/items/" + item.item_id,
                                  session,
                                  {
                                    shared: !item.shared,
                                    expected_version: group.version,
                                  },
                                  "PATCH",
                                ),
                              );
                            })
                          }
                        >
                          Make {item.shared ? "individual" : "shared"}
                        </button>
                        <button
                          type="button"
                          className="danger"
                          disabled={busy}
                          aria-label={"Remove " + item.name}
                          onClick={() =>
                            run(async () => {
                              setGroup(
                                await api<GroupView>(
                                  base +
                                    "/items/" +
                                    item.item_id +
                                    "?expected_version=" +
                                    group.version,
                                  session,
                                  undefined,
                                  "DELETE",
                                ),
                              );
                            })
                          }
                        >
                          <Trash2 size={14} aria-hidden /> Remove
                        </button>
                      </div>
                    )}
                  </div>
                ))}
                <div className="grp-totals num">
                  <div className="between">
                    <span>Subtotal</span>
                    <span>{money(group.subtotal_paise)}</span>
                  </div>
                  <div className="between">
                    <span>Delivery</span>
                    <span>{money(group.delivery_paise)}</span>
                  </div>
                  <div className="between">
                    <span>Other fees</span>
                    <span>{money(group.fees_paise)}</span>
                  </div>
                  <div className="between total">
                    Combined total <b>{money(group.total_paise)}</b>
                  </div>
                  {group.delivery && (
                    <small className="grp-muted-copy">
                      Estimated {group.delivery.eta_minutes} min · simulated
                    </small>
                  )}
                </div>
              </div>
            )}

            {!group.valid && group.items.length > 0 && (
              <p className="warn">
                Needs attention · {group.reasons.map(explain).join(" ")}
              </p>
            )}

            {group.is_host ? (
              <div className="row wrap grp-host-actions">
                {group.status === "open" && group.items.length > 0 && (
                  <button
                    type="button"
                    className="btn"
                    disabled={busy || !group.valid}
                    onClick={() =>
                      run(async () => {
                        const updated = await api<GroupView>(
                          base + "/review",
                          session,
                          { expected_version: group.version },
                        );
                        setGroup(updated);
                        setReviewOpen(true);
                      })
                    }
                  >
                    Review &amp; approve checkout
                  </button>
                )}
                {group.status === "locked" && (
                  <>
                    <button
                      type="button"
                      className="btn"
                      disabled={busy}
                      onClick={() =>
                        run(async () => {
                          if (pending) {
                            setReviewOpen(true);
                            return;
                          }
                          const updated = await api<GroupView>(
                            base + "/review",
                            session,
                            { expected_version: group.version },
                          );
                          setGroup(updated);
                          setReviewOpen(true);
                        })
                      }
                    >
                      {pending ? "Review pending decision" : "Preview checkout"}
                    </button>
                    <button
                      type="button"
                      className="outline"
                      disabled={busy}
                      onClick={() =>
                        run(async () => {
                          setGroup(
                            await api<GroupView>(base + "/reopen", session, {
                              expected_version: group.version,
                            }),
                          );
                          setReviewOpen(false);
                          setToast("Group reopened for changes.");
                        })
                      }
                    >
                      Reopen group
                    </button>
                  </>
                )}
                {(group.status === "open" || group.status === "locked") && (
                  <button
                    type="button"
                    className="danger"
                    disabled={busy}
                    onClick={() => setCancelOpen(true)}
                  >
                    Cancel group
                  </button>
                )}
              </div>
            ) : (
              <small className="grp-muted-copy">
                Only the host can finalize the combined order and approve
                checkout. No split payments.
              </small>
            )}
          </section>

          {group.status === "open" && (
            <section className="grp-band" aria-label="Add dishes to group">
              <div className="between">
                <h2>Add dishes</h2>
                <label className="acct-check-row">
                  <input
                    type="checkbox"
                    checked={shared}
                    onChange={(e) => setShared(e.target.checked)}
                  />
                  <span>Share with group</span>
                </label>
              </div>
              <div className="grp-search-field">
                <Search size={16} aria-hidden />
                <input
                  type="search"
                  aria-label="Search eligible dishes"
                  placeholder="Find a dish"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </div>
              {!dishes ? (
                <Loader />
              ) : !dishes.items.length ? (
                <Empty>No compatible dishes available right now.</Empty>
              ) : (
                <div className="grp-dish-ledger">
                  {dishes.items.map((x) => {
                    const r =
                      "restaurant" in x ? x.restaurant : dishes.restaurant!;
                    const d = "dish" in x ? x.dish : x;
                    return (
                      <article className="grp-dish-item" key={d.id}>
                        <div className="grp-dish-copy">
                          <div className="between">
                            <strong>{d.name}</strong>
                            <b className="num">{money(d.price.unit_paise)}</b>
                          </div>
                          <small className="grp-muted-copy">
                            {r.name} · {diets[d.veg_type] || d.veg_type}
                            {d.jain_friendly ? " · Jain" : ""} ·{" "}
                            <Star size={12} aria-hidden /> {d.rating} ·{" "}
                            <Clock size={12} aria-hidden /> ~
                            {d.delivery.eta_minutes} min · Spice {d.spice_level}
                            /5
                          </small>
                        </div>
                        <button
                          type="button"
                          className="outline food-add"
                          disabled={busy || !r.available || !d.eligible}
                          onClick={() =>
                            run(async () => {
                              setGroup(
                                await api<GroupView>(base + "/items", session, {
                                  dish_id: d.id,
                                  quantity: 1,
                                  shared,
                                  expected_version: group.version,
                                }),
                              );
                              setToast(
                                `Added ${d.name} (${shared ? "shared" : "individual"}).`,
                              );
                            })
                          }
                        >
                          Add {shared ? "shared" : "item"}
                        </button>
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          )}
        </div>

        {/* Right: Participant roster & subtotals */}
        <aside className="grp-side-col" aria-label="Participants and totals">
          <section className="grp-side-block">
            <h2>Participants ({group.participants.length})</h2>
            <ul className="grp-roster">
              {group.participants.map((p, idx) => (
                <li key={idx}>
                  <span className="grp-avatar" aria-hidden>
                    {initials(p.display_name)}
                  </span>
                  <div>
                    <strong>
                      {p.display_name}
                      {p.is_you ? " (You)" : ""}
                    </strong>
                    <small>{p.role === "host" ? "Host" : "Guest"}</small>
                    {p.is_you && p.diet && (
                      <small className="grp-private-note">
                        {diets[p.diet] || p.diet}
                        {p.allergens && p.allergens.length
                          ? " · Excludes " + p.allergens.map(label).join(", ")
                          : " · No listed exclusions"}
                      </small>
                    )}
                  </div>
                </li>
              ))}
            </ul>
            <p className="grp-privacy-note">
              {group.has_shared_restrictions
                ? "Active dietary or allergen restrictions apply to shared dishes. "
                : ""}
              Shared dishes are checked against every participant&apos;s
              restrictions without revealing private profile details. Individual
              items must satisfy both your restrictions and the host&apos;s
              order restrictions.
            </p>
          </section>

          <section className="grp-side-block">
            <h2>Contributions</h2>
            <dl className="grp-contrib-list">
              {group.participant_totals.map((pt, idx) => (
                <div key={idx}>
                  <dt>
                    {pt.display_name}
                    {pt.is_you ? " (You)" : ""}
                    <small>
                      {pt.item_count} item{pt.item_count === 1 ? "" : "s"}
                    </small>
                  </dt>
                  <dd className="num">{money(pt.subtotal_paise)}</dd>
                </div>
              ))}
            </dl>
          </section>
        </aside>
      </div>

      {reviewOpen && pending && (
        <Dialog
          title={
            pending.kind === "additional"
              ? "Second approval required"
              : "Review group checkout"
          }
          close={() => setReviewOpen(false)}
        >
          {pending.kind === "additional" && (
            <p className="warn">
              Above ₹2,000. No order was created yet. Review the combined total
              again and approve separately.
            </p>
          )}
          <div className="bill">
            <h3>{pending.summary.restaurant_name}</h3>
            {pending.summary.items.map((l, idx) => (
              <div key={idx} className="between">
                <span>
                  {l.quantity} × {l.name}
                </span>
                <b className="num">{money(l.subtotal_paise)}</b>
              </div>
            ))}
            <div className="between total">
              Total <b className="num">{money(pending.summary.total_paise)}</b>
            </div>
          </div>
          <div className="approval-meta">
            <span>Expires {date(pending.expires_at)}</span>
            <span className="badge badge-neutral">Simulated</span>
          </div>
          <div className="approval-actions">
            <button
              type="button"
              className="outline"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  const res = await api<GroupDecision>(
                    base + "/approvals/" + pending.approval_id + "/decision",
                    session,
                    { decision: "reject" },
                  );
                  setDecisionNote(res);
                  setReviewOpen(false);
                  await refresh();
                })
              }
            >
              Reject
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  const res = await api<GroupDecision>(
                    base + "/approvals/" + pending.approval_id + "/decision",
                    session,
                    { decision: "approve" },
                  );
                  setDecisionNote(res);
                  await refresh();
                  if (res.status === "awaiting_additional_approval") {
                    setReviewOpen(true);
                  } else {
                    setReviewOpen(false);
                  }
                })
              }
            >
              {pending.kind === "additional"
                ? "Approve high-value group order"
                : "Approve group order"}
            </button>
          </div>
        </Dialog>
      )}

      {cancelOpen && (
        <Dialog title="Cancel group order?" close={() => setCancelOpen(false)}>
          <p>
            This revokes the invite link and closes the group for everyone.
          </p>
          <div className="approval-actions">
            <button
              type="button"
              className="outline"
              onClick={() => setCancelOpen(false)}
            >
              Keep open
            </button>
            <button
              type="button"
              className="danger"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  setCancelOpen(false);
                  setGroup(
                    await api<GroupView>(base + "/cancel", session, {
                      expected_version: group.version,
                    }),
                  );
                })
              }
            >
              Confirm cancellation
            </button>
          </div>
        </Dialog>
      )}
    </section>
  );
}
