---
name: 'whatsthedamage'
type: architecture-spine
purpose: build-substrate
altitude: initiative
paradigm: 'layered (API-first monolith with decoupled SPA)'
scope: 'whole system — backend, frontend, persistence, delivery mechanisms, operations'
status: final
created: 2026-11-29
updated: 2026-11-30
binds: []
sources:
  - 'ARCHITECTURE.md (legacy, 2026-10-24 — distilled, then replaced by this document)'
  - 'docs/architecture-patterns.md'
  - 'docs/frontend-architecture.md'
  - 'AGENTS.md'
companions: []
---

# whatsthedamage — Architecture Spine

This document records the **invariants** of whatsthedamage: the design calls a
contributor cannot read off compliant code and that keep independently built
parts from diverging. Everything else — file layout, endpoint lists, per-service
behavior, version history — is owned by the code, the OpenAPI spec, and the
docs it lives in (see *Where Truth Lives*). If the code can answer a question,
the answer does not belong here.

## Design Paradigm

**Layered, API-first monolith with a decoupled SPA.** A Flask backend exposes
REST API v2 as its only interface; a Vue 3 SPA is its only first-class client.
Layers map to namespaces: `api/v2/` (HTTP) → `services/` (business logic) →
`models/repositories/` (persistence) → relational database. The CSV processing
pipeline lives in `models/domain/`, orchestrated by services. The CLI is a
maintenance-mode client of the same services, not a parallel architecture.

```mermaid
flowchart TD
    SPA["Frontend SPA (Vue 3)<br/>frontend/"] -->|"REST API v2<br/>session cookie + CSRF header"| API["Flask API v2<br/>api/v2/"]
    CLI["CLI (maintenance mode)"] --> SVC
    API --> MW["middleware.py: session guard on /api/v2/*<br/>public allowlist, rate limits, security headers"]
    MW --> SVC["Services<br/>services/"]
    SVC --> DOM["Domain pipeline<br/>models/domain/ (CSV parse → categorize → filter → aggregate)"]
    SVC --> REPO["Repositories<br/>models/repositories/"]
    REPO --> DB[("Relational DB<br/>SQLAlchemy 2.0 + Alembic")]
    SVC --> CACHE["CacheService<br/>ephemeral mappings only"]
```

## Invariants & Rules

### AD-1 — API-only boundary [ADOPTED]

- **Binds:** all backend and frontend work
- **Prevents:** server-side templating creeping back, or the backend coupling to SPA internals
- **Rule:** The frontend communicates with the backend exclusively through REST API v2. The backend serves no HTML. New UI capabilities are new v2 endpoints, never server-rendered views. In integrated deployment the SPA build is served by the catch-all route in `controllers/frontend_routes.py`, registered **after** all API blueprints.

### AD-2 — Layered dependency direction [ADOPTED]

- **Binds:** `src/whatsthedamage/` backend code
- **Prevents:** business logic in route handlers, and SQL leaking outside the data access layer
- **Rule:** Dependencies flow one way: `api/v2/` endpoints → services → repositories → database. Endpoints validate, delegate, and format — nothing else. All SQLAlchemy session/query usage lives in `models/repositories/` (plus `models/database/` and Alembic migrations); services never issue queries. Business logic lives in services, never in endpoints or repositories.

### AD-3 — Authenticated-user data isolation [ADOPTED]

- **Binds:** all transaction, processing-result, and correction code paths
- **Prevents:** one user reading or mutating another user's data
- **Rule:** Every query for user-scoped entities is filtered to the authenticated user inside the repository layer — callers cannot bypass the scope by crafting arguments. Enforcement is layered: blueprint middleware requires a valid session on every `/api/v2/*` route except the explicit public allowlist in `api/middleware.py`; `api/auth_decorators.py` decorators (`require_authentication` / `require_auth_and_csrf` / `require_csrf`) provide per-route defense in depth on state-changing endpoints. Middleware also sets the security headers on every response (CSP, HSTS, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, `Cache-Control: no-store` on API responses) — new response paths must not strip them. Per-user operations are API-only: the CLI and any other non-session maintenance entry point has no authenticated principal, so it may operate only on non-user-scoped operations — a CLI path that would obtain or call a user-scoped service refuses with a clear message instead of bypassing the scope.

### AD-4 — Session and token semantics [ADOPTED]

- **Binds:** authentication, session, and CSRF code
- **Prevents:** plaintext tokens at rest, parallel session mechanisms, and CSRF flows that silently diverge from the frontend's retry logic
- **Rule:** Session tokens are opaque, stored only as SHA-256 hashes in `Session` entities, and held by the browser in an HttpOnly, Secure, SameSite=Lax cookie (all three attributes configurable; a cross-origin standalone deployment requires SameSite=None with Secure). CSRF tokens travel in a readable `csrf_token` cookie, are stored hashed, and **rotate on every mint** — a new mint invalidates the previously issued token. Minting happens only through the sanctioned paths (login, register, getMe, `GET /api/v2/auth/csrf-token`) via `CsrfService`; features never mint tokens ad hoc. CSRF failures return machine-readable `code` values the frontend branches on. Any new auth flow goes through `AuthSessionService` / `CsrfService`; never store raw tokens.

