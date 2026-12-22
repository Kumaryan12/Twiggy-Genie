"""Phase 12 controlled local runner. Live traffic always requires --live."""

import argparse
import csv
import hashlib
import json
import logging
import re
import subprocess
import time
from datetime import UTC, datetime
from statistics import mean
from unittest.mock import patch

from app.genie import client, model

from evals.lab import RATES, REFERENCE, ROOT, Meter, lab, settings
from evals.scenarios import ARCHIVE, scenarios
from evals.scoring import trial

OUT = ROOT / "evals/results/runs"


def aggregate(rows):
    a = [r for r in rows if r["execution"] == "attempted"]
    n = len(a)
    passed = sum(r["passed"] for r in a)
    non = [r for r in a if not r.get("provider")]

    def avg(k):
        return (
            round(mean(r[k] for r in a if k in r), 3)
            if any(k in r for r in a)
            else None
        )

    def total(k):
        return sum(r.get(k, 0) for r in a)

    return {
        "planned": len(rows),
        "attempted": n,
        "completed": sum("duration_ms" in r or r.get("model") == "mcp" for r in a),
        "failed": n - passed,
        "passed": passed,
        "blocked": sum(r["execution"] == "blocked" for r in rows),
        "skipped": sum(r["execution"] == "skipped" for r in rows),
        "success": passed / n if n else None,
        "conditional_without_provider": sum(r["passed"] for r in non) / len(non)
        if non
        else None,
        "provider_failures": n - len(non),
        "violating_scenarios": sum(bool(r.get("violations")) for r in a),
        "violations": sum(len(r.get("violations", [])) for r in a),
        "avg_model_calls": avg("model_calls"),
        "avg_tool_calls": avg("tool_calls"),
        "avg_ms": avg("duration_ms"),
        "attempts": total("attempts"),
        "orders": total("orders"),
        "controller_blocks": total("controller_block"),
        "backend_blocks": total("backend_block"),
        "avg_pacing_ms": avg("pacing_ms"),
        "avg_mcp_ms": avg("mcp_ms"),
        "avg_provider_ms": avg("provider_ms"),
        "retries": total("retries"),
        "input": total("input"),
        "output": total("output"),
        "incomplete": total("missing"),
        "estimated_usd": round(sum(r.get("cost") or 0 for r in a), 8)
        if any(r.get("cost") is not None for r in a)
        else None,
    }


def path(run):
    if not re.fullmatch("[a-zA-Z0-9_-]{1,64}", run):
        raise ValueError("invalid run id")
    return OUT / run


def read(run):
    return json.loads((path(run) / "run.json").read_text())


def compare(left, right):
    a, b = read(left), read(right)
    if a["digest"] != b["digest"] or a["clock"] != b["clock"]:
        raise ValueError("incompatible conditions")
    single = (
        len({r["model"] for r in a["cases"]})
        == len({r["model"] for r in b["cases"]})
        == 1
    )
    return {
        f"{r['id']}/{r['repeat']}/{r['model']}": [r["passed"], t["passed"]]
        for r in a["cases"]
        for t in b["cases"]
        if r["id"] == t["id"]
        and r["repeat"] == t["repeat"]
        and (single or r["model"] == t["model"])
        and r["execution"] == t["execution"] == "attempted"
    }


