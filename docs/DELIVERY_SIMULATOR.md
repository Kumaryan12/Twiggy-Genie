# Persistent delivery simulation

## Configuration and scheduling

The FastAPI service reads the following environment settings through Settings and Compose.

Variable | Default | Validation and meaning
---|---:|---
ORDER_SIMULATOR_ENABLED | true | Boolean controlling background polling. Read-time reconciliation remains active
ORDER_SIMULATION_SPEED | 60 | Integer 1–3600, simulated seconds per wall second
ORDER_SIMULATOR_POLL_SECONDS | 1 | Finite 0.1–60 seconds between batches
ORDER_SIMULATOR_BATCH_SIZE | 50 | Integer 1–500 orders per transaction

Use speed 1 for real-time simulation. New placements persist their speed and four UTC deadlines. Existing schedules survive restarts and configuration changes. A client cannot set these values. Set the variables before recreating the API container to change deployment configuration.

Let T be original placement time. Use the checkout snapshot's prep_minutes and travel_minutes. Divide each duration in seconds by speed to obtain P and R. Acceptance is T + P/10, preparation starts at T + P/4, dispatch is T + P, and delivery is T + P + R. Both early steps fit inside the original preparation estimate. For ten minutes of prep and five minutes of travel at 60×, offsets are 1, 2.5, 10 and 15 wall seconds. A zero travel component produces adjacent dispatch and delivery events with the same effective time. Microsecond rounding never changes sequence order.

Original ETA remains the checkout estimate in minutes. The API rounds positive remaining wall seconds and remaining simulated seconds up independently. The simulated remainder uses the precise wall duration multiplied by stored speed. All activity is simulated. There are no courier coordinates.

## Worker

FastAPI lifespan starts one cooperative asyncio task per enabled API process with a configured database. A synchronous batch runs through asyncio.to_thread with a fresh SQLAlchemy session and transaction. It selects due rows ordered by next_at then order_id with FOR UPDATE SKIP LOCKED and a bounded limit. A partial index excludes terminal records. Each row advances as many consecutive deadlines as are due at the batch instant. Each flush fires the same validation and append trigger used by read-time reconciliation.

The scheduled instant becomes effective_at. The command or batch observation time becomes recorded_at. It can be later after downtime and is shared by steps reconciled in one pass. It is not an independently measured commit timestamp. Sequence gives the authoritative order. Migration events identify their source. A failed batch rolls back, logs only the exception class and retries on a doubled delay capped at 60 seconds. Success resets the delay. Statement timeout is ten seconds and lock timeout two seconds for the worker. Shutdown sets a stop event, interrupts idle waiting and awaits an in-progress batch. A terminated process can lose uncommitted work. The next pass starts from the last durable version.

A large overdue queue can require several poll intervals. A persistent database error or invalid row can impede its batch. Monitor simulation_failed and simulation_advanced. The worker has no separate queue or distributed leadership. All instances must share the database and use synchronized clocks. The current health route measures API liveness only.

## Verification

Test observations on Apple M5, 16 GiB, macOS 26.7.3 and local Docker PostgreSQL 17.11. Four sequential transactions with a batch limit of five processed 20, 20, 20 and 16 transitions across 19 independent overdue orders. One deliberately locked order was skipped and its four steps completed after release. The following pass added zero. All 20 timelines contained five events. Mean 9.475 ms, median 9.475 ms, nearest-rank P95 9.597 ms per timed batch. This includes session acquisition, loopback PostgreSQL and commit, excluding HTTP and fixture setup. The small sample is a local observation only.

The [live audit](ORDER_LIFECYCLE_AUDIT_RESULTS.md) additionally checks actual service downtime and read-only PostgreSQL state. With --restart it stops only the local Compose api after PREPARING, waits across the stored completion deadline and starts it again. It verifies delivery from SQL before sending another HTTP tracking request. The second order is cancelled while eligible and checked after its original deadline. Without --restart the API remains running. Each successful audit creates two persistent simulated orders and replaces the recorded reports. Use only a local Docker context. If interrupted during downtime, run `docker compose start api` and check health.
