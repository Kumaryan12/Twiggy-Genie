"""Authenticated conversation and decision resources."""

import asyncio
import json
import logging
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID

from anyio import to_thread
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, field_validator

from . import streams
from .db import settings
from .genie import approval, client, model, store
from .genie.graph import Agent
from .genie.model import SECRET
from .genie.policy import guidance
from .schemas import Input
from .security import DB, Current


class Message(Input):
    message: str = Field(min_length=1, max_length=2000)
    client_message_id: str = Field(pattern=r"^[a-zA-Z0-9_.:-]{1,100}$")

    @field_validator("message")
    @classmethod
    def safe(cls, text):
        if settings.environment == "production" and text.lstrip().startswith("/"):
            raise ValueError("Development commands are disabled")
        if not text.strip() or SECRET.search(text):
            raise ValueError("Empty or sensitive input")
        return text.strip()


class Decision(Input):
    decision: Literal["approve", "reject"]


def principal(request: Request, user: Current, db: DB):
    if "origin" in request.headers and (
        len(request.headers.getlist("origin")) != 1
        or request.headers["origin"] not in settings.cors_origins
    ):
        raise HTTPException(403, "untrusted_origin")
    uid = user.id
    db.close()
    return uid


Owner = Annotated[UUID, Depends(principal)]
router = APIRouter(prefix="/api/genie/conversations", tags=["Genie"])
logger = logging.getLogger("twiggy")


@router.post("", status_code=201)
def create(uid: Owner, body: Input):
    return store.create(uid)


@router.get("")
def conversations(uid: Owner):
    return store.read(uid)


@router.get("/{cid}")
def detail(uid: Owner, cid: UUID):
    return store.read(uid, cid)


def report(cid, tid, start, reply):
    logger.info(
        json.dumps(
            {
                "event": "genie",
                "conversation_id": str(cid),
                "turn_id": str(tid),
                "duration_ms": round((monotonic() - start) * 1000, 2),
                "outcome": reply["status"],
                "code": reply.get("error_code"),
                "model": settings.groq_model,
                **reply.get("metrics", {}),
            }
        )
    )


@router.post("/{cid}/messages")
async def message(request: Request, uid: Owner, cid: UUID, body: Message):
    global claiming
    if len(tasks) + claiming >= 8:
        raise HTTPException(503, "turn_capacity")
    claiming += 1
    try:
        work = await to_thread.run_sync(store.start, uid, cid, body)
        if "reply" in work:
            return work["reply"]
        return await execute(request.headers["authorization"], uid, cid, body, work)
    finally:
        claiming -= 1


tasks = set()
claiming = 0


async def shutdown():
    current = list(tasks)
    for task in current:
        task.cancel()
    await asyncio.gather(*current, return_exceptions=True)


def done(task):
    tasks.discard(task)
    if not task.cancelled() and task.exception():
        logger.error("Background turn interrupted")


@router.post("/{cid}/turns", status_code=202)
async def create_turn(request: Request, uid: Owner, cid: UUID, body: Message):
    global claiming
    full = len(tasks) + claiming >= 8
    claiming += 1
    try:
        work = await to_thread.run_sync(store.start, uid, cid, body, True, full)
    finally:
        claiming -= 1
    if "existing" in work:
        return {"turn_id": work["existing"], "state": work["state"]}
    task = asyncio.create_task(
        execute(request.headers["authorization"], uid, cid, body, work)
    )
    tasks.add(task)
    task.add_done_callback(done)
    return {"turn_id": work["turn"], "state": "running"}


@router.get("/{cid}/turns/{tid}")
def status(uid: Owner, cid: UUID, tid: UUID):
    state, events = streams.read(uid, cid, tid)
    return {"turn_id": tid, "state": state, "sequence": len(events)}


@router.get("/{cid}/turns/{tid}/events")
async def events(request: Request, uid: Owner, cid: UUID, tid: UUID):
    return await streams.subscribe(request, uid, cid, tid)


