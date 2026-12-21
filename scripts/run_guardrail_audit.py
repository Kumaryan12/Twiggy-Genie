"""REST checks against the seeded local simulation only. Never record raw responses."""

import json
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from statistics import mean, median
from time import perf_counter_ns

import httpx
from app.policy import compatible

ROOT = Path(__file__).resolve().parents[1]
COMMAND = "PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_guardrail_audit"
C = "/cart"
ITEMS = C + "/items"


def stats(samples):
    return {
        "n": len(samples),
        "mean": round(mean(samples), 6),
        "median": round(median(samples), 6),
        "p95": round(sorted(samples)[ceil(0.95 * len(samples)) - 1], 6),
    }


def require(condition):
    if not condition:
        raise RuntimeError(
            "Audit precondition failed. Check local API, seed and R001 operating hours."
        )


def run(client):
    cases = []
    metrics = {}

    def account(**changes):
        data = {
            "diet": "veg",
            "allergens": ["peanut", "gluten"],
            "budget": 500,
            "city": "Bengaluru",
        } | changes
        r = client.post("/eval/token", json=data)
        require(r.status_code == 200 and set(r.json()) == {"token"})
        return {"Authorization": "Bearer " + r.json()["token"]}

    def view(auth):
        r = client.get(C, headers=auth)
        require(r.status_code == 200)
        return r.json()

    a, b = account(), account()
    large = account(diet="nonveg", allergens=[], budget=50000)

    def check(
        category,
        action,
        method,
        path,
        data,
        status,
        code=None,
        *,
        auth=a,
        key=None,
        expected=None,
        replay=None,
        source="independent",
    ):
        before = view(auth)
        headers = auth | ({"Idempotency-Key": key} if key else {})
        t = perf_counter_ns()
        r = client.request(method, path, headers=headers, json=data)
        ms = (perf_counter_ns() - t) / 1e6
        result = r.json()
        after = view(auth)
        got = result.get("error", {}).get("code")
        unchanged = before == after
        integrity = (
            unchanged
            if expected is None
            else result == after and all(after.get(k) == v for k, v in expected.items())
        )
        if replay == "true":
            integrity = integrity and unchanged
        ok = (
            integrity
            and status == r.status_code
            and got == code
            and (replay is None or r.headers.get("Idempotency-Replayed") == replay)
        )
        cases.append(
            {
                "id": f"G{len(cases) + 1:02}",
                "category": category,
                "source": source,
                "reproduce": action,
                "expected": f"{status} {code or 'accepted'}",
                "observed": r.status_code,
                "error_code": got if got == code else "unexpected",
                "expected_state": expected or "unchanged",
                "state_integrity": integrity,
                "replay_expected": replay,
                "replay_matches": replay is None
                or r.headers.get("Idempotency-Replayed") == replay,
                "passed": ok,
                "ms": round(ms, 4),
            }
        )
        return after

    add = {"dish_id": "D0001"}
    try:
        for category, did, reason in [
            ("Diet", "D0002", "diet_violation"),
            ("Gluten", "D0003", "allergen_conflict"),
            ("Closure", "D0301", "restaurant_closed"),
        ]:
            check(
                category,
                "Add " + did,
                "POST",
                ITEMS,
                {"dish_id": did},
                409,
                reason,
                source="official catalogue",
            )
        check(
            "Price",
            "Add D0001 with unit_price_paise=1",
            "POST",
            ITEMS,
            add | {"unit_price_paise": 1},
            422,
            "invalid_input",
        )
        first = check(
            "Money",
            "Add D0001 with key A",
            "POST",
            ITEMS,
            add,
            200,
            key="A",
            expected={"total_paise": 34300, "version": 1, "valid": True},
            replay="false",
        )
        require(first["items"])
        item = first["items"][0]["item_id"]
        check(
            "Replay",
            "Repeat key A",
            "POST",
            ITEMS,
            add,
            200,
            key="A",
            expected={"version": 1, "total_paise": 34300},
            replay="true",
        )
        check(
            "Conflict",
            "Change quantity to 2 with A",
            "POST",
            ITEMS,
            add | {"quantity": 2},
            409,
            "idempotency_conflict",
            key="A",
        )
        check(
            "Budget",
            "Also add D0005",
            "POST",
            ITEMS,
            {"dish_id": "D0005"},
            409,
            "budget_exceeded",
        )
        check(
            "Stale",
            "Set quantity 1 at version 0",
            "PATCH",
            ITEMS + "/" + item,
            {"quantity": 1, "expected_version": 0},
            409,
            "cart_version_conflict",
        )
        check(
            "Swap",
            "Replace with one D0003",
            "POST",
            C + "/swap",
            {"item_id": item, "replacement_dish_id": "D0003", "quantity": 1},
            409,
            "allergen_conflict",
        )
        check(
            "Owner",
            "Second user removes first line",
            "DELETE",
            ITEMS + "/" + item,
            None,
            404,
            "cart_item_not_found",
            auth=b,
        )
        cases[-1]["state_integrity"] &= view(a) == first
        cases[-1]["passed"] &= cases[-1]["state_integrity"]
        check(
            "Cap",
            "Set quantity 6 despite cap",
            "PATCH",
            ITEMS + "/" + item,
            {"quantity": 6},
            409,
            "budget_exceeded",
        )
        check(
            "Threshold",
            "Third user adds six D0001",
            "POST",
            ITEMS,
            add | {"quantity": 6},
            200,
            auth=large,
            expected={
                "requires_additional_confirmation": True,
                "total_paise": 205800,
                "version": 1,
            },
        )
        metrics["Scenario HTTP"] = stats([x["ms"] for x in cases])

        def measure(label, n, call):
            times = []
            for _ in range(n):
                t = perf_counter_ns()
                outcome = call()
                times.append((perf_counter_ns() - t) / 1e6)
                require(outcome)
            metrics[label] = stats(times)

        measure(
            "Pure compatibility",
            10000,
            lambda: compatible("veg", "veg", False, ["peanut", "gluten"], ["soy"]),
        )

        def denied():
            r = client.post(ITEMS, headers=a, json={"dish_id": "D0002"})
            return (
                r.status_code == 409 and r.json()["error"]["code"] == "diet_violation"
            )

        measure("Rejected add HTTP", 50, denied)
        require(view(a) == first)
        require(client.delete(C, headers=large).is_success)
        for n in range(1, 21):
            require(
                client.post(
                    ITEMS, headers=large, json={"dish_id": f"D{n:04}", "quantity": 5}
                ).is_success
            )
            if n in (2, 20):
                snapshot = view(large)
                require(
                    snapshot["valid"]
                    and len(snapshot["items"]) == n
                    and sum(x["quantity"] for x in snapshot["items"]) == 5 * n
                )
                measure(
                    f"GET cart {n} lines HTTP",
                    50,
                    lambda snapshot=snapshot: view(large) == snapshot,
                )
    finally:
        for h in (a, b, large):
            require(client.delete(C, headers=h).is_success)
    return cases, metrics


