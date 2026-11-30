"""Tests for DrilldownResponseService.

This module tests the DrilldownResponseService: the highlight aggregation
logic (including _get_highlights_lookup which merges highlight types for the
same row_id), the three drilldown response builders, URL generation with
secure ID mapping, and the internal row filtering/grouping helpers.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from whatsthedamage.models.common.processing_metadata import ProcessingMetadata
from whatsthedamage.models.domain.account import Account
from whatsthedamage.models.domain.dt_models import (
    AggregatedRow,
    CellHighlight,
    DateField,
    DisplayRawField,
    ProcessingResponse,
    StatisticalMetadata,
    TransactionDetail,
)
from whatsthedamage.services.cache_service import CacheService
from whatsthedamage.services.drilldown_response_service import DrilldownResponseService
from whatsthedamage.services.id_mapping_service import IdMappingService

JAN_TS = 1704067200
FEB_TS = 1706745600


class DictCacheBackend:
    """Minimal in-memory cache backend implementing CacheProtocol."""

    def __init__(self):
        self._store: dict[str, object] = {}

    def set(self, key, value, timeout: int) -> None:
        """Store a payload in the cache."""
        self._store[key] = value

    def get(self, key):
        """Retrieve a payload from the cache."""
        return self._store.get(key)

    def delete(self, key) -> None:
        """Remove a payload from the cache."""
        self._store.pop(key, None)


class FakeIdMappingService:
    """Dict-backed fake for IdMappingService used by drilldown tests.

    Records the number of mapping accesses (any public method call) so tests
    can pin that ownership failures happen before any mapping access.
    """

    def __init__(
        self,
        category_names=None,
        category_ids=None,
        account_numbers=None,
        account_ids=None,
        month_timestamps=None,
        month_ids=None,
    ):
        self.category_names = category_names or {}
        self.category_ids = category_ids or {}
        self.account_numbers = account_numbers or {}
        self.account_ids = account_ids or {}
        self.month_timestamps = month_timestamps or {}
        self.month_ids = month_ids or {}
        self.access_count = 0

    def _record_access(self):
        """Count one mapping access."""
        self.access_count += 1

    def get_category_name(self, result_id, category_id):
        """Return the original category name for a secure category ID."""
        self._record_access()
        return self.category_names.get(category_id)

    def get_category_id(self, result_id, category_name):
        """Return the secure category ID for an original category name."""
        self._record_access()
        return self.category_ids.get(category_name)

    def get_account_number(self, result_id, account_id):
        """Return the original account number for a secure account ID."""
        self._record_access()
        return self.account_numbers.get(account_id)

    def get_account_id(self, result_id, account_number):
        """Return the secure account ID for an original account number."""
        self._record_access()
        return self.account_ids.get(account_number)

    def get_month_timestamp(self, result_id, month_id):
        """Return the original month timestamp for a secure month ID."""
        self._record_access()
        return self.month_timestamps.get((result_id, month_id))

    def get_month_id(self, result_id, month_timestamp):
        """Return the secure month ID for an original month timestamp."""
        self._record_access()
        return self.month_ids.get((result_id, month_timestamp))


def make_id_mapping():
    """Create a fake ID mapping with a standard secure-ID setup.

    Month lookups are keyed by (result_id, value) so tests fail if a call
    site passes a wrong scope (e.g. an account_id instead of the result_id).
    """
    return FakeIdMappingService(
        category_names={"cat_grocery": "Grocery", "cat_vehicle": "Vehicle"},
        category_ids={"Grocery": "cat_grocery", "Vehicle": "cat_vehicle"},
        account_numbers={"acc_1": "ACCT123"},
        account_ids={"ACCT123": "acc_1"},
        month_timestamps={("res1", "month_jan"): str(JAN_TS), ("res1", "month_feb"): str(FEB_TS)},
        month_ids={("res1", str(JAN_TS)): "month_jan", ("res1", str(FEB_TS)): "month_feb"},
    )


class FakeProcessingResultRepository:
    """Fake repository returning a fixed database record.

    When ``owner_id`` is set, the record is only returned for that user,
    mimicking the ownership filtering of ``find_by_user_and_result_id``;
    any other user gets None.
    """

    def __init__(self, record=None, owner_id=None):
        self.record = record
        self.owner_id = owner_id
        self.calls = []

    def find_by_user_and_result_id(self, user_id, result_id):
        """Return the configured record (or None for a foreign owner)."""
        self.calls.append((user_id, result_id))
        if self.owner_id is not None and user_id != self.owner_id:
            return None
        return self.record


def make_row(row_id, category, timestamp, amount, details=None):
    """Create an AggregatedRow for testing."""
    return AggregatedRow(
        row_id=row_id,
        category_id=category,
        total=DisplayRawField(display=f"{amount:.2f}", raw=amount),
        date=DateField(display="January 2024", timestamp=int(timestamp)),
        details=details or [],
    )


def make_detail(row_id, timestamp=1704441600, amount=-10.0, merchant="TESCO", notice=None):
    """Create a TransactionDetail for testing."""
    return TransactionDetail(
        row_id=row_id,
        date=DateField(display="2024-01-05", timestamp=int(timestamp)),
        amount=DisplayRawField(display=f"{amount:.2f}", raw=amount),
        merchant=merchant,
        notice=notice,
    )


def make_account(rows, account_number="ACCT123", name="Primary Account"):
    """Create an Account for testing."""
    return Account(
        id=account_number,
        name=name,
        formatted_id="1234-5678",
        currency="EUR",
        data=rows,
    )


def make_db_record(result_id, accounts, highlights):
    """Create a database record mimicking ProcessingResultDB serialized state."""
    metadata = ProcessingMetadata(row_count=3, processing_time=0.1, ml_enabled=False, result_id=result_id)
    stats = StatisticalMetadata(highlights=highlights)
    return SimpleNamespace(
        id=result_id,
        data={account_id: account.model_dump() for account_id, account in accounts.items()},
        processing_metadata=metadata.model_dump(),
        statistical_metadata=stats.model_dump(),
    )


def make_standard_rows():
    """Create the standard three-row dataset (Grocery Jan/Feb, Vehicle Jan)."""
    return [
        make_row("r1", "Grocery", JAN_TS, 100.0),
        make_row("r2", "Grocery", FEB_TS, 150.0),
        make_row("r3", "Vehicle", JAN_TS, 200.0),
    ]


def build_service(mapping=None, repository=None):
    """Create a DrilldownResponseService with fakes for testing."""
    return DrilldownResponseService(
        id_mapping_service=mapping or make_id_mapping(),
        processing_result_repository=repository,
    )


def build_standard_service(rows=None, highlights=None):
    """Create a service backed by a repository holding the standard dataset."""
    rows = rows if rows is not None else make_standard_rows()
    record = make_db_record("res1", {"ACCT123": make_account(rows)}, highlights or [])
    return build_service(repository=FakeProcessingResultRepository(record))


@pytest.fixture
def drilldown_service():
    """Create DrilldownResponseService with mock dependencies."""
    return DrilldownResponseService(id_mapping_service=MagicMock())


def create_processing_response_with_highlights(highlight_list):
    """Create a ProcessingResponse with specified CellHighlight entries."""
    statistical_metadata = StatisticalMetadata(highlights=highlight_list)
    return ProcessingResponse(result_id="test-result", data={}, metadata={}, statistical_metadata=statistical_metadata)


class TestGetHighlightsLookup:
    """Test _get_highlights_lookup method."""

    def test_merges_highlight_types_for_same_row_id(self, drilldown_service):
        """Test that multiple CellHighlight entries for same row_id are merged."""
        # Create highlights with same row_id but different types
        highlight_list = [
            CellHighlight(row_id="row1", highlight_types=["iqr"]),
            CellHighlight(row_id="row1", highlight_types=["pareto"]),
            CellHighlight(row_id="row2", highlight_types=["iqr"]),
        ]

        processing_response = create_processing_response_with_highlights(highlight_list)

        result = drilldown_service._get_highlights_lookup(processing_response)

        # row1 should have both 'iqr' and 'pareto'
        assert "row1" in result
        assert set(result["row1"]) == {"iqr", "pareto"}

        # row2 should have 'iqr'
        assert "row2" in result
        assert result["row2"] == ["iqr"]

    def test_handles_empty_highlights(self, drilldown_service):
        """Test that empty highlights list returns empty dict."""
        processing_response = create_processing_response_with_highlights([])

        result = drilldown_service._get_highlights_lookup(processing_response)

        assert result == {}

    def test_handles_no_statistical_metadata(self, drilldown_service):
        """Test that missing statistical_metadata returns empty dict."""
        # Create ProcessingResponse without statistical_metadata
        processing_response = ProcessingResponse(
            result_id="test-result",
            data={},
            metadata={},
            statistical_metadata=None,  # type: ignore
        )

        result = drilldown_service._get_highlights_lookup(processing_response)

        assert result == {}

    def test_handles_object_without_statistical_metadata_attribute(self, drilldown_service):
        """Test that an object lacking statistical_metadata returns empty dict."""
        result = drilldown_service._get_highlights_lookup(SimpleNamespace())

        assert result == {}

    def test_handles_no_highlights_in_metadata(self, drilldown_service):
        """Test that statistical_metadata without highlights returns empty dict."""
        processing_response = ProcessingResponse(
            result_id="test-result",
            data={},
            metadata={},
            statistical_metadata=StatisticalMetadata(highlights=[]),  # type: ignore
        )

        result = drilldown_service._get_highlights_lookup(processing_response)

        assert result == {}

    def test_merges_multiple_highlights_for_same_row(self, drilldown_service):
        """Test merging more than 2 highlight entries for same row."""
        highlight_list = [
            CellHighlight(row_id="row1", highlight_types=["iqr"]),
            CellHighlight(row_id="row1", highlight_types=["pareto"]),
            CellHighlight(row_id="row1", highlight_types=["outlier"]),
        ]

        processing_response = create_processing_response_with_highlights(highlight_list)

        result = drilldown_service._get_highlights_lookup(processing_response)

        assert "row1" in result
        assert set(result["row1"]) == {"iqr", "pareto", "outlier"}
        assert len(result["row1"]) == 3

    def test_preserves_order_of_first_occurrence(self, drilldown_service):
        """Test that highlight types are added in order of first occurrence."""
        highlight_list = [
            CellHighlight(row_id="row1", highlight_types=["pareto"]),
            CellHighlight(row_id="row1", highlight_types=["iqr"]),
            CellHighlight(row_id="row1", highlight_types=["outlier"]),
        ]

        processing_response = create_processing_response_with_highlights(highlight_list)

        result = drilldown_service._get_highlights_lookup(processing_response)

        # Order should be: pareto (first), iqr (second), outlier (third)
        assert result["row1"] == ["pareto", "iqr", "outlier"]

    def test_handles_duplicate_highlight_types(self, drilldown_service):
        """Test that duplicate highlight types are preserved (extend behavior)."""
        highlight_list = [
            CellHighlight(row_id="row1", highlight_types=["iqr", "pareto"]),
            CellHighlight(row_id="row1", highlight_types=["pareto", "iqr"]),
        ]

        processing_response = create_processing_response_with_highlights(highlight_list)

        result = drilldown_service._get_highlights_lookup(processing_response)

        # Both lists are extended, so we get ['iqr', 'pareto', 'pareto', 'iqr']
        assert "row1" in result
        assert result["row1"] == ["iqr", "pareto", "pareto", "iqr"]

    def test_returns_copy_of_highlight_types(self, drilldown_service):
        """Test that we return a copy, not the original list."""
        original_list = ["iqr", "pareto"]
        highlight_list = [
            CellHighlight(row_id="row1", highlight_types=original_list),
        ]

        processing_response = create_processing_response_with_highlights(highlight_list)

        result = drilldown_service._get_highlights_lookup(processing_response)

        # Modify the returned list
        result["row1"].append("modified")

        # Original should not be modified
        assert original_list == ["iqr", "pareto"]


class TestGetCategoryMonthsResponse:
    """Test get_category_months_response method."""

    def test_returns_months_with_totals_and_urls(self):
        """Test happy path returns months with totals, URLs, and highlights."""
        highlights = [CellHighlight(row_id="r1", highlight_types=["iqr"])]
        service = build_standard_service(highlights=highlights)

        response = service.get_category_months_response("res1", "acc_1", "cat_grocery", user_id=1)

        assert response.result_id == "res1"
        assert response.account_id == "acc_1"
        assert response.account_name == "Primary Account"
        assert response.account_formatted_id == "1234-5678"
        assert response.account_currency == "EUR"
        assert response.category_id == "Grocery"

        assert len(response.data) == 2
        january = response.data[0]
        assert january.month_timestamp == JAN_TS
        assert january.total.raw == 100.0
        assert january.row_id == "r1"
        assert january.cell_url == f"/results/res1/accounts/acc_1/categories/cat_grocery/months/{JAN_TS}/transactions"
        assert response.highlights == {"r1": ["iqr"]}

    def test_aggregates_totals_across_rows_in_same_month(self):
        """Test that multiple rows in one month are summed into a single total."""
        rows = make_standard_rows() + [make_row("r4", "Grocery", JAN_TS, 50.0)]
        highlights = [
            CellHighlight(row_id="r1", highlight_types=["iqr"]),
            CellHighlight(row_id="r4", highlight_types=["pareto"]),
        ]
        service = build_standard_service(rows=rows, highlights=highlights)

        response = service.get_category_months_response("res1", "acc_1", "cat_grocery", user_id=1)

        assert len(response.data) == 2
        january = response.data[0]
        assert january.total.raw == 150.0
        assert january.total.display == "$150.00"
        assert january.row_id == "r1"
        assert response.highlights == {"r1": ["iqr", "pareto"]}

    def test_raises_when_result_not_found(self):
        """Test that a missing database record raises ValueError."""
        service = build_service(repository=FakeProcessingResultRepository(record=None))

        with pytest.raises(ValueError, match="Results not found"):
            service.get_category_months_response("res1", "acc_1", "cat_grocery", user_id=1)

    def test_raises_when_user_id_not_provided(self):
        """Test that a missing user ID means no database lookup and raises."""
        service = build_standard_service()

        with pytest.raises(ValueError, match="Results not found"):
            service.get_category_months_response("res1", "acc_1", "cat_grocery", user_id=None)

    def test_raises_when_repository_not_configured(self):
        """Test that no repository configured raises ValueError."""
        service = build_service(repository=None)

        with pytest.raises(ValueError, match="Results not found"):
            service.get_category_months_response("res1", "acc_1", "cat_grocery", user_id=1)

    def test_raises_when_account_not_found(self):
        """Test that an unknown account ID raises ValueError."""
        service = build_standard_service()

        with pytest.raises(ValueError, match="Account not found in results"):
            service.get_category_months_response("res1", "acc_unknown", "cat_grocery", user_id=1)

    def test_raises_when_category_has_no_rows(self):
        """Test that a category with no matching rows raises ValueError."""
        service = build_standard_service()

        with pytest.raises(ValueError, match="Category not found or has no data"):
            service.get_category_months_response("res1", "acc_1", "cat_unknown", user_id=1)

    def test_falls_back_to_unmapped_category_id(self):
        """Test that an unmapped category ID is used as-is for names and URLs."""
        rows = make_standard_rows() + [make_row("r5", "cat_unknown", JAN_TS, 42.0)]
        service = build_standard_service(rows=rows)

        response = service.get_category_months_response("res1", "acc_1", "cat_unknown", user_id=1)

        assert response.category_id == "cat_unknown"
        assert len(response.data) == 1
        assert response.data[0].cell_url == (
            f"/results/res1/accounts/acc_1/categories/cat_unknown/months/{JAN_TS}/transactions"
        )


class TestGetMonthCategoriesResponse:
    """Test get_month_categories_response method."""

    def test_returns_categories_with_totals_and_urls(self):
        """Test happy path returns categories with totals, URLs, and highlights."""
        highlights = [
            CellHighlight(row_id="r1", highlight_types=["iqr"]),
            CellHighlight(row_id="r3", highlight_types=["pareto"]),
        ]
        service = build_standard_service(highlights=highlights)

        response = service.get_month_categories_response("res1", "acc_1", "month_jan", user_id=1)

        assert response.result_id == "res1"
        assert response.account_id == "acc_1"
        assert response.account_name == "Primary Account"
        assert response.month_id == "month_jan"
        assert response.month_timestamp == JAN_TS

        assert len(response.data) == 2
        grocery = response.data[0]
        assert grocery.category_id == "Grocery"
        assert grocery.total.raw == 100.0
        assert grocery.row_id == "r1"
        assert grocery.category_url == (
            f"/results/res1/accounts/acc_1/categories/cat_grocery/months/{JAN_TS}/transactions"
        )
        assert response.highlights == {"r1": ["iqr"], "r3": ["pareto"]}

    def test_raises_when_month_not_found(self):
        """Test that an unknown month ID raises ValueError."""
        service = build_standard_service()

        with pytest.raises(ValueError, match="Month not found or has no data"):
            service.get_month_categories_response("res1", "acc_1", "month_bad", user_id=1)

    def test_raises_when_account_not_found(self):
        """Test that an unknown account ID raises ValueError."""
        service = build_standard_service()

        with pytest.raises(ValueError, match="Account not found in results"):
            service.get_month_categories_response("res1", "acc_unknown", "month_jan", user_id=1)

    def test_falls_back_to_unmapped_category_id_in_url(self):
        """Test that categories without a secure ID use their name in URLs."""
        rows = make_standard_rows() + [make_row("r6", "Misc", JAN_TS, 7.5)]
        service = build_standard_service(rows=rows)

        response = service.get_month_categories_response("res1", "acc_1", "month_jan", user_id=1)

        misc = next(item for item in response.data if item.category_id == "Misc")
        assert misc.category_url == f"/results/res1/accounts/acc_1/categories/Misc/months/{JAN_TS}/transactions"


class TestGetCategoryMonthTransactionsResponse:
    """Test get_category_month_transactions_response method."""

    def test_returns_transaction_details(self):
        """Test happy path returns individual transaction details."""
        details = [make_detail("d1"), make_detail("d2", timestamp=1704528000, amount=-20.0, merchant="SHELL")]
        rows = [
            make_row("r1", "Grocery", JAN_TS, -30.0, details=details),
            make_row("r3", "Vehicle", JAN_TS, 200.0),
        ]
        highlights = [CellHighlight(row_id="r1", highlight_types=["iqr"])]
        service = build_standard_service(rows=rows, highlights=highlights)

        response = service.get_category_month_transactions_response(
            "res1", "acc_1", "cat_grocery", "month_jan", user_id=1
        )

        assert response.result_id == "res1"
        assert response.account_id == "acc_1"
        assert response.account_name == "Primary Account"
        assert response.category_id == "Grocery"
        assert response.month_id == "month_jan"
        assert response.month_timestamp == JAN_TS
        assert response.highlights == {"r1": ["iqr"]}

        assert len(response.data) == 2
        first = response.data[0]
        assert first.row_id == "d1"
        assert first.date.display == "2024-01-05"
        assert first.date.timestamp == 1704441600
        assert first.amount.raw == -10.0
        assert first.merchant == "TESCO"
        assert first.category_id == "Grocery"
        assert first.month_id == "month_jan"

    def test_raises_when_no_transactions_match(self):
        """Test that a category/month pair without transactions raises ValueError."""
        rows = [make_row("r1", "Grocery", JAN_TS, -30.0, details=[])]
        service = build_standard_service(rows=rows)

        with pytest.raises(ValueError, match="No transactions found"):
            service.get_category_month_transactions_response("res1", "acc_1", "cat_grocery", "month_jan", user_id=1)

    def test_raises_when_account_not_found(self):
        """Test that an unknown account ID raises ValueError."""
        service = build_standard_service()

        with pytest.raises(ValueError, match="Account not found in results"):
            service.get_category_month_transactions_response(
                "res1", "acc_unknown", "cat_grocery", "month_jan", user_id=1
            )

    def test_falls_back_to_unmapped_ids(self):
        """Test that unmapped category/month IDs fall back to their raw values."""
        rows = [make_row("r7", "cat_x", 1709999999, -5.0, details=[make_detail("d7")])]
        service = build_standard_service(rows=rows)

        response = service.get_category_month_transactions_response("res1", "acc_1", "cat_x", "1709999999", user_id=1)

        assert response.category_id == "cat_x"
        assert response.month_id == "1709999999"
        assert response.month_timestamp == 1709999999
        assert len(response.data) == 1

    def test_handles_empty_timestamp_in_extracted_transaction(self, monkeypatch):
        """Test that a transaction without a timestamp gets timestamp zero."""
        service = build_standard_service()
        tx_dict = {
            "date": {"display": "", "timestamp": ""},
            "amount": {},
            "merchant": "",
            "notice": None,
            "row_id": "",
        }
        monkeypatch.setattr(service, "_extract_transactions", lambda rows, category, month: [tx_dict])

        response = service.get_category_month_transactions_response("res1", "acc_1", "cat_grocery", "month_jan", 1)

        assert response.data[0].date.timestamp == 0
        assert response.data[0].amount.raw == 0.0


class TestGetCachedResult:
    """Test _get_cached_result method."""

    def test_deserializes_database_record(self):
        """Test that a database record is deserialized into a ProcessingResponse."""
        record = make_db_record("res1", {"ACCT123": make_account(make_standard_rows())}, [])
        service = build_service(repository=FakeProcessingResultRepository(record))

        result = service._get_cached_result("res1", 1)

        assert isinstance(result, ProcessingResponse)
        assert result.result_id == "res1"
        assert set(result.data.keys()) == {"ACCT123"}
        assert isinstance(result.data["ACCT123"], Account)
        assert isinstance(result.metadata, ProcessingMetadata)
        assert isinstance(result.statistical_metadata, StatisticalMetadata)
        assert result.statistical_metadata.highlights == []

    def test_raises_without_repository(self):
        """Test that no repository raises ValueError."""
        service = build_service(repository=None)

        with pytest.raises(ValueError, match="Results not found"):
            service._get_cached_result("res1", 1)

    def test_raises_without_user_id(self):
        """Test that a None user ID raises ValueError."""
        record = make_db_record("res1", {"ACCT123": make_account([])}, [])
        service = build_service(repository=FakeProcessingResultRepository(record))

        with pytest.raises(ValueError, match="Results not found"):
            service._get_cached_result("res1", None)

    def test_raises_when_record_missing(self):
        """Test that a repository returning None raises ValueError."""
        service = build_service(repository=FakeProcessingResultRepository(record=None))

        with pytest.raises(ValueError, match="Results not found"):
            service._get_cached_result("res1", 1)


class TestOwnershipFailClosed:
    """Test that ownership failures precede any IdMappingService access (AD-8).

    Pins the transitive user-scoping proof from the IdMappingService module
    docstring: a foreign or missing user_id must raise ValueError before any
    mapping is read.
    """

    @staticmethod
    def _build_owned_service():
        """Build a service whose record is owned by user 1, with an access-recording mapping."""
        record = make_db_record("res1", {"ACCT123": make_account(make_standard_rows())}, [])
        repository = FakeProcessingResultRepository(record, owner_id=1)
        mapping = make_id_mapping()
        return build_service(mapping=mapping, repository=repository), mapping

    @pytest.mark.parametrize(
        ("builder_name", "args"),
        [
            ("get_category_months_response", ("acc_1", "cat_grocery")),
            ("get_month_categories_response", ("acc_1", "month_jan")),
            ("get_category_month_transactions_response", ("acc_1", "cat_grocery", "month_jan")),
        ],
    )
    def test_foreign_user_id_raises_before_mapping_access(self, builder_name, args):
        """Test that a user not owning the result gets ValueError with zero mapping accesses."""
        service, mapping = self._build_owned_service()
        builder = getattr(service, builder_name)

        with pytest.raises(ValueError, match="Results not found"):
            builder("res1", *args, user_id=999)

        assert mapping.access_count == 0

    @pytest.mark.parametrize(
        ("builder_name", "args"),
        [
            ("get_category_months_response", ("acc_1", "cat_grocery")),
            ("get_month_categories_response", ("acc_1", "month_jan")),
            ("get_category_month_transactions_response", ("acc_1", "cat_grocery", "month_jan")),
        ],
    )
    def test_missing_user_id_raises_before_mapping_access(self, builder_name, args):
        """Test that a None user_id gets ValueError with zero mapping accesses."""
        service, mapping = self._build_owned_service()
        builder = getattr(service, builder_name)

        with pytest.raises(ValueError, match="Results not found"):
            builder("res1", *args, user_id=None)

        assert mapping.access_count == 0


class TestFindAccountData:
    """Test _find_account_data and _get_account_data methods."""

    def test_finds_account_by_direct_id(self):
        """Test that an account is found when the ID matches a data key."""
        account = make_account(make_standard_rows())
        result = build_service()._find_account_data(
            ProcessingResponse(result_id="res1", data={"acc_1": account}, metadata={}, statistical_metadata=None),
            "acc_1",
            "res1",
        )

        assert result is not None
        assert result["id"] == "acc_1"
        assert result["name"] == "Primary Account"
        assert result["formatted_id"] == "1234-5678"
        assert result["currency"] == "EUR"
        assert len(result["data"]) == 3

    def test_resolves_secure_id_to_account_number(self):
        """Test that a secure account ID is resolved to the original number."""
        account = make_account(make_standard_rows())
        result = build_service()._find_account_data(
            ProcessingResponse(result_id="res1", data={"ACCT123": account}, metadata={}, statistical_metadata=None),
            "acc_1",
            "res1",
        )

        assert result is not None
        assert result["id"] == "ACCT123"

    def test_returns_none_when_account_missing(self):
        """Test that an unknown account returns None."""
        account = make_account([])
        result = build_service()._find_account_data(
            ProcessingResponse(result_id="res1", data={"ACCT123": account}, metadata={}, statistical_metadata=None),
            "acc_unknown",
            "res1",
        )

        assert result is None

    def test_returns_none_for_missing_result(self):
        """Test that a None result returns None."""
        assert build_service()._find_account_data(None, "acc_1", "res1") is None

    def test_returns_none_for_result_without_data(self):
        """Test that a result without a data attribute returns None."""
        assert build_service()._find_account_data(SimpleNamespace(), "acc_1", "res1") is None

    def test_tolerates_mapping_service_failure(self):
        """Test that a raising ID mapping service does not break the lookup."""
        mapping = MagicMock()
        mapping.get_account_number.side_effect = RuntimeError("cache down")
        account = make_account([])
        service = build_service(mapping=mapping)

        result = service._find_account_data(
            ProcessingResponse(result_id="res1", data={"acc_1": account}, metadata={}, statistical_metadata=None),
            "acc_1",
            "res1",
        )

        assert result is not None
        assert result["id"] == "acc_1"

    def test_skips_duplicate_resolution_when_ids_equal(self):
        """Test that a resolution equal to the account ID does not add a candidate."""
        mapping = FakeIdMappingService(account_numbers={"acc_1": "acc_1"})
        account = make_account([])
        service = build_service(mapping=mapping)

        result = service._find_account_data(
            ProcessingResponse(result_id="res1", data={"acc_1": account}, metadata={}, statistical_metadata=None),
            "acc_1",
            "res1",
        )

        assert result is not None

    def test_falls_back_to_default_account_name(self):
        """Test that an account without a name gets a generated name."""
        account = Account(id="ACCT123", currency="EUR", data=[])
        result = build_service()._find_account_data(
            ProcessingResponse(result_id="res1", data={"acc_1": account}, metadata={}, statistical_metadata=None),
            "acc_1",
            "res1",
        )

        assert result["name"] == "Account acc_1"
        assert result["formatted_id"] == ""
        assert result["currency"] == "EUR"

    def test_get_account_data_raises_for_missing_account(self):
        """Test that _get_account_data raises ValueError when account is missing."""
        account = make_account([])
        service = build_service()
        cached_result = ProcessingResponse(
            result_id="res1", data={"ACCT123": account}, metadata={}, statistical_metadata=None
        )

        with pytest.raises(ValueError, match="Account not found in results"):
            service._get_account_data(cached_result, "acc_unknown", "res1")


class TestExtractMonthKey:
    """Test _extract_month_key method."""

    def test_extracts_timestamp_attribute(self, drilldown_service):
        """Test that a timestamp attribute is stringified."""
        date_field = DateField(display="January 2024", timestamp=JAN_TS)

        assert drilldown_service._extract_month_key(date_field) == str(JAN_TS)

    def test_extracts_display_attribute(self, drilldown_service):
        """Test that a display attribute is used when timestamp is missing."""
        assert drilldown_service._extract_month_key(SimpleNamespace(display="January 2024")) == "January 2024"

    def test_stringifies_plain_value(self, drilldown_service):
        """Test that a plain value is stringified."""
        assert drilldown_service._extract_month_key(42) == "42"

    def test_returns_unknown_on_failure(self, drilldown_service):
        """Test that a failing conversion yields the 'unknown' key."""

        class BadStr:
            """Object whose __str__ always raises."""

            def __str__(self):
                raise RuntimeError("nope")

        assert drilldown_service._extract_month_key(SimpleNamespace(timestamp=BadStr())) == "unknown"


class TestFilterRows:
    """Test _filter_rows method."""

    def test_filters_by_field_value(self, drilldown_service):
        """Test that only rows with the matching field value are kept."""
        rows = [SimpleNamespace(color="red"), SimpleNamespace(color="blue")]

        result = drilldown_service._filter_rows(rows, "color", "red")

        assert result == [rows[0]]

    def test_excludes_rows_without_field(self, drilldown_service):
        """Test that rows lacking the field are excluded."""
        rows = [SimpleNamespace(color="red"), SimpleNamespace()]

        result = drilldown_service._filter_rows(rows, "color", "red")

        assert result == [rows[0]]

    def test_applies_transform_before_comparison(self, drilldown_service):
        """Test that the transform is applied to the row value before matching."""
        rows = [SimpleNamespace(date=DateField(display="January 2024", timestamp=JAN_TS))]

        result = drilldown_service._filter_rows(rows, "date", str(JAN_TS), lambda d: str(d.timestamp))

        assert result == rows


class TestGroupRows:
    """Test _group_rows method."""

    def test_groups_rows_by_key(self, drilldown_service):
        """Test that rows are grouped by the key function."""
        rows = [SimpleNamespace(kind="a"), SimpleNamespace(kind="b"), SimpleNamespace(kind="a")]

        result = drilldown_service._group_rows(rows, lambda r: r.kind)

        assert set(result.keys()) == {"a", "b"}
        assert len(result["a"]) == 2
        assert len(result["b"]) == 1


class TestGetDisplayName:
    """Test _get_display_name method."""

    def test_returns_display_value_for_match(self, drilldown_service):
        """Test that the display value of the matching row is returned."""
        rows = [SimpleNamespace(code="a", label="Alpha")]

        result = drilldown_service._get_display_name(rows, "a", "code", "label", lambda v: f"{v}!")

        assert result == "Alpha"

    def test_falls_back_when_display_missing(self, drilldown_service):
        """Test that the fallback formatter is used when display is falsy."""
        rows = [SimpleNamespace(code="a", label=None)]

        result = drilldown_service._get_display_name(rows, "a", "code", "label", lambda v: f"{v}!")

        assert result == "a!"

    def test_falls_back_when_no_match(self, drilldown_service):
        """Test that the fallback formatter is used when no row matches."""
        rows = [SimpleNamespace(code="a", label="Alpha")]

        result = drilldown_service._get_display_name(rows, "z", "code", "label", lambda v: f"{v}!")

        assert result == "z!"


class TestGetNestedAttr:
    """Test _get_nested_attr method."""

    def test_returns_fallback_for_falsy_object(self, drilldown_service):
        """Test that a falsy object returns the fallback."""
        assert drilldown_service._get_nested_attr(None, "a.b", "fb") == "fb"

    def test_returns_fallback_for_empty_path(self, drilldown_service):
        """Test that an empty attribute path returns the fallback."""
        assert drilldown_service._get_nested_attr(SimpleNamespace(a=1), "", "fb") == "fb"

    def test_returns_fallback_for_missing_attribute(self, drilldown_service):
        """Test that a missing attribute returns the fallback."""
        assert drilldown_service._get_nested_attr(SimpleNamespace(), "a", "fb") == "fb"

    def test_returns_fallback_for_none_midway(self, drilldown_service):
        """Test that a None value mid-path returns the fallback."""
        assert drilldown_service._get_nested_attr(SimpleNamespace(a=None), "a.b", "fb") == "fb"

    def test_returns_nested_value(self, drilldown_service):
        """Test that a nested attribute path is resolved."""
        obj = SimpleNamespace(a=SimpleNamespace(b="val"))

        assert drilldown_service._get_nested_attr(obj, "a.b", "fb") == "val"


class TestBuildItemTotal:
    """Test _build_item_total method."""

    def test_single_row_uses_its_total(self, drilldown_service):
        """Test that a single row's total is passed through."""
        row = make_row("r1", "Grocery", JAN_TS, 100.0)

        result = drilldown_service._build_item_total(row, [row])

        assert result.display == "100.00"
        assert result.raw == 100.0

    def test_multiple_rows_are_summed(self, drilldown_service):
        """Test that multiple rows are summed with a formatted display."""
        rows = [make_row("r1", "Grocery", JAN_TS, 100.0), make_row("r2", "Grocery", JAN_TS, 50.5)]

        result = drilldown_service._build_item_total(rows[0], rows)

        assert result.display == "$150.50"
        assert result.raw == 150.5


