# payment-microservices-fastapi

A payment platform implemented as **three independent FastAPI microservices**,
built from the 11 API specifications in this project. Each service owns its own
database and shares a small common library for the cross-cutting concerns the
specs require identically everywhere: the standard error envelope, bearer-token
auth, `Correlation-ID` handling, `Accept` negotiation, pagination, Redis-backed
`Idempotency-Key` semantics, and resilient handling of dependency failures.

## Services & endpoints

| Service | Port | Endpoints |
| --- | --- | --- |
| **payments** | 8001 | `POST /payments` · `GET /payments/{id}` · `POST /payments/{id}/refund` · `POST /webhooks/stripe` · `GET /customers/{id}/transactions` |
| **rewards** | 8002 | `GET /customers/{id}/wallet` · `POST /customers/{id}/points/redeem` · `GET /customers/{id}/offers` |
| **admin** | 8003 | `GET /admin/reconciliation/runs` · `GET /admin/disputes/{id}` · `GET /admin/payments/flagged` |

## Layout

```
libs/common/pay_common/     shared: errors, auth, middleware, pagination, ids,
                            idempotency (Redis), resilience, service_client, timeutil, db
services/payments/          payments & ledger service (+ Stripe webhook ingestion)
services/rewards/           loyalty/rewards service
services/admin/             ops/finance admin service
  app/                      config, database, models, schemas, routers, services (business logic), seed
  tests/                    pytest suite
docker-compose.yml          all 3 services + a Postgres per service + Redis
Makefile                    install / seed / test / run helpers
```

## Tech stack

FastAPI · Pydantic v2 · **async SQLAlchemy 2.0** · Redis · Postgres (SQLite
fallback for local dev/tests) · pytest.

## Async architecture

The application layer is fully asynchronous end to end: route handlers, the
service layer, and database access are all `async`, backed by SQLAlchemy's
`AsyncSession` over `asyncpg` (Postgres) or `aiosqlite` (SQLite). `DATABASE_URL`
may be given with a sync or async driver — `pay_common.db` normalizes it
(`postgresql://` / `postgresql+psycopg` → `asyncpg`, `sqlite://` → `aiosqlite`).
Sessions use `expire_on_commit=False` so response objects stay usable after
commit without a lazy round-trip; relationships that are traversed after a query
(e.g. in the webhook processor) are eager-loaded with `selectinload`.

## Schema management

There is no migration tool. Each service creates its tables on startup via a
FastAPI lifespan hook (`pay_common.db.create_all` over the async engine), and the
seed scripts create them too. This keeps the services runnable with zero setup;
for production you would put a real migration step in front of startup.

## Resilient dependency handling (microservice exception handling)

Failures that cross a service boundary are handled centrally and mapped to the
spec's error envelope:

- **`pay_common/resilience.py`** — a `CircuitBreaker` plus `call_with_resilience`
  (per-call timeout, bounded **retries** with exponential backoff, breaker). A
  transient dependency failure is retried; when exhausted or the breaker is open
  the caller gets `503.GATEWAY.1000`. A domain `APIError` (e.g. a `402` card
  decline) is never retried.
- **Stripe gateway** — every provider call runs through the breaker + retry path.
  A hard decline is a `402`; a persistent provider outage/timeout surfaces as
  `503`.
- **`pay_common/service_client.py`** — a resilient async HTTP client for
  service-to-service calls: transport errors and downstream 5xx are retried and
  breaker-guarded (→ `503`), while downstream 4xx envelopes are re-raised
  faithfully with their original code/status/details.
- **Global handlers** (`pay_common/errors.py`) translate SQLAlchemy
  `IntegrityError` → `409`, other DB/`SQLAlchemyError` (e.g. connection loss) →
  `503`, upstream/timeout errors → `503`, and anything unexpected → `500` — each
  logged with the request's `Correlation-ID`.

## Quick start (local, SQLite + in-memory idempotency — zero setup)

```bash
python -m venv .venv && source .venv/bin/activate
make install          # shared lib + all three services (editable)
make seed             # creates tables + sample data; prints dev bearer tokens
make test             # run all suites
make run-payments     # serve payments on :8001  (run-rewards / run-admin similarly)
```

Each service defaults its `DATABASE_URL` to a local SQLite file and, with no
`REDIS_URL` set, uses an in-process idempotency store — so nothing external is
required to run or test. Point `*_DATABASE_URL` at Postgres and set `REDIS_URL`
to run against real infrastructure (see `.env.example`).

## Run everything on Postgres + Redis via Docker

```bash
docker compose up --build
# payments :8001  rewards :8002  admin :8003, a Postgres per service, and Redis
```

## Conventions from the specs

- **Amounts** are integers in *minor* currency units (e.g. cents) everywhere.
- **Error envelope**: every non-2xx response is
  `{"errors":[{"code","message","details":[...]}]}` where `code` is
  `{status}.{domain}.{sequence}` (e.g. `404.PAY.1000`) and `details` is only
  populated for 400/409/422.
- **Auth** (mocked): a JWT bearer token is decoded (signature not verified) and
  its `sub` / `roles` claims drive authorization. Expired tokens yield
  `401.GATEWAY.1001`. Mint dev tokens with `pay_common.auth.mint_token(...)`;
  `make seed` prints a set.
- **Idempotency-Key** is required on all state-changing endpoints and stored in
  **Redis** (shared across replicas; in-memory fallback for dev). A key is
  reserved before work begins (so concurrent duplicates are safe), then the
  result is cached: a replay with the same payload returns the cached result, a
  replay with a different payload — or an in-flight duplicate — returns `409`.
- **Correlation-ID** is echoed back (or generated when absent) on every
  response.
- **Accept**: `application/json` is the only produced media type; any other
  explicit `Accept` returns `406`.

## Stripe & auth are stubbed

`services/payments/app/services/stripe_gateway.py` emulates charge/refund and
webhook-signature verification deterministically (no keys or network needed).
The webhook receiver verifies the signature, deduplicates by event id, persists
the raw event to `payment_events`, and applies the resulting state transition.
Swap the gateway and `pay_common.auth.decode_token` for real implementations to
go live — the routers depend only on those interfaces.

## Interactive docs

Each service serves OpenAPI docs at `/docs` (Swagger UI) and `/redoc` once
running.
