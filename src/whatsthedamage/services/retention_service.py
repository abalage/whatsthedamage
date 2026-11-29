"""Data retention service.

Implements the retention policy (see docs/retention-policy.md):

- Users can request account deletion; the deletion is scheduled with
  a grace period during which logging in cancels it. The request may
  also ask for the user's shared correction contributions to be
  withdrawn (GDPR Art. 7(3), default off).
- The purge job deletes accounts whose grace period has elapsed and
  the accounts of users inactive for longer than the inactivity
  window, together with all of their personal data. Shared
  corrections are anonymized and retained unless the user requested
  their withdrawal with the account deletion.
- The purge job also deletes expired and revoked session rows
  (they contain IP address and user agent data).
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import cast

from flask import Flask
from sqlalchemy.orm import Session as SqlAlchemySession

from whatsthedamage.models.database.user import User as UserDB
from whatsthedamage.models.repositories.session_repository import SqlAlchemySessionRepository
from whatsthedamage.models.repositories.unit_of_work import SqlAlchemyUnitOfWork
from whatsthedamage.models.repositories.user_repository import SqlAlchemyUserRepository
from whatsthedamage.services.auth_errors import InvalidPasswordError
from whatsthedamage.services.password_service import PasswordService
from whatsthedamage.utils.logging import get_logger


class RetentionService:
    """Service for data retention and account deletion.

    Orchestrates account deletion requests and the periodic purge
    that permanently deletes accounts (and all of their personal
    data) of users past their deletion grace period or inactive for
    longer than the retention window. The account purge itself runs
    through a unit of work, so the deletion of all personal data is
    atomic.

    Attributes:
        user_repository: Repository for user data access.
        session_repository: Repository for session data access
            (session purge and revocation).
        password_service: Service for password verification.
        session_factory: Session factory used to run the account
            purge in a single transaction (unit of work).
        deletion_grace_days: Grace period (in days) between an
            account deletion request and the actual purge.
        inactivity_days: Days without a login after which the purge
            job deletes a user's personal data.
        logger: Logger instance for audit logging.
    """

    def __init__(
        self,
        user_repository: SqlAlchemyUserRepository,
        session_repository: SqlAlchemySessionRepository,
        password_service: PasswordService,
        session_factory: Callable[[], SqlAlchemySession],
        deletion_grace_days: int = 7,
        inactivity_days: int = 180,
    ):
        """Initialize RetentionService.

        Args:
            user_repository: Repository for user data access.
            session_repository: Repository for session data access
                (session purge and revocation).
            password_service: Service for password verification.
            session_factory: Session factory used to run the account
                purge in a single transaction (unit of work).
            deletion_grace_days: Grace period (in days) between an
                account deletion request and the actual purge.
            inactivity_days: Days without a login after which the
                purge job deletes a user's personal data.
        """
        self.user_repository = user_repository
        self.session_repository = session_repository
        self.password_service = password_service
        self.session_factory = session_factory
        self.deletion_grace_days = deletion_grace_days
        self.inactivity_days = inactivity_days
        self.logger = get_logger(__name__)

    def request_account_deletion(
        self, user: UserDB, password: str, revoke_shared_corrections: bool = False
    ) -> datetime:
        """Schedule the user's account deletion.

        Verifies the user's password, schedules the deletion after the
        grace period, records whether the user's shared correction
        contributions must be withdrawn with the account, and revokes
        all of the user's sessions. Logging in before the scheduled
        timestamp cancels the deletion (and the withdrawal request).

        Args:
            user: The authenticated user requesting deletion.
            password: Current password for confirmation.
            revoke_shared_corrections: Whether the user's shared
                correction contributions must be withdrawn when the
                account is deleted (default False).

        Returns:
            The UTC timestamp after which the account is deleted.

        Raises:
            ValueError: If the password is incorrect.
        """
        if not self.password_service.verify_password(password, cast(str, user.password_hash)):
            self.logger.warning(
                "Account deletion request failed: invalid password",
                extra={
                    "context": {
                        "action": "account_deletion",
                        "status": "failed",
                        "reason": "invalid_password",
                        "user_id": user.id,
                    }
                },
            )
            raise InvalidPasswordError("Invalid password")

        scheduled_deletion_at = datetime.now(UTC) + timedelta(days=self.deletion_grace_days)

        self.user_repository.schedule_deletion(
            cast(int, user.id), scheduled_deletion_at, revoke_shared_corrections=revoke_shared_corrections
        )
        self.session_repository.revoke_by_user_id(cast(int, user.id))

        self.logger.info(
            "Account deletion scheduled",
            extra={
                "context": {
                    "action": "account_deletion",
                    "status": "scheduled",
                    "user_id": user.id,
                    "scheduled_deletion_at": scheduled_deletion_at.isoformat(),
                    "revoke_shared_corrections": revoke_shared_corrections,
                }
            },
        )
        return scheduled_deletion_at

    def purge(self, now: datetime | None = None) -> dict[str, int]:
        """Run the retention purge job.

        Deletes accounts whose deletion grace period has elapsed and
        the accounts of users inactive for longer than the inactivity
        window, together with all of their personal data. Deletion is
        permanent; an inactive user must register a new account.
        Shared corrections of a deleted user are withdrawn when the
        user requested revocation with the account deletion; other
        shared corrections are anonymized and retained. Expired and
        revoked session rows (IP address, user agent) are physically
        deleted as deletion proof. Intended to be run periodically,
        e.g. daily via the ``flask retention-purge`` command.

        Args:
            now: Current UTC timestamp; defaults to the actual time.

        Returns:
            Mapping of purge result counts:
            ``accounts_deleted`` (grace period elapsed),
            ``inactive_accounts_deleted``, and
            ``expired_sessions_deleted``.
        """
        if now is None:
            now = datetime.now(UTC)

        accounts_deleted = self._purge_due_deletions(now)
        inactive_accounts_deleted = self._purge_inactive_users(now)
        pending_registrations_deleted = self.user_repository.delete_expired_pending(now)
        expired_sessions_deleted = self.session_repository.cleanup_expired_and_revoked()
        if expired_sessions_deleted:
            self.logger.info(
                "Expired and revoked sessions deleted",
                extra={
                    "context": {
                        "action": "retention_purge",
                        "status": "sessions_deleted",
                        "expired_sessions_deleted": expired_sessions_deleted,
                    }
                },
            )

        if pending_registrations_deleted:
            self.logger.info(
                "Expired pending registrations deleted",
                extra={
                    "context": {
                        "action": "retention_purge",
                        "status": "pending_registrations_deleted",
                        "pending_registrations_deleted": pending_registrations_deleted,
                    }
                },
            )

        result = {
            "accounts_deleted": accounts_deleted,
            "inactive_accounts_deleted": inactive_accounts_deleted,
            "expired_sessions_deleted": expired_sessions_deleted,
            "pending_registrations_deleted": pending_registrations_deleted,
        }
        self.logger.info(
            "Retention purge completed",
            extra={"context": {"action": "retention_purge", "status": "success", **result}},
        )
        return result

    def _delete_account(self, user: UserDB) -> None:
        """Delete a user's account with all of its personal data.

        The purge runs inside a single unit of work so a mid-failure
        cannot leave a half-deleted account behind. When the user
        requested revocation with the account deletion, the user's
        shared correction contributions are withdrawn (GDPR
        Art. 7(3)); otherwise the anonymized shared corrections are
        retained and only the user linkage is removed.

        Args:
            user: User entity to delete.
        """
        user_id = cast(int, user.id)
        with SqlAlchemyUnitOfWork(self.session_factory) as uow:
            counts = uow.purge_user(user_id, revoke_shared_corrections=bool(user.revoke_shared_corrections))
            uow.commit()

        action = "contributions_withdrawn" if ("contributions_withdrawn" in counts) else "contribution_links_deleted"
        self.logger.info(
            "Account personal data purged",
            extra={
                "context": {
                    "action": "retention_purge",
                    "status": "personal_data_purged",
                    "user_id": user_id,
                    action: counts.get(action, 0),
                    **counts,
                }
            },
        )

    def _purge_due_deletions(self, now: datetime) -> int:
        """Delete accounts whose grace period has elapsed.

        Args:
            now: Current UTC timestamp.

        Returns:
            Number of accounts deleted.
        """
        due_users = self.user_repository.find_due_for_deletion(now)
        for user in due_users:
            self._delete_account(user)
            self.logger.info(
                "Account deleted after grace period",
                extra={"context": {"action": "retention_purge", "status": "account_deleted", "user_id": user.id}},
            )
        return len(due_users)

    def _purge_inactive_users(self, now: datetime) -> int:
        """Delete the accounts of inactive users.

        Deletes the account and its personal data of users whose last
        activity is older than the inactivity window. The deletion is
        permanent; a returning user must register a new account.
        Shared corrections of inactive users are anonymized and are
        retained (no revocation was requested).

        Args:
            now: Current UTC timestamp.

        Returns:
            Number of accounts deleted.
        """
        cutoff = now - timedelta(days=self.inactivity_days)
        inactive_users = self.user_repository.find_inactive_since(cutoff)
        for user in inactive_users:
            self._delete_account(user)
            self.logger.info(
                "Account deleted after inactivity",
                extra={
                    "context": {
                        "action": "retention_purge",
                        "status": "account_deleted",
                        "reason": "inactivity",
                        "user_id": user.id,
                    }
                },
            )
        return len(inactive_users)


def create_retention_service_from_app(app: Flask) -> RetentionService:
    """Build a RetentionService from a Flask application's extensions.

    Args:
        app: Flask application with repositories and services
            registered in its extensions dictionary.

    Returns:
        Configured RetentionService instance.
    """
    from whatsthedamage.config.auth_config import get_auth_config

    auth_config = get_auth_config()
    return RetentionService(
        user_repository=app.extensions["user_repository"],
        session_repository=app.extensions["session_repository"],
        password_service=app.extensions["password_service"],
        session_factory=app.extensions["db_session_factory"],
        deletion_grace_days=auth_config.ACCOUNT_DELETION_GRACE_DAYS,
        inactivity_days=auth_config.RETENTION_INACTIVITY_DAYS,
    )