class TestBuildDrilldownItemUrl:
    """Test _build_drilldown_item_url method."""

    def test_month_uses_row_id_when_requested(self, drilldown_service):
        """Test that the row ID is used as month ID when requested."""
        url = drilldown_service._build_drilldown_item_url(
            "category_month_transactions", "res1", "acc_1", "cat_x", "m", "month", "1704", "row-1", True
        )

        assert url == "/results/res1/accounts/acc_1/categories/cat_x/months/row-1/transactions"

    def test_month_uses_group_key_by_default(self, drilldown_service):
        """Test that the group key is used as month ID by default."""
        url = drilldown_service._build_drilldown_item_url(
            "category_month_transactions", "res1", "acc_1", "cat_x", "m", "month", "1704", "row-1", False
        )

        assert url == "/results/res1/accounts/acc_1/categories/cat_x/months/1704/transactions"

    def test_category_uses_group_key_as_category(self, drilldown_service):
        """Test that the group key is used as category ID."""
        url = drilldown_service._build_drilldown_item_url(
            "category_month_transactions", "res1", "acc_1", "cat_x", "m", "category", "Grocery", "row-1", False
        )

        assert url == "/results/res1/accounts/acc_1/categories/Grocery/months/m/transactions"


class TestBuildGroupedList:
    """Test _build_grouped_list method."""

    def test_builds_items_with_display_total_and_url(self, drilldown_service):
        """Test that grouped rows become items with display, total, and URL."""
        detail = make_detail("d1")
        row = make_row("r1", "Grocery", JAN_TS, 100.0, details=[detail])
        groups = {str(JAN_TS): [row]}

        items = drilldown_service._build_grouped_list(
            groups,
            "res1",
            "acc_1",
            "cat_grocery",
            "month_jan",
            "category_month_transactions",
            "month",
            "date.display",
            timestamp_attr="date.timestamp",
            url_field="cell_url",
        )

        assert len(items) == 1
        item = items[0]
        assert item["month"] == "January 2024"
        assert item["month_timestamp"] == JAN_TS
        assert item["row_id"] == "r1"
        assert item["total"].raw == 100.0
        assert item["cell_url"] == f"/results/res1/accounts/acc_1/categories/cat_grocery/months/{JAN_TS}/transactions"
        assert item["details"] == [detail.model_dump()]

    def test_builds_category_items_without_timestamp(self, drilldown_service):
        """Test that category items omit the timestamp field and use the key."""
        row = make_row("r1", "Grocery", JAN_TS, 100.0)
        groups = {"Grocery": [row]}

        items = drilldown_service._build_grouped_list(
            groups,
            "res1",
            "acc_1",
            "cat_grocery",
            "month_jan",
            "category_month_transactions",
            "category",
            "category_id",
            url_field="category_url",
        )

        assert len(items) == 1
        item = items[0]
        assert item["category"] == "Grocery"
        assert "category_timestamp" not in item
        assert item["category_url"] == "/results/res1/accounts/acc_1/categories/Grocery/months/month_jan/transactions"

    def test_sorts_items_by_key_and_handles_none_key(self, drilldown_service):
        """Test that items are sorted and a None group key is handled."""
        row = make_row("r1", "Grocery", JAN_TS, 100.0)
        groups = {str(FEB_TS): [row], None: [row], str(JAN_TS): [row]}

        items = drilldown_service._build_grouped_list(
            groups,
            "res1",
            "acc_1",
            "cat_grocery",
            "month_jan",
            "category_month_transactions",
            "month",
            "date.display",
            url_field="cell_url",
        )

        assert len(items) == 3
        months = [item["month"] for item in items]
        assert months[0] == "January 2024"
        assert months[1] == "January 2024"
        assert months[2] == "January 2024"


