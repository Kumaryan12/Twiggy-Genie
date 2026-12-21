"""One bounded database batch per poll, with cooperative shutdown."""

import asyncio
import json
import logging
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import engine, settings
from .fulfilment import reconcile_due_orders, utc_now

logger = logging.getLogger("twiggy")


def batch():
    with Session(engine) as db, db.begin():
        db.execute(text("SET LOCAL statement_timeout='10s'"))
        db.execute(text("SET LOCAL lock_timeout='2s'"))
        return reconcile_due_orders(db, utc_now(), settings.order_simulator_batch_size)


async def run_worker(stop):
    interval = settings.order_simulator_poll_seconds
    delay = interval
    while not stop.is_set():
        try:
            count = await asyncio.to_thread(batch)
            if count:
                logger.info(
                    json.dumps({"event": "simulation_advanced", "transitions": count})
                )
            delay = interval
        except Exception as exc:  # noqa: BLE001 - isolate a failed batch and never print SQL or parameters
            logger.error(
                json.dumps(
                    {"event": "simulation_failed", "exception": type(exc).__name__}
                )
            )
            delay = min(60, delay * 2)
        try:
            await asyncio.wait_for(stop.wait(), timeout=delay)
        except TimeoutError:
            continue


@asynccontextmanager
async def lifespan(app):
    if not settings.order_simulator_enabled or engine is None:
        yield
        return
    stop = asyncio.Event()
    task = asyncio.create_task(run_worker(stop))
    try:
        yield
    finally:
        stop.set()
        await task
