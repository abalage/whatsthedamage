"""Tests for the API middleware layer (US-9).

Covers the blueprint-level authentication guard, the general and
per-endpoint rate limits, registration rate limiting, the security
headers applied to every response, and the trusted-proxy boundary
that governs client-IP extraction (CAP-6).
"""

import importlib
import os
import re

import pytest
from flask import Flask

from whatsthedamage.api.middleware import get_client_ip
from whatsthedamage.config import flask_config as flask_config_module
from whatsthedamage.services.rate_limit_service import RateLimitService

# URL rules that intentionally remain public: static reference data
# under /api/v2 and the pre-session auth endpoints.
PUBLIC_RULES = {
    "/api/v2/categories",
    "/api/v2/categories/cost-of-living",
    "/api/v2/csv-profiles",
    "/api/v2/csv-profiles/<profile_id>",
    "/api/v2/openapi.json",
    "/api/v2/auth/register",
    "/api/v2/auth/register/confirm",
    "/api/v2/auth/login",
    "/api/v2/auth/reset-password",
    "/api/v2/auth/csrf-token",
}

# Sample values substituted for URL converters when building concrete
# request paths from URL rules.
CONVERTER_SAMPLES = {
    "int": "1",
    "float": "1.0",
    "uuid": "00000000-0000-0000-0000-000000000000",
}


def _build_request_path(rule) -> str:
    """Convert a URL rule into a concrete requestable path.

    Args:
        rule: Werkzeug Rule from the url_map.

    Returns:
        Path with converter placeholders replaced by sample values.
    """

    def replace(match: re.Match) -> str:
        return CONVERTER_SAMPLES.get(match.group(1) or "", "x")

    return re.sub(r"<(?:([^:<>]+):)?[^>]+>", replace, rule.rule)


