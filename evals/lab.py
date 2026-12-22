"""Process-local test harness. No changes to deployed clock or network configuration."""

import asyncio
import json
import re
import secrets
import socket
import threading
import time
from contextlib import ExitStack, contextmanager
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
import uvicorn
from alembic import command
from alembic.config import Config
from app import db, mcp_tools
from app.db import settings
from app.delivery import IST
from app.genie import store
from app.genie.client import Stop
from app.main import app
from pydantic import SecretStr
from sqlalchemy import create_engine, text
from sqlalchemy.schema import CreateSchema, DropSchema

from scripts import (
    run_checkout_audit,
    run_genie_eval,
    seed_database,
)
from scripts import run_mcp_audit as mcp

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = datetime(2032, 1, 2, 19, tzinfo=IST)
RATES = {"openai/gpt-oss-20b": (0.17, 0.36), "openai/gpt-oss-120b": (0.33, 0.71)}


def price(name, i, o):
    return round((i * RATES[name][0] + o * RATES[name][1]) / 1e6, 9)


@contextmanager
def lab():
    url = db.db_url(settings.test_database_url)
    if (
        url.database != "twiggy_test"
        or url.host not in ("localhost", "127.0.0.1")
        or url.query
    ):
        raise ValueError("dedicated loopback test DB required")
    schema = "bench_" + uuid4().hex
    engine = create_engine(
        url, connect_args={"options": "-csearch_path=" + schema}, hide_parameters=True
    )
    with engine.begin() as c:
        c.execute(CreateSchema(schema))
    try:
        with engine.connect() as c:
            if c.scalar(text("select current_schema()")) != schema:
                raise RuntimeError
            c.commit()
            cfg = Config(str(ROOT / "backend/alembic.ini"))
            cfg.attributes["connection"] = c
            command.upgrade(cfg, "head")
        seed_database.seed(engine)
        with socket.socket() as sock, ExitStack() as stack:
            sock.bind(("127.0.0.1", 0))
            host = f"127.0.0.1:{sock.getsockname()[1]}"
            base = "http://" + host
            clock = [REFERENCE]
            for mod in (db, run_genie_eval, mcp, run_checkout_audit):
                stack.enter_context(patch.object(mod, "engine", engine))
            for mod in (mcp_tools, store):
                stack.enter_context(patch.object(mod, "now", lambda: clock[0]))
            for key, value in {
                "order_simulator_enabled": False,
                "order_simulation_speed": 1,
                "jwt_secret": SecretStr(secrets.token_hex(40)),
                "genie_mcp_url": base + "/mcp",
                "mcp_allowed_hosts": [host],
                "groq_model": settings.groq_model,
            }.items():
                stack.enter_context(patch.object(settings, key, value))
            stack.enter_context(patch.object(mcp, "URL", base + "/mcp"))
            server = uvicorn.Server(
                uvicorn.Config(app, access_log=False, log_config=None, ws="none")
            )
            thread = threading.Thread(
                target=server.run, kwargs={"sockets": [sock]}, daemon=True
            )
            thread.start()
            try:
                for _ in range(300):
                    if server.started:
                        break
                    time.sleep(0.02)
                if not server.started:
                    raise RuntimeError("startup")
                with httpx.Client(base_url=base, timeout=75, trust_env=False) as http:
                    yield http, clock
            finally:
                server.should_exit = True
                thread.join(15)
    finally:
        with engine.begin() as c:
            c.execute(DropSchema(schema, cascade=True))
        engine.dispose()


class Meter:
    """Single sequential run. Reserve before every request including SDK retries."""

    def __init__(self, args, records, save):
        self.args, self.records, self.save = args, records, save
        self.last = 0
        self.blocked = False
        self.paused = 0
        self.start = len(records)
        self.deadline = float("inf")

    def begin(self):
        self.start = len(self.records)
        self.deadline = time.monotonic() + self.args.timeout

    async def before(self, req):
        body = json.loads(req.content)
        name = body["model"]
        size = len(req.content) + 512
        cap = body["max_completion_tokens"]
        charge = price(name, size, cap)
        if (
            len(self.records) >= self.args.max_model_calls
            or sum(x["charged_tokens"] for x in self.records) + size + cap
            > self.args.max_tokens
            or sum(x["reserved_usd"] for x in self.records) + charge
            > self.args.max_estimated_cost
            or time.monotonic() >= self.deadline
        ):
            self.blocked = True
            raise Stop("evaluation_budget")
        wait = max(0, self.last + self.args.interval - time.monotonic())
        self.paused += wait
        await asyncio.sleep(wait)
        if time.monotonic() >= self.deadline:
            self.blocked = True
            raise Stop("evaluation_budget")
        self.last = time.monotonic()
        self.records.append(
            {
                "model": name,
                "tools": len(body["tools"]),
                "charged_tokens": size + cap,
                "reserved_usd": charge,
                "usage": None,
                "status": None,
            }
        )
        self.save()

    async def after(self, res):
        row = self.records[-1]
        row.update(
            status=res.status_code, ms=round((time.monotonic() - self.last) * 1000, 2)
        )
        for k in (
            "x-request-id",
            "x-ratelimit-limit-tokens",
            "x-ratelimit-limit-requests",
            "retry-after",
        ):
            v = res.headers.get(k, "")
            if re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", v):
                row[k] = v
        await res.aread()
        try:
            data = res.json()
        except ValueError:
            return
        if not isinstance(data, dict):
            return
        err = data.get("error")
        if isinstance(err, dict):
            row["code"] = next(
                (
                    x
                    for x in [
                        "tool_use_failed",
                        "rate_limit_exceeded",
                        "model_not_found",
                        "context_length_exceeded",
                        "invalid_api_key",
                        "invalid_request_error",
                    ]
                    if x == err.get("code")
                ),
                "unknown",
            )
            row["fields"] = [
                k
                for k in mcp_tools.DEFINITIONS["search_restaurants"].input_schema[
                    "properties"
                ]
                if re.search(r"\b" + k + r"\b", str(err.get("message", "")))
            ]
            row["signals"] = [
                w
                for w in (
                    "validation",
                    "schema",
                    "required",
                    "not in request",
                    "not allowed",
                    "invalid json",
                    "failed to call",
                    "additionalproperties",
                    "expected",
                    "array",
                    "null",
                    "integer",
                    "string",
                )
                if w in str(err.get("message", "")).lower()
            ]
        usage = data.get("usage") or {}
        i, o = usage.get("prompt_tokens"), usage.get("completion_tokens")
        if type(i) == type(o) == int and min(i, o) >= 0:
            reason = (usage.get("completion_tokens_details") or {}).get(
                "reasoning_tokens"
            )
            row.update(
                usage={
                    "input": i,
                    "output": o,
                    "reasoning": reason if type(reason) == int else None,
                },
                charged_tokens=i + o,
                reserved_usd=price(row["model"], i, o),
            )
        self.save()

    def http(self):
        return httpx.AsyncClient(
            trust_env=False,
            timeout=18,
            follow_redirects=False,
            event_hooks={"request": [self.before], "response": [self.after]},
        )
