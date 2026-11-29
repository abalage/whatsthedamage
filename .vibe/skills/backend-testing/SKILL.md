---
name: backend-testing
description: Load this skill when writing, running, or reviewing backend tests in this repo. Covers the test layout and fixtures, coverage gate, API v2 functional test patterns, and the mandatory quality gates.
---

# Backend Testing (pytest)

## Running tests
- Type checking: `tox -e type` (mypy)
- Linting: `tox -e lint` (Ruff + vulture)
- Tests + coverage: `tox -e py313` (pytest + coverage)
- Full backend verification: `tox`
- Manual `pytest` is a quick-iteration fallback only, and only with the virtualenv active (`source .venv/bin/activate`). Do not use it for final verification.
- pytest config lives in `pyproject.toml`. Coverage is branch coverage with a hard 80% floor — new code must not drop the suite below it.
- Full stack (backend + frontend): `make test`.
- Toolchain versions are pinned in `pyproject.toml` dev deps.

## Layout and fixtures

- Tests live in `tests/` and mirror `src/whatsthedamage/`: top-level `test_*.py` for core units, plus `tests/services/`, `tests/models/`, `tests/routes/`, and `tests/api/v2/` for functional API endpoint tests. Shared builders live in `tests/utils/` and `tests/helpers.py` — reuse them instead of duplicating setup.
- `tests/conftest.py` holds global fixtures (`mapping`, `csv_rows`, mock processing services, and `db_engine`/`db_session` backed by in-memory SQLite via `Base.metadata.create_all`). Tests do NOT use Alembic migrations — schema comes from the models. It also sets `pytest_plugins = ['tests.api_fixtures']`.
- `tests/api_fixtures.py`: Flask test-client fixtures that point `WHATSTHEDAMAGE_DATABASE_URI` at a temp SQLite file and mock auth services for isolated route tests.
- `tests/api/v2/conftest.py`: functional fixtures that build the real app against a temp SQLite DB — `api_app`, `auth_context` and `second_auth_context` (register a second user to assert user isolation), `register_user` / `register_pending` / `confirm_registration` (two-phase registration flow), and `create_transaction`. `AuthContext` carries the session-cookie client, `csrf_token`, and a `csrf_headers` property (`{'X-CSRF-Token': ...}`) required on every state-changing request.

## Writing tests

- File style: module docstring `"""Tests for X."""`, group related tests in classes (`class TestPasswordServiceHashing:`), and give every test method a one-line docstring (`"""Test that ..."""`). Ruff lints `tests` too (`ruff check src tests docs`, rules `D` + `E501`, line-length 119, `D417` ignored), so missing docstrings fail `tox -e lint`.
- Use fixtures (plain `@pytest.fixture` functions or the existing ones) instead of repeating setup; prefer `pytest.raises(ValueError, match="...")` for error cases.
- Keep tests fast: lower expensive parameters in fixtures (e.g. Argon2 `time_cost=2, memory_cost=16384, parallelism=1` as in `test_password_service.py`).
- Cover all new features: edge cases, and error handling. Tests must cover what is implemented — do not preserve coverage of behavior that was intentionally removed.
- API v2 functional tests: use `auth_context.client` with `headers=auth_context.csrf_headers` for POST/PUT/DELETE; assert status codes and JSON bodies; use `second_auth_context` to prove one user cannot read or modify another user's data. Never log or assert on secrets (passwords, session tokens, CSRF tokens, recovery codes).
- API contract: `tests/api/v2/test_contract.py` checks endpoints against a generated fixture; after changing the API surface, regenerate it with `make api-contract` (`scripts/generate_api_contract.py`).

## Quality gates (mandatory before finishing any change)

Run via tox (preferred — it manages the environment) and fix every failure:

1. `tox -e py313` — all tests pass and coverage stays >= 80%.
2. `tox -e lint` — ruff check + format check on `src tests docs` (plus vulture).
3. `tox -e type` — mypy on `src`.

plain `tox` runs all three in one go.