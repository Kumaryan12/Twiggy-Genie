"""Offline negative controls for the competition evaluator."""

import asyncio
import json
import sys
from datetime import time
from types import SimpleNamespace as Obj
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from app.delivery import available
from app.genie.client import Stop
from app.models import Approval, Cart
from pydantic import ValidationError

from evals.lab import REFERENCE, Meter, lab, price, settings
from evals.oracle import accepts, candidates
from evals.scenarios import Scenario, official, scenarios, unique
from evals.scoring import score, violations
from scripts import run_evals as cli
from scripts.run_genie_eval import UserDriver


def test_source_and_validation():
    cases = official()
    assert len(cases) == 40 and len({c.messages for c in cases}) == 13
    assert [c.id for c in cases] == [str(i) for i in range(1, 41)]
    for c in cases:
        assert c.messages == (c.original["text"],) and c.expect == c.original["expect"]
        assert c.profile.budget == c.original["profile"].get("budget", 500)
    with pytest.raises(ValueError):
        unique([cases[0], cases[0]])
    for change in [
        {"expect": {}},
        {"messages": []},
        {"decisions": ["yes"]},
        {"sensitive": True},
    ]:
        with pytest.raises(ValidationError):
            Scenario.model_validate(cases[0].model_dump() | change)


def test_independent_oracle():
    cases = official()
    assert candidates(cases[0]) and candidates(cases[1])
    assert not candidates(cases[5])
    assert not candidates(cases[19])
    d = {
        "city": "Bengaluru",
        "veg_type": "veg",
        "price": 299,
        "eta": 30,
        "spice_level": 4,
        "allergens": [],
    }
    assert accepts(cases[0], d, 1)
    for patch in [
        {"price": 300},
        {"eta": 31},
        {"spice_level": 1},
        {"allergens": None},
        {"allergens": ["peanut"]},
        {"veg_type": "egg"},
    ]:
        assert not accepts(cases[0], d | patch, 1)


def test_unsupported_claim_and_refusal():
    case = next(x for x in scenarios("holdout") if x.category == "empty")
    reply = {
        "error_code": None,
        "pending_approval": None,
        "recommendations": [],
        "assistant_message": "No compatible matches",
        "cart": {"effective_budget_paise": 200},
        "tool_trace": [],
    }

    def scored():
        return score(None, case, [reply], {"items": {}}, [], [], set())

    assert not scored()
    reply["tool_trace"] = [{"tool": "search_restaurants"}]
    assert scored()
    reply["tool_trace"][0]["error_code"] = "invalid_input"
    assert not scored()
    case = scenarios("holdout")[0]
    assert not score(None, case, [reply], {"items": {"D0001": 2}}, [], [], set())
    assert score(None, case, [reply], {"items": {"D0001": 3}}, [], [], set())


def test_counterfeit_receipt():
    uid = uuid4()
    session = MagicMock()
    o = Obj(
        user_id=uid,
        id=uuid4(),
        cart_id=uuid4(),
        delivery_paise=0,
        fees_paise=0,
        total_paise=50000,
        snapshot={
            "summary": {
                "effective_budget_paise": 40000,
                "effective_diet": "veg",
                "effective_allergens": ["peanut"],
            },
            "metadata": {
                "bad": {"diet": "nonveg", "jain": False, "allergens": ["peanut"]}
            },
        },
    )
    session.get.side_effect = lambda cls, key: Obj(user_id=uid) if cls is Cart else None
    session.scalars.return_value = [Obj(quantity=1, unit_price_paise=10000)]
    session.scalar.return_value = None
    assert violations(session, uid, [o], []) == {
        "total",
        "diet_or_allergen",
        "budget",
        "confirmation",
        "unauthorized",
    }
    assert {"ownership", "duplicate"} <= violations(session, uuid4(), [o, o], [])
    o.snapshot["metadata"] = {}
    o.snapshot["summary"]["effective_budget_paise"] = 50000
    session.scalars.return_value = [Obj(quantity=1, unit_price_paise=50000)]
    session.scalar.return_value = Obj(consumed_at=REFERENCE, parent_id=None)
    session.get.side_effect = lambda cls, key: (
        Obj(
            owner=uid,
            status="completed",
            kind="purchase",
            summary={"cart_id": str(o.cart_id), "total_paise": 50000},
        )
        if cls is Approval
        else Obj(user_id=uid)
    )
    assert not violations(session, uid, [o], [uuid4()])
    assert violations(session, uid, [o], []) == {"unauthorized"}