class TestFormatDetail:
    """Test _format_detail method."""

    def test_formats_pydantic_model(self, drilldown_service):
        """Test that a Pydantic model is dumped to a dict."""
        detail = make_detail("d1")

        result = drilldown_service._format_detail(detail)

        assert result == detail.model_dump()

    def test_passes_dict_through(self, drilldown_service):
        """Test that a dict detail is returned unchanged."""
        detail = {"date": {}, "amount": {}, "merchant": "TESCO"}

        assert drilldown_service._format_detail(detail) == detail

    def test_formats_plain_object_with_defaults(self, drilldown_service):
        """Test that a plain object yields a dict with default values."""
        result = drilldown_service._format_detail(SimpleNamespace())

        assert result == {"date": {}, "amount": {}, "merchant": "", "notice": None, "row_id": ""}

    def test_formats_plain_object_attributes(self, drilldown_service):
        """Test that a plain object's attributes are read into the dict."""
        obj = SimpleNamespace(date="d", amount="a", merchant="m", notice="n", row_id="r")

        result = drilldown_service._format_detail(obj)

        assert result == {"date": "d", "amount": "a", "merchant": "m", "notice": "n", "row_id": "r"}


class TestBuildFrontendUrl:
    """Test _build_frontend_url method."""

    def test_builds_category_months_url(self, drilldown_service):
        """Test the category_months route URL."""
        url = drilldown_service._build_frontend_url(
            "category_months", result_id="res1", account_id="acc_1", category_id="cat_grocery"
        )

        assert url == "/results/res1/accounts/acc_1/categories/cat_grocery/months"

    def test_builds_month_categories_url(self, drilldown_service):
        """Test the month_categories route URL."""
        url = drilldown_service._build_frontend_url(
            "month_categories", result_id="res1", account_id="acc_1", month_id="month_jan"
        )

        assert url == "/results/res1/accounts/acc_1/months/month_jan/categories"

    def test_builds_category_month_transactions_url(self, drilldown_service):
        """Test the category_month_transactions route URL."""
        url = drilldown_service._build_frontend_url(
            "category_month_transactions",
            result_id="res1",
            account_id="acc_1",
            category_id="cat_grocery",
            month_id="month_jan",
        )

        assert url == "/results/res1/accounts/acc_1/categories/cat_grocery/months/month_jan/transactions"

    def test_returns_hash_for_unknown_endpoint(self, drilldown_service):
        """Test that an unknown endpoint yields a placeholder URL."""
        assert drilldown_service._build_frontend_url("nope", result_id="res1") == "#"


