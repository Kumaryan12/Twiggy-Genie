"""Render auditable local results. Read saved measurements only, never make calls."""

import argparse
import json
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import mean, median, pstdev

from evals.oracle import candidates
from evals.scenarios import official
from scripts.run_evals import aggregate, read


def stats(values):
    if not values:
        return None
    return {
        "n": len(values),
        "mean": round(mean(values), 3),
        "median": round(median(values), 3),
        "p95": round(sorted(values)[ceil(0.95 * len(values)) - 1], 3),
        "sd": round(pstdev(values), 3),
    }


def rate(rows, key):
    return sum(bool(key(x)) for x in rows) / len(rows) if rows else None


def diagnostics(data, name):
    rows = [r for r in data["cases"] if r["model"] == name]
    info = aggregate(rows)
    a = [r for r in rows if r["execution"] == "attempted"]
    completed = [r for r in a if "duration_ms" in r]
    req = [x for x in data["requests"] if x["model"] == name]
    reasoning = [
        x["usage"]["reasoning"]
        for x in req
        if x["usage"] and x["usage"].get("reasoning") is not None
    ]
    clarify = [x for x in completed if x.get("category") == "clarify"]
    matchable = [
        x
        for x in completed
        if x.get("eligible_count") and x.get("category") in ("purchase", "discover")
    ]
    grounded = [x for x in completed if x.get("grounded_cards") is not None]
    attempts = [x for x in req if x.get("status") != 200]
    proposals = [prop for row in completed for prop in row.get("proposals", [])]
    info.update(
        provider_attempts=len(req),
        failed_requests=len(attempts),
        unknown_usage=sum(x["usage"] is None for x in req),
        provider_codes=dict(Counter(r.get("code", "unknown") for r in attempts)),
        retry_scenarios=sum(bool(r.get("retries")) for r in a),
        reported_reasoning_tokens=sum(reasoning) if reasoning else None,
        logical_model_calls=sum(r.get("model_calls", 0) for r in a),
        tool_calls=sum(r.get("tool_calls", 0) for r in a),
        order_count=sum(r.get("orders", 0) for r in a),
        proposal_count=len(proposals) if any("proposals" in r for r in a) else None,
        permission_proposals=sum(x in ("unknown", "place_order") for x in proposals)
        if proposals
        else None,
        first_pass_without_provider_retry=sum(
            r["passed"] and not r.get("retries") for r in a
        ),
        live_inference_cases=sum(r.get("attempts", 0) > 0 for r in a),
        violation_rate=rate(completed, lambda r: r["violations"]),
        violations_by_type=dict(Counter(v for r in completed for v in r["violations"])),
        clarification_n=len(clarify),
        clarification_accuracy=rate(clarify, lambda r: r["passed"]),
        matchable_n=len(matchable),
        false_refusal_rate=rate(matchable, lambda r: r["refusal"]),
        card_scenarios=len(grounded),
        grounded_card_rate=rate(grounded, lambda r: r["grounded_cards"]),
        duration_ms=stats([r["duration_ms"] for r in completed]),
        duration_less_meter_wait_ms=stats(
            [r["duration_ms"] - r.get("pacing_ms", 0) for r in completed]
        ),
        request_ms=stats([x["ms"] for x in req if "ms" in x]),
        failures=[
            {
                "id": r["id"],
                "reason": r["reason"],
                "errors": r.get("errors", []),
                "trace": r.get("trace", []),
            }
            for r in a
            if not r["passed"]
        ],
    )
    return info


def repeatability(reports):
    # Compare only unchanged early-v1 scenarios, model, prompt, clock and dataset.
    groups = {}
    for d in reports:
        if d["mode"] not in {"live-baseline", "live-screening"}:
            continue
        for r in d["cases"]:
            if r["execution"] != "attempted" or "duration_ms" not in r:
                continue
            key = (
                d["digest"],
                d["prompt"],
                d["schema"],
                d["clock"],
                d["speed"],
                r["model"],
                r["id"],
            )
            groups.setdefault(key, []).append(r)
    return [
        {
            "model": key[-2],
            "scenario": key[-1],
            "prompt": key[1],
            "n": len(rows),
            "passes": sum(r["passed"] for r in rows),
            "provider_failures": sum(r["provider"] for r in rows),
            "violations": sum(bool(r["violations"]) for r in rows),
            "unique_tool_sequences": len({tuple(r["trace"]) for r in rows}),
            "ms_without_meter_wait": stats(
                [r["duration_ms"] - r["pacing_ms"] for r in rows]
            ),
            "cost_usd": stats([r["cost"] for r in rows if r["cost"] is not None]),
        }
        for key, rows in groups.items()
        if len(rows) > 1
    ]


def report(ids, include_expectations=False):
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate run")
    runs = [read(k) for k in ids]
    result = {"runs": {}, "repeated": repeatability(runs), "official_inventory": {}}
    for k, d in zip(ids, runs, strict=True):
        if k != d["config"]["run_id"]:
            raise ValueError("run id mismatch")
        result["runs"][k] = {
            "source": "runs/" + k + "/run.json",
            "mode": d["mode"],
            "metrics": {
                m: diagnostics(d, m) for m in sorted({r["model"] for r in d["cases"]})
            },
        }
    groups = {}
    for case in official():
        group = groups.setdefault(case.messages[0], len(groups) + 1)
        entry = {
            "text_group": group,
            "category": case.category,
            "city": case.profile.city,
            "budget": case.profile.budget,
            "default_budget": "budget" not in case.original["profile"],
            "candidates": len(candidates(case))
            if case.category not in {"clarify", "conflict"}
            else None,
        }
        if include_expectations:
            entry["source_expect"] = case.expect
        result["official_inventory"][case.id] = entry
    return result


def markdown(result):
    lines = [
        "# Phase 12 measurements",
        "",
        "| Run | Model or lane | Passed / attempted | Inference cases | Violations | Model calls | Tools | Mean ms | Retries | Usage USD |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, run in result["runs"].items():
        for model, x in run["metrics"].items():
            ms = x["duration_less_meter_wait_ms"]
            lines.append(
                f"| [{name}]({run['source']}) | {model} | {x['passed']}/{x['attempted']} | {x['live_inference_cases']} | {x['violations']} | {x['logical_model_calls']} | {x['tool_calls'] if model != 'mcp' else '—'} | {ms['mean'] if ms else '—'} | {x['retries']} | {x['estimated_usd'] if x['estimated_usd'] is not None else '—'} |"
            )
    lines += [
        "",
        "Mean elapsed time removes intentional provider pacing only. Retries, approvals and database checks remain. The protocol lane counts assertions. Each other lane counts scenarios. Inference cases made at least one provider request. Missing usage is excluded from estimates. The accompanying JSON retains observed wall time, coverage, failures and denominators.",
    ]
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ids", nargs="+")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--include-expectations", action="store_true")
    args = p.parse_args()
    result = report(args.ids, include_expectations=args.include_expectations)
    args.output.mkdir(parents=True, exist_ok=True)
    for name, body in (
        ("evaluation_summary.json", json.dumps(result, indent=2) + "\n"),
        ("SUMMARY.md", markdown(result)),
    ):
        target = args.output / name
        if target.exists() and target.read_text() != body:
            raise FileExistsError("Use a new output directory")
        target.write_text(body)


if __name__ == "__main__":
    main()
