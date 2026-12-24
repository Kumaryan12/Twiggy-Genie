export type Profile = {
  city: string;
  budget: number;
  allergens: string[];
  diet: string;
  full_name: string | null;
  address: string | null;
};
export type Identity = { session: string; account_type: string; id: string };
export type Line = {
  name: string;
  dish_id: string;
  item_id: string;
  quantity: number;
  subtotal_paise: number;
  unit_price_paise: number;
  reasons: string[];
};
export type Summary = {
  restaurant_name: string | null;
  items: Line[];
  delivery_paise: number;
  fees_paise: number;
  subtotal_paise: number;
  total_paise: number;
  effective_budget_paise: number;
  effective_allergens: string[];
  effective_diet: string;
  delivery?: { eta_minutes: number };
  constraints: {
    max_eta: number | null;
    min_spice: number | null;
    max_spice: number | null;
  };
  address?: string;
  city?: string;
  cart_id: string;
  cart_version?: number;
};
export type Cart = Summary & {
  version: number;
  remaining_budget_paise: number;
  valid: boolean;
  reasons: string[];
};
export type Tracking = {
  reference: string;
  order_id: string;
  status: string;
  timeline: { sequence: number; status: string; effective_at: string }[];
  terminal: boolean;
  placed_at: string;
  original_eta_minutes: number;
  remaining_wall_seconds: number | null;
  can_cancel: boolean;
  simulation_speed: number;
};
export type Details = { purchase: Summary; fulfilment: Tracking };
export type Approval = {
  approval_id: string;
  expires_at: string;
  state: string;
  kind: "preference" | "purchase" | "additional" | "cancel" | "clear";
  summary: Summary & {
    field: string;
    previous: number;
    proposed: number;
    status: string;
    reference: string;
    version?: number;
  };
};
export type RecommendationReason = "ordered_before" | "similar_cuisine";
export type Card = {
  recommendation_reason?: RecommendationReason | null;
  dish_id: string;
  restaurant_id: string;
  restaurant: string;
  name: string;
  diet: string;
  rating: number;
  eta_minutes: number;
  allergens_known: boolean;
  allergens: string[] | null;
  jain_friendly: boolean;
  price_paise: number;
  spice: number;
};
export type Message = {
  turn_id?: string;
  execution?: string;
  client_message_id: string;
  message: string;
  assistant_message: string | null;
  tool_trace?: {
    tool: string;
    duration_ms?: number;
    label: string;
    outcome: string;
    error_code?: string;
  }[];
  recommendations?: Card[];
  status?: string;
  error_code?: string;
  duration_ms?: number;
};
export type Decision = {
  status: string;
  assistant_message: string;
  pending_approval?: Approval;
  order?: {
    reference: string;
    order_id: string;
    total_paise: number;
    replayed: boolean;
  };
};
export type Chat = {
  conversation_id: string;
  updated_at: string;
  version: number;
  messages: Message[];
  pending_approval: Approval | null;
  last_decision?: Decision;
};
export type Reply = Message & {
  metrics: { duration_ms: number };
  pending_approval: Approval | null;
  replayed?: boolean;
};
export const chats = "/genie/conversations";
export const diets: Record<string, string> = {
  veg: "Vegetarian",
  nonveg: "Nonvegetarian",
  jain: "Jain",
  eggetarian: "Eggetarian",
  egg: "Contains egg",
};
export const tags = [
  "dairy",
  "gluten",
  "soy",
  "peanut",
  "tree_nut",
  "egg",
  "shellfish",
];
export const label = (v: string) => v.replaceAll("_", " ");
export const date = (s: string) =>
  new Date(s).toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