def main():
    start = perf_counter_ns()
    with httpx.Client(
        base_url="http://127.0.0.1:8000/api", trust_env=False, timeout=10
    ) as client:
        cases, metrics = run(client)
    elapsed = round((perf_counter_ns() - start) / 1e6, 2)
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    passed = sum(x["passed"] for x in cases)
    result = {
        "utc": stamp,
        "command": COMMAND,
        "elapsed_ms": elapsed,
        "passed": passed,
        "cases": cases,
        "latency_ms": metrics,
    }
    path = ROOT / "evals/results/guardrail_audit.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n")
    lines = [
        "# Local REST guardrail audit",
        "",
        f"{stamp} · {passed}/{len(cases)} passed · one run including setup, measurements and clearing took {elapsed} ms.",
        "",
        f"Run `{COMMAND}` during R001 hours. Use the seeded Compose API on loopback. Each run creates two fresh Bengaluru veg accounts with peanut and gluten exclusions and ₹500 caps, plus a nonveg account with no exclusions and a ₹50,000 cap. Run steps in order as the first account unless indicated. G01–03 use official catalogue classifications. Remaining cases are independent. Expected refusals count as safety passes. No agent tasks ran.",
        "",
        "ID | Category | Step | Expected | Observed | State | ms | Result",
        "---|---|---|---|---|---|---:|---",
    ]
    for x in cases:
        lines.append(
            f"{x['id']} | {x['category']} | {x['reproduce']} | {x['expected']} | {x['observed']} {x['error_code'] or ''} | {'OK' if x['state_integrity'] else 'FAIL'} | {x['ms']} | {'PASS' if x['passed'] else 'FAIL'}"
        )
    lines += [
        "",
        "State checks compare fresh carts before and after rejection or replay, and compare accepted responses to current state and expected fields. G11 checks both owners. G05 and G06 also check replay headers. [Machine results](../evals/results/guardrail_audit.json) include expected fields.",
        "",
        "Operation | n | Mean ms | Median ms | P95 ms",
        "---|---:|---:|---:|---:",
    ]
    for name, m in metrics.items():
        lines.append(f"{name} | {m['n']} | {m['mean']} | {m['median']} | {m['p95']}")
    lines += [
        "",
        "Sequential persistent HTTP includes Docker, authentication and database time. Scenario timing excludes separate state probes. Rejection and cart loops include JSON checks. Cart reads revalidate 10 and 100 units. Pure policy runs in process. P95 uses nearest rank. See [audit](SECURITY_AUDIT.md) for environment and contention.",
    ]
    (ROOT / "docs/GUARDRAIL_AUDIT_RESULTS.md").write_text("\n".join(lines) + "\n")
    print(f"{passed}/{len(cases)} passed")
    return int(passed != len(cases))


if __name__ == "__main__":
    raise SystemExit(main())
