"""Test factory for creating DrilldownResponseService with test doubles.

This module provides utilities for creating DrilldownResponseService instances
with mock dependencies for unit testing.
"""

from whatsthedamage.models.domain.account import Account
from whatsthedamage.models.domain.dt_models import StatisticalMetadata
from whatsthedamage.services.drilldown_response_service import DrilldownResponseService


class MockIdMappingService:
    """Mock IdMappingService for testing.

    Records the number of mapping accesses (any public method call) so tests
    can assert that ownership failures happen before any mapping access.
    """

    def __init__(self, mappings: dict | None = None):
        """Initialize mock ID mapping service.

        Args:
            mappings: Dictionary containing predefined mappings
        """
        self._mappings = mappings or {}
        self._reverse_mappings = {}
        self.access_count = 0

    def _record_access(self) -> None:
        """Count one mapping access."""
        self.access_count += 1

    def get_account_number(self, result_id: str, account_id: str) -> str | None:
        """Get original account number from secure account ID."""
        self._record_access()
        key = f"account:{result_id}:{account_id}"
        return self._mappings.get(key)

    def get_account_id(self, result_id: str, account_number: str) -> str | None:
        """Get secure account ID from original account number."""
        self._record_access()
        key = f"account_reverse:{result_id}:{account_number}"
        return self._mappings.get(key)

    def get_category_name(self, result_id: str, category_id: str) -> str | None:
        """Get original category name from secure category ID."""
        self._record_access()
        key = f"category:{result_id}:{category_id}"
        return self._mappings.get(key)

    def get_category_id(self, result_id: str, category_name: str) -> str | None:
        """Get secure category ID from original category name."""
        self._record_access()
        key = f"category_reverse:{result_id}:{category_name}"
        return self._mappings.get(key)

    def get_month_timestamp(self, result_id: str, month_id: str) -> str | None:
        """Get original month timestamp from secure month ID."""
        self._record_access()
        return self._mappings.get(f"month:{result_id}:{month_id}")

    def get_month_id(self, result_id: str, month_timestamp: str) -> str | None:
        """Get secure month ID from original month timestamp."""
        self._record_access()
        return self._mappings.get(f"month_reverse:{result_id}:{month_timestamp}")


class MockDataFormattingService:
    """Mock DataFormattingService for testing."""

    def __init__(self, formatting_results: dict | None = None):
        """Initialize mock data formatting service.

        Args:
            formatting_results: Dictionary containing formatting results
        """
        self._formatting_results = formatting_results or {}

    def format_account_id(self, account_number: str) -> str:
        """Format account number for display."""
        return self._formatting_results.get("account_id", account_number)

    def _convert_metadata_to_highlights_dict(self, statistical_metadata: StatisticalMetadata) -> dict[str, list[str]]:
        """Convert statistical metadata to highlights dictionary."""
        return self._formatting_results.get("highlights", {})


class MockStatisticalAnalysisService:
    """Mock StatisticalAnalysisService for testing."""

    def compute_statistical_metadata(
        self, datatables_responses: dict[str, Account], algorithms: list[str], direction: str | None = None
    ) -> StatisticalMetadata:
        """Compute statistical metadata for processing results."""
        return StatisticalMetadata(highlights=[])


class DrilldownTestFactory:
    """Factory for creating DrilldownResponseService with test doubles."""

    @staticmethod
    def create_drilldown_response_service(
        id_mappings: dict | None = None,
        formatting_results: dict | None = None,
    ) -> DrilldownResponseService:
        """Create DrilldownResponseService with mock dependencies.

        Args:
            id_mappings: Dictionary containing ID mappings
            formatting_results: Dictionary containing formatting results

        Returns:
            DrilldownResponseService instance with mock dependencies
        """
        return DrilldownResponseService(
            id_mapping_service=MockIdMappingService(id_mappings),
            data_formatting_service=MockDataFormattingService(formatting_results),
            statistical_analysis_service=MockStatisticalAnalysisService(),
        )

    @staticmethod
    def create_with_real_dependencies() -> DrilldownResponseService:
        """Create DrilldownResponseService with real dependencies for integration testing.

        Returns:
            DrilldownResponseService instance with real dependencies
        """

        from flask import Flask
        from flask_caching import Cache

        from whatsthedamage.models.domain.dt_models import ProcessingResponse
        from whatsthedamage.services.cache_service import CacheService
        from whatsthedamage.services.id_mapping_service import IdMappingService
        from whatsthedamage.services.response_formatting_service import ResponseFormattingService
        from whatsthedamage.services.statistical_analysis_service import StatisticalAnalysisService

        # Create Flask app and cache for real dependencies
        app = Flask(__name__)
        flask_cache = Cache(app, config={"CACHE_TYPE": "SimpleCache"})

        # Create adapter to convert Flask Cache to CacheProtocol
        class FlaskCacheAdapter:
            """Adapter to make Flask Cache compatible with CacheProtocol."""

            def __init__(self, cache: Cache):
                self._cache = cache

            def set(self, key: str, value: ProcessingResponse, timeout: int) -> None:
                """Store value in cache with timeout."""
                self._cache.set(key, value, timeout=timeout)

            def get(self, key: str) -> ProcessingResponse | None:
                """Retrieve value from cache."""
                return self._cache.get(key)

            def delete(self, key: str) -> None:
                """Delete value from cache."""
                self._cache.delete(key)

        cache_service = CacheService(FlaskCacheAdapter(flask_cache))

        # Create real service instances
        id_mapping_service = IdMappingService(cache_service)
        data_formatting_service = ResponseFormattingService()
        statistical_analysis_service = StatisticalAnalysisService(enabled_algorithms=["iqr", "pareto"])

        return DrilldownResponseService(
            id_mapping_service=id_mapping_service,
            data_formatting_service=data_formatting_service,
            statistical_analysis_service=statistical_analysis_service,
        )
