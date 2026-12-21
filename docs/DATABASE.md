# PostgreSQL storage

Revision `115318c1affc` adds five cart tables to the seven in `eeb95717f9ad`. Alembic tracks the revision separately.

```mermaid
erDiagram
  users ||--|| user_profiles : owns
  users ||--o{ user_allergens : avoids
  allergens ||--o{ user_allergens : identifies
  restaurants ||--o{ dishes : lists
  dishes ||--o{ dish_allergens : declares
  allergens ||--o{ dish_allergens : identifies
  users ||--o{ carts : owns
  restaurants o|--o{ carts : supplies
  carts ||--o{ cart_items : contains
  dishes ||--o{ cart_items : identifies
  carts ||--|| cart_constraints : retains
  carts ||--o{ cart_allergens : avoids
  allergens ||--o{ cart_allergens : identifies
  users ||--o{ cart_retries : scopes
  carts {
    uuid id PK
    uuid user_id FK
    string restaurant_id FK
    string status
    bigint version
    timestamptz created_at
    timestamptz updated_at
  }
  cart_items {
    uuid id PK
    uuid cart_id FK
    string dish_id FK
    int quantity
    timestamptz created_at
    timestamptz updated_at
  }
  cart_constraints {
    uuid cart_id PK,FK
    int max_total_paise
    string diet
    int max_eta
    int min_spice
    int max_spice
    float latitude
    float longitude
    string location_city
  }
  cart_allergens {
    uuid cart_id PK,FK
    string allergen PK,FK
  }
  cart_retries {
    uuid user_id PK,FK
    string operation PK
    string key_digest PK
    string payload_digest
    jsonb response
    timestamptz created_at
  }
  users {
    uuid id PK
    string email UK
    string password_hash
    string account_type
    boolean active
    timestamptz created_at
    timestamptz updated_at
  }
  user_profiles {
    uuid user_id PK,FK
    string full_name
    string diet
    int budget_paise
    string city
    string address
    float latitude
    float longitude
    timestamptz created_at
    timestamptz updated_at
  }
  restaurants {
    string id PK
    string name
    string description
    string city
    string cuisine
    float lat
    float lng
    float rating
    time opening_time
    time closing_time
    boolean is_open
    int price_band
  }
  dishes {
    string id PK
    string restaurant_id FK
    string name
    string description
    int price_paise
    string veg_type
    boolean jain_friendly
    int spice_level
    int prep_minutes
    float rating
    boolean allergens_known
  }
  allergens {
    string name PK
  }
  user_allergens {
    uuid user_id PK,FK
    string allergen PK,FK
  }
  dish_allergens {
    string dish_id PK,FK
    string allergen PK,FK
  }
```

## Invariants

Signup and evaluation provisioning insert both account and profile atomically. The shared key prevents multiple profiles. A check links account type to hash presence. Deleting an account removes its profile and restrictions. Deleting a dish removes its links. Referenced restaurants and allergens cannot be deleted. Link keys prevent duplicates. Profile coordinates must be supplied together and within range. Account and profile timestamps use database time, with SQLAlchemy updating modification time on writes.

Restaurant city and cuisine, dish restaurant ID and reverse dish allergen lookup have indexes. Text IDs preserve leading zeros. Ratings and coordinates use floating point. Positive money amounts use integer paise. The whole-rupee API multiplies by 100. Constraints allow spice 0–5 and restrict dish categories to veg, egg and nonveg.

## Import

From the repository root, follow [local setup](../README.md), then run the following.

```sh
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic current && .venv/bin/alembic check)
PYTHONPATH=backend backend/.venv/bin/python -m scripts.seed_database
```

The seed checks the pinned archive digest and recomputed audit against the tracked summary. Unexpected revisions require review. The importer converts local hours into two time columns and preserves explicit availability. Twelve ranges cross midnight and nine restaurants are closed. All eight flagged descriptions remain untrusted strings. Dish descriptions are absent in v1. Preserve the 430 spice zeros.

One transaction upserts the official restaurants and dishes, replaces only their allergen links, then reads back every imported field and link before commit. Users and profiles are untouched. Empty lists have a true known flag and zero links (875 dishes). Missing metadata would require a false flag. The pinned v1 input has none. The 40 sample intents remain offline evaluation data.

## Operations

Local Compose publishes the persistent development database on 127.0.0.1 port 55432 and the temporary test service on 55433. The test fixture requires a loopback URL for twiggy_test, creates a random schema, runs upgrade, downgrade, upgrade and model comparison there, and removes only that schema. Never downgrade development or production to test reversibility. The automatic test exercises the equivalent of `alembic downgrade base` only on the disposable schema.

For remote PostgreSQL set DATABASE_URL in the host process to a PostgreSQL URL with URL-encoded credentials and verified TLS. Use a direct connection for migrations. The Compose API targets its own local db service. Keep Supabase access server-side and restrict table exposure before deployment. The SQLAlchemy engine reuses connections with pre-ping. Sessions close after requests and roll back uncommitted work.

## Cart invariants

