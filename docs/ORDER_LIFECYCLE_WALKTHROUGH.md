# Twelve order lifecycle questions

### 1. Why can the purchase say PLACED after delivery?

PLACED is the original transaction outcome. A retry must reconstruct exactly the receipt returned to the caller, even weeks later. Separate fulfilment state holds current progress. The details endpoint presents the immutable purchase alongside its live timeline so consumers can explicitly choose the correct field.

### 2. How does checkout guarantee one timeline?

The placement transaction inserts a fulfilment after the order and lines are sealed. Its primary key is the order UUID. PostgreSQL appends event one during insertion and checks for the required fulfilment at commit. A failed event, initialization or placement commit rolls everything back. Replay reads the frozen order directly.

### 3. What happened to the original 21 orders?

The migration used their historical creation times and delivery estimates at 60×. All were overdue. Each received PLACED followed by the four scheduled transitions, giving 105 events. The source marks them as migration history. Full record comparisons confirmed purchase, item, receipt and converted cart values were unchanged.

### 4. How does acceleration preserve ETA?

At 60×, one simulated minute occupies one wall second. Acceptance occurs at one tenth of preparation, preparation starts at one quarter and dispatch occurs at the full prep estimate. Travel then determines completion. These stages subdivide the original ETA. The original minutes remain visible even when simulation runs faster.

### 5. How are ties and delayed processing handled?

The effective time is the original boundary and the recording time is when reconciliation observed it. A zero travel duration makes dispatch and delivery simultaneous. Flushing each step separately preserves the intermediate state. Sequence numbers order the two events even if their timestamps are equal.

### 6. How do two workers avoid duplicate events?

Each batch locks due rows with FOR UPDATE SKIP LOCKED. Another worker takes only available rows. Progress, version and events commit together. Even when one worker has just released an order the next sees its new deadline or terminal state. Unique constraints guard against duplicate sequences and statuses.

### 7. Why can a cancellation be refused when the screen still says ACCEPTED?

The display can lag behind the schedule. The server acquires the owned fulfilment lock, reads the authoritative time and applies every due transition. At the exact preparation deadline that includes PREPARING. It commits the valid progression and returns 409 with the current state. The decision is independent of browser time.

### 8. What if cancellation succeeds but the response disappears?

Retry the cancellation. Once CANCELLED is stored there is no next deadline. The service returns that state without appending another event or replacing the reason. Original totals, the converted cart and the consumed placement authorization stay intact. No financial refund is represented.

### 9. How does recovery work after downtime?

The worker needs only the stored state and next deadline. Every overdue boundary is applied sequentially until it reaches the present or a terminal state. The live audit stopped the API during PREPARING, waited through completion and observed DELIVERED directly in PostgreSQL after startup before calling the tracking endpoint.

### 10. How does the service protect order privacy?

Authentication resolves the active subject. The query joins the requested fulfilment to orders filtered by that subject before returning any data. A foreign order and an unknown UUID produce the same 404. A display reference cannot grant access. Event history is loaded only for the resulting owned orders.

### 11. What happens if event persistence or the worker fails?

The event is inserted by a trigger in the same SQL transaction as the updated state. An exception rolls back both. The background loop logs a sanitized exception class and retries after bounded backoff. During shutdown it waits for the in-flight batch. A recurring bad record could still delay a batch and requires monitoring.

### 12. How should future tools and streaming reuse this implementation?

A trusted adapter should authenticate, construct OrderService with a fresh session, parse the UUID and invoke track_order or cancel_order. For future streaming, send the initial snapshot and version, then fetch later committed sequences under renewed ownership checks. Use stable event IDs for deduplication and close at a terminal state. Avoid retaining database locks while a client waits.
