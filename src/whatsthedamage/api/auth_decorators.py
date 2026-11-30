"""Authentication decorators for Flask API endpoints.

This module provides decorators for handling authentication and authorization
in a DRY (Don't Repeat Yourself) manner across API endpoints.
"""

from collections.abc import Callable
from functools import wraps
from typing import TYPE_CHECKING, ParamSpec, TypeVar, cast

from flask import current_app, jsonify, request

from whatsthedamage.api.error_codes import ErrorCode
from whatsthedamage.api.helpers import json_error_response

if TYPE_CHECKING:
    from whatsthedamage.models.database.session import Session as SessionDB
    from whatsthedamage.models.database.user import User as UserDB
    from whatsthedamage.services.auth_session_service import AuthSessionService

T = TypeVar("T")
P = ParamSpec("P")


# State-changing HTTP methods that require CSRF protection
CSRF_PROTECTED_METHODS = {"POST", "PUT", "DELETE", "PATCH"}


def authenticate_request() -> "tuple[UserDB, SessionDB] | None":
    """Validate the current request's session cookie.

    Shared by the blueprint middleware and the decorators so both
    defense-in-depth layers validate the session identically.

    Returns:
        Tuple of (user, session) when authenticated, None otherwise.
    """
    auth_service = cast("AuthSessionService", current_app.extensions.get("auth_service"))
    if not auth_service:
        return None

    session_token = request.cookies.get("session_token")
    if not session_token:
        return None

    result = auth_service.validate_session(session_token)
    if not result:
        return None

    user, session = result
    return user, session


def require_authentication(f: Callable[P, T]) -> Callable[P, T]:
    """Decorator to require authentication for API endpoints.

    This decorator checks for a valid session token in the request cookies
    and validates it using the AuthSessionService. If authentication fails,
    it returns a 401 Unauthorized response.

    The authenticated user is attached to the Flask request context as `request.user`.

    Args:
        f: The endpoint function to decorate

    Returns:
        Decorated function that requires authentication

    Example:
        @v2_bp.route('/protected')
        @require_authentication
        def protected_endpoint():
            user = request.user  # Access authenticated user
            return jsonify({'message': 'Authenticated'})
    """

    @wraps(f)
    def decorated_function(*args: P.args, **kwargs: P.kwargs) -> object:
        if not current_app.extensions.get("auth_service"):
            return jsonify({"error": "Authentication service not available"}), 500

        result = authenticate_request()
        if not result:
            return jsonify({"error": "Authentication required"}), 401

        # Attach user to request context for convenience
        request.user, request.session = result  # type: ignore[attr-defined]

        return f(*args, **kwargs)

    # The wrapper short-circuits with a Flask error response on auth
    # failures; only the happy path has f's return type.
    return cast("Callable[P, T]", decorated_function)


def require_csrf(f: Callable[P, T]) -> Callable[P, T]:
    """Decorator to require CSRF token validation for state-changing requests.

    This decorator validates the X-CSRF-Token header against the session's
    stored CSRF token hash. Only applies to POST, PUT, DELETE, and PATCH methods.
    Requires an authenticated session (must be used after @require_authentication
    or on endpoints that already have a session).

    The CSRF token should be sent by the client in the X-CSRF-Token header.

    Args:
        f: The endpoint function to decorate

    Returns:
        Decorated function that validates CSRF tokens for state-changing requests

    Example:
        @v2_bp.route('/data', methods=['POST'])
        @require_authentication
        @require_csrf
        def create_data():
            # CSRF token is automatically validated for POST requests
            return jsonify({'message': 'Data created'})
    """

    @wraps(f)
    def decorated_function(*args: P.args, **kwargs: P.kwargs) -> object:
        # Only validate CSRF for state-changing methods
        if request.method not in CSRF_PROTECTED_METHODS:
            return f(*args, **kwargs)

        # Get authentication service
        auth_service = cast("AuthSessionService", current_app.extensions.get("auth_service"))
        if not auth_service:
            return jsonify({"error": "Authentication service not available"}), 500

        # Get session from request context (set by @require_authentication)
        session = getattr(request, "session", None)
        if not session:
            return json_error_response(
                "CSRF token requires authenticated session", 403, ErrorCode.CSRF_SESSION_REQUIRED
            )

        # Get CSRF token from header
        csrf_token = request.headers.get("X-CSRF-Token")
        if not csrf_token:
            return json_error_response(
                "CSRF token required for state-changing requests", 403, ErrorCode.CSRF_TOKEN_MISSING
            )

        # Validate CSRF token
        if not session.csrf_token_hash:
            return json_error_response("Session has no CSRF token", 403, ErrorCode.CSRF_TOKEN_NOT_SET)

        if not auth_service.validate_csrf_token(csrf_token, session.csrf_token_hash):
            return json_error_response("Invalid CSRF token", 403, ErrorCode.CSRF_TOKEN_INVALID)

        return f(*args, **kwargs)

    # The wrapper short-circuits with a Flask error response on CSRF
    # failures; only the happy path has f's return type.
    return cast("Callable[P, T]", decorated_function)


def require_auth_and_csrf(f: Callable[P, T]) -> Callable[P, T]:
    """Decorator that combines authentication and CSRF validation.

    Composes @require_authentication and @require_csrf in the correct
    order. For state-changing requests (POST, PUT, DELETE, PATCH), it
    validates both the session token and the CSRF token.

    Args:
        f: The endpoint function to decorate

    Returns:
        Decorated function that requires both authentication and CSRF validation

    Example:
        @v2_bp.route('/data', methods=['POST'])
        @require_auth_and_csrf
        def create_data():
            user = request.user  # Access authenticated user
            return jsonify({'message': 'Data created'})
    """
    return require_authentication(require_csrf(f))