The unique partial index uq_active_cart_user covers user_id where status is active. A successful placement converts its source cart. Version begins at zero. A cart has a nullable venue, which the service derives from its nonempty final item set. Each cart has at most one row per dish with quantity between 1 and 20. The service enforces the 20-line and 100-unit limits. No price is stored on a line. The shared constraint key and composite allergen key keep policy separate from profile preferences. A location has either both coordinates and a city or none. Jain is encoded by the most restrictive diet value.

Deleting a user without checkout history cascades to carts and cart retries. Checkout foreign keys restrict deletion of referenced records. Deleting a cart cascades to its items and policy. Referenced catalogue records are protected by restrictive foreign keys. The extra cart_retries table stores bounded successful responses for transactionally consistent retries, independently of active cart status. See [cart operations](CART.md). The disposable tests also downgrade to the previous revision and verify that users remain while cart tables disappear.

## Phase 6 checkout storage

Revision c61f9182a040 adds three tables to 115318c1affc, for 15 application tables. No earlier revision's data is rewritten. Alembic upgrade, downgrade to 115318c1affc, re-upgrade, full empty-schema rebuild and metadata checks run in the generated test schema. Never downgrade development. The downgrade drops checkout history.

```mermaid
erDiagram
  users ||--o{ carts : owns
  users ||--o{ order_confirmations : receives
  users ||--o{ orders : places
  carts ||--o{ order_confirmations : previews
  carts ||--o| orders : converts
  order_confirmations o|--o| order_confirmations : continues
  order_confirmations ||--o| orders : authorizes
  restaurants ||--o{ orders : supplies
  orders ||--|{ order_items : records
  dishes ||--o{ order_items : identifies
```

- order_confirmations uses a UUID primary key, unique digest, indexed cart FK and version, owner FK, canonical JSONB, snapshot digest, timezone-aware creation, deadline, consumption and invalidation. One partial unique index permits one outstanding record per owner. The optional unique parent FK identifies a continuation. A unique optional order FK identifies a completed receipt. A unique owner and key digest pair enforces durable retry scope. The challenge parent is consumed without an order and must have a matching child by commit.
- orders stores an immutable UUID, unique source cart FK, indexed owner FK, restaurant FK, PLACED status, four bigint paise amounts, historical JSONB and timestamp. Derive the public reference from the UUID. The initial status and creation time represent the single placement event. The Phase 7 timeline is stored separately.
- order_items uses the order and dish FKs as its composite key. It freezes name, quantity, unit price, line subtotal and dietary metadata. Quantity is bounded to 1–20 and bigint multiplication checks the line amount. Order charges must be nonnegative and totals must balance.
- Database triggers prevent updates and deletes of order history and consumed receipts. Line insertion stops once the order is sealed. Deferred validation checks the converted cart, consumed matching confirmation, snapshot, high-value parent and line sum. Checkout foreign keys restrict deletion. Define a reviewed retention and privacy process before operating outside the simulation. Sensitive addresses, coordinates and restrictions are present in internal historical data even though raw confirmation tokens are absent.

## Phase 7 fulfilment storage

Revision d74e1f9027b1 upgrades c61f9182a040 and brings the schema to 17 application tables. All seven earlier checkout triggers remain enabled. All lifecycle timestamps use timezone-aware columns and UTC service instants.

```mermaid
erDiagram
    USERS ||--o{ ORDERS : owns
    ORDERS ||--|{ ORDER_ITEMS : preserves
    ORDERS ||--|| ORDER_FULFILMENTS : initializes
    ORDER_FULFILMENTS ||--|{ ORDER_EVENTS : records
```

- order_fulfilments uses order_id as both primary key and foreign key. It stores status, version, speed, immutable accepted_at, preparing_at, dispatch_at and completion_at deadlines, next_at, changed_at, created_at, updated_at, cancelled_at and optional reason. The four milestone fields are scheduled deadlines even if cancelled. The partial (next_at, order_id) index excludes terminal states. The order history index uses (user_id, created_at, id).
- order_events uses a generated UUID primary key, order_id FK, sequence, prior and new status, event_type, source, effective_at, recorded_at and optional reason. Unique (order_id, sequence) supports ordered reads. Unique (order_id, status) prevents repeated stages. Raw reasons remain owner-only and must be escaped for display.
- The deferred require_fulfilment trigger rejects incomplete order commits. The record_step trigger checks the initial state, legal transitions, immutable schedule, sequence, deadline and cancellation cutoff, then appends one event per SQL change. Direct client SQL insertion, updates and deletion of events are blocked by triggers for ordinary database operations. Removing fulfilments is prohibited. Privileged schema administrators remain trusted.
- Backfill uses the original UTC creation time, recorded preparation and travel values and a frozen 60× factor. A conflict on order_id skips initialization. Only overdue nonterminal steps progress, one SQL update per stage. The migration generated five ordered events for each of 21 past-due purchases. All 21 purchases, 21 lines, 35 confirmation records and 21 converted carts matched their pre-migration values. A populated disposable schema test repeated the backfill without duplicates. Never downgrade development. Downgrade discards the separate lifecycle history.
