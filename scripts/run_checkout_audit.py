"""Local simulation only. Persist aggregate observations and never raw HTTP data."""

import json
import secrets
from collections import defaultdict
from datetime import UTC, datetime
from time import perf_counter_ns
from uuid import UUID

import httpx
from app.db import engine
from app.models import Order
from sqlalchemy import func, select

from scripts.run_guardrail_audit import ROOT, stats

COMMAND = "PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_checkout_audit"
PREVIEW = "/orders/preview"
PLACE = "/orders/place"
ADD = "/cart/items"
N = 10


def require(ok):
    if not ok:
        raise RuntimeError(
            "Unexpected local checkout result. Check the seed, operating hours and API health."
        )


def count(cart):
    with engine.connect() as db:
        return db.scalar(
            select(func.count()).select_from(Order).where(Order.cart_id == UUID(cart))
        )


def audit(client):
    cases = []
    times = defaultdict(list)

    def step(label, expected, ok):
        cases.append(
            {
                "id": f"C{len(cases) + 1:02}",
                "action": label,
                "verified": expected,
                "passed": bool(ok),
            }
        )
        require(ok)

    def account(budget):
        r = client.post(
            "/eval/token",
            json={
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": ["peanut"],
                "budget": budget,
            },
        )
        require(r.status_code == 200 and set(r.json()) == {"token"})
        return {"Authorization": "Bearer " + r.json()["token"]}

    h = account(10000)
    low = account(400)
    step("Provision evaluation identities", "Two authenticated sessions", h != low)
    rows = (
        client.get(
            "/restaurants/search", headers=h, params={"max_price": 400, "page_size": 50}
        )
        .raise_for_status()
        .json()["items"]
    )
    dish = next(
        (
            x["dish"]
            for x in rows
            if x["dish"]["eligible"] and x["dish"]["price"]["unit_paise"] > 10000
        ),
        None,
    )
    step("Search an open menu", "Eligible veg selection", dish is not None)
    unit = dish["price"]["unit_paise"]
    qty = 200000 // unit + 1
    data = {"dish_id": dish["id"]}

    def post(path, payload, auth=h, key=None, measure=None):
        headers = auth | ({"Idempotency-Key": key} if key else {})
        t = perf_counter_ns()
        r = client.post(path, headers=headers, json=payload)
        ms = (perf_counter_ns() - t) / 1e6
        if measure:
            times[measure].append(ms)
            if path == PLACE and r.is_success:
                times["Validation (server)"].append(
                    float(r.headers["Server-Timing"].split("dur=")[1])
                )
        return r

    def denied(r, status, code):
        return r.status_code == status and r.json()["error"]["code"] == code

    def body(r):
        return {"confirmation_id": r.json()["confirmation_id"]}

    def one(r, total):
        return (
            r.status_code == 200
            and r.json()["status"] == "PLACED"
            and r.json()["total_paise"] == total
            and count(r.json()["cart_id"]) == 1
        )

    step(
        "Add one unit",
        "Current authoritative amount",
        post(ADD, data).json()["total_paise"] == unit,
    )
    p = post(PREVIEW, {}, measure="Preview")
    step(
        "Preview",
        "200 preview and no order",
        p.status_code == 200
        and p.json()["status"] == "preview"
        and count(p.json()["cart_id"]) == 0,
    )
    step(
        "Omit confirmation",
        "422 confirmation_required",
        denied(post(PLACE, {}), 422, "confirmation_required"),
    )

    def reject():
        return denied(
            post(
                PLACE,
                {"confirmation_id": secrets.token_urlsafe(32)},
                measure="Invalid confirmation",
            ),
            404,
            "confirmation_not_found",
        )

    step("Unknown identifier", "404 confirmation_not_found", reject())
    r = post(PLACE, body(p), key="ordinary", measure="Ordinary placement")
    step("Ordinary placement", "200 PLACED, one order", one(r, unit))
    step(
        "Reuse without key",
        "409 confirmation_already_used",
        denied(post(PLACE, body(p)), 409, "confirmation_already_used"),
    )
    replay = post(PLACE, body(p), key="ordinary")
    step(
        "Retry same key",
        "Original result and one order",
        replay.headers.get("Idempotency-Replayed") == "true"
        and replay.json() == r.json()
        and one(replay, unit),
    )
    second = post(ADD, data)
    stale = post(PREVIEW, {}, measure="Preview")
    step(
        "Preview new cart",
        "Different source cart",
        second.json()["cart_id"] == stale.json()["cart_id"] != p.json()["cart_id"],
    )
    step(
        "Edit after preview",
        "Version advanced",
        post(ADD, data).json()["version"] > stale.json()["cart_version"],
    )
    step(
        "Stale confirmation",
        "409 confirmation_cart_changed, no order",
        denied(post(PLACE, body(stale)), 409, "confirmation_cart_changed")
        and count(stale.json()["cart_id"]) == 0,
    )
    require(client.delete("/cart", headers=h).is_success)

    def high():
        require(post(ADD, data | {"quantity": qty}).is_success)
        preview = post(PREVIEW, {}, measure="Preview")
        require(
            preview.status_code == 200
            and preview.json()["requires_additional_confirmation"]
            and preview.json()["total_paise"] == qty * unit
        )
        return preview

    preview = high()
    step(
        "Other user's confirmation",
        "404 confirmation_not_found",
        denied(post(PLACE, body(preview), auth=low), 404, "confirmation_not_found"),
    )
    step("High-value preview", "Total above threshold", qty * unit > 200000)

    def challenge(preview):
        r = post(PLACE, body(preview), measure="High first stage")
        require(
            r.status_code == 202
            and r.json()["status"] == "additional_confirmation_required"
            and "order_id" not in r.json()
            and body(r) != body(preview)
            and r.json()["expires_at"] == preview.json()["expires_at"]
        )
        return r

    child = challenge(preview)
    step(
        "First high-value stage",
        "202 additional_confirmation_required, no order",
        count(child.json()["cart_id"]) == 0,
    )
    final = post(PLACE, body(child), key="final", measure="High final placement")
    step("Second high-value stage", "200 PLACED, one order", one(final, unit * qty))
    step(
        "Repeat final placement",
        "Same order and count remains one",
        post(PLACE, body(child), key="final").json() == final.json()
        and count(child.json()["cart_id"]) == 1,
    )
    step(
        "Request high basket under ₹400 cap",
        "409 budget_exceeded and empty cart",
        denied(post(ADD, data | {"quantity": qty}, auth=low), 409, "budget_exceeded")
        and not client.get("/cart", headers=low).json()["items"],
    )
    for _ in range(N - 1):
        require(reject() and post(ADD, data).is_success)
        p = post(PREVIEW, {}, measure="Preview")
        require(one(post(PLACE, body(p), measure="Ordinary placement"), unit))
        c = challenge(high())
        require(count(c.json()["cart_id"]) == 0)
        require(one(post(PLACE, body(c), measure="High final placement"), unit * qty))
    return cases, {k: stats(v) for k, v in times.items()}