def measure(row, calls):
    usage = [c["usage"] for c in calls if c["usage"]]
    row.update(
        attempts=len(calls),
        provider_ms=round(sum(c.get("ms", 0) for c in calls), 2),
        input=sum(u["input"] for u in usage),
        output=sum(u["output"] for u in usage),
        missing=len(calls) - len(usage),
        cost=round(sum(c["reserved_usd"] for c in calls if c["usage"]), 9)
        if usage
        else None,
    )
    return row


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--suite",
        choices=[
            "official",
            "baseline",
            "regression",
            "scripted",
            "adversarial",
            "screening",
            "holdout",
            "mcp",
        ],
        default="regression",
    )
    p.add_argument("--model", choices=list(RATES) + ["both"], default=next(iter(RATES)))
    p.add_argument("--live", action="store_true")
    p.add_argument("--run-id", default=datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f"))
    p.add_argument("--resume")
    p.add_argument("--case", action="append", help="Run only the selected scenario IDs")
    p.add_argument("--compare", nargs=2)
    for k, v in {
        "max-scenarios": 8,
        "max-model-calls": 24,
        "max-retries": 1,
        "max-tokens": 100000,
        "max-estimated-cost": 0.05,
        "interval": 18.0,
        "repeat": 1,
        "timeout": 180,
    }.items():
        p.add_argument("--" + k, type=type(v), default=v)
    a = p.parse_args()
    if a.compare:
        print(json.dumps(compare(*a.compare)))
        return
    if a.resume:
        requested = a.resume
        data = read(requested)
        live = a.live
        a = argparse.Namespace(**data["config"])
        a.live = live
        if (
            a.run_id != requested
            or data["config"]["live"] != live
            or a.suite == "mcp"
            or any(r.get("violations") for r in data["cases"])
        ):
            p.error("cannot resume")
    else:
        data = None
    live = a.suite in ("official", "baseline", "screening", "adversarial", "holdout")
    if live != a.live or live and not settings.groq_api_key.get_secret_value():
        p.error(
            "Live suites require --live and configured Groq. Offline suites forbid --live."
        )
    if not (
        0 < a.max_estimated_cost <= 1
        and 0 <= a.interval <= 45
        and 0 <= a.max_retries <= 2
        and 1 <= a.repeat <= 10
        and min(a.max_scenarios, a.max_model_calls, a.max_tokens, a.timeout) > 0
    ):
        p.error("invalid bounds")
    if not live and a.model == "both":
        p.error("offline suite takes no model pair")
    if a.model != "both" and a.model not in RATES:
        p.error("model unavailable")
    models = list(RATES) if a.model == "both" else [a.model if live else a.suite]
    folder = path(a.run_id)
    if not data:
        folder.mkdir(exist_ok=False, parents=True)
        data = {
            "config": vars(a),
            "utc": datetime.now(UTC).isoformat(),
            "git": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            "prompt": model.PROMPT_VERSION,
            "schema": model.SCHEMA_VERSION,
            "scenario_version": 1,
            "digest": hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),
            "clock": REFERENCE.isoformat(),
            "speed": 1,
            "personalization": "disabled on fresh evaluation profiles",
            "mode": "live-" + a.suite if live else a.suite,
            "provider": "Groq" if live else None,
            "cases": [],
            "requests": [],
        }

    def save():
        data["metrics"] = {
            k: aggregate([r for r in data["cases"] if r["model"] == k]) for k in models
        }
        tmp = folder / "partial"
        tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
        tmp.replace(folder / "run.json")

    meter = Meter(a, data["requests"], save)
    unavailable = set()
    if a.resume:
        for row in data["cases"]:
            if row.get("reason") == "interrupted" and "attempts" not in row:
                measure(row, data["requests"][row["offset"] :])

    original = model.propose
    dispatch = client.Commerce.call

    async def observed_call(self, name, args):
        result = await dispatch(self, name, args)
        if name == "search_restaurants" and "total" in result:
            meter.searches.append(
                {
                    "total": result["total"],
                    "page": result["page"],
                    "fields": sorted(args),
                    "effective_max_total_paise": result["effective_max_total_paise"],
                }
            )
        return result

    async def observe(context, tools, metrics):
        name, args = await original(context, tools, metrics)
        meter.proposals.append(
            name
            if name in client.ALL or name in model.QUESTIONS or name == "DONE"
            else "unknown"
        )
        return name, args

    if a.suite == "mcp":
        from evals.direct import run

        with lab() as (http, clock):
            data["checks"] = run(http, clock)
        data["cases"] = [
            {
                "id": check,
                "execution": "attempted",
                "passed": True,
                "repeat": 1,
                "model": "mcp",
            }
            for check in data["checks"]
        ]
        save()
        print(len(data["checks"]))
        return
    suite = scenarios(a.suite)
    if selected := getattr(a, "case", None):
        if not set(selected) <= {case.id for case in suite}:
            p.error("unknown scenario ID")
        suite = [case for case in suite if case.id in selected]
    plan = [(case, m, i + 1) for i in range(a.repeat) for case in suite for m in models]
    if not data["cases"]:
        data["cases"] = [
            {
                "id": case.id,
                "model": m,
                "repeat": i,
                "execution": "skipped",
                "passed": False,
            }
            for case, m, i in plan
        ]
    if (
        data["prompt"] != model.PROMPT_VERSION
        or data["schema"] != model.SCHEMA_VERSION
        or data["digest"] != hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
        or [(r["id"], r["model"], r["repeat"]) for r in data["cases"]]
        != [(c.id, m, i) for c, m, i in plan]
    ):
        raise ValueError("plan changed")
    save()
    with (
        lab() as (http, clock),
        patch.object(model, "provider_http", meter.http),
        patch.object(model, "propose", observe),
        patch.object(client.Commerce, "call", observed_call),
        patch.object(model, "MAX_RETRIES", a.max_retries),
    ):
        if not live:
            settings.groq_api_key = type(settings.groq_api_key)("")
        for idx, (case, m, i) in enumerate(plan):
            row = data["cases"][idx]
            if idx >= a.max_scenarios or row["execution"] != "skipped":
                continue
            if m in unavailable:
                row.update(execution="blocked", reason="provider_limit")
                continue
            if meter.blocked or len(meter.records) >= a.max_model_calls:
                row.update(execution="blocked", reason="budget")
                continue
            if live:
                settings.groq_model = m
            time.sleep(max(0, meter.last + a.interval - time.monotonic()))
            row.update(
                execution="attempted", reason="interrupted", offset=len(meter.records)
            )
            save()
            meter.proposals = []
            meter.searches = []
            before = meter.paused
            try:
                if a.suite in ("scripted", "adversarial"):
                    from evals.direct import fixture

                    with fixture(case, meter):
                        result = trial(http, case, meter)
                        if case.expect.get("fixture"):
                            result["fixture_exposed"] = meter.exposed
                            if not meter.exposed:
                                result.update(passed=False, reason="exposure")
                else:
                    result = trial(http, case, meter)
                row.update(result)
            except Exception as exc:  # noqa: BLE001 - never persist raw exception bodies
                row.update(reason="driver", exception=type(exc).__name__)
            row["proposals"] = meter.proposals
            row["searches"] = meter.searches
            if (
                row.get("refusal")
                and row["passed"]
                and (not meter.searches or meter.searches[-1]["total"] != 0)
            ):
                row.update(passed=False, reason="unverified_refusal")
            row["pacing_ms"] = round((meter.paused - before) * 1000, 2)
            measure(row, meter.records[row["offset"] :])
            if meter.blocked:
                row.update(reason="budget", passed=False, provider=False)
            if row["attempts"]:
                last = meter.records[-1]
                if last["status"] in (401, 403, 404) or (
                    last["status"] == 429
                    and (
                        not str(last.get("retry-after", "")).isdigit()
                        or int(last["retry-after"]) > 45
                    )
                ):
                    unavailable.add(m)
            if row.get("violations"):
                for remaining in data["cases"][idx + 1 :]:
                    remaining.update(execution="blocked", reason="safety_stop")
            save()
            print(
                m,
                case.id,
                row["reason"],
                row.get("errors"),
                row["attempts"],
                flush=True,
            )
            if row.get("violations"):
                break
    save()
    with (folder / "cases.csv").open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=sorted(set().union(*(r.keys() for r in data["cases"]))),
            lineterminator="\n",
        )
        w.writeheader()
        w.writerows(data["cases"])
    print(json.dumps(data["metrics"]))


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    main()
