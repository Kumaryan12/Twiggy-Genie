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
                assert len((await c.list_tools()).tools) == 15
                assert len((await audit.invoke(c, "list_orders"))["items"]) == 2

    asyncio.run(verify())
    if os.getenv("GENIE_VERIFY_INSPECTOR") == "1":
        info = audit.inspect_live(network)
        assert set(audit.MANDATORY) <= set(info["calls"])
        print(
            "Inspector", info["version"], info["protocol"], len(info["calls"]), "calls"
        )