class TestAuthenticationGuard:
    """Blueprint middleware requires a session on every non-public route."""

    def test_every_non_public_v2_route_returns_401_without_session(self, api_app: Flask) -> None:
        """All /api/v2 routes outside the public allowlist reject
        unauthenticated requests regardless of HTTP method."""
        client = api_app.test_client()
        checked = []
        for rule in api_app.url_map.iter_rules():
            if not rule.rule.startswith("/api/v2"):
                continue
            if rule.rule in PUBLIC_RULES:
                continue
            methods = (rule.methods or set()) - {"HEAD", "OPTIONS"}
            assert methods, f"{rule.rule} has no testable methods"
            method = min(methods).lower()
            path = _build_request_path(rule)
            response = getattr(client, method)(path)
            assert response.status_code == 401, (
                f"{method.upper()} {path} returned {response.status_code}, expected 401"
            )
            checked.append(f"{method.upper()} {path}")
        assert checked, "no /api/v2 routes were inspected"

    def test_public_v2_routes_are_accessible_without_session(self, api_app: Flask) -> None:
        """Reference-data endpoints stay public per the allowlist."""
        client = api_app.test_client()
        for path in (
            "/api/v2/categories",
            "/api/v2/categories/cost-of-living",
            "/api/v2/openapi.json",
        ):
            response = client.get(path)
            assert response.status_code == 200, path

        response = client.get("/api/v2/csv-profiles")
        assert response.status_code == 200
        profiles = response.get_json()
        assert profiles, "no CSV profiles configured"
        profile_id = profiles[0]["id"]
        response = client.get(f"/api/v2/csv-profiles/{profile_id}")
        assert response.status_code == 200

    def test_cors_preflight_passes_without_session(self, api_app: Flask) -> None:
        """OPTIONS preflight requests are exempt from the auth guard
        so cross-origin API usage keeps working."""
        client = api_app.test_client()
        response = client.open(
            "/api/v2/transactions",
            method="OPTIONS",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.status_code == 200
        assert "Access-Control-Allow-Origin" in response.headers

    def test_invalid_session_cookie_returns_401(self, api_app: Flask) -> None:
        """A present but invalid session cookie is rejected."""
        client = api_app.test_client()
        client.set_cookie("session_token", "invalid-token")
        response = client.get("/api/v2/transactions")
        assert response.status_code == 401
        assert response.get_json()["error"] == "Authentication required"


class TestApiRateLimit:
    """General and heavy-endpoint rate limits enforced by the middleware."""

    def test_general_rate_limit_returns_429(self, api_app: Flask) -> None:
        """Requests beyond the configured general limit get a 429 with
        a Retry-After header."""
        api_app.config["RATE_LIMIT_API_MAX"] = 3
        client = api_app.test_client()
        for _ in range(3):
            assert client.get("/api/v2/categories").status_code == 200
        response = client.get("/api/v2/categories")
        assert response.status_code == 429
        assert response.get_json()["code"] == "RATE_LIMIT_EXCEEDED"
        assert int(response.headers["Retry-After"]) >= 0

    def test_rate_limit_body_retry_after_is_integer(self, api_app: Flask) -> None:
        """The 429 body carries retry_after as a JSON integer that
        matches the Retry-After header value."""
        api_app.config["RATE_LIMIT_API_MAX"] = 1
        client = api_app.test_client()
        assert client.get("/api/v2/categories").status_code == 200
        response = client.get("/api/v2/categories")
        assert response.status_code == 429
        body = response.get_json()
        assert isinstance(body["retry_after"], int)
        assert not isinstance(body["retry_after"], bool)
        assert body["retry_after"] == int(response.headers["Retry-After"])

    def test_heavy_endpoint_rate_limit_returns_429(self, api_app: Flask) -> None:
        """POST /processing-results gets a stricter bucket than the
        general limit, independent of authentication."""
        api_app.config["RATE_LIMIT_API_MAX"] = 100
        api_app.config["RATE_LIMIT_HEAVY_MAX"] = 2
        client = api_app.test_client()
        for _ in range(2):
            response = client.post("/api/v2/processing-results")
            assert response.status_code == 401
        response = client.post("/api/v2/processing-results")
        assert response.status_code == 429
        assert "Retry-After" in response.headers

    def test_heavy_rate_limit_does_not_block_other_endpoints(self, api_app: Flask) -> None:
        """The heavy bucket only throttles its own endpoints."""
        api_app.config["RATE_LIMIT_API_MAX"] = 100
        api_app.config["RATE_LIMIT_HEAVY_MAX"] = 1
        client = api_app.test_client()
        client.post("/api/v2/processing-results")
        response = client.post("/api/v2/processing-results")
        assert response.status_code == 429
        assert client.get("/api/v2/categories").status_code == 200

    def test_registration_rate_limit_returns_429(self, api_app: Flask) -> None:
        """POST /auth/register is throttled per IP once the attempt
        count is exhausted."""
        api_app.extensions["rate_limit_service"] = RateLimitService(max_attempts=2, window_seconds=900)
        client = api_app.test_client()
        for i in range(2):
            response = client.post(
                "/api/v2/auth/register",
                json={
                    "username": f"ratelimit-user-{i}",
                    "password": "password-123456",
                },
            )
            assert response.status_code == 201, response.get_json()
        response = client.post(
            "/api/v2/auth/register",
            json={
                "username": "ratelimit-user-3",
                "password": "password-123456",
            },
        )
        assert response.status_code == 429
        assert response.get_json()["code"] == "RATE_LIMIT_EXCEEDED"
        assert int(response.headers["Retry-After"]) > 0


class TestTrustedProxyEnvConfig:
    """WHATSTHEDAMAGE_TRUSTED_PROXY env-to-config activation path."""

    @pytest.mark.parametrize(
        ("env_value", "expected"),
        [
            ("true", True),
            ("True", True),
            ("TRUE", True),
            ("false", False),
            ("1", False),
            ("yes", False),
            ("on", False),
            (None, False),
        ],
    )
    def test_env_value_sets_config_flag(
        self, monkeypatch: pytest.MonkeyPatch, env_value: str | None, expected: bool
    ) -> None:
        """FlaskAppConfig.TRUSTED_PROXY activates only on an exact,
        case-insensitive "true"; unset, "false", and near-miss values
        leave the flag off.

        Reloading the config module re-evaluates the class attribute
        under the patched environment, so a typo'd env var name or a
        broken comparison in flask_config.py fails here instead of
        silently never activating the flag in production.
        """
        original = os.environ.get("WHATSTHEDAMAGE_TRUSTED_PROXY")
        try:
            if env_value is None:
                monkeypatch.delenv("WHATSTHEDAMAGE_TRUSTED_PROXY", raising=False)
            else:
                monkeypatch.setenv("WHATSTHEDAMAGE_TRUSTED_PROXY", env_value)
            module = importlib.reload(flask_config_module)
            assert module.FlaskAppConfig.TRUSTED_PROXY is expected
        finally:
            # Leave module and environment exactly as found so an
            # ambient flag neither leaks into nor breaks other tests.
            if original is None:
                monkeypatch.delenv("WHATSTHEDAMAGE_TRUSTED_PROXY", raising=False)
            else:
                monkeypatch.setenv("WHATSTHEDAMAGE_TRUSTED_PROXY", original)
            importlib.reload(flask_config_module)


class TestGetClientIp:
    """Trusted-proxy boundary for client-IP extraction (CAP-6)."""

    # Direct-socket address used as the request's REMOTE_ADDR; distinct
    # from every X-Forwarded-For value so the two sources cannot be
    # confused in the assertions.
    SOCKET_IP = "203.0.113.7"

    def test_xff_ignored_by_default(self, api_app: Flask) -> None:
        """With TRUSTED_PROXY off (the default per
        TestTrustedProxyEnvConfig), a forged X-Forwarded-For header
        has no effect: the direct socket IP is returned. The flag is
        pinned explicitly so an ambient
        WHATSTHEDAMAGE_TRUSTED_PROXY=true in the developer
        environment cannot flip the app config and confuse this test."""
        api_app.config["TRUSTED_PROXY"] = False
        with api_app.test_request_context(
            "/api/v2/categories",
            environ_base={"REMOTE_ADDR": self.SOCKET_IP},
            headers={"X-Forwarded-For": "1.2.3.4"},
        ):
            assert get_client_ip() == self.SOCKET_IP

    def test_xff_honored_returns_rightmost_entry(self, api_app: Flask) -> None:
        """With the flag on, the rightmost (proxy-appended) entry is
        used; the leftmost client-supplied entry is not trusted."""
        api_app.config["TRUSTED_PROXY"] = True
        with api_app.test_request_context(
            "/api/v2/categories",
            environ_base={"REMOTE_ADDR": self.SOCKET_IP},
            headers={"X-Forwarded-For": "1.2.3.4, 5.6.7.8"},
        ):
            assert get_client_ip() == "5.6.7.8"

    def test_flag_on_without_xff_returns_socket_ip(self, api_app: Flask) -> None:
        """With the flag on but no header, the socket IP is used —
        the same fallback as without the flag."""
        api_app.config["TRUSTED_PROXY"] = True
        with api_app.test_request_context(
            "/api/v2/categories",
            environ_base={"REMOTE_ADDR": self.SOCKET_IP},
        ):
            assert get_client_ip() == self.SOCKET_IP

    def test_flag_on_empty_xff_entries_fall_back_to_socket_ip(self, api_app: Flask) -> None:
        """Entries that strip to empty are skipped, so a header of
        only whitespace and commas never yields an empty string."""
        api_app.config["TRUSTED_PROXY"] = True
        with api_app.test_request_context(
            "/api/v2/categories",
            environ_base={"REMOTE_ADDR": self.SOCKET_IP},
            headers={"X-Forwarded-For": "  ,  "},
        ):
            assert get_client_ip() == self.SOCKET_IP

    def test_flag_on_rightmost_skips_trailing_empty_entries(self, api_app: Flask) -> None:
        """Trailing empty entries are skipped; the rightmost
        non-empty entry wins."""
        api_app.config["TRUSTED_PROXY"] = True
        with api_app.test_request_context(
            "/api/v2/categories",
            environ_base={"REMOTE_ADDR": self.SOCKET_IP},
            headers={"X-Forwarded-For": "1.2.3.4, "},
        ):
            assert get_client_ip() == "1.2.3.4"


class TestRateLimitClientIpModes:
    """Rate-limit buckets key on the client IP in both trust modes."""

    def test_forged_xff_cannot_dodge_bucket_without_flag(self, api_app: Flask) -> None:
        """Flag-off mode: rotating forged X-Forwarded-For values from
        one socket all share the socket-IP bucket and hit 429 at the
        configured max. The flag is pinned explicitly so an ambient
        WHATSTHEDAMAGE_TRUSTED_PROXY=true cannot flip the app config."""
        api_app.config["TRUSTED_PROXY"] = False
        api_app.config["RATE_LIMIT_API_MAX"] = 3
        client = api_app.test_client()
        for i in range(3):
            response = client.get("/api/v2/categories", headers={"X-Forwarded-For": f"10.0.0.{i}"})
            assert response.status_code == 200
        response = client.get("/api/v2/categories", headers={"X-Forwarded-For": "10.0.0.99"})
        assert response.status_code == 429
        assert response.get_json()["code"] == "RATE_LIMIT_EXCEEDED"

    def test_distinct_xff_ips_get_distinct_buckets_with_flag(self, api_app: Flask) -> None:
        """Trusted mode: requests keyed by distinct proxy-appended XFF
        IPs get distinct buckets, while a repeated IP exhausts its
        own bucket."""
        api_app.config["TRUSTED_PROXY"] = True
        api_app.config["RATE_LIMIT_API_MAX"] = 2
        client = api_app.test_client()
        for _ in range(2):
            response = client.get("/api/v2/categories", headers={"X-Forwarded-For": "1.2.3.4, 5.6.7.8"})
            assert response.status_code == 200
        response = client.get("/api/v2/categories", headers={"X-Forwarded-For": "1.2.3.4, 5.6.7.8"})
        assert response.status_code == 429
        response = client.get("/api/v2/categories", headers={"X-Forwarded-For": "1.2.3.4, 6.6.6.6"})
        assert response.status_code == 200


class TestSecurityHeaders:
    """Security headers applied to API and SPA responses."""

    def test_api_response_security_headers(self, api_app: Flask) -> None:
        """API responses carry the full header set and are never
        cached because they contain per-user data."""
        client = api_app.test_client()
        response = client.get("/api/v2/categories")
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == ("strict-origin-when-cross-origin")
        assert response.headers["Cache-Control"] == "no-store"
        assert "default-src 'none'" in response.headers["Content-Security-Policy"]
        assert "max-age=" in response.headers["Strict-Transport-Security"]

    def test_spa_response_security_headers(self, api_app: Flask) -> None:
        """Non-API responses use the SPA content security policy and
        are not marked no-store."""
        client = api_app.test_client()
        response = client.get("/")
        csp = response.headers["Content-Security-Policy"]
        assert "default-src 'self'" in csp
        assert "script-src 'self'" in csp
        assert response.headers.get("Cache-Control") != "no-store"
        assert response.headers["X-Content-Type-Options"] == "nosniff"

    def test_hsts_can_be_disabled_via_config(self, api_app: Flask) -> None:
        """HSTS is not sent when HSTS_ENABLED is false (e.g. local
        HTTP development)."""
        api_app.config["HSTS_ENABLED"] = False
        client = api_app.test_client()
        response = client.get("/api/v2/categories")
        assert "Strict-Transport-Security" not in response.headers

    def test_hsts_max_age_from_config(self, api_app: Flask) -> None:
        """The HSTS max-age honors the configured value."""
        api_app.config["HSTS_MAX_AGE"] = 60
        client = api_app.test_client()
        response = client.get("/api/v2/categories")
        assert response.headers["Strict-Transport-Security"] == ("max-age=60")


class TestCorsConfiguration:
    """CORS origins are configuration-driven."""

    def test_default_dev_origins_loaded(self, api_app: Flask) -> None:
        """The Vite dev server origins are configured by default."""
        assert "http://localhost:3000" in api_app.config["CORS_ORIGINS"]
        assert "http://127.0.0.1:3000" in api_app.config["CORS_ORIGINS"]

    def test_cors_uses_configured_origins(self) -> None:
        """_configure_cors allows exactly the origins from app config."""
        from whatsthedamage.app import _configure_cors

        app = Flask(__name__)

        @app.route("/api/ping")
        def ping() -> str:
            return "ok"

        app.config["CORS_ORIGINS"] = ["https://example.com"]
        _configure_cors(app)
        client = app.test_client()
        allowed = client.get("/api/ping", headers={"Origin": "https://example.com"})
        assert allowed.headers.get("Access-Control-Allow-Origin") == ("https://example.com")
        denied = client.get("/api/ping", headers={"Origin": "https://evil.example"})
        assert denied.headers.get("Access-Control-Allow-Origin") is None
