"""ID Mapping Service for secure URL generation.

This service provides bidirectional mapping between sensitive data (account numbers,
category names, timestamps) and opaque identifiers to prevent information leakage
in URLs while maintaining the ability to look up the original data.

Key scoping proof (AD-8):
    Every key this service writes starts with the owning-service namespace
    ``idmap:`` and carries the processing result's ``result_id`` as its scope
    segment. AD-8 requires cache keys for user-derived data to be scoped to
    the authenticated user or to a proven globally-unique id; this service uses
    the latter escape hatch. The proof is transitive: ``result_id`` is a uuid4
    primary key (globally unique), and every cache access goes through
    ``DrilldownResponseService``, which validates ownership via
    ``SqlAlchemyProcessingResultRepository.find_by_user_and_result_id`` —
    fail-closed with ``ValueError("Results not found")`` on a missing or
    foreign ``user_id`` — before any mapping is read. The one exception is
    ``DrilldownResponseService.generate_drilldown_urls``, which only writes
    mappings from caller-supplied owned result data. No key this service
    writes is reachable outside that chain, so no key needs an explicit
    ``user_id`` scope.
"""

import hashlib
from typing import cast

from whatsthedamage.models.domain.account import Account
from whatsthedamage.services.cache_service import CacheService

#: The payload type for every mapping this service writes. All cache I/O is
#: funneled through the typed ``_read``/``_write`` accessors, so this is the
#: single place where the ``CacheProtocol`` ``object`` boundary is narrowed.
_Payload = str