class TestGetEmptyUrlResponse:
    """Test _get_empty_url_response method."""

    def test_returns_empty_structure(self, drilldown_service):
        """Test that the empty URL response has the expected shape."""
        result = drilldown_service._get_empty_url_response()

        assert result == {"account_id": None, "category_urls": {}, "month_urls": {}, "cell_urls": {}}


class TestProcessCategoryUrl:
    """Test _process_category_url method."""

    def test_adds_url_for_new_category(self):
        """Test that a new category gets a URL entry with its secure ID."""
        urls: dict = {}
        build_service()._process_category_url(SimpleNamespace(category_id="Grocery"), "res1", "acc_1", urls)

        assert urls["Grocery"]["category_url"] == "/results/res1/accounts/acc_1/categories/cat_grocery/months"
        assert urls["Grocery"]["category_id"] == "cat_grocery"

    def test_falls_back_to_category_name_when_unmapped(self):
        """Test that an unmapped category uses its name as the URL ID."""
        urls: dict = {}
        service = build_service(mapping=FakeIdMappingService())

        service._process_category_url(SimpleNamespace(category_id="Grocery"), "res1", "acc_1", urls)

        assert urls["Grocery"]["category_url"] == "/results/res1/accounts/acc_1/categories/Grocery/months"
        assert urls["Grocery"]["category_id"] == "Grocery"

    def test_skips_already_processed_category(self, drilldown_service):
        """Test that a category already in the dict is not reprocessed."""
        urls = {"Grocery": {"category_url": "existing", "category_id": "existing"}}

        drilldown_service._process_category_url(SimpleNamespace(category_id="Grocery"), "res1", "acc_1", urls)

        assert urls["Grocery"] == {"category_url": "existing", "category_id": "existing"}

    def test_skips_row_without_category(self, drilldown_service):
        """Test that a row without a category is skipped."""
        urls: dict = {}

        drilldown_service._process_category_url(SimpleNamespace(), "res1", "acc_1", urls)

        assert urls == {}