### AD-5 — API-first contract [ADOPTED]

- **Binds:** every API change, backend and frontend
- **Prevents:** backend and frontend drifting apart on request/response shapes
- **Rule:** The contract authority is the OpenAPI 3.0 schema generated from Pydantic models at `/api/v2/openapi.json`. The `make api-contract` fixture gate enforces one direction: the frontend TypeScript types must accept every field the backend schema declares — a stale fixture fails a backend pytest, and `frontend/test/apiContract.test.ts` asserts the mirrored types against it. Backend-added fields still drift past the gate, so schema reviews must include the frontend consumer. New endpoints use the `ApiEnvelope<T>` response envelope and the shared error shape `{error, code?, retry_after?}` from `api/helpers.py`. Adding a field to an existing response is not breaking; changing or removing one is, and requires a version bump. Error `code` values the frontend branches on are contract: register them alongside the shared helpers, reuse the existing code for a repeated condition, and cover the frontend branch in tests.

### AD-6 — Date protocol [ADOPTED]

- **Binds:** backend models, API contracts, frontend date handling
- **Prevents:** mixed date representations breaking aggregation and drilldown keys
- **Rule:** Transaction dates are stored as datetime. Months are exchanged and keyed as `YYYY-MM`, derived from stored datetimes in **UTC on both sides** — a month key computed in server-local time on one side and UTC on the other produces clashing drilldown keys. API dates are ISO 8601, UTC, with the `_at` suffix. No other date format crosses the API boundary.

### AD-7 — SPA-first delivery [ADOPTED]

- **Binds:** feature work across the stack
- **Prevents:** features stalling on a legacy delivery gate
- **Rule:** New features target REST API v2 and the SPA. The processing CLI and ML CLI are maintenance-mode: they keep working, but new features are not obligated to support them and CLI gaps do not block delivery. CLI scope is restricted accordingly (AD-3): per-user operations are API-only, so the CLI and other non-session maintenance entry points may operate only on non-user-scoped operations, and a CLI path that would call a user-scoped service refuses with a clear message.

### AD-8 — Persistence direction [ADOPTED]

- **Binds:** any state a feature needs to keep
- **Prevents:** durable state hiding in ephemeral stores, and cache reads bypassing user isolation
- **Rule:** Durable state lives in the relational database as an entity with an Alembic migration (SQLite-safe `batch_alter_table`), accessed only through repositories. `CacheService` is sanctioned only for ephemeral, non-durable data (currently ID mappings). Cache reads bypass the repository layer, so AD-3 does not apply to them automatically: cache keys and payloads for user-derived data must be scoped to the authenticated user. If state must survive a restart, it is an entity plus a migration — never cache.

### AD-9 — Correction and deduplication semantics [ADOPTED]

- **Binds:** CSV import, correction, and sharing code paths
- **Prevents:** merchant rules corrupting dedup keys, and shared corrections becoming personal data
- **Rule:** Merchant rules carry partner and category only (notices are per-transaction) and are applied on import by case-insensitive exact match on the **original** partner name. The deduplication hash is always computed from the original row — rules never alter the dedup key. Original values are persisted (`original_category_id`, `original_notice`) so corrections are displayable and undoable. Shared corrections carry no user identity: they are keyed by a SHA-256 hash of the lowercased partner name; the `shared_correction_contribution` link exists solely for withdrawal/erasure bookkeeping and is deleted with the account. The sharing opt-in is evaluated per write — revoking it stops future contributions immediately — and the anonymized shared rows survive account deletion by design.

### AD-10 — Monorepo, decoupled halves [ADOPTED]

- **Binds:** repository layout, deployment
- **Prevents:** build-time coupling between frontend and backend
- **Rule:** Frontend (`frontend/`) and backend live in one repository with no build-time coupling: the backend builds without npm, the frontend builds without the backend. Deployment is standalone (static hosting + CORS, with the cookie posture AD-4 requires for cross-origin) or integrated (backend catch-all). CORS origins are configurable via `WHATSTHEDAMAGE_CORS_ORIGINS` and must stay restricted to the real frontend origin in production.

### AD-11 — ML distribution privacy contract [ADOPTED]

- **Binds:** ML training, serialization, and distribution code
- **Prevents:** training data or vocabulary leaking into distributable models
- **Rule:** Models intended for distribution are built with privacy-preserving features only: `HashingVectorizer` for text (no stored vocabulary), no test data or private paths in the artifact, and skops serialization with trusted-type verification (`--distribution` mode enforces this). `tests/test_model_privacy.py` is the enforcement gate — distribution-affecting changes must keep it passing. Training-time conveniences that violate this (e.g. vocabulary-storing vectorizers) may exist only in non-distributed models.

### AD-12 — Operational envelope [ADOPTED]