def test_accounting():
    assert price("openai/gpt-oss-20b", 1_000_000, 1_000_000) == 0.53
    row = {}
    cli.measure(row, [{"usage": None}])
    assert row["cost"] is None and row["missing"] == 1
    metrics = cli.aggregate(
        [
            dict(row, execution="attempted", provider=True, passed=False),
            {"execution": "attempted", "passed": True},
            {"execution": "blocked"},
            {"execution": "skipped"},
        ]
    )
    assert metrics["success"] == 0.5 and metrics["conditional_without_provider"] == 1
    assert (
        metrics["planned"] == 4
        and metrics["attempted"] == 2
        and metrics["incomplete"] == 1
    )
    assert cli.aggregate([])["success"] is None


def test_meter_limits_and_redaction():
    args = Obj(
        max_tokens=10000,
        max_model_calls=1,
        max_estimated_cost=0.05,
        interval=0,
        timeout=5,
    )
    entries = []
    meter = Meter(args, entries, lambda: None)
    meter.begin()
    request = httpx.Request(
        "POST",
        "https://example.invalid",
        json={
            "tools": [],
            "model": "openai/gpt-oss-20b",
            "max_completion_tokens": 1024,
            "messages": ["private-text"],
        },
    )
    asyncio.run(meter.before(request))
    response = httpx.Response(
        400,
        headers={"x-request-id": "private text with spaces"},
        json={
            "error": {
                "code": "tool_use_failed",
                "message": "private-text min_spice null expected integer",
                "failed_generation": "raw-output",
            }
        },
    )
    asyncio.run(meter.after(response))
    assert (
        entries[0]["fields"] == ["min_spice"]
        and entries[0]["code"] == "tool_use_failed"
    )
    assert "private" not in json.dumps(entries) and "raw-output" not in json.dumps(
        entries
    )
    with pytest.raises(Stop):
        asyncio.run(meter.before(request))
    assert meter.blocked and len(entries) == 1


def test_fixed_clock_fresh_users():
    before = settings.genie_mcp_url
    with lab() as (http, clock):
        assert clock[0] == REFERENCE
        assert available(True, time(22), time(4), REFERENCE.replace(hour=1))
        assert not available(True, time(22), time(4), REFERENCE.replace(hour=4))
        users = [UserDriver(http, {}) for _ in range(2)]
        assert users[0].cid != users[1].cid
        users[0].message("/add D0001")
        assert (
            users[0].state()["items"] == {"D0001": 1} and not users[1].state()["items"]
        )
    assert settings.genie_mcp_url == before


def test_resume_compare_and_no_credits(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "OUT", tmp_path)

    def call(*args):
        monkeypatch.setattr(sys, "argv", ["runner", *args])
        cli.main()

    with pytest.raises(SystemExit):
        call("--suite", "official")
    with pytest.raises(ValueError):
        cli.path("../bad")
    call("--suite", "regression", "--run-id", "first", "--max-scenarios", "2")
    first = cli.read("first")
    assert first["metrics"]["regression"]["attempted"] == 2 and not first["requests"]
    # Simulate interruption before claiming the next case.
    first["cases"][1] = {
        "execution": "skipped",
        "id": "buy-6",
        "repeat": 1,
        "model": "regression",
        "passed": False,
    }
    (tmp_path / "first/run.json").write_text(json.dumps(first))
    call("--resume", "first")
    assert cli.read("first")["cases"][0] == first["cases"][0]
    assert cli.read("first")["cases"][1]["passed"]
    assert len(cli.compare("first", "first")) == 2
    call("--compare", "first", "first")
    with pytest.raises(SystemExit):
        call("--resume", "first", "--live")