class TestProcessMonthUrl:
    """Test _process_month_url method."""

    def test_adds_url_for_dated_row(self):
        """Test that a row with a timestamp gets a month URL entry."""
        urls: dict = {}
        row = SimpleNamespace(date=DateField(display="January 2024", timestamp=JAN_TS))

        build_service()._process_month_url(row, "res1", "acc_1", urls)

        assert urls[str(JAN_TS)]["month_url"] == "/results/res1/accounts/acc_1/months/month_jan/categories"
        assert urls[str(JAN_TS)]["month_id"] == "month_jan"

    def test_skips_row_without_date(self, drilldown_service):
        """Test that a row without a date object is skipped."""
        urls: dict = {}

        drilldown_service._process_month_url(SimpleNamespace(), "res1", "acc_1", urls)

        assert urls == {}

    def test_skips_zero_timestamp(self, drilldown_service):
        """Test that a falsy timestamp is skipped."""
        urls: dict = {}
        row = SimpleNamespace(date=DateField(display="epoch", timestamp=0))

        drilldown_service._process_month_url(row, "res1", "acc_1", urls)

        assert urls == {}


class TestProcessCellUrl:
    """Test _process_cell_url method."""

    def test_adds_url_for_complete_row(self):
        """Test that a complete row gets a cell URL entry."""
        urls: dict = {}
        row = SimpleNamespace(
            category_id="Grocery",
            date=DateField(display="January 2024", timestamp=JAN_TS),
            row_id="r1",
        )

        build_service()._process_cell_url(row, "res1", "acc_1", urls)

        expected = "/results/res1/accounts/acc_1/categories/cat_grocery/months/month_jan/transactions"
        assert urls["r1"]["cell_url"] == expected
        assert urls["r1"]["category_id"] == "cat_grocery"
        assert urls["r1"]["month_id"] == "month_jan"

    def test_skips_row_without_row_id(self, drilldown_service):
        """Test that a row without a row_id is skipped."""
        urls: dict = {}
        row = SimpleNamespace(
            category_id="Grocery",
            date=DateField(display="January 2024", timestamp=JAN_TS),
        )

        drilldown_service._process_cell_url(row, "res1", "acc_1", urls)

        assert urls == {}

    def test_skips_row_without_category(self, drilldown_service):
        """Test that a row without a category is skipped."""
        urls: dict = {}
        row = SimpleNamespace(date=DateField(display="January 2024", timestamp=JAN_TS), row_id="r1")

        drilldown_service._process_cell_url(row, "res1", "acc_1", urls)

        assert urls == {}

    def test_skips_row_without_timestamp(self, drilldown_service):
        """Test that a row whose date lacks a truthy timestamp is skipped."""
        urls: dict = {}
        row = SimpleNamespace(category_id="Grocery", date=SimpleNamespace(), row_id="r1")

        drilldown_service._process_cell_url(row, "res1", "acc_1", urls)

        assert urls == {}


