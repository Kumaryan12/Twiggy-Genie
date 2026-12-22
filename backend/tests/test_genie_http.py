"""Loopback network exercise against the test schema. No provider traffic."""

import asyncio
import os
import secrets
import socket
import threading
import time
from datetime import datetime
from uuid import uuid4

import httpx
import pytest
import uvicorn
from app import db
from app.db import settings
from app.delivery import IST
from app.main import app
from mcp import Client
from pydantic import SecretStr

from scripts import run_mcp_audit as audit


@pytest.fixture
def network(seeded, monkeypatch):
    # Bind an OS-assigned ephemeral loopback socket. Never touch the Compose port.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host = f"127.0.0.1:{sock.getsockname()[1]}"
        base = "http://" + host
        monkeypatch.setattr(settings, "mcp_allowed_hosts", [host])
        monkeypatch.setattr(settings, "genie_mcp_url", base + "/mcp")
        monkeypatch.setattr(settings, "groq_api_key", SecretStr(""))
        monkeypatch.setattr(settings, "jwt_secret", SecretStr(secrets.token_hex(40)))
        monkeypatch.setattr(settings, "order_simulator_enabled", False)
        monkeypatch.setattr(settings, "order_simulation_speed", 1)
        monkeypatch.setattr(db, "engine", seeded)
        monkeypatch.setattr(
            "app.mcp_tools.now", lambda: datetime(2032, 1, 2, 19, tzinfo=IST)
        )
        monkeypatch.setattr(audit, "URL", base + "/mcp")
        server = uvicorn.Server(
            uvicorn.Config(app, access_log=False, log_config=None, ws="none")
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.025)
            assert server.started
            with httpx.Client(base_url=base, trust_env=False, timeout=20) as http:
                yield http
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive()


def test_genie_loopback(network):
    h = {"Authorization": audit.provision(network, budget=5000)}
    path = "/api/genie/conversations"

    def post(suffix, body):
        r = network.post(path + suffix, headers=h, json=body)
        assert r.is_success and "confirmation_id" not in r.text
        return r.json()

    path += "/" + post("", {})["conversation_id"]

    def send(message):
        return post(
            "/messages", {"message": message, "client_message_id": str(uuid4())}
        )

    def decide(a, choice="approve"):
        return post(
            "/approvals/" + a["approval_id"] + "/decision", {"decision": choice}
        )

    assert send("Find a meal")["error_code"] == "model_unavailable"
    for n in (1, 6):
        assert send(f"/add D0001 {n}")["cart"]["items"][0]["quantity"] == n
        a = send("/preview")["pending_approval"]
        assert decide(a, "reject")["status"] == "rejected"
        a = send("/preview")["pending_approval"]
        assert network.get(path, headers=h).json()["pending_approval"] == a
        result = decide(a)
        if n == 6:
            assert result["status"] == "awaiting_additional_approval"
            assert len(network.get("/api/orders", headers=h).json()["items"]) == 1
            result = decide(result["pending_approval"])
        assert result["status"] == "order_placed"
    assert len(network.get("/api/orders", headers=h).json()["items"]) == 2

    async def verify():
        for mode in ["auto", "legacy"]:
            async with Client(
                audit.URL, auth=audit.Bearer(h["Authorization"]), mode=mode
            ) as c:
                assert len((await c.list_tools()).tools) == 16
                assert len((await audit.invoke(c, "list_orders"))["items"]) == 2

    asyncio.run(verify())
    if os.getenv("GENIE_VERIFY_INSPECTOR") == "1":
        info = audit.inspect_live(network)
        assert set(audit.MANDATORY) <= set(info["calls"])
        print(
            "Inspector", info["version"], info["protocol"], len(info["calls"]), "calls"
        )


def test_live_fanout_and_resume(network, monkeypatch):
    import asyncio
    import json
    from concurrent.futures import ThreadPoolExecutor

    from app.genie.client import Commerce

    h = {"Authorization": audit.provision(network, budget=5000)}
    base = "/api/genie/conversations"
    path = (
        base
        + "/"
        + network.post(base, headers=h, json={}).json()["conversation_id"]
        + "/turns"
    )
    original = Commerce.call
    gate = threading.Event()

    async def delayed(self, name, args):
        if name == "add_to_cart":
            await asyncio.to_thread(gate.wait, 5)
        return await original(self, name, args)

    monkeypatch.setattr(Commerce, "call", delayed)
    body = {"message": "/add D0001 1", "client_message_id": "one"}

    def create():
        return network.post(path, headers=h, json=body).json()["turn_id"]

    with ThreadPoolExecutor(3) as pool:
        ids = list(pool.map(lambda _: create(), range(3)))
        assert len(set(ids)) == 1
        turn = path + "/" + ids[0]
        url = turn + "/events"

        def observe():
            with network.stream("GET", url, headers=h) as r:
                assert r.headers["content-type"].startswith("text/event-stream")
                for line in r.iter_lines():
                    if line.startswith("data: "):
                        e = json.loads(line[6:])
                        if e.get("payload", {}).get("tool") == "add_to_cart":
                            assert e["type"] == "tool.started"
                            return e["id"]

        try:
            cursors = list(pool.map(lambda _: observe(), range(3)))
            assert len(set(cursors)) == 1 and cursors[0]
            assert network.get(turn, headers=h).json()["state"] == "running"
        finally:
            gate.set()
        replay = network.get(url, headers=h | {"Last-Event-ID": cursors[0]})
        assert "tool.started" not in replay.text and "cart.updated" in replay.text
        assert "turn.completed" in replay.text and "event: end" in replay.text
        seq = [
            int(line.split(":")[-1])
            for line in network.get(url, headers=h).text.splitlines()
            if line.startswith("id: ")
        ]
        assert seq == list(range(1, len(seq) + 1))
        assert create() == ids[0]
        assert network.get("/api/cart", headers=h).json()["items"][0]["quantity"] == 1
