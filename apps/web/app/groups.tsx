"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Users,
  Link2,
  Copy,
  RefreshCw,
  ShieldAlert,
  Minus,
  Plus,
  Trash2,
  Star,
  Clock,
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
type Restaurant = { id: string; name: string; cuisine: string; available: boolean };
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
    <section className="stack">
      <div className="between">
        <div>
          <span className="eyebrow">Shared ordering</span>
          <h1>Group orders</h1>
        </div>
        <button className="btn" disabled={busy} onClick={create}>
          <Users /> Create group order
        </button>
      </div>
      <p>
        Invite others to add dishes to one shared order. Only the host approves
        and places checkout. No split payments or group chat.
      </p>
      {error && (
        <p role="alert" className="warn">
          {error}
        </p>
      )}
      {note && (
        <p role="status" className="note">
          {note}
        </p>
      )}
      {created && (
        <div className="panel stack">
          <h2>Invite link ready</h2>
          <small>
            Share this link only with people joining this order. It is shown once
            and expires {date(created.invite_expires_at)}.
          </small>
          <input
            aria-label="Shareable invite link"
            readOnly
            value={shareUrl}
            onFocus={(e) => e.currentTarget.select()}
          />
          <div className="row wrap">
            <button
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
              <Copy /> Copy link
            </button>
            <a
              className="btn"
              href={"/groups/" + encodeURIComponent(created.group_id)}
            >
              Open group order
            </a>
          </div>
        </div>
      )}
      <form className="panel stack" onSubmit={join}>
        <h2>Join a group order</h2>
        <label>
          Invite link or token
          <input
            type="text"
            value={inviteInput}
            onChange={(e) => setInviteInput(e.target.value)}
            placeholder="Paste invitation link or token"
            required
          />
        </label>
        <button className="outline" type="submit" disabled={busy}>
          <Link2 /> Join group
        </button>
      </form>
      <div className="stack">
        <h2>Your group orders</h2>
        {!items ? (
          <Loader />
        ) : !items.length ? (
          <Empty>No group orders yet. Create one or join with an invite link.</Empty>
        ) : (
          items.map((g) => (
            <a
              key={g.group_id}
              href={"/groups/" + encodeURIComponent(g.group_id)}
              className="panel stack"
            >
              <div className="between">
                <strong>{g.restaurant_name || "New group order"}</strong>
                <span className="badge">{statusLabel[g.status]}</span>
              </div>
              <small>
                {g.is_host ? "Host" : "Participant"} · {g.city} ·{" "}
                {g.participant_count} joined · {g.item_count} item
                {g.item_count === 1 ? "" : "s"} · {money(g.total_paise)}
              </small>
              <small>Updated {date(g.updated_at)}</small>
            </a>
          ))
        )}
      </div>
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
      const g = await api<GroupView>("/groups/join", session, { token: cleaned });
      router.replace("/groups/" + encodeURIComponent(g.group_id));
    } catch (err) {
      setError(explain(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="narrow panel stack">
      <span className="eyebrow">Group invitation</span>
      <h1>Join group order</h1>
      <p>
        Joining shares your display name. Your diet and listed allergen
        exclusions are checked privately on the server and are not shown to
        other participants.
      </p>
      {error && (
        <p role="alert" className="warn">
          {error}
        </p>
      )}
      <form className="stack" onSubmit={submit}>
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
            <Link2 /> Join group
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
      <section className="narrow panel stack">
        <p role="alert" className="warn">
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

  return (
    <section className="stack">
      <div className="between">
        <div>
          <span className="eyebrow">Group order · {group.city}</span>
          <h1>{group.restaurant_name || "Choose a restaurant"}</h1>
        </div>
        <div className="row wrap">
          <span className="badge">{statusLabel[group.status]}</span>
          <button
            className="icon"
            disabled={busy}
            aria-label="Refresh group order"
            onClick={() => run(refresh)}
          >
            <RefreshCw />
          </button>
        </div>
      </div>

      {error && (
        <p role="alert" className="warn">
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
        <div className="panel stack">
          <h2>Order placed</h2>
          <p>
            Reference <strong>{group.order_reference}</strong> · Combined total{" "}
            <strong>{money(group.total_paise)}</strong>
          </p>
          <a
            className="btn"
            href={"/orders/" + encodeURIComponent(group.order_id)}
          >
            Track delivery
          </a>
        </div>
      )}

      {group.is_host && group.status === "open" && (
        <div className="panel stack">
          <div className="between">
            <h2>Invitation link</h2>
            <span className="badge">
              {group.invite_active ? "Active" : "Revoked / expired"}
            </span>
          </div>
          <small>
            Expires {date(group.invite_expires_at)}. Rotating issues a new link
            and immediately disables any previous link.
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
              <Link2 /> {group.invite_active ? "Rotate link" : "Create new link"}
            </button>
            {inviteUrl && (
              <button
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
                <Copy /> Copy
              </button>
            )}
            {group.invite_active && (
              <button
                className="danger"
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    await api<GroupInvite>(base + "/invite/revoke", session, {});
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
        </div>
      )}

      <div className="panel stack">
        <h2>Participants ({group.participants.length})</h2>
        <div className="row wrap chips">
          {group.participants.map((p, idx) => (
            <div className="note" key={idx}>
              <strong>
                {p.display_name}
                {p.is_you ? " (You)" : ""}
              </strong>{" "}
              · {p.role === "host" ? "Host" : "Guest"}
              {p.is_you && p.diet && (
                <small className="block">
                  {diets[p.diet] || p.diet}
                  {p.allergens && p.allergens.length
                    ? " · Excludes " + p.allergens.map(label).join(", ")
                    : " · No listed exclusions"}
                </small>
              )}
            </div>
          ))}
        </div>
        <small>
          {group.has_shared_restrictions
            ? "Active dietary or allergen restrictions apply to shared dishes. "
            : ""}
          Shared dishes are automatically checked against every
          participant&apos;s restrictions without revealing private profile
          details. Individual items must satisfy both your restrictions and the
          host&apos;s order restrictions.
        </small>
      </div>

      <div className="panel stack">
        <div className="between">
          <h2>Combined order</h2>
          <strong>{money(group.total_paise)}</strong>
        </div>
        {group.is_host && group.effective_budget_paise !== null && (
          <>
            <progress
              aria-label="Group spending against host limit"
              max={group.effective_budget_paise}
              value={group.total_paise}
            />
            <small>
              Host limit {money(group.effective_budget_paise)} ·{" "}
              {money(group.remaining_budget_paise ?? 0)} remaining
            </small>
          </>
        )}
        <div className="row wrap">
          {group.participant_totals.map((pt, idx) => (
            <small className="note" key={idx}>
              {pt.display_name}
              {pt.is_you ? " (You)" : ""}: {pt.item_count} item
              {pt.item_count === 1 ? "" : "s"} · {money(pt.subtotal_paise)}
            </small>
          ))}
        </div>

        {!group.items.length ? (
          <Empty>No dishes added yet.</Empty>
        ) : (
          <div className="bill">
            {group.items.map((item) => (
              <div key={item.item_id} className="line stack">
                <div className="between">
                  <strong>
                    {item.name} · {item.shared ? "Shared" : "Individual"}
                  </strong>
                  <b>{money(item.subtotal_paise)}</b>
                </div>
                <small>
                  {item.owner_display_name}
                  {item.is_owner ? " (You)" : ""} · {item.quantity} ×{" "}
                  {money(item.unit_price_paise)} · {item.dish_id}
                </small>
                {!item.eligible && (
                  <p className="warn">
                    <ShieldAlert size={16} />{" "}
                    {item.reasons.map(explain).join(" ")}{" "}
                    {item.blocked_by.length > 0 &&
                      `(blocked by: ${item.blocked_by.join(", ")})`}
                  </p>
                )}
                {item.is_owner && group.status === "open" && (
                  <div className="row wrap">
                    <div className="row qty">
                      <button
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
                        <Minus />
                      </button>
                      <span>{item.quantity}</span>
                      <button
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
                        <Plus />
                      </button>
                    </div>
                    <button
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
                      <Trash2 /> Remove
                    </button>
                  </div>
                )}
              </div>
            ))}
            <div className="between">
              Subtotal<span>{money(group.subtotal_paise)}</span>
            </div>
            <div className="between">
              Delivery<span>{money(group.delivery_paise)}</span>
            </div>
            <div className="between">
              Other fees<span>{money(group.fees_paise)}</span>
            </div>
            <div className="between total">
              Combined total <b>{money(group.total_paise)}</b>
            </div>
            {group.delivery && (
              <small>Estimated {group.delivery.eta_minutes} min · simulated</small>
            )}
          </div>
        )}

        {!group.valid && group.items.length > 0 && (
          <p className="warn">
            Needs attention · {group.reasons.map(explain).join(" ")}
          </p>
        )}

        {group.is_host ? (
          <div className="row wrap">
            {group.status === "open" && group.items.length > 0 && (
              <button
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
                className="danger"
                disabled={busy}
                onClick={() => setCancelOpen(true)}
              >
                Cancel group
              </button>
            )}
          </div>
        ) : (
          <small>
            Only the host can finalize the combined order and approve checkout.
            No split payments.
          </small>
        )}
      </div>

      {group.status === "open" && (
        <div className="panel stack">
          <div className="between">
            <h2>Add dishes</h2>
            <label className="row">
              <input
                type="checkbox"
                checked={shared}
                onChange={(e) => setShared(e.target.checked)}
              />
              Share with group
            </label>
          </div>
          <input
            type="search"
            aria-label="Search eligible dishes"
            placeholder="Find a dish"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {!dishes ? (
            <Loader />
          ) : !dishes.items.length ? (
            <Empty>No compatible dishes available right now.</Empty>
          ) : (
            <div className="cards">
              {dishes.items.map((x) => {
                const r = "restaurant" in x ? x.restaurant : dishes.restaurant!;
                const d = "dish" in x ? x.dish : x;
                return (
                  <article className="panel stack" key={d.id}>
                    <div className="between">
                      <strong>{d.name}</strong>
                      <b>{money(d.price.unit_paise)}</b>
                    </div>
                    <small>
                      {r.name} · {diets[d.veg_type] || d.veg_type}
                      {d.jain_friendly ? " · Jain" : ""}
                    </small>
                    <div className="row wrap tiny">
                      <span>
                        <Star /> {d.rating}
                      </span>
                      <span>
                        <Clock /> ~{d.delivery.eta_minutes} min
                      </span>
                      <span>Spice {d.spice_level}/5</span>
                    </div>
                    <button
                      className="outline"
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
        </div>
      )}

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
                <b>{money(l.subtotal_paise)}</b>
              </div>
            ))}
            <div className="between total">
              Total <b>{money(pending.summary.total_paise)}</b>
            </div>
          </div>
          <small>Expires {date(pending.expires_at)}</small>
          <div className="row wrap">
            <button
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
          <button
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
        </Dialog>
      )}
    </section>
  );
}
