"""Single controlled full vs minimal discovery probe, opt in only."""

import json
import logging
import subprocess
import sys
from argparse import Namespace
from unittest.mock import patch

from app.genie import client

from evals.lab import ROOT, Meter, lab, model, settings
from scripts.run_genie_eval import CASES, UserDriver


def run():
    logging.disable(logging.CRITICAL)
    single = "--zero" in sys.argv
    out = (
        ROOT
        / "evals/results"
        / ("zero_probe.json" if single else "discovery_probe.json")
    )
    if sys.argv[1:] not in (["--live"], ["--live", "--zero"]) or out.exists():
        raise SystemExit("Requires --live and a fresh output")
    data = {
        "source": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "requests": [],
        "cases": [],
    }

    def save():
        out.write_text(json.dumps(data, indent=2) + "\n")

    meter = Meter(
        Namespace(
            max_tokens=65000,
            max_model_calls=6,
            max_estimated_cost=0.02,
            interval=9,
            timeout=60,
        ),
        data["requests"],
        save,
    )
    with lab() as (http, _), patch.object(model, "provider_http", meter.http):
        settings.groq_model = "openai/gpt-oss-20b"
        original = client.registry
        for n in [9] if single else [2, 1, 3, 9, 2]:
            name, msgs, p = CASES[n]
            u = UserDriver(http, p)
            meter.begin()
            if len(data["cases"]) == 4:

                def minimal(tools):
                    s, d = original(tools)
                    return s, [
                        x for x in d if x["function"]["name"] == "search_restaurants"
                    ]

                client.registry = minimal
            try:
                r = u.message(msgs[0])
            finally:
                client.registry = original
            if meter.start == len(data["requests"]):
                r["error_code"] = "budget_blocked"
            data["cases"].append(
                {
                    "name": name,
                    "code": r["error_code"],
                    "category": r["metrics"].get("provider_failure"),
                    "tools": [t["tool"] for t in r["tool_trace"]],
                    "matches": len(r["recommendations"]),
                }
            )
            save()
            print(name, r["error_code"], len(r["recommendations"]), flush=True)


if __name__ == "__main__":
    run()