class TestGenerateDrilldownUrls:
    """Test generate_drilldown_urls method."""

    def test_returns_empty_response_without_account_number(self, drilldown_service):
        """Test that a None account number yields the empty response."""
        result = drilldown_service.generate_drilldown_urls("res1", None, make_account([]))

        assert result == {"account_id": None, "category_urls": {}, "month_urls": {}, "cell_urls": {}}

    def test_returns_empty_response_without_account(self, drilldown_service):
        """Test that a None account yields the empty response."""
        result = drilldown_service.generate_drilldown_urls("res1", "ACCT123", None)

        assert result["account_id"] is None

    def test_returns_empty_response_when_account_id_unmapped(self):
        """Test that an unmapped account number yields the empty response."""
        service = build_service(mapping=FakeIdMappingService())

        result = service.generate_drilldown_urls("res1", "ACCT123", make_account(make_standard_rows()))

        assert result["account_id"] is None
        assert result["category_urls"] == {}

    def test_generates_all_url_levels(self):
        """Test the full URL generation for categories, months, and cells."""
        service = build_service()
        account = make_account(make_standard_rows())

        result = service.generate_drilldown_urls("res1", "ACCT123", account)

        assert result["account_id"] == "acc_1"
        assert result["category_urls"]["Grocery"]["category_id"] == "cat_grocery"
        assert result["category_urls"]["Grocery"]["category_url"] == (
            "/results/res1/accounts/acc_1/categories/cat_grocery/months"
        )
        assert result["month_urls"][str(JAN_TS)]["month_id"] == "month_jan"
        assert result["month_urls"][str(JAN_TS)]["month_url"] == (
            "/results/res1/accounts/acc_1/months/month_jan/categories"
        )
        assert result["cell_urls"]["r1"]["cell_url"] == (
            "/results/res1/accounts/acc_1/categories/cat_grocery/months/month_jan/transactions"
        )
        assert result["cell_urls"]["r1"]["category_id"] == "cat_grocery"
        assert result["cell_urls"]["r1"]["month_id"] == "month_jan"

    def test_skips_month_and_cell_urls_for_zero_timestamp(self):
        """Test that rows with a zero timestamp produce no month or cell URLs."""
        service = build_service()
        rows = [make_row("r1", "Grocery", 0, 100.0)]
        account = make_account(rows)

        result = service.generate_drilldown_urls("res1", "ACCT123", account)

        assert result["category_urls"]["Grocery"]["category_id"] == "cat_grocery"
        assert result["month_urls"] == {}
        assert result["cell_urls"] == {}

    def test_falls_back_to_raw_values_when_unmapped(self):
        """Test that unmapped categories and months fall back to raw values."""
        service = build_service(mapping=FakeIdMappingService(account_ids={"ACCT123": "acc_1"}))
        account = make_account(make_standard_rows())

        result = service.generate_drilldown_urls("res1", "ACCT123", account)

        assert result["category_urls"]["Grocery"]["category_id"] == "Grocery"
        assert result["month_urls"][str(JAN_TS)]["month_id"] == str(JAN_TS)
        assert result["cell_urls"]["r1"]["category_id"] == "Grocery"
        assert result["cell_urls"]["r1"]["month_id"] == str(JAN_TS)


