/**
 * Mirror of the backend error-code registry
 * (src/whatsthedamage/api/error_codes.py). Every machine-readable
 * `code` value the API can emit in an error body lives here; the
 * backend registry is the authority and this module must stay in
 * parity with it (pinned by the fixture-checked test in
 * test/errorCodes.test.ts).
 *
 * Branch on these constants — never on hard-coded literals — so a
 * backend rename surfaces here instead of silently breaking a
 * frontend branch.
 * @module js/api/errorCodes
 */

/**
 * Machine-readable error codes emitted by the API v2 backend.
 * Values are contract (AD-5); member names mirror the backend enum.
 */
export const ErrorCode = {
  // CSRF guard
  CSRF_SESSION_REQUIRED: 'CSRF_SESSION_REQUIRED',
  CSRF_TOKEN_MISSING: 'CSRF_TOKEN_MISSING',
  CSRF_TOKEN_NOT_SET: 'CSRF_TOKEN_NOT_SET',
  CSRF_TOKEN_INVALID: 'CSRF_TOKEN_INVALID',

  // Rate limiting
  RATE_LIMIT_EXCEEDED: 'RATE_LIMIT_EXCEEDED',

  // Registration
  MISSING_BODY: 'MISSING_BODY',
  MISSING_USERNAME: 'MISSING_USERNAME',
  MISSING_PASSWORD: 'MISSING_PASSWORD',
  MISSING_PENDING_TOKEN: 'MISSING_PENDING_TOKEN',
  MISSING_RECOVERY_CODE: 'MISSING_RECOVERY_CODE',
  USERNAME_EXISTS: 'USERNAME_EXISTS',
  PASSWORD_TOO_WEAK: 'PASSWORD_TOO_WEAK',
  REGISTRATION_INVALID: 'REGISTRATION_INVALID',

  // Login / session
  INVALID_CREDENTIALS: 'INVALID_CREDENTIALS',
  ACCOUNT_INACTIVE: 'ACCOUNT_INACTIVE',
  ACCOUNT_DELETION_PENDING: 'ACCOUNT_DELETION_PENDING',
  AUTHENTICATION_FAILED: 'AUTHENTICATION_FAILED',
  INVALID_SESSION: 'INVALID_SESSION',
  NOT_AUTHENTICATED: 'NOT_AUTHENTICATED',

  // Account management
  VALIDATION_ERROR: 'VALIDATION_ERROR',
  USER_NOT_FOUND: 'USER_NOT_FOUND',
  MISSING_CURRENT_PASSWORD: 'MISSING_CURRENT_PASSWORD',
  MISSING_NEW_PASSWORD: 'MISSING_NEW_PASSWORD',
  INTERNAL_ERROR: 'INTERNAL_ERROR',

  // Duplicate resources
  DUPLICATE_CORRECTION: 'DUPLICATE_CORRECTION',
  DUPLICATE_TRANSACTION: 'DUPLICATE_TRANSACTION',
} as const;

/** Union type of all API error-code values */
export type ErrorCodeValue = (typeof ErrorCode)[keyof typeof ErrorCode];