class IdMappingService:
    """Service for mapping sensitive data to opaque identifiers and vice versa."""

    _NAMESPACE = "idmap"

    def __init__(self, cache_service: CacheService):
        """Initialize the ID mapping service with CacheService.

        Args:
            cache_service: CacheService instance for storing ID mappings
        """
        self._cache = cache_service

    @classmethod
    def _mapping_key(cls, result_id: str, kind: str, value: str) -> str:
        """Build the forward mapping key for a value inside a result scope.

        Args:
            result_id: Processing result ID providing the key's scope segment
            kind: Mapping kind segment ('account', 'category', 'month')
            value: Original value being mapped

        Returns:
            Cache key of the form ``idmap:mapping:{result_id}:{kind}:{value}``
        """
        return f"{cls._NAMESPACE}:mapping:{result_id}:{kind}:{value}"

    @classmethod
    def _reverse_mapping_key(cls, result_id: str, kind: str, value: str) -> str:
        """Build the reverse mapping key for an opaque ID inside a result scope.

        Args:
            result_id: Processing result ID providing the key's scope segment
            kind: Mapping kind segment ('account', 'category', 'month')
            value: Opaque ID being mapped back to its original value

        Returns:
            Cache key of the form ``idmap:reverse_mapping:{result_id}:{kind}:{value}``
        """
        return f"{cls._NAMESPACE}:reverse_mapping:{result_id}:{kind}:{value}"

    def _read(self, key: str) -> _Payload | None:
        """Read a mapping payload from the cache.

        Args:
            key: Cache key to read

        Returns:
            The payload stored under the key, or None on a miss
        """
        return cast("_Payload | None", self._cache.get(key))

    def _write(self, key: str, value: _Payload) -> None:
        """Write a mapping payload to the cache.

        Args:
            key: Cache key to write
            value: Payload to store
        """
        self._cache.set(key, value)

    def _generate_deterministic_id(self, prefix: str, value: str) -> str:
        """Generate a deterministic opaque ID from a value.

        Uses SHA-256 hashing to create consistent IDs for the same input.

        Args:
            prefix: ID prefix (e.g., 'acc', 'cat', 'month')
            value: Original value to hash

        Returns:
            Opaque identifier string
        """
        hash_obj = hashlib.sha256(value.encode("utf-8"))
        return f"{prefix}_{hash_obj.hexdigest()[:8]}"

    def get_account_id(self, result_id: str, account_number: str) -> str:
        """Map account number to opaque ID.

        Args:
            result_id: Processing result ID for namespace isolation
            account_number: Original account number

        Returns:
            Opaque account ID
        """
        cache_key = self._mapping_key(result_id, "account", account_number)
        cached_id = self._read(cache_key)
        if cached_id:
            return cached_id

        # Generate deterministic ID and cache it
        account_id = self._generate_deterministic_id("acc", account_number)
        self._write(cache_key, account_id)

        # Store reverse mapping for lookup
        self._write(self._reverse_mapping_key(result_id, "account", account_id), account_number)
        return account_id

    def get_account_number(self, result_id: str, account_id: str) -> str | None:
        """Reverse mapping: Get original account number from opaque ID.

        Args:
            result_id: Processing result ID for namespace isolation
            account_id: Opaque account ID

        Returns:
            Original account number or None if not found
        """
        return self._read(self._reverse_mapping_key(result_id, "account", account_id))

    def get_category_id(self, result_id: str, category_name: str) -> str:
        """Map category name to opaque ID.

        Args:
            result_id: Processing result ID for namespace isolation
            category_name: Original category name

        Returns:
            Opaque category ID
        """
        cache_key = self._mapping_key(result_id, "category", category_name)
        cached_id = self._read(cache_key)
        if cached_id:
            return cached_id

        # Generate deterministic ID and cache it
        category_id = self._generate_deterministic_id("cat", category_name)
        self._write(cache_key, category_id)

        # Store reverse mapping for lookup
        self._write(self._reverse_mapping_key(result_id, "category", category_id), category_name)
        return category_id

    def get_category_name(self, result_id: str, category_id: str) -> str | None:
        """Reverse mapping: Get original category name from opaque ID.

        Args:
            result_id: Processing result ID for namespace isolation
            category_id: Opaque category ID

        Returns:
            Original category name or None if not found
        """
        return self._read(self._reverse_mapping_key(result_id, "category", category_id))

    def get_month_id(self, result_id: str, month_timestamp: str) -> str:
        """Map timestamp to opaque month ID using hashing.

        Uses the same approach as accounts and categories for consistent security.
        Like account and category keys, month keys are scoped by ``result_id``:
        the timestamp alone is not user-derivable-safe, the result scope carries
        the transitive user scoping (see the module docstring's AD-8 proof).

        Args:
            result_id: Processing result ID for namespace isolation
            month_timestamp: Unix timestamp string

        Returns:
            Opaque month ID (e.g., 'month_a1b2c3d4')
        """
        cache_key = self._mapping_key(result_id, "month", month_timestamp)
        cached_id = self._read(cache_key)
        if cached_id:
            return cached_id

        # Generate deterministic ID and cache it
        month_id = self._generate_deterministic_id("month", month_timestamp)
        self._write(cache_key, month_id)

        # Store reverse mapping for lookup
        self._write(self._reverse_mapping_key(result_id, "month", month_id), month_timestamp)
        return month_id

    def get_month_timestamp(self, result_id: str, month_id: str) -> str | None:
        """Reverse mapping: Get original timestamp from opaque month ID.

        Args:
            result_id: Processing result ID for namespace isolation
            month_id: Opaque month ID (e.g., 'month_a1b2c3d4')

        Returns:
            Original timestamp string or None if not found
        """
        if not month_id.startswith("month_"):
            return None

        # Look up the original timestamp from cache using reverse mapping
        return self._read(self._reverse_mapping_key(result_id, "month", month_id))

    def create_mappings_for_result(self, result_id: str, dt_responses_by_account: dict[str, Account]) -> None:
        """Create all necessary mappings for a processing result.

        This method should be called after processing to pre-generate all ID mappings.

        Args:
            result_id: Processing result ID
            dt_responses_by_account: Dictionary of Account by account
        """
        for account_number, dt_response in dt_responses_by_account.items():
            # Create account mapping
            self.get_account_id(result_id, account_number)

            # Create category and month mappings
            for row in dt_response.data:
                self.get_category_id(result_id, row.category_id)
                self.get_month_id(result_id, str(row.date.timestamp))

    def clear_mappings_for_result(self, result_id: str) -> None:
        """Clear all mappings for a specific result.

        Args:
            result_id: Processing result ID to clear
        """
        # Note: Flask-Caching SimpleCache doesn't provide easy key enumeration
        # In production, consider using a more sophisticated cache backend
        # For now, we'll rely on cache timeout for automatic cleanup
