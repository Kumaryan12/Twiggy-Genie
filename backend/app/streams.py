"""Replay only committed projections. No commerce calls or session across yields."""

import asyncio
import json
import re
from collections import Counter
from datetime import UTC
from time import monotonic

from anyio import to_thread
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db
from .genie import store
from .genie.events import Event, checked
from .models import Order, OrderEvent, Turn
from .security import authenticate

connections = Counter()


def read(uid, cid, key, token=None):
    with Session(db.engine) as s:
        if token and authenticate(token, s).id != uid:
            raise HTTPException(401, "invalid_token")
        if cid:
            c = store.owned(s, uid, cid)
            t = s.scalar(select(Turn).filter_by(id=key, conversation_id=cid))
            if not t:
                raise HTTPException(404, "not_found")
            return store.state(c, t), t.events
        rows = s.scalars(
            select(OrderEvent)
            .join(Order, Order.id == OrderEvent.order_id)
            .where(Order.id == key, Order.user_id == uid)
            .order_by(OrderEvent.sequence)
        ).all()
        if not rows:
            raise HTTPException(404, "not_found")
        return (
            "terminal" if rows[-1].status in ("DELIVERED", "CANCELLED") else "running"
        ), [
            {
                "type": "order.progress",
                "sequence": e.sequence,
                "timestamp": e.recorded_at.astimezone(UTC).isoformat(),
                "payload": {
                    "event_id": str(e.id),
                    "status": e.status,
                    "effective_at": e.effective_at.astimezone(UTC).isoformat(),
                },
            }
            for e in rows
        ]


def frame(key, e: Event):
    seq = e["sequence"]
    ident = f"{key}:{seq}"
    data = json.dumps(
        dict(e, id=ident, resource_id=str(key)), allow_nan=False, separators=(",", ":")
    )
    if len(data) > 1024 or not re.fullmatch(r"[a-z]+[.][a-z_]+", e["type"]):
        raise ValueError("invalid event")
    if e["type"] != "order.progress":
        checked(e["type"], e["payload"])
    return f"id: {ident}\nevent: {e['type']}\ndata: {data}\n\n"


class Feed(StreamingResponse):
    async def __call__(self, scope, receive, send):
        try:
            async with asyncio.timeout(55):
                await super().__call__(scope, receive, send)
        finally:
            connections[self.uid] -= 1
            if not connections[self.uid]:
                del connections[self.uid]


async def subscribe(request, uid, cid, key):
    cursor = request.query_params.get("after", "0")
    headers = request.headers.getlist("last-event-id")
    if headers:
        prefix = f"{key}:"
        if (
            len(headers) != 1
            or not headers[0].startswith(prefix)
            or "after" in request.query_params
        ):
            raise HTTPException(422, "invalid_cursor")
        cursor = headers[0][len(prefix) :]
    if not re.fullmatch(r"0|[1-9][0-9]{0,2}", cursor):
        raise HTTPException(422, "invalid_cursor")
    offset = int(cursor)
    token = request.headers["authorization"].split()[1]

    async def snapshot():
        return await to_thread.run_sync(read, uid, cid, key, token)

    initial = await snapshot()
    if offset > len(initial[1]):
        raise HTTPException(409, "cursor_ahead")
    if connections[uid] >= 6 or sum(connections.values()) >= 96:
        raise HTTPException(429, "stream_limit")

    async def generate():
        pos = offset
        status, events = initial
        start = heartbeat = monotonic()
        yield ": connected\n\n"
        while True:
            for e in events[pos:]:
                if e["sequence"] != pos + 1:
                    yield "event: reset\ndata: {}\n\n"
                    return
                yield frame(key, e)
                pos += 1
            if status != "running":
                yield "event: end\ndata: " + json.dumps({"state": status}) + "\n\n"
                return
            if monotonic() - start > 45:
                return
            if monotonic() - heartbeat >= 10:
                yield ": heartbeat\n\n"
                heartbeat = monotonic()
            await asyncio.sleep(0.12 if cid else 1)
            try:
                status, events = await snapshot()
            except HTTPException:
                return

    feed = Feed(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )
    feed.uid = uid
    connections[uid] += 1
    return feed