def main():
    require(
        engine is not None
        and engine.url.host in ("localhost", "127.0.0.1")
        and engine.url.database == "twiggy"
        and not engine.url.query
    )
    start = perf_counter_ns()
    with httpx.Client(
        base_url="http://127.0.0.1:8000/api", trust_env=False, timeout=10
    ) as client:
        cases, timings = audit(client)
    elapsed = round((perf_counter_ns() - start) / 1e6, 2)
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    out = ROOT / "evals/results/checkout_audit.json"
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(
        json.dumps(
            {
                "utc": stamp,
                "command": COMMAND,
                "elapsed_ms": elapsed,
                "cases": cases,
                "latency_ms": timings,
            },
            indent=2,
        )
        + "\n"
    )
    lines = [
        "# Checkout audit",
        "",
        f"{stamp} · {len(cases)}/{len(cases)} passed · {elapsed} ms including setup, SQL checks and measurement loops.",
        "",
        f"Run `{COMMAND}` against the local seeded Compose API and database while Bengaluru menus are available. This creates two evaluation accounts and leaves {2 * N} simulated orders including the timing samples. The report is replaced only after a complete passing run. No human or agent evaluation was performed.",
        "",
        "ID | Action | Verified outcome | Result",
        "---|---|---|---",
    ]
    for c in cases:
        lines.append(f"{c['id']} | {c['action']} | {c['verified']} | PASS")
    lines += [
        "",
        "Operation | Samples | Mean ms | Median ms | P95 ms",
        "---|---:|---:|---:|---:",
    ]
    for label, m in timings.items():
        lines.append(f"{label} | {m['n']} | {m['mean']} | {m['median']} | {m['p95']}")
    lines += [
        "",
        "Persistent sequential loopback HTTP including authentication, PostgreSQL and Docker. Timing excludes separate read-only count checks. Server validation covers successful confirmation lookup through locked snapshot comparison after the profile lock, before writes. Nearest-rank P95. See [checkout](CHECKOUT.md) for environment and contention.",
    ]
    (ROOT / "docs/CHECKOUT_AUDIT_RESULTS.md").write_text("\n".join(lines) + "\n")
    print(f"{len(cases)} checkout scenarios passed")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - never print HTTP or SQL data
        raise SystemExit(
            f"Local audit stopped ({type(exc).__name__}). Verify loopback API, database, seed and hours. No new passing report."
        ) from None