export const money = (v: number) => "₹" + (v / 100).toFixed(2);
export const errors: Record<string, string> = {
  invalid_credentials: "Check your email and password.",
  invalid_input: "Check the fields and try again.",
  invalid_filters: "Check the filters, including the spice range.",
  budget_exceeded: "Over budget. Reduce the quantity or choose a cheaper dish.",
  diet_violation: "This dish conflicts with your diet.",
  allergen_conflict: "This item contains an excluded allergen.",
  allergen_metadata_unknown:
    "Missing allergen details. Please choose another dish.",
  cart_restaurant_conflict:
    "Your basket belongs to another restaurant. Keep it or clear it explicitly before switching.",
  restaurant_closed: "Restaurant closed. Choose an open restaurant.",
  cart_version_conflict:
    "The basket changed elsewhere. Review its current contents.",
  cancellation_closed: "Cancellation closed. Check the latest delivery status.",
  decision_closed:
    "This review is no longer active. Check your orders before requesting another.",
  turn_busy: "Genie is still working. Refresh in a moment.",
  connection_interrupted:
    "Connection interrupted. Check current state before trying again.",
  service_unavailable:
    "Genie could not reach the ordering tools. Check the basket and orders before retrying.",
  model_timeout:
    "Genie timed out. Check any completed actions before continuing.",
  model_error:
    "Genie could not plan this request. Try a simpler request or browse manually.",
  model_auth: "The model is unavailable. Manual ordering is still available.",
  turn_timeout:
    "Request timed out. Refresh your chat and basket before continuing.",
  eta_limit_exceeded: "This exceeds your ETA limit. Choose a faster option.",
  spice_violation: "This dish falls outside your spice limits.",
  service_error: "Service unavailable. Refresh to try again.",
  model_unavailable:
    "Natural-language requests are unavailable. You can still browse.",
  rate_limited: "Request limit reached. Wait a moment or browse manually.",
  not_found: "This page or record is unavailable.",
  expired: "Your session ended. Please sign in again.",
  group_not_found: "Group order unavailable or you are not a participant.",
  group_host_only: "Only the host can perform this action.",
  group_item_not_owned: "You can only edit or remove your own items.",
  group_item_not_found: "This group item is no longer available.",
  group_invite_invalid: "This invite link is invalid.",
  group_invite_revoked: "This invite link has been revoked.",
  group_invite_expired: "This invite link has expired.",
  group_locked: "This group order is locked for checkout.",
  group_cart_locked:
    "This basket is bound to a finalized group order. Reopen or cancel the group before editing it.",
  group_checkout_required:
    "Complete checkout from the group order page so participant restrictions are rechecked.",
  group_closed: "This group order is closed.",
  group_version_conflict: "The group changed elsewhere. Review the latest items.",
  group_cart_modified: "The host basket changed outside this group. Reopen to review again.",
  group_already_ordered: "This group order has already been placed.",
  group_already_finalized: "This group order is already finalized.",
  group_not_finalized: "Finalize the group before checkout.",
  group_full: "This group order has reached its participant limit.",
  host_cart_not_empty: "Clear your personal basket before finalizing the group order.",
  city_mismatch: "Your city must match the group order city.",
  empty_cart: "Add at least one item before reviewing checkout.",
};
export function explain(e: unknown) {
  const code = e instanceof Error ? e.message : String(e);
  return Object.hasOwn(errors, code) ? errors[code] : label(code);
}
export async function api<T>(
  path: string,
  session = "",
  body?: object,
  method = body ? "POST" : "GET",
  key?: string,
): Promise<T> {
  const res = await fetch("/api" + path, {
    method,
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(75000),
    headers: {
      "X-Twiggy": "web",
      "X-Session": session,
      ...(body ? { "Content-Type": "application/json" } : {}),
      ...(key ? { "Idempotency-Key": key } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  }).catch(() => {
    throw Error("connection_interrupted");
  });
  const data = await res.json().catch(() => {
    throw Error("connection_interrupted");
  });
  if (!res.ok) {
    if (res.status >= 500) throw Error("connection_interrupted");
    if (res.status === 401 && session)
      window.dispatchEvent(new Event("expired"));
    throw Error(
      res.status === 429 ? "rate_limited" : data.error?.code || "service_error",
    );
  }
  return data;
}
