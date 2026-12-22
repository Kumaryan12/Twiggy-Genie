"""Short database transactions. No session crosses an inference or MCP await."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import db
from ..db import settings
from ..models import Approval, Conversation, Profile, Turn, User
from .events import checked
from .policy import guidance

# A local single-process install can opt out of recovering approvals after restart.
vault = Fernet(
    settings.genie_approval_key.get_secret_value().encode() or Fernet.generate_key()
)


def now():
    return datetime.now(UTC)


def owned(s, uid, cid, lock=False):
    if lock:
        s.get(User, uid, with_for_update=True)
    row = s.scalar(select(Conversation).filter_by(id=cid, owner=uid))
    if row is None:
        raise HTTPException(404, "conversation_not_found")
    return row


def brief(c):
    return {
        "conversation_id": str(c.id),
        "version": c.version,
        "updated_at": c.updated_at.isoformat(),
    }


def create(uid):
    with Session(db.engine) as s, s.begin():
        c = Conversation(owner=uid)
        s.add(c)
        s.flush()
        return brief(c)


def public(a):
    return {
        "approval_id": str(a.id),
        "kind": a.kind,
        "expires_at": a.expires.isoformat(),
        "summary": a.summary,
        "state": a.status,
    }


def active(s, c):
    return s.scalar(
        select(Approval)
        .filter_by(owner=c.owner, conversation_id=c.id)
        .where(Approval.status.in_(["pending", "executing", "uncertain"]))
        .order_by(Approval.created_at.desc())
        .limit(1)
    )


def visible_cards(cards, enabled):
    if enabled:
        return cards
    return [
        card | {"recommendation_reason": None}
        if card.get("recommendation_reason")
        else card
        for card in cards
    ]


def read(uid, cid=None):
    with Session(db.engine) as s:
        if cid is None:
            return {
                "items": [
                    brief(c)
                    for c in s.scalars(
                        select(Conversation)
                        .filter_by(owner=uid)
                        .order_by(Conversation.updated_at.desc())
                        .limit(50)
                    )
                ]
            }
        c = owned(s, uid, cid)
        turns = list(
            s.scalars(
                select(Turn)
                .filter_by(conversation_id=c.id)
                .order_by(Turn.sequence.desc())
                .limit(20)
            )
        )
        personalized = s.get(Profile, uid).personalization_enabled
        a = active(s, c)
        pending = (
            public(a) if a and (a.status != "pending" or a.expires > now()) else None
        )
        return brief(c) | {
            "messages": [
                {
                    "message": t.message,
                    "client_message_id": t.client_message_id,
                    "assistant_message": (t.response or {}).get("assistant_message"),
                    "sequence": t.sequence,
                    "turn_id": str(t.id),
                    "execution": state(c, t),
                    "recommendations": visible_cards(
                        (t.response or {}).get("recommendations", []), personalized
                    ),
                    "tool_trace": (t.response or {}).get("tool_trace", []),
                    "error_code": (t.response or {}).get("error_code"),
                    "status": (t.response or {}).get("status"),
                    "duration_ms": (t.response or {})
                    .get("metrics", {})
                    .get("duration_ms"),
                }
                for t in reversed(turns)
            ],
            "pending_approval": pending,
            "last_decision": c.context.get("last_decision"),
        }


def reserve(s, c):
    if s.scalar(
        select(Conversation.id)
        .filter_by(owner=c.owner)
        .where(Conversation.until > now())
        .limit(1)
    ):
        raise HTTPException(409, "turn_busy")
    c.lease = uuid4()
    c.until = now() + timedelta(seconds=settings.genie_max_turn_seconds + 20)
    c.version += 1


def release(c, lease):
    if c.lease != lease:
        raise HTTPException(409, "stale_turn")
    c.lease = c.until = None


def record(t, kind, payload):
    t.events = [
        *t.events,
        {
            "type": kind,
            "sequence": len(t.events) + 1,
            "timestamp": now().isoformat(),
            "payload": checked(kind, payload),
        },
    ]


def append(uid, cid, work, kind, payload):
    with Session(db.engine) as s, s.begin():
        c = owned(s, uid, cid, True)
        if c.lease != work["lease"] or c.until <= now():
            raise HTTPException(409, "stale_turn")
        record(s.get(Turn, work["turn"]), kind, payload)


def state(c, t):
    if t.response is not None:
        return "failed" if t.response["status"] == "stopped" else t.response["status"]
    return (
        "running"
        if c.version == t.sequence and c.until and c.until > now()
        else "interrupted"
    )


def start(uid, cid, body, resolve=False, full=False):
    with Session(db.engine) as s, s.begin():
        c = owned(s, uid, cid, True)
        prior = s.scalar(
            select(Turn).filter_by(
                conversation_id=cid, client_message_id=body.client_message_id
            )
        )
        if prior:
            if prior.message != body.message:
                raise HTTPException(409, "message_conflict")
            if resolve:
                return {"existing": prior.id, "state": state(c, prior)}
            if prior.response is None:
                raise HTTPException(
                    409,
                    "turn_busy"
                    if c.until and c.until > now()
                    else "interrupted_check_state",
                )
            return {
                "reply": prior.response
                | {
                    "replayed": True,
                    "pending_approval": None,
                    "recommendations": visible_cards(
                        prior.response.get("recommendations", []),
                        s.get(Profile, uid).personalization_enabled,
                    ),
                }
            }
        if full:
            raise HTTPException(503, "turn_capacity")
        reserve(s, c)
        a = active(s, c)
        if a:
            if a.status != "pending":
                raise HTTPException(409, "resolve_previous_decision")
            a.status = "invalidated"
            a.protected = None
        if c.version > 500:
            raise HTTPException(409, "conversation_limit")
        history = [
            {
                "user": t.message[:400],
                "assistant": t.response["assistant_message"][:400],
            }
            for t in s.scalars(
                select(Turn)
                .filter_by(conversation_id=cid)
                .where(Turn.response.is_not(None))
                .order_by(Turn.sequence.desc())
                .limit(8)
            )
        ]
        turn = Turn(
            conversation_id=cid,
            sequence=c.version,
            client_message_id=body.client_message_id,
            events=[],
            message=body.message,
        )
        record(turn, "turn.started", {})
        s.add(turn)
        s.flush()
        return {
            "turn": turn.id,
            "lease": c.lease,
            "history": history[::-1],
            "memory": {k: v for k, v in c.context.items() if k != "last_decision"},
        }


def issue(s, c, kind, data):
    summary = data.copy()
    protected = None
    expires = now() + timedelta(minutes=5)
    if kind in ("purchase", "additional"):
        protected = vault.encrypt(summary.pop("confirmation_id").encode())
        expires = datetime.fromisoformat(summary["expires_at"])
        s.execute(
            update(Approval)
            .where(
                Approval.owner == c.owner,
                Approval.status == "pending",
                Approval.kind.in_(["purchase", "additional"]),
            )
            .values(status="invalidated", protected=None)
        )
    a = Approval(
        owner=c.owner,
        conversation_id=c.id,
        kind=kind,
        summary=summary,
        protected=protected,
        expires=expires,
    )
    s.add(a)
    s.flush()
    return public(a)


def finish(uid, cid, work, reply, memory, approval):
    with Session(db.engine) as s, s.begin():
        c = owned(s, uid, cid, True)
        release(c, work["lease"])
        if approval:
            reply["pending_approval"] = issue(s, c, *approval)
            reply["status"] = "awaiting_approval"
        c.context = c.context | memory
        reply["version"] = c.version
        t = s.get(Turn, work["turn"])
        t.response = reply | {"pending_approval": None}
        if approval:
            record(t, "approval.required", {"kind": approval[0]})
        record(
            t,
            "turn.failed" if reply["status"] == "stopped" else "turn.completed",
            {"status": reply["status"]},
        )
        return reply


def close(a, status):
    a.status = status
    a.protected = None


def claim(uid, cid, aid, decision):
    with Session(db.engine, expire_on_commit=False) as s, s.begin():
        c = owned(s, uid, cid, True)
        a = s.scalar(
            select(Approval)
            .filter_by(owner=uid, conversation_id=cid, id=aid)
            .with_for_update()
        )
        if not a:
            raise HTTPException(404, "approval_not_found")
        recover = a.status in ("executing", "uncertain")
        if (not recover and a.status != "pending") or (
            recover and decision != "approve"
        ):
            raise HTTPException(409, "decision_closed")
        reserve(s, c)
        status = None
        if not recover and a.expires <= now():
            status = "expired"
        elif decision == "reject":
            status = "rejected"
        elif a.protected:
            try:
                vault.decrypt(a.protected)
            except InvalidToken:
                status = "invalidated"
        if status:
            close(a, status)
            release(c, c.lease)
            response = {
                "status": status,
                "assistant_message": "Decision rejected."
                if status == "rejected"
                else "Request a fresh preview after checking your orders.",
                "pending_approval": None,
            }
            c.context = c.context | {"last_decision": response}
            return response
        a.status = "executing"
        return a, c.lease


def settle(uid, cid, aid, lease, result):
    with Session(db.engine) as s, s.begin():
        c = owned(s, uid, cid, True)
        release(c, lease)
        a = s.scalar(
            select(Approval)
            .filter_by(id=aid, owner=uid, conversation_id=cid, status="executing")
            .with_for_update()
        )
        if not a:
            raise HTTPException(409, "decision_closed")
        reply = {
            "pending_approval": None,
            "conversation_id": str(cid),
            "version": c.version,
        }
        if result is None:
            a.status = "uncertain"
            reply.update(
                status="uncertain",
                assistant_message="Outcome unknown. Retry this same approved decision to reconcile it.",
                pending_approval=public(a),
            )
        elif "error" in result:
            code = result["error"]["code"]
            close(a, "failed")
            reply.update(
                status="failed", error_code=code, assistant_message=guidance(code)
            )
        else:
            close(a, "completed")
            if result.get("outcome") == "additional_confirmation_required":
                a.result = {"status": "challenge"}
                s.flush()
                child = issue(s, c, "additional", result)
                reply.update(
                    status="awaiting_additional_approval",
                    pending_approval=child,
                    assistant_message="Above ₹2,000. No order created. Review the amount again and decide separately.",
                )
            elif a.kind in ("purchase", "additional"):
                order = {
                    k: result[k]
                    for k in (
                        "order_id",
                        "reference",
                        "status",
                        "total_paise",
                        "replayed",
                    )
                }
                a.result = order
                c.context = {"orders": [order]}
                reply.update(
                    order=order,
                    status="order_placed",
                    assistant_message=f"Order {order['reference']} was placed.",
                )
            elif a.kind == "cancel":
                a.result = {"status": result["status"], "order_id": result["order_id"]}
                reply.update(
                    status="cancelled",
                    assistant_message=f"Order {result['reference']} was cancelled.",
                )
            else:
                a.result = {"version": result["version"]}
                reply.update(
                    status="completed",
                    cart=result,
                    assistant_message="Cart updated. Review the current restrictions and items.",
                )
        c.context = c.context | {
            "last_decision": {
                k: v for k, v in reply.items() if k not in ("cart", "pending_approval")
            }
        }
        return reply