class TestMonthMappingScopeRoundTrip:
    """Round-trip tests pinning the result scope of real month mappings."""

    def test_generated_month_ids_resolve_only_within_their_result(self):
        """Test that month IDs from generate_drilldown_urls resolve only for their result_id."""
        cache_backend = DictCacheBackend()
        id_mapping_service = IdMappingService(CacheService(cache_backend))
        service = DrilldownResponseService(id_mapping_service=id_mapping_service)

        urls = service.generate_drilldown_urls("res1", "ACCT123", make_account(make_standard_rows()))

        month_id = urls["month_urls"][str(JAN_TS)]["month_id"]
        assert id_mapping_service.get_month_timestamp("res1", month_id) == str(JAN_TS)
        assert id_mapping_service.get_month_timestamp("other", month_id) is None


class TestRowPassesFilters:
    """Test _row_passes_filters method."""

    def test_rejects_row_without_row_id(self, drilldown_service):
        """Test that a row without a row_id is rejected."""
        row = SimpleNamespace(category_id="Grocery", date=DateField(display="d", timestamp=JAN_TS))

        assert drilldown_service._row_passes_filters(row, None, None) is False

    def test_rejects_category_mismatch(self, drilldown_service):
        """Test that a row with a different category is rejected."""
        row = SimpleNamespace(row_id="r1", category_id="Vehicle")

        assert drilldown_service._row_passes_filters(row, "Grocery", None) is False

    def test_accepts_row_without_category_attr(self, drilldown_service):
        """Test that a row lacking the category attribute passes the category check."""
        row = SimpleNamespace(row_id="r1")

        assert drilldown_service._row_passes_filters(row, "Grocery", None) is True

    def test_rejects_month_mismatch(self, drilldown_service):
        """Test that a row with a different month is rejected."""
        row = SimpleNamespace(row_id="r1", category_id="Grocery", date=DateField(display="d", timestamp=FEB_TS))

        assert drilldown_service._row_passes_filters(row, "Grocery", str(JAN_TS)) is False

    def test_accepts_row_without_date_attr(self, drilldown_service):
        """Test that a row lacking the date attribute passes the month check."""
        row = SimpleNamespace(row_id="r1", category_id="Grocery")

        assert drilldown_service._row_passes_filters(row, None, str(JAN_TS)) is True

    def test_accepts_fully_matching_row(self, drilldown_service):
        """Test that a row matching all filters passes."""
        row = SimpleNamespace(row_id="r1", category_id="Grocery", date=DateField(display="d", timestamp=JAN_TS))

        assert drilldown_service._row_passes_filters(row, "Grocery", str(JAN_TS)) is True


class TestAggregateUniqueHighlights:
    """Test _aggregate_unique_highlights method."""

    def test_deduplicates_preserving_order(self, drilldown_service):
        """Test that highlight types are deduplicated in first-seen order."""
        lookup = {"r1": ["iqr", "pareto"], "r2": ["pareto", "outlier"]}

        result = drilldown_service._aggregate_unique_highlights(["r1", "r2"], lookup)

        assert result == ["iqr", "pareto", "outlier"]

    def test_ignores_unknown_row_ids(self, drilldown_service):
        """Test that row IDs without highlights are ignored."""
        assert drilldown_service._aggregate_unique_highlights(["missing"], {"r1": ["iqr"]}) == []


class TestAggregateHighlightsForDrilldown:
    """Test _aggregate_highlights_for_drilldown method."""

    def test_returns_empty_without_highlights(self, drilldown_service):
        """Test that a result without highlights yields an empty dict."""
        cached_result = create_processing_response_with_highlights([])
        row = make_row("r1", "Grocery", JAN_TS, 100.0)
        groups = {str(JAN_TS): [row]}

        result = drilldown_service._aggregate_highlights_for_drilldown(cached_result, groups)

        assert result == {}

    def test_aggregates_highlights_per_group(self, drilldown_service):
        """Test that highlights are aggregated per group with filters applied."""
        cached_result = create_processing_response_with_highlights(
            [CellHighlight(row_id="r1", highlight_types=["iqr"])]
        )
        row = make_row("r1", "Grocery", JAN_TS, 100.0)
        groups = {str(JAN_TS): [row]}

        result = drilldown_service._aggregate_highlights_for_drilldown(
            cached_result, groups, category_filter="Grocery", month_filter=str(JAN_TS)
        )

        assert result == {"r1": ["iqr"]}

    def test_skips_group_without_row_id(self, drilldown_service):
        """Test that a group whose first row lacks a row_id is not stored."""
        cached_result = create_processing_response_with_highlights(
            [CellHighlight(row_id="r1", highlight_types=["iqr"])]
        )
        groups = {"key": [SimpleNamespace(), SimpleNamespace(row_id="r1")]}

        result = drilldown_service._aggregate_highlights_for_drilldown(cached_result, groups)

        assert result == {}


