"""Registry of machine-readable API error codes.

Every error `code` value the API emits in a response body is a member
of :class:`ErrorCode` (AD-5: codes are contract). Emission sites
reference the enum member instead of a string literal so two endpoints
can never invent diverging codes for the same condition; the frontend
mirrors these values in ``frontend/src/js/api/errorCodes.ts`` (kept in
parity by a fixture gate on both sides).

The enum mixes in ``str`` rather than using ``enum.StrEnum`` so the
members serialize identically through ``jsonify`` on every supported
Python version. Renaming a member's value is a breaking API change:
the value strings are the contract, not the member names.
"""

from enum import Enum


class ErrorCode(str, Enum):
    """Machine-readable error codes emitted in API error bodies."""

    # CSRF guard (auth_decorators.py)
    CSRF_SESSION_REQUIRED = "CSRF_SESSION_REQUIRED"
    CSRF_TOKEN_MISSING = "CSRF_TOKEN_MISSING"
    CSRF_TOKEN_NOT_SET = "CSRF_TOKEN_NOT_SET"
    CSRF_TOKEN_INVALID = "CSRF_TOKEN_INVALID"

    # Rate limiting (middleware.py)
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"

    # Registration (auth endpoints)
    MISSING_BODY = "MISSING_BODY"
    MISSING_USERNAME = "MISSING_USERNAME"
    MISSING_PASSWORD = "MISSING_PASSWORD"
    MISSING_PENDING_TOKEN = "MISSING_PENDING_TOKEN"
    MISSING_RECOVERY_CODE = "MISSING_RECOVERY_CODE"
    USERNAME_EXISTS = "USERNAME_EXISTS"
    PASSWORD_TOO_WEAK = "PASSWORD_TOO_WEAK"
    REGISTRATION_INVALID = "REGISTRATION_INVALID"

    # Login / session
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    ACCOUNT_INACTIVE = "ACCOUNT_INACTIVE"
    ACCOUNT_DELETION_PENDING = "ACCOUNT_DELETION_PENDING"
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    INVALID_SESSION = "INVALID_SESSION"
    NOT_AUTHENTICATED = "NOT_AUTHENTICATED"

    # Account management
    VALIDATION_ERROR = "VALIDATION_ERROR"
    USER_NOT_FOUND = "USER_NOT_FOUND"
    MISSING_CURRENT_PASSWORD = "MISSING_CURRENT_PASSWORD"
    MISSING_NEW_PASSWORD = "MISSING_NEW_PASSWORD"
    INTERNAL_ERROR = "INTERNAL_ERROR"

    # Duplicate resources (endpoints)
    DUPLICATE_CORRECTION = "DUPLICATE_CORRECTION"
    DUPLICATE_TRANSACTION = "DUPLICATE_TRANSACTION"