async def execute(auth, uid, cid, body, work):
    async def publish(kind, data):
        await to_thread.run_sync(store.append, uid, cid, work, kind, data)

    start = monotonic()
    agent = None
    code = None
    metrics = {"model": settings.groq_model, "model_calls": 0, "tool_trace": []}
    try:
        async with (
            asyncio.timeout(settings.genie_max_turn_seconds),
            client.connect(auth) as commerce,
        ):
            agent = Agent(
                commerce,
                body.message,
                work["turn"],
                work["history"],
                work["memory"],
                metrics,
            )
            agent.publish = publish
            model.progress.set(publish)
            try:
                await agent.run()
            except client.Stop as exc:
                code = exc.code
    except TimeoutError:
        code = "turn_timeout"
    except Exception:  # noqa: BLE001 - transport errors may include credentials
        code = "service_unavailable"
    memory = agent.memory if agent else {}
    cart = agent.cart if agent else None
    if cart:
        memory.update(
            cart_id=cart["cart_id"],
            version=cart["version"],
            constraints=cart["constraints"],
        )
    localized_error = {
        "ambiguous_item": "which_item",
        "budget_exceeded": "budget",
        "allergen_conflict": "allergy",
        "unknown_restriction": "restriction",
    }.get(code)
    answer = guidance(code) if code else agent.answer
    if localized_error and agent:
        answer = agent.saying(localized_error, answer)
    if code and agent and agent.actions and agent.language == "en":
        answer += " Completed steps include " + ", ".join(agent.actions) + "."
    status = "stopped" if code else agent.status
    if code in {
        "ambiguous_item",
        "ambiguous_cuisine",
        "unavailable_cuisine",
        "unknown_cuisine",
        "ambiguous_usual",
        "unknown_selection",
        "unknown_restriction",
        "unknown_limit",
        "one_limit",
        "whole_line_only",
        "intent_required",
    }:
        status = "clarification"
    memory["clarification"] = answer if status == "clarification" else None
    metrics.update(
        tool_calls=len(metrics["tool_trace"]),
        duration_ms=round((monotonic() - start) * 1000, 2),
    )
    reply = {
        "conversation_id": str(cid),
        "turn_id": str(work["turn"]),
        "recommendations": agent.recommendations if agent else [],
        "status": status,
        "error_code": code,
        "assistant_message": answer[:3000],
        "cart": cart,
        "pending_approval": None,
        "metrics": metrics,
        "tool_trace": metrics["tool_trace"],
    }
    result = await to_thread.run_sync(
        store.finish, uid, cid, work, reply, memory, None if code else agent.approval
    )
    report(cid, work["turn"], start, result)
    return result


@router.post("/{cid}/approvals/{aid}/decision")
async def decide(request: Request, uid: Owner, cid: UUID, aid: UUID, body: Decision):
    start = monotonic()
    claim = await to_thread.run_sync(store.claim, uid, cid, aid, body.decision)
    if isinstance(claim, dict):
        report(cid, aid, start, claim)
        return claim
    record, lease = claim
    try:
        async with (
            asyncio.timeout(settings.genie_max_turn_seconds),
            client.connect(request.headers["authorization"]) as commerce,
        ):
            result = await approval.dispatch(commerce, record)
    except Exception:  # noqa: BLE001 - retain exact key and private material for recovery
        result = None
    response = await to_thread.run_sync(store.settle, uid, cid, aid, lease, result)
    tool = {
        "cancel": "cancel_order",
        "clear": "clear_cart",
        "preference": "update_cart_constraints",
    }.get(record.kind, "place_order")
    response["metrics"] = {
        "model_calls": 0,
        "tool_calls": int(result is not None),
        "decision_tool": tool,
        "duration_ms": round((monotonic() - start) * 1000, 2),
    }
    report(cid, aid, start, response)
    return response
