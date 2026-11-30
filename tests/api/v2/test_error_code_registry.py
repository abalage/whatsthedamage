"""Tests for the API error-code registry and its emission-site parity.

The registry in ``whatsthedamage.api.error_codes`` is the single
authority for machine-readable error codes (AD-5). These tests pin:

1. Registry hygiene: unique, stable, machine-readable values.
2. Emission-site parity: every code emitted by the shared error
   helpers references a registry member - no string literal remains
   at any emission site and no inline dict bypasses the helper.
3. Fixture parity: the checked-in frontend mirror fixture matches the
   registry exactly, so the TypeScript constants in
   ``frontend/src/js/api/errorCodes.ts`` cannot drift from the backend.
"""

import ast
import json
from pathlib import Path

from tests.api.v2.conftest import AuthContext, create_transaction
from whatsthedamage.api.error_codes import ErrorCode
from whatsthedamage.api.helpers import create_error_response

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SRC_ROOT = PROJECT_ROOT / "src" / "whatsthedamage"
FIXTURE_PATH = PROJECT_ROOT / "frontend" / "test" / "fixtures" / "error-codes.json"

ERROR_HELPERS = {"json_error_response", "create_error_response"}
HELPERS_MODULE = "whatsthedamage.api.helpers"


def _parse_file(path: Path) -> ast.Module:
    """Parse a backend source file into an AST."""
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _imports_shared_helper(tree: ast.Module) -> bool:
    """Whether a module binds one of the shared error helpers."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module == HELPERS_MODULE and any(alias.name in ERROR_HELPERS for alias in node.names):
                return True
            if node.module == "whatsthedamage.api" and any(alias.name == "helpers" for alias in node.names):
                return True
        elif isinstance(node, ast.Import) and any(alias.name == HELPERS_MODULE for alias in node.names):
            return True
    return False


def _discover_emission_modules() -> tuple[Path, ...]:
    """Find every backend module that imports a shared error helper.

    Auto-discovery (instead of a hand-maintained list) so a new
    emission module is covered by the parity scan the moment it
    starts using the helpers.
    """
    modules = tuple(path for path in sorted(SRC_ROOT.rglob("*.py")) if _imports_shared_helper(_parse_file(path)))
    assert modules, "no emission modules discovered; the scan is broken"
    return modules


EMISSION_MODULES = _discover_emission_modules()


def _helper_call_names(tree: ast.Module) -> set[str]:
    """Local names that invoke the shared error helpers in a module.

    Covers plain and aliased from-imports
    (``import json_error_response as jer``); attribute calls
    (``helpers.json_error_response``) match on the attribute name,
    which is always the real helper name.
    """
    names = set(ERROR_HELPERS)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == HELPERS_MODULE:
            for alias in node.names:
                if alias.name in ERROR_HELPERS and alias.asname:
                    names.add(alias.asname)
    return names


def _call_name(call: ast.Call) -> str | None:
    """The plain or attribute name a call resolves to, if any."""
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None


def _error_code_argument(call: ast.Call) -> ast.expr | None:
    """Extract the error-code expression of a shared-helper call."""
    if len(call.args) >= 3:
        return call.args[2]
    for keyword in call.keywords:
        if keyword.arg == "error_code":
            return keyword.value
    return None


class TestErrorCodeRegistry:
    """Registry hygiene: the vocabulary is machine-readable and stable."""

    def test_values_are_unique(self):
        """Two registry members never share one code value."""
        values = [member.value for member in ErrorCode]
        assert len(values) == len(set(values))

    def test_values_are_machine_readable(self):
        """Every value is a non-empty UPPER_SNAKE_CASE string."""
        for member in ErrorCode:
            assert member.value
            assert member.value == member.value.upper()
            assert member.value.replace("_", "").isalnum()

    def test_values_serialize_as_plain_strings(self):
        """A registry member serializes to its exact value string, so
        JSON bodies carry the value, not the enum repr."""
        for member in ErrorCode:
            assert json.dumps({"code": member}) == json.dumps({"code": member.value})


class TestEmissionSiteParity:
    """Every emitted code references the registry - no literals, no bypasses."""

    def test_error_code_arguments_reference_the_registry(self):
        """The error-code argument of every shared-helper call (plain,
        aliased, or attribute) is an ErrorCode attribute naming an
        existing registry member; a raw string literal fails so new
        codes cannot bypass the registry."""
        checked = 0
        for path in EMISSION_MODULES:
            tree = _parse_file(path)
            helper_names = _helper_call_names(tree)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                if _call_name(node) not in helper_names:
                    continue
                code_arg = _error_code_argument(node)
                if code_arg is None:
                    continue
                checked += 1
                assert isinstance(code_arg, ast.Attribute), f"{path}:{node.lineno} passes a non-registry error code"
                assert isinstance(code_arg.value, ast.Name) and code_arg.value.id == "ErrorCode", (
                    f"{path}:{node.lineno} passes a non-registry error code"
                )
                assert code_arg.attr in ErrorCode.__members__, (
                    f"{path}:{node.lineno} references unknown ErrorCode.{code_arg.attr}"
                )
        assert checked > 0, "no emission sites found; the scan is broken"

    def test_every_registry_member_is_emitted(self):
        """Every ErrorCode member is referenced by at least one emission
        site, so a dead code cannot silently propagate to the fixture
        and the frontend mirror with all gates green."""
        referenced: set[str] = set()
        for path in EMISSION_MODULES:
            tree = _parse_file(path)
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Attribute)
                    and isinstance(node.value, ast.Name)
                    and node.value.id == "ErrorCode"
                ):
                    referenced.add(node.attr)
        missing = set(ErrorCode.__members__) - referenced
        assert not missing, f"ErrorCode members with no emission site: {sorted(missing)}"

    def test_no_inline_code_dict_bypasses_the_helper(self):
        """No emission module builds an error body dict with a `code`
        key by hand, and no statement assigns a `code` key by subscript
        (``body["code"] = ...``); all coded bodies go through the
        shared helper."""
        for path in EMISSION_MODULES:
            tree = _parse_file(path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Dict):
                    keys = [k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
                    assert "code" not in keys, (
                        f"{path}:{node.lineno} builds an inline coded error body; "
                        "use json_error_response with an ErrorCode member"
                    )
                if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for target in targets:
                        if (
                            isinstance(target, ast.Subscript)
                            and isinstance(target.slice, ast.Constant)
                            and target.slice.value == "code"
                        ):
                            raise AssertionError(
                                f"{path}:{node.lineno} assigns a `code` key by subscript; "
                                "use json_error_response with an ErrorCode member"
                            )


class TestSharedErrorShape:
    """Unit coverage of the shared helper with registry codes."""

    def test_registry_code_serializes_as_value_string(self):
        """The body carries the registry value string under `code`."""
        body, status = create_error_response("Boom", 400, ErrorCode.CSRF_TOKEN_INVALID)
        assert status == 400
        assert body["code"] == "CSRF_TOKEN_INVALID"
        assert isinstance(body["code"], str)

    def test_retry_after_is_an_integer(self):
        """retry_after stays an integer; the header owns the string form."""
        body, _ = create_error_response("Slow down", 429, ErrorCode.RATE_LIMIT_EXCEEDED, 42)
        assert body["retry_after"] == 42
        assert isinstance(body["retry_after"], int)

    def test_error_only_body_has_no_code_or_retry_after(self):
        """Without a code the body carries only the error message."""
        body, status = create_error_response("Plain failure", 400)
        assert body == {"error": "Plain failure"}
        assert status == 400


class TestErrorCodeFixture:
    """The frontend mirror fixture matches the backend registry."""

    def test_fixture_matches_registry_exactly(self):
        """The checked-in fixture is exactly the registry's values; on
        mismatch regenerate it from whatsthedamage.api.error_codes."""
        with open(FIXTURE_PATH, encoding="utf-8") as handle:
            fixture = json.load(handle)

        registry_values = sorted(member.value for member in ErrorCode)
        assert sorted(fixture) == registry_values, (
            "The error-code fixture is out of date with the backend "
            "registry. Regenerate frontend/test/fixtures/error-codes.json "
            "from whatsthedamage.api.error_codes and update the TS mirror "
            "in frontend/src/js/api/errorCodes.ts."
        )


class TestDuplicateSitesFunctional:
    """Functional parity of the duplicate 409 bodies.

    Both former inline-dict sites emit the shared {error, code} shape
    with registry codes after being routed through the shared helper.
    """

    def test_duplicate_transaction_returns_shared_shape(self, auth_context: AuthContext):
        """Creating a transaction with an existing dedup hash returns a
        {error, code} body with DUPLICATE_TRANSACTION from the registry."""
        payload = {
            "date": "2026-01-15",
            "transaction_type": "debit",
            "original_partner": "TEST MERCHANT",
            "amount": -42.5,
            "currency": "EUR",
            "account": "main",
            "category_id": "grocery",
            "confidence": 0.9,
        }
        create_transaction(auth_context)

        response = auth_context.client.post("/api/v2/transactions", json=payload, headers=auth_context.csrf_headers)

        assert response.status_code == 409
        body = response.get_json()
        assert set(body.keys()) == {"error", "code"}
        assert body["code"] == ErrorCode.DUPLICATE_TRANSACTION.value

    def test_duplicate_correction_returns_shared_shape(self, auth_context: AuthContext):
        """Creating a second correction for the same partner returns a
        {error, code} body with DUPLICATE_CORRECTION from the registry."""
        create = {"original_partner": "TEST MERCHANT", "corrected_partner": "Merchant Ltd"}
        first = auth_context.client.post("/api/v2/corrections", json=create, headers=auth_context.csrf_headers)
        assert first.status_code == 201

        response = auth_context.client.post(
            "/api/v2/corrections", json={"original_partner": "TEST MERCHANT"}, headers=auth_context.csrf_headers
        )

        assert response.status_code == 409
        body = response.get_json()
        assert set(body.keys()) == {"error", "code"}
        assert body["code"] == ErrorCode.DUPLICATE_CORRECTION.value

    def test_duplicate_processing_result_returns_shared_shape(
        self, api_client_with_mock, mock_processing_service, sample_csv_file
    ):
        """A duplicate processing-result upload returns a {error, code}
        body with DUPLICATE_TRANSACTION from the registry (the second
        former inline-dict site, reached when the processing flow
        raises an already-exists ValueError)."""
        mock_processing_service.process_with_details.side_effect = ValueError(
            "ProcessingResult with result_id 'x' already exists"
        )

        response = api_client_with_mock.post(
            "/api/v2/processing-results",
            data={"csv_file": sample_csv_file},
            content_type="multipart/form-data",
            headers={"X-CSRF-Token": "test_csrf_token"},
        )

        assert response.status_code == 409
        body = response.get_json()
        assert set(body.keys()) == {"error", "code"}
        assert body["code"] == ErrorCode.DUPLICATE_TRANSACTION.value
        assert "already exists" in body["error"]