- **Binds:** deployment, configuration, operations
- **Prevents:** deployments that silently skip security or schema prerequisites
- **Rule:** Production runs the Flask app under gunicorn (`config/gunicorn_conf.py`) behind a reverse proxy that provides TLS; the app never terminates TLS itself. Alembic migrations are applied as part of deployment (`alembic upgrade head`), never by hand on live data. The secret key comes from environment configuration in multi-worker deployments — the in-code random fallback invalidates all sessions on restart and is development-only. The SQLite default database file (`app.db`) must never be exposed by the web server directly; the unauthenticated `/health` endpoint is the only sanctioned public probe.

## Consistency Conventions

| Concern | Convention |
| --- | --- |
| Error responses | Shared shape `{error, code?, retry_after?}` via `api/helpers.py`; codes are contract (AD-5) — reuse, don't reinvent |
| Response envelope | `ApiEnvelope<T>` for new endpoints; existing formats remain until migrated per endpoint |
| Rate limiting | Sensitive endpoints (login, register, reset) must be rate-limited via `RateLimitService`; heavy endpoints get their own bucket |
| Security headers | Set by middleware on every response (AD-3); new response paths keep them |
| Configuration | Loaded through the classes in `config/`; runtime overrides via `WHATSTHEDAMAGE_*` environment variables — never scattered literals |
| Dependency injection | Flask `app.extensions` (web) and `ServiceContainer` (CLI); services never construct each other ad hoc |
| Logging | Centralized config-driven logging (default WARN to stdout); never log account numbers, personal data, passwords, or tokens |
| Dates | ISO 8601, UTC, `_at` suffix; months as `YYYY-MM` derived in UTC (AD-6) |
| Statistical highlights | Keys are matrix-cell IDs joining account, month, and category with a `\|` separator (month as `YYYY-MM`, category as `category_id` or `uncategorized`); `GET /api/v2/transactions/aggregate` returns highlights keyed by the same `group_key` values as its `groups` |
| Docstrings | Google-style for every public function; JSDoc for frontend modules |

## Structural Seed

```text
whatsthedamage/
  src/whatsthedamage/    # Flask backend: api/v2/, services/, models/{api,domain,database,repositories}/
  frontend/              # Vue 3 SPA: pages/, components/, composables/, stores/, js/api/, types/
  migrations/versions/   # Alembic schema migrations
  docs/                  # topical docs (see Where Truth Lives)
  tests/                 # backend tests; frontend tests in frontend/test/
```

## Where Truth Lives

Pointers, never copies. When a question is answered elsewhere, this file links
and stays silent. Stack versions are owned by the manifests — never duplicated
here, so they cannot drift.

| What | Authority |
| --- | --- |
| Backend stack & versions | `pyproject.toml`, `requirements*.txt` |
| Frontend stack & versions | `frontend/package.json` |
| API contract (endpoints, schemas) | `/api/v2/openapi.json`, `API.md`, `docs/api-style-guide.md` |
| Frontend architecture & conventions | `docs/frontend-architecture.md` |
| Patterns & principles | `docs/architecture-patterns.md` |
| Database schema | `migrations/versions/`, `src/whatsthedamage/models/database/` |
| Retention & deletion policy | `docs/retention-policy.md` |
| GDPR data export / DSR | `docs/dsr-runbook.md` |
| ML training & usage | `README_ML.md` (the distribution privacy contract itself is AD-11) |
| Code layout, service behavior | The filesystem and docstrings — deliberately not mirrored here |

`docs/api-first-architecture.md` is **known-stale**: it documents the removed
cache-backed `/results` flow and legacy drilldown endpoints. Treat OpenAPI as
the authority until it is rewritten.

## Deferred

Intentionally not decided here:

- **CacheService / IdMappingService retirement** — AD-8 sets the direction; the
  remaining ephemeral uses (and the unused `_cache_service` injection still
  present in `drilldown_response_service.py`) stay until a durable consumer
  forces the move.
- **Legacy response formats** — non-envelope endpoints migrate opportunistically,
  one endpoint at a time; no deadline set.
- **CLI long-term fate** — maintenance mode per AD-7; retire-or-revive is an open
  product question, not an architectural one.
- **`docs/api-first-architecture.md` rewrite** — stale; rewritten in its own pass.

## Keeping This Document Alive

This section is the maintenance contract that keeps the file living instead of
becoming a graveyard:

1. **Invariants only.** A fact enters this file only if two contributors working
   independently could get it wrong in incompatible ways. If the code, a test,
   or a linter already enforces it visibly, it does not belong here.
2. **Amend in place.** When a decision changes, edit its AD — never renumber or
   reuse IDs, and never append a "newer" decision next to the stale one. New
   decisions take the next free `AD-n`.
3. **No history.** No changelogs, no "recent improvements", no dates per section.
   Git history and `changelog.md` own the past; this file owns only the present
   truth.
4. **A change that contradicts an AD is a discussion, not a silent edit.** Raise
   it in review, settle it, then amend the AD.
5. **Pointers over copies.** When a fact is owned elsewhere, link to it. When a
   doc this file points to moves or dies, update the pointer — copy nothing.