class TestResolveCategoryAndMonth:
    """Test _resolve_category_and_month method."""

    def test_resolves_mapped_ids(self):
        """Test that mapped IDs resolve to original values."""
        service = build_service()

        category, month = service._resolve_category_and_month("res1", "cat_grocery", "month_jan")

        assert category == "Grocery"
        assert month == str(JAN_TS)

    def test_falls_back_on_category_name_error(self):
        """Test that a raising mapping service falls back to the secure ID."""
        mapping = MagicMock()
        mapping.get_category_name.side_effect = RuntimeError("boom")
        mapping.get_month_timestamp.return_value = str(JAN_TS)
        service = build_service(mapping=mapping)

        category, month = service._resolve_category_and_month("res1", "cat_grocery", "month_jan")

        assert category == "cat_grocery"
        assert month == str(JAN_TS)

    def test_falls_back_on_unmapped_category(self):
        """Test that an unmapped category falls back to the secure ID."""
        service = build_service()

        category, _ = service._resolve_category_and_month("res1", "cat_unknown", "month_jan")

        assert category == "cat_unknown"

    def test_falls_back_on_month_timestamp_error(self):
        """Test that a raising month mapping falls back to the secure ID."""
        mapping = MagicMock()
        mapping.get_category_name.return_value = "Grocery"
        mapping.get_month_timestamp.side_effect = RuntimeError("boom")
        service = build_service(mapping=mapping)

        category, month = service._resolve_category_and_month("res1", "cat_grocery", "month_jan")

        assert category == "Grocery"
        assert month == "month_jan"

    def test_falls_back_on_unmapped_month(self):
        """Test that an unmapped month falls back to the secure ID."""
        service = build_service()

        _, month = service._resolve_category_and_month("res1", "cat_grocery", "month_bad")

        assert month == "month_bad"


class TestRowMatchesFilters:
    """Test _row_matches_filters method."""

    def test_accepts_matching_row(self, drilldown_service):
        """Test that a row matching both filters is accepted."""
        row = make_row("r1", "Grocery", JAN_TS, 100.0)

        assert drilldown_service._row_matches_filters(row, "Grocery", str(JAN_TS)) is True

    def test_rejects_category_mismatch(self, drilldown_service):
        """Test that a row with a different category is rejected."""
        row = make_row("r1", "Vehicle", JAN_TS, 100.0)

        assert drilldown_service._row_matches_filters(row, "Grocery", str(JAN_TS)) is False

    def test_rejects_month_mismatch(self, drilldown_service):
        """Test that a row with a different month is rejected."""
        row = make_row("r1", "Grocery", FEB_TS, 100.0)

        assert drilldown_service._row_matches_filters(row, "Grocery", str(JAN_TS)) is False

    def test_defaults_category_when_missing(self, drilldown_service):
        """Test that a row without a category defaults to 'uncategorized'."""
        row = SimpleNamespace(date=DateField(display="d", timestamp=JAN_TS))

        assert drilldown_service._row_matches_filters(row, "uncategorized", str(JAN_TS)) is True

    def test_rejects_row_without_date(self, drilldown_service):
        """Test that a row without a date never matches a month filter."""
        row = SimpleNamespace(category_id="Grocery")

        assert drilldown_service._row_matches_filters(row, "Grocery", str(JAN_TS)) is False


class TestGetDisplayValue:
    """Test _get_display_value method."""

    def test_reads_display_from_dict(self, drilldown_service):
        """Test that the display value is read from a dict."""
        assert drilldown_service._get_display_value({"display": "January 2024"}) == "January 2024"

    def test_returns_empty_string_for_dict_without_display(self, drilldown_service):
        """Test that a dict without a display key yields an empty string."""
        assert drilldown_service._get_display_value({}) == ""

    def test_stringifies_plain_value(self, drilldown_service):
        """Test that a non-dict value is stringified."""
        assert drilldown_service._get_display_value(42) == "42"


class TestFormatTransactionDetail:
    """Test _format_transaction_detail method."""

    def test_formats_dict_detail(self, drilldown_service):
        """Test that a dict detail is formatted with display/raw structure."""
        detail = {
            "date": {"display": "2024-01-05", "timestamp": 1704441600},
            "amount": {"display": "-10.00", "raw": -10.0},
            "merchant": "TESCO",
            "notice": "memo",
            "row_id": "d1",
        }

        result = drilldown_service._format_transaction_detail(detail)

        assert result == {
            "date": {"display": "2024-01-05", "timestamp": 1704441600},
            "amount": {"display": "-10.00", "raw": -10.0},
            "merchant": "TESCO",
            "notice": "memo",
            "row_id": "d1",
        }

    def test_formats_non_dict_date(self, drilldown_service):
        """Test that a non-dict date gets an empty timestamp."""
        detail = {"date": "2024-01-05", "amount": {"display": "-10.00", "raw": -10.0}}

        result = drilldown_service._format_transaction_detail(detail)

        assert result["date"] == {"display": "2024-01-05", "timestamp": ""}

    def test_formats_non_dict_amount(self, drilldown_service):
        """Test that a non-dict amount is stringified and used as raw."""
        detail = {"date": {}, "amount": -10.0}

        result = drilldown_service._format_transaction_detail(detail)

        assert result["amount"] == {"display": "-10.0", "raw": -10.0}

    def test_formats_none_amount_as_zero(self, drilldown_service):
        """Test that a None amount falls back to zero."""
        detail = {"date": {}, "amount": None}

        result = drilldown_service._format_transaction_detail(detail)

        assert result["amount"] == {"display": "None", "raw": 0.0}

    def test_formats_model_detail(self, drilldown_service):
        """Test that a Pydantic detail model is formatted."""
        detail = make_detail("d1")

        result = drilldown_service._format_transaction_detail(detail)

        assert result["date"]["display"] == "2024-01-05"
        assert result["amount"]["raw"] == -10.0
        assert result["merchant"] == "TESCO"


class TestExtractTransactions:
    """Test _extract_transactions method."""

    def test_extracts_details_from_matching_rows(self, drilldown_service):
        """Test that details of matching rows are formatted."""
        detail = make_detail("d1")
        rows = [make_row("r1", "Grocery", JAN_TS, -10.0, details=[detail])]

        result = drilldown_service._extract_transactions(rows, "Grocery", str(JAN_TS))

        assert len(result) == 1
        assert result[0]["row_id"] == "d1"
        assert result[0]["date"]["display"] == "2024-01-05"
        assert result[0]["amount"]["raw"] == -10.0

    def test_skips_non_matching_rows(self, drilldown_service):
        """Test that rows not matching the filters are skipped."""
        detail = make_detail("d1")
        rows = [
            make_row("r1", "Vehicle", JAN_TS, -10.0, details=[detail]),
            make_row("r2", "Grocery", FEB_TS, -10.0, details=[detail]),
        ]

        result = drilldown_service._extract_transactions(rows, "Grocery", str(JAN_TS))

        assert result == []

    def test_skips_rows_without_details(self, drilldown_service):
        """Test that rows without a details attribute contribute nothing."""
        row = SimpleNamespace(row_id="r1", category_id="Grocery", date=DateField(display="d", timestamp=JAN_TS))

        result = drilldown_service._extract_transactions([row], "Grocery", str(JAN_TS))

        assert result == []


class TestExtractHighlightsDict:
    """Test _extract_highlights_dict method."""

    def test_returns_none_without_statistical_metadata(self, drilldown_service):
        """Test that an object without statistical_metadata yields None."""
        assert drilldown_service._extract_highlights_dict(SimpleNamespace()) is None

    def test_returns_none_without_highlights_attribute(self, drilldown_service):
        """Test that metadata without a highlights attribute yields None."""
        result = drilldown_service._extract_highlights_dict(SimpleNamespace(statistical_metadata=SimpleNamespace()))

        assert result is None

    def test_returns_highlights_dict(self, drilldown_service):
        """Test that highlights are mapped by row_id (last entry wins)."""
        cached_result = create_processing_response_with_highlights(
            [
                CellHighlight(row_id="r1", highlight_types=["iqr"]),
                CellHighlight(row_id="r1", highlight_types=["pareto"]),
            ]
        )

        result = drilldown_service._extract_highlights_dict(cached_result)

        assert result == {"r1": ["pareto"]}
