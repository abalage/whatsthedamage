# API-First Architecture: Frontend ↔ Backend Communication

This document explains the **API-first architecture** of What's the Damage: how the
Vue SPA communicates with the Flask backend exclusively through REST API v2, and how
the contract between them is owned and enforced.

**Contract authority.** The OpenAPI 3.0.3 schema — served live at
`GET /api/v2/openapi.json` and built in `src/whatsthedamage/api/v2/schema.py` — is
the **single point of truth** for the API: endpoints, parameters, request/response
schemas, security schemes, and status codes. This document explains the
architecture around it and holds the development conventions; when the two
disagree, OpenAPI wins. There is no separate endpoint reference document: the
former `API.md` (repo root) and `docs/api-style-guide.md` were retired because both
had drifted from the live API, and their still-valid conventions were merged into
this document. The one-directional contract fixture gate (`make api-contract`) is
described under [Contract Enforcement](#contract-enforcement).

## Table of Contents

- [Backend: Blueprint Architecture](#backend-blueprint-architecture)
- [Backend: Sub-Blueprint Route Inventory](#backend-sub-blueprint-route-inventory)
- [Backend: Service Delegation and Persistence](#backend-service-delegation-and-persistence)
- [Frontend: The API Client](#frontend-the-api-client)
- [Interaction Patterns](#interaction-patterns)
- [Error Handling](#error-handling)
- [Contract Enforcement](#contract-enforcement)
- [Response Envelope and Breaking Changes](#response-envelope-and-breaking-changes)
- [Conventions](#conventions)
- [Architecture Diagram](#architecture-diagram)
- [Best Practices](#best-practices)

---

## Backend: Blueprint Architecture

The backend is API-only: no server-side templating, no HTML rendering (AD-1). All API
routes live under the `/api/v2` URL prefix, organized as sub-blueprints of a single
parent blueprint. `app.py::_register_blueprints` registers them in this order:

```
main_bp        (controllers/routes.py)        /health, /favicon.ico
v2_bp         (api/v2/endpoints/__init__.py) /api/v2 — parent, wraps itself with
                                               register_api_middleware(v2_bp,
                                               PUBLIC_V2_ROUTES), then registers:
  reference_bp         (endpoints/reference.py)
  processing_results_bp (endpoints/processing_results.py)
  transactions_bp      (endpoints/transactions.py)
  corrections_bp       (endpoints/corrections.py)
  statistics_bp        (endpoints/statistics.py)
auth_bp       (api/v2/auth/endpoints.py)     /api/v2/auth — self-applies
                                              register_api_middleware(auth_bp,
                                              PUBLIC_AUTH_ROUTES)
frontend_bp   (controllers/frontend_routes.py)  catch-all, registered LAST so API
                                                  routes always win
```

**Middleware** (`api/middleware.py::register_api_middleware`) runs on every API
request: blueprint middleware requires a valid session on every route except the
explicit public allowlists (`PUBLIC_V2_ROUTES`, `PUBLIC_AUTH_ROUTES`) and applies
rate limiting (with a stricter bucket for the heavy routes `POST /processing-results`
and `POST /recalculate-statistics`). CORS preflight (`OPTIONS`) requests are exempt
so they can pass without credentials. Security headers on every response (API and
SPA alike) are set by the separate app-level `after_request` hook
`register_security_headers`, registered in `app.py`. Route decorators in
`api/auth_decorators.py` (`require_authentication`, `require_csrf`,
`require_auth_and_csrf`) add per-route defense in depth on state-changing endpoints.
Global error handlers live in `api/error_handlers.py`.

## Backend: Sub-Blueprint Route Inventory

All routes below are prefixed with `/api/v2`. `A` marks endpoints that require an
authenticated session; `A+C` also requires a CSRF token. This inventory is the
human at-a-glance map; the authoritative parameter and response documentation for
each route is the OpenAPI schema at `/api/v2/openapi.json`.

**`reference_bp`** — public reference data (no session required):

| Route | Method | Handler |
|-------|--------|---------|
| `/categories` | GET | `get_categories` |
| `/categories/cost-of-living` | GET | `get_cost_of_living_categories` |
| `/csv-profiles` | GET | `get_csv_profiles` |
| `/csv-profiles/<profile_id>` | GET | `get_csv_profile` |
| `/openapi.json` | GET | `get_openapi_spec` |

**`processing_results_bp`** — CSV processing and result listings:

| Route | Method | Handler |
|-------|--------|---------|
| `/processing-results` | POST | `create_processing_result` (A+C, heavy rate limit) |
| `/processing-results` | GET | `list_processing_results` (A) |
| `/processing-results/<result_id>` | GET | `get_processing_result_by_id` (A) |

**`transactions_bp`** — transaction data access and edits:

| Route | Method | Handler |
|-------|--------|---------|
| `/transactions` | GET | `list_transaction_entities` (A) |
| `/transactions/aggregate` | GET | `aggregate_transactions` (A) |
| `/transactions/<int:transaction_id>` | GET | `get_transaction_entity` (A) |
| `/transactions` | POST | `create_transaction_entity` (A+C) |
| `/transactions/<int:transaction_id>` | PUT | `update_transaction_entity` (A+C) |
| `/transactions/<int:transaction_id>/undo` | POST | `undo_transaction_entity` (A+C) |
| `/transactions/<int:transaction_id>` | DELETE | `delete_transaction_entity` (A+C) |

**`corrections_bp`** — category corrections (all require a session; writes also CSRF):

| Route | Method | Handler |
|-------|--------|---------|
| `/corrections` | GET | `list_corrections` (A) |
| `/corrections/<int:correction_id>` | GET | `get_correction` (A) |
| `/corrections` | POST | `create_correction` (A+C) |
| `/corrections/<int:correction_id>` | PUT | `update_correction` (A+C) |
| `/corrections/<int:correction_id>` | DELETE | `delete_correction` (A+C) |

**`statistics_bp`**:

| Route | Method | Handler |
|-------|--------|---------|
| `/recalculate-statistics` | POST | `recalculate_statistics` (A+C, heavy rate limit) |

**`auth_bp`** (prefix `/api/v2/auth`, `A+C` marks the session+CSRF routes):

| Route | Method | Access |
|-------|--------|--------|
| `/register` | POST | public, rate-limited |
| `/register/confirm` | POST | public, rate-limited |
| `/login` | POST | public, rate-limited |
| `/reset-password` | POST | public, rate-limited |
| `/csrf-token` | GET | public |
| `/logout` | POST | A+C |
| `/me` | GET | A (safe method — CSRF not required) |
| `/me` | PUT | A+C |
| `/me/password` | PUT | A+C |
| `/me/recovery-code` | POST | A+C |
| `/me/export` | GET | A (session via middleware) |
| `/account` | DELETE | A+C |

## Backend: Service Delegation and Persistence

Endpoints validate, delegate, and format — nothing else (AD-2). Business logic lives
in services (`src/whatsthedamage/services/`); all database access lives in
repositories (`src/whatsthedamage/models/repositories/`). Services are provided
through Flask `app.extensions` (see `api/helpers.py` factory functions such as
`_get_processing_service`, `_get_transaction_import_service`,
`_get_processing_result_repository`).

### The processing flow (POST /processing-results)

This is the primary write path. There is **no cache**: processing results are
persisted to the relational database.

```
HTTP multipart request (csv_file, optional config_file + filters)
    ↓
validate_csv_file / get_config_file / parse_request_params / save_uploaded_files
    (api/helpers.py)
    ↓
ProcessingService.process_with_details(...)
    (services/processing_service.py — CSV parse → categorize (regex or ML) →
     filter → aggregate; domain pipeline in models/domain/)
    ↓
TransactionImportService.extract_result_date_range / extract_csv_rows_from_result
    (services/transaction_import_service.py)
    ↓
SqlAlchemyUnitOfWork (models/repositories/unit_of_work.py)
    uow.processing_results.add(ProcessingResultDB)        — result metadata
    import_service.persist_result_transactions(user, …)  — per-transaction rows
    uow.commit()                                          — single transaction: a
                                                           failure cannot leave a
                                                           partial import
    ↓
201 JSON: {result_id, user_id, csv_profile_id, row_count, processing_time,
           ml_enabled, start_date, end_date, created_at, transactions_count,
           message}   — metadata only, no transaction data
    ↓
cleanup_files in a finally block
```

### The data path (GET /transactions, GET /transactions/aggregate)

Processed data is read back through two endpoints (full parameter and response
schemas in the OpenAPI spec):

- **`GET /api/v2/transactions`** — filterable, paginated list of persisted
  transaction entities. Filters cover pagination (`limit`, `offset`), date and
  month ranges, category, account, partner, transaction type, amount bounds, and
  `result_id`, plus `sort_by`/`sort_order`. Delegates to
  `TransactionRepository.find_by_user_with_filters`. Response:
  `{transactions, total_count, limit, offset}`.
- **`GET /api/v2/transactions/aggregate`** — grouped aggregation for the results
  views and drilldown pages. Takes the repository filters plus a required
  `group_by` (category|month|account|category_month), optional `algorithms`
  (default `iqr,pareto`) and `direction` (columns|rows). Uses
  `StatisticalAnalysisService.group_transactions` and `compute_group_highlights`.
  Response: `{result_id, account, category_id, month, group_by, groups,
  highlights, total_count}`; highlights are keyed by the same `group_key` values
  as `groups`.

All transaction and result queries are scoped to the authenticated user inside the
repository layer (AD-3) — callers cannot bypass the scope by crafting arguments.

## Frontend: The API Client

All API communication flows through the `js/api/` modules. `frontend/src/js/api.ts`
is a barrel module; the implementation lives in `frontend/src/js/api/`:

| Module | Responsibility |
|--------|----------------|
| `request.ts` | The single transport: `request<T>()` sends with `credentials: 'include'`, attaches the `X-CSRF-Token` header on POST/PUT/DELETE/PATCH, throws `AppError` on non-OK responses, and retries exactly once on `403 CSRF_TOKEN_INVALID` after re-minting a token via `GET /auth/csrf-token` |
| `auth.ts` | All `/auth` endpoints (register, confirm, login, logout, me, password, recovery-code, export, csrf-token, reset-password, account deletion) |
| `transactions.ts` | `fetchTransactionsByResult` (GET `/transactions` with query), `fetchAllTransactions` (client-side paging), `updateTransaction`, `undoTransaction`, `fetchAggregatedTransactions` (GET `/transactions/aggregate`), plus drilldown wrappers `fetchMonthCategories` and `fetchCategoryMonthTransactions` |
| `processing.ts` | `createTransaction` (POST `/processing-results`, multipart), `recalculateStatistics` (POST `/recalculate-statistics`), `fetchCategories`, `fetchCostOfLivingCategories`, `fetchAllCsvProfiles`, `fetchProcessingResults`, `fetchProcessingResultMetadata` |
| `errorCodes.ts` | The machine-readable error-code values, mirroring the backend registry (see [Error Handling](#error-handling)) |

The base URL comes from `VITE_API_BASE_URL` (default `/api/v2`), enabling standalone
frontend deployment against any backend. Note that a cross-origin standalone
deployment additionally requires the backend's `WHATSTHEDAMAGE_CORS_ORIGINS` to
allow the SPA's origin (cookies and the CSRF flow rely on the CORS configuration
recorded in AD-4/AD-10).

**Type mapping.** TypeScript response types live in `frontend/src/types/api.ts`
(auth types in `types/auth.ts`); the header comment maps them to the backend models
in `src/whatsthedamage/models/api/responses.py` and `models/domain/dt_models.py`.
Responses are flat domain shapes — e.g. `TransactionListResponse {transactions,
total_count, limit, offset}` and `AggregatedTransactionsResponse {result_id, …,
group_by, groups, highlights, total_count}`. There is no client-side envelope
unwrapping: no endpoint returns `ApiEnvelope` yet.

**Rendering.** The results views are pure Vue: `components/data/VueDataTable.vue`
renders tables, `js/resultsTransform.ts` converts flat transaction rows into the
client-side account/category/month matrix, and `composables/useTableHighlight.ts`
applies statistical-highlight CSS classes from the `statistical` Pinia store
(`stores/statistical.ts`). Nothing flows through `window` globals.

## Interaction Patterns

### Pattern 1: CSV processing

```
pages/Import.vue → useFormWithNavigation.submitForm()
  → stores/form.ts prepareSubmit() → api.processing.createTransaction(FormData)
      POST /api/v2/processing-results   (multipart; CSRF header)
  ← 201 {result_id, row_count, …}       (metadata only)
  → datasetStore.invalidateAll()
  → router.push({name: 'results', query: {resultId}})
```

### Pattern 2: Results loading

```
pages/Categories.vue → datasetStore.load(resultId)
  → fetchAllTransactions(resultId)  (GET /api/v2/transactions, client-side paging)
  → fetchProcessingResultMetadata(resultId)  (GET /api/v2/processing-results/{id})
  → resultsTransform.ts builds the accounts matrix client-side
  → loadHighlights() → recalculateStatistics / stored statistical settings
      → statisticalStore.setHighlights(...)
```

### Pattern 3: Drilldown navigation

Drilldown pages are frontend routes (`/results/accounts/{a}/categories/{c}/months`,
etc.) whose data comes from the aggregate and transactions endpoints — the URL
structure is a SPA concern, not an API concern:

```
useDrilldownData / useAggregatedGroups read route params
  → fetchMonthCategories  → GET /api/v2/transactions/aggregate?group_by=category&month=…
  → fetchCategoryMonthTransactions → GET /api/v2/transactions?… (filtered, paged)
```

### Pattern 4: Statistics recalculation

```
components/Layout.vue triggerRecalculate() (settings UI)
  → api.processing.recalculateStatistics(resultId, algorithms, direction)
      POST /api/v2/recalculate-statistics  (A+C, heavy rate limit)
  ← {status, result_id, highlights, algorithms, direction}
  → statisticalStore.setHighlights(response.highlights)
  → useTableHighlight re-applies CSS classes per cell
```

## Error Handling

All API errors share one shape (`api/helpers.py::create_error_response` /
`json_error_response`):

```json
{
  "error": "Human-readable message",
  "code": "RATE_LIMIT_EXCEEDED",
  "retry_after": 42
}
```

`code` values are enumerated in the backend registry
`src/whatsthedamage/api/error_codes.py::ErrorCode` and mirrored in
`frontend/src/js/api/errorCodes.ts` — codes the frontend branches on are contract
(AD-5): reuse the existing code for a repeated condition, register new ones
alongside the shared helpers, and cover the frontend branch in tests. `retry_after`
is an integer (seconds) on both sides.

## Contract Enforcement

The contract is enforced by a one-directional fixture gate:

1. `make api-contract` runs `scripts/generate_api_contract.py`, which dumps the
   `components.schemas` of `/api/v2/openapi.json` to
   `frontend/test/fixtures/api-contract-schemas.json`.
2. A backend pytest (`tests/api/v2/test_api_contract_fixture.py`) fails when the
   checked-in fixture no longer matches the generated schema, so a backend
   contract change forces an explicit regeneration — the gate cannot be forgotten.
3. `frontend/test/apiContract.test.ts` asserts the mirrored types against the
   fixture: **every field a frontend type declares must exist in the backend
   schema**, so a backend rename or removal of a consumed field fails the gate at
   test time.

The gate is one-directional by design: **backend-added fields the frontend does not
model drift past it**, so schema reviews must include the frontend consumer. Adding
a field to an existing response is not breaking; changing or removing one is.

## Response Envelope and Breaking Changes

New endpoints use the `ApiEnvelope<T>` response envelope (`models/api/responses.py`
— `status`, `data`, `meta`, `links`, `timestamp`) together with the shared error
shape. **No current endpoint returns an envelope**: existing endpoints keep their
flat formats and migrate one endpoint at a time — and each migration is itself a
breaking change.

Migrating an existing endpoint to `ApiEnvelope` changes every response from the
flat shape to the envelope, so it requires either an API version bump or a
coordinated same-release backend and frontend change (AD-5). In this monorepo the
SPA is the only consumer, so the realistic path is the coordinated same-release
change: endpoint, OpenAPI schema, and frontend types move together in one release.

## Conventions

These conventions govern all new endpoints. They were consolidated from the
retired `docs/api-style-guide.md`; the rule of thumb throughout is that the
OpenAPI schema is the contract and this section is how you keep it honest.

### Naming

| Entity | Convention | Example |
|--------|------------|---------|
| Response model (Python) | Defined in `src/whatsthedamage/models/api/responses.py` (requests in `models/api/requests.py`) | `ProcessingResultCreatedResponse` |
| TypeScript interface | Mirror the backend model name exactly, exported from `frontend/src/types/api.ts` | `ProcessingResultCreatedResponse` |
| API path | kebab-case under `/api/v2` | `/processing-results`, `/recalculate-statistics` |
| Frontend function | camelCase in `frontend/src/js/api/` | `fetchProcessingResults`, `recalculateStatistics` |
| Response field | snake_case IDs, timestamps, flags; plural nouns for arrays, singular for objects | `result_id`, `ml_enabled`, `highlights`, `metadata` |

### Validation

- Backend: every request parameter, path variable, and file upload is validated
  (MIME type, size, content); never trust client input. Endpoints return
  validated shapes — no raw dicts assembled ad hoc in handlers when a Pydantic
  model exists, and no generic `Any` types in models.
- Frontend: every API function has a TypeScript return type annotation and a JSDoc
  comment; no `any`/`unknown` for response types — responses are typed in
  `types/api.ts` and mirror the backend models exactly.

### Testing

- Backend endpoint tests live in `tests/api/v2/` (one file per endpoint group);
  contract-level assertions are covered by the fixture gate described under
  [Contract Enforcement](#contract-enforcement) — `make api-contract` plus
  `tests/api/v2/test_api_contract_fixture.py` and
  `frontend/test/apiContract.test.ts` must stay green.
- Frontend API tests live in `frontend/test/`; every error-code branch the
  frontend acts on must be covered there (AD-5).

### Checklist for a new endpoint

- [ ] Route added under the correct sub-blueprint in `api/v2/endpoints/` (or
      `api/v2/auth/`); path is kebab-case.
- [ ] Endpoint validates, delegates to a service, formats — no business logic in
      the route (AD-2); user-scoped queries stay inside the repository layer
      (AD-3).
- [ ] Response uses `ApiEnvelope<T>` from `models/api/responses.py`; new error
      codes registered in `api/error_codes.py` and mirrored in
      `frontend/src/js/api/errorCodes.ts`.
- [ ] `api/v2/schema.py` updated — the OpenAPI spec is generated from it, and the
      endpoint's documentation **is** that spec (there is no separate endpoint
      reference document to update).
- [ ] Fixture gate regenerated (`make api-contract`) and both gate tests green.
- [ ] TypeScript types added to `frontend/src/types/api.ts`; API function with
      return type and JSDoc added to `frontend/src/js/api/`; frontend error-code
      branches tested.

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│ FRONTEND SPA (Vue 3 + Pinia)                                 │
│  pages/ (Import, Categories, drilldown, …)                   │
│    │ state: stores/ (form, dataset, statistical, …)         │
│    ▼                                                        │
│  frontend/src/js/api/  (request transport + endpoint modules)│
└──────────────────────┬──────────────────────────────────────┘
                       │  session cookie + CSRF header
                       ▼  REST API v2 (OpenAPI at /api/v2/openapi.json)
┌─────────────────────────────────────────────────────────────┐
│ BACKEND (Flask, API-only)                                   │
│  api/v2/endpoints/ sub-blueprints + api/v2/auth/             │
│    │ api/middleware.py: session guard, rate limits, headers │
│    ▼                                                        │
│  services/ (processing, transaction import, statistical, …)│
│    ▼                                                        │
│  models/repositories/ (+ Unit of Work) → relational DB     │
└─────────────────────────────────────────────────────────────┘
```

## Best Practices

### For frontend developers

1. Always use the `js/api/` modules — never call `fetch` directly in components.
2. Handle errors at the component level via `AppError`: the message is
   `error.message`, and the HTTP status and URL travel inside the error's
   `context` object (`error.context.status`, `error.context.url`). Branch on
   registry `errorCodes.ts` values, not on message text.
3. Add response types to `frontend/src/types/api.ts` and keep the contract fixture
   gate green (`make api-contract` + `apiContract.test.ts`).
4. For new endpoints, consume `ApiEnvelope` via a typed `fetchEnvelope`-style helper.

### For backend developers

1. Keep routes thin: validate, delegate to a service, format the response.
2. New endpoints use `ApiEnvelope<T>` and register new error codes in
   `api/error_codes.py`.
3. Scope every user-data query inside the repository layer (AD-3); never accept a
   user id from the request.
4. Update `api/v2/schema.py` when routes or shapes change — OpenAPI is generated
   from it, and the fixture gate depends on it.
5. Write Google-style docstrings for every public function; do not use `Any` in
   Pydantic models.

### For both

1. Adding a response field is safe; changing or removing one is a breaking change
   (version bump or coordinated same-release change).
2. Update the OpenAPI schema and the frontend types in the same change set.
3. `make test` (backend + frontend gates) must be green before merge.

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| v4 | 2026-12 | Became the single human-facing API document: retired `API.md` and `docs/api-style-guide.md`, absorbed the style guide's live conventions into [Conventions](#conventions), and declared the OpenAPI 3.0.3 spec at `/api/v2/openapi.json` the single point of truth for endpoints and schemas |
| v3 | 2026-11 | Rewritten to the current architecture: sub-blueprints, DB-persisted results, `/transactions` + `/transactions/aggregate` data path (replaces the removed cache-backed `/results` flow) |
| v2 | 2025-01 | Initial API-first architecture with drilldown endpoints |
