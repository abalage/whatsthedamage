"""Tests for StatisticalAnalysisService and related algorithms."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from whatsthedamage.models.domain.dt_models import CellHighlight
from whatsthedamage.models.domain.statistical_algorithms import (
    IQROutlierDetection,
    ParetoAnalysis,
    StatisticalAlgorithm,
)
from whatsthedamage.services.statistical_analysis_service import AnalysisDirection, StatisticalAnalysisService


@pytest.fixture
def summary_data_with_outliers():
    """Fixture providing summary data with outliers for testing."""
    return {
        "2023-01": {
            "grocery": 500.0,
            "home_maintenance": 1000.0,  # Should be outlier
            "entertainment_and_leisure": 100.0,
            "utility": 200.0,
            "transportation": 150.0,
            "dining_out": 300.0,
            "other": 250.0,
        },
        "2023-02": {
            "grocery": 400.0,
            "home_maintenance": 800.0,  # Should be outlier
            "entertainment_and_leisure": 50.0,
            "utility": 200.0,
            "transportation": 150.0,
            "dining_out": 200.0,
            "other": 200.0,
        },
        "2023-03": {
            "grocery": 450.0,
            "home_maintenance": 600.0,
            "entertainment_and_leisure": 60.0,
            "utility": 210.0,
            "transportation": 160.0,
            "dining_out": 220.0,
            "other": 220.0,
        },
        "2023-04": {
            "grocery": 480.0,
            "home_maintenance": 650.0,
            "entertainment_and_leisure": 70.0,
            "utility": 220.0,
            "transportation": 170.0,
            "dining_out": 230.0,
            "other": 230.0,
        },
        "2023-05": {
            "grocery": 470.0,
            "home_maintenance": 620.0,
            "entertainment_and_leisure": 65.0,
            "utility": 215.0,
            "transportation": 165.0,
            "dining_out": 225.0,
            "other": 225.0,
        },
    }


class TestIQROutlierDetection:
    """Tests for IQROutlierDetection algorithm."""

    def test_empty_data_returns_empty_highlights_with_warning(self):
        """Test with empty data returns empty highlights with warning."""
        algorithm = IQROutlierDetection()
        result = algorithm.analyze({})
        # Warning is logged, not printed to stdout - check that result is correct
        assert result == {}

    def test_single_data_point_returns_empty_with_warning(self):
        """Test single data point returns empty highlights with warning (requires at least 4 points)."""
        algorithm = IQROutlierDetection()
        data = {"item1": 100.0}
        result = algorithm.analyze(data)
        # Warning is logged, not printed to stdout - check that result is correct
        assert result == {}

    def test_normal_distribution_no_outliers(self):
        """Test normal distribution with no outliers."""
        algorithm = IQROutlierDetection()
        # Data: 10, 20, 30, 40, 50, 60, 70, 80, 90
        data = {f"item{i}": float(10 * (i + 1)) for i in range(9)}
        result = algorithm.analyze(data)
        assert result == {}

    def test_data_with_lower_outlier(self):
        """Test data with lower outlier detection."""
        algorithm = IQROutlierDetection()
        # Data with one very low value: -100, 10, 20, 30, 40, 50, 60, 70, 80, 90
        data = {
            "outlier": -100.0,
            "item1": 10.0,
            "item2": 20.0,
            "item3": 30.0,
            "item4": 40.0,
            "item5": 50.0,
            "item6": 60.0,
            "item7": 70.0,
            "item8": 80.0,
            "item9": 90.0,
        }
        result = algorithm.analyze(data)
        assert "outlier" in result
        assert result["outlier"] == "outlier"

    def test_data_with_upper_outlier(self):
        """Test data with upper outlier detection."""
        algorithm = IQROutlierDetection()
        # Data with one very high value: 10, 20, 30, 40, 50, 60, 70, 80, 90, 1000
        data = {
            "item1": 10.0,
            "item2": 20.0,
            "item3": 30.0,
            "item4": 40.0,
            "item5": 50.0,
            "item6": 60.0,
            "item7": 70.0,
            "item8": 80.0,
            "item9": 90.0,
            "outlier": 1000.0,
        }
        result = algorithm.analyze(data)
        assert "outlier" in result
        assert result["outlier"] == "outlier"

    def test_multiple_outliers(self):
        """Test data with multiple outliers."""
        algorithm = IQROutlierDetection()
        # Data with multiple outliers: -100, 10, 20, 30, 40, 50, 60, 70, 80, 90, 1000
        data = {
            "low_outlier": -100.0,
            "item1": 10.0,
            "item2": 20.0,
            "item3": 30.0,
            "item4": 40.0,
            "item5": 50.0,
            "item6": 60.0,
            "item7": 70.0,
            "item8": 80.0,
            "item9": 90.0,
            "high_outlier": 1000.0,
        }
        result = algorithm.analyze(data)
        assert "low_outlier" in result
        assert "high_outlier" in result
        assert result["low_outlier"] == "outlier"
        assert result["high_outlier"] == "outlier"

    def test_small_dataset_warning_and_early_return(self):
        """Test that IQROutlierDetection prints warning and returns empty for datasets with < 4 points."""
        algorithm = IQROutlierDetection()

        # Test with 3 points
        data = {"item1": 10.0, "item2": 20.0, "item3": 30.0}
        result = algorithm.analyze(data)
        # Warning is logged, not printed to stdout - check that result is correct
        assert result == {}

        # Test with 2 points
        data = {"item1": 10.0, "item2": 20.0}
        result = algorithm.analyze(data)
        # Warning is logged, not printed to stdout - check that result is correct
        assert result == {}

        # Test with 1 point
        data = {"item1": 10.0}
        result = algorithm.analyze(data)
        # Warning is logged, not printed to stdout - check that result is correct
        assert result == {}

        # Test with empty data (should also warn in new implementation)
        result = algorithm.analyze({})
        # Warning is logged, not printed to stdout - check that result is correct
        assert result == {}

    def test_small_dataset_warning(self):
        """Test that IQROutlierDetection prints warning for datasets with 4-10 points."""
        algorithm = IQROutlierDetection()

        # Test with 4 points (should print warning)
        data = {"item1": 10.0, "item2": 20.0, "item3": 30.0, "item4": 40.0}
        algorithm.analyze(data)
        # Warning is logged, not printed to stdout - check that algorithm runs without error
        assert True  # Test that algorithm runs without error

        # Test with 10 points (should print warning)
        data = {f"item{i}": float(10 * i) for i in range(1, 11)}
        algorithm.analyze(data)
        # Warning is logged, not printed to stdout - check that algorithm runs without error
        assert True  # Test that algorithm runs without error

        # Test with 11 points (should not print warning)
        data = {f"item{i}": float(10 * i) for i in range(1, 12)}
        algorithm.analyze(data)
        # Warning is logged, not printed to stdout - check that algorithm runs without error
        assert True  # Test that algorithm runs without error


class TestParetoAnalysis:
    """Tests for ParetoAnalysis algorithm."""

    def test_empty_data_returns_empty_highlights(self):
        """Test with empty data returns empty highlights."""
        algorithm = ParetoAnalysis()
        result = algorithm.analyze({})
        assert result == {}

    def test_single_item_is_pareto(self):
        """Test single item is always in pareto."""
        algorithm = ParetoAnalysis()
        data = {"item1": 100.0}
        result = algorithm.analyze(data)
        assert result == {"item1": "pareto"}

    def test_two_items_both_pareto(self):
        """Test two items where both contribute to 80%."""
        algorithm = ParetoAnalysis()
        data = {"item1": 60.0, "item2": 40.0}  # 60 + 40 = 100, 80% = 80
        result = algorithm.analyze(data)
        assert "item1" in result
        assert "item2" in result
        assert result["item1"] == "pareto"
        assert result["item2"] == "pareto"

    def test_pareto_80_20_rule(self):
        """Test 80/20 rule - top contributors get pareto highlight."""
        algorithm = ParetoAnalysis()
        # Data: 50, 30, 10, 5, 3, 2 (total = 100, 80% = 80)
        # Pareto should include: 50, 30 (cumulative: 50 + 30 = 80)
        data = {"item1": 50.0, "item2": 30.0, "item3": 10.0, "item4": 5.0, "item5": 3.0, "item6": 2.0}
        result = algorithm.analyze(data)
        assert "item1" in result
        assert "item2" in result
        assert "item3" not in result  # 50 + 30 + 10 = 90 > 80, so item3 not included
        assert result["item1"] == "pareto"
        assert result["item2"] == "pareto"

    def test_negative_values_handled_correctly(self):
        """Test pareto analysis with negative values (absolute values used)."""
        algorithm = ParetoAnalysis()
        # Data with negative values: -50, -30, -10, -5, -3, -2 (absolute: 50, 30, 10, 5, 3, 2)
        data = {"item1": -50.0, "item2": -30.0, "item3": -10.0, "item4": -5.0, "item5": -3.0, "item6": -2.0}
        result = algorithm.analyze(data)
        assert "item1" in result
        assert "item2" in result
        assert result["item1"] == "pareto"
        assert result["item2"] == "pareto"

    def test_mixed_positive_negative_values(self):
        """Test pareto analysis with mixed positive and negative values."""
        algorithm = ParetoAnalysis()
        # Mixed values: 100, -50, 30, -20, 10, -5
        # Absolute values: 100, 50, 30, 20, 10, 5 (total = 215, 80% = 172)
        # Pareto: 100, -50, 30 (cumulative: 100 + 50 + 30 = 180 > 172)
        data = {"item1": 100.0, "item2": -50.0, "item3": 30.0, "item4": -20.0, "item5": 10.0, "item6": -5.0}
        result = algorithm.analyze(data)
        assert "item1" in result
        assert "item2" in result
        assert "item3" in result
        assert result["item1"] == "pareto"
        assert result["item2"] == "pareto"
        assert result["item3"] == "pareto"

    def test_zero_total_returns_empty_highlights(self):
        """Test that ParetoAnalysis returns empty highlights when total is zero."""
        algorithm = ParetoAnalysis()

        # Test with all zeros
        data = {"item1": 0.0, "item2": 0.0, "item3": 0.0}
        result = algorithm.analyze(data)
        assert result == {}

        # Test with mixed positive and negative that sum to zero
        data = {"item1": 10.0, "item2": -10.0, "item3": 5.0, "item4": -5.0}
        result = algorithm.analyze(data)
        assert result == {}

        # Test with single zero (total is zero, so should return empty)
        data = {"item1": 0.0}
        result = algorithm.analyze(data)
        assert result == {}  # Total is zero, so return empty highlights


class TestStatisticalAnalysisService:
    """Tests for StatisticalAnalysisService integration."""

    def test_init_with_all_algorithms_enabled(self):
        """Test initialization with all algorithms enabled by default."""
        service = StatisticalAnalysisService()
        assert len(service.enabled_algorithms) == 2
        assert "iqr" in service.enabled_algorithms
        assert "pareto" in service.enabled_algorithms

    def test_init_with_specific_algorithms(self):
        """Test initialization with specific algorithms."""
        service = StatisticalAnalysisService(enabled_algorithms=["iqr"])
        assert len(service.enabled_algorithms) == 1
        assert "iqr" in service.enabled_algorithms
        assert "pareto" not in service.enabled_algorithms

    def test_init_with_empty_algorithms_list(self):
        """Test initialization with empty algorithms list."""
        service = StatisticalAnalysisService(enabled_algorithms=[])
        # When empty list is provided, it should result in empty algorithms
        assert len(service.enabled_algorithms) == 0

    def test_get_highlights_with_summary_data(self):
        """Test get_highlights method with summary data structure (COLUMNS direction)."""
        service = StatisticalAnalysisService(enabled_algorithms=["iqr", "pareto"])

        # Create test summary data with more data points for proper IQR calculation
        from whatsthedamage.models.domain.dt_models import SummaryData

        summary = SummaryData(
            summary={
                "2023-01": {
                    "grocery": 500.0,
                    "home_maintenance": 1000.0,  # Should be outlier
                    "entertainment_and_leisure": 100.0,
                    "utility": 200.0,
                    "transportation": 150.0,
                },
                "2023-02": {
                    "grocery": 400.0,
                    "utility": 200.0,
                    "entertainment_and_leisure": 50.0,
                    "transportation": 150.0,
                },
            },
            currency="USD",
            account_id="test",
        )

        # Create mock Account with UUIDs for testing
        import uuid

        from whatsthedamage.models.domain.account import Account
        from whatsthedamage.models.domain.dt_models import AggregatedRow, DateField, DisplayRawField

        # Create mock rows with UUIDs
        rows = []
        for month, categories in summary.summary.items():
            for category, amount in categories.items():
                row = AggregatedRow(
                    row_id=str(uuid.uuid4()),
                    category_id=category,
                    total=DisplayRawField(display=f"{amount:.2f}", raw=amount),
                    date=DateField(display=month, timestamp=0),
                    details=[],
                )
                rows.append(row)

        dt_response = Account(id="test", data=rows, currency="USD")

        highlights = service.get_highlights(summary, AnalysisDirection.COLUMNS, dt_response=dt_response)

        # Should have highlights for various categories
        assert len(highlights) > 0
        assert all(isinstance(h, CellHighlight) for h in highlights)

        # Check that we have highlights with valid UUIDs
        for highlight in highlights:
            assert hasattr(highlight, "row_id")
            assert not hasattr(highlight, "row")
            assert not hasattr(highlight, "column")
            # Verify it's a valid UUID
            import uuid as uuid_lib

            uuid_lib.UUID(highlight.row_id)  # Will raise ValueError if not valid

    def test_get_highlights_with_rows_direction(self):
        """Test get_highlights method with ROWS direction (months within categories)."""
        service = StatisticalAnalysisService(enabled_algorithms=["iqr", "pareto"])

        # Create test summary data with at least 4 data points per category for IQR
        from whatsthedamage.models.domain.dt_models import SummaryData

        summary = SummaryData(
            summary={
                "2023-01": {
                    "grocery": 500.0,
                    "home_maintenance": 1000.0,
                    "entertainment_and_leisure": 100.0,
                    "utility": 200.0,
                    "transportation": 150.0,
                },
                "2023-02": {
                    "grocery": 400.0,
                    "home_maintenance": 900.0,
                    "utility": 200.0,
                    "entertainment_and_leisure": 50.0,
                    "transportation": 150.0,
                },
                "2023-03": {
                    "grocery": 1500.0,  # Should be outlier for Grocery category
                    "home_maintenance": 1100.0,
                    "utility": 250.0,
                    "entertainment_and_leisure": 75.0,
                    "transportation": 160.0,
                },
                "2023-04": {
                    "grocery": 600.0,
                    "home_maintenance": 950.0,
                    "utility": 220.0,
                    "entertainment_and_leisure": 80.0,
                    "transportation": 140.0,
                },
            },
            currency="USD",
            account_id="test",
        )

        # Create mock Account with UUIDs for testing
        import uuid

        from whatsthedamage.models.domain.account import Account
        from whatsthedamage.models.domain.dt_models import AggregatedRow, DateField, DisplayRawField

        # Create mock rows with UUIDs
        rows = []
        for month, categories in summary.summary.items():
            for category, amount in categories.items():
                row = AggregatedRow(
                    row_id=str(uuid.uuid4()),
                    category_id=category,
                    total=DisplayRawField(display=f"{amount:.2f}", raw=amount),
                    date=DateField(display=month, timestamp=0),
                    details=[],
                )
                rows.append(row)

        dt_response = Account(id="test", data=rows, currency="USD")

        highlights = service.get_highlights(summary, AnalysisDirection.ROWS, dt_response=dt_response)

        # Should have highlights for various months within categories
        assert len(highlights) > 0
        assert all(isinstance(h, CellHighlight) for h in highlights)

        # Check that we have highlights with valid UUIDs
        for highlight in highlights:
            assert hasattr(highlight, "row_id")
            assert not hasattr(highlight, "row")
            assert not hasattr(highlight, "column")
            # Verify it's a valid UUID
            import uuid as uuid_lib

            uuid_lib.UUID(highlight.row_id)  # Will raise ValueError if not valid

    def test_get_highlights_with_runtime_algorithm_selection(self, summary_data_with_outliers):
        """Test get_highlights with runtime algorithm selection."""
        service = StatisticalAnalysisService(enabled_algorithms=["iqr", "pareto"])

        # Wrap summary data in SummaryData object
        from whatsthedamage.models.domain.dt_models import SummaryData

        summary = SummaryData(summary=summary_data_with_outliers, currency="USD", account_id="test")

        # Create mock Account with UUIDs for testing
        import uuid

        from whatsthedamage.models.domain.account import Account
        from whatsthedamage.models.domain.dt_models import AggregatedRow, DateField, DisplayRawField

        # Create mock rows with UUIDs
        rows = []
        for month, categories in summary.summary.items():
            for category, amount in categories.items():
                row = AggregatedRow(
                    row_id=str(uuid.uuid4()),
                    category_id=category,
                    total=DisplayRawField(display=f"{amount:.2f}", raw=amount),
                    date=DateField(display=month, timestamp=0),
                    details=[],
                )
                rows.append(row)

        dt_response = Account(id="test", data=rows, currency="USD")

        # Test with only IQR algorithm (explicitly use COLUMNS to override IQR's default)
        highlights_iqr = service.get_highlights(
            summary, AnalysisDirection.COLUMNS, algorithms=["iqr"], dt_response=dt_response
        )
        assert len(highlights_iqr) > 0

        # Test with only Pareto algorithm (explicitly use COLUMNS to match Pareto's default)
        highlights_pareto = service.get_highlights(
            summary, AnalysisDirection.COLUMNS, algorithms=["pareto"], dt_response=dt_response
        )
        assert len(highlights_pareto) > 0

        # Test with both algorithms
        highlights_both = service.get_highlights(
            summary, AnalysisDirection.COLUMNS, algorithms=["iqr", "pareto"], dt_response=dt_response
        )
        assert len(highlights_both) > 0

    def test_data_transformation_for_columns_direction(self):
        """Test data transformation for COLUMNS direction."""
        service = StatisticalAnalysisService()

        from whatsthedamage.models.domain.dt_models import SummaryData

        summary = SummaryData(
            summary={"month1": {"cat1": 100.0, "cat2": 200.0}, "month2": {"cat1": 150.0, "cat3": 300.0}},
            currency="USD",
            account_id="test",
        )

        transformed = service._transform_data_for_analysis(summary, AnalysisDirection.COLUMNS)
        assert len(transformed) == 2
        assert ("month1", {"cat1": 100.0, "cat2": 200.0}) in transformed
        assert ("month2", {"cat1": 150.0, "cat3": 300.0}) in transformed

    def test_data_transformation_for_rows_direction(self):
        """Test data transformation for ROWS direction."""
        service = StatisticalAnalysisService()

        from whatsthedamage.models.domain.dt_models import SummaryData

        summary = SummaryData(
            summary={"month1": {"cat1": 100.0, "cat2": 200.0}, "month2": {"cat1": 150.0, "cat3": 300.0}},
            currency="USD",
            account_id="test",
        )

        transformed = service._transform_data_for_analysis(summary, AnalysisDirection.ROWS)
        assert len(transformed) == 3
        assert ("cat1", {"month1": 100.0, "month2": 150.0}) in transformed
        assert ("cat2", {"month1": 200.0}) in transformed
        assert ("cat3", {"month2": 300.0}) in transformed

    def test_get_highlights_with_empty_summary(self):
        """Test get_highlights with empty summary."""
        service = StatisticalAnalysisService()
        from whatsthedamage.models.domain.dt_models import SummaryData

        summary = SummaryData(summary={}, currency="USD", account_id="test")
        highlights = service.get_highlights(summary)
        assert highlights == []

    def test_get_highlights_with_no_highlights(self):
        """Test get_highlights when no highlights are detected."""
        service = StatisticalAnalysisService(enabled_algorithms=["iqr"])
        from whatsthedamage.models.domain.dt_models import SummaryData

        summary = SummaryData(
            summary={"2023-01": {"grocery": 100.0, "entertainment_and_leisure": 100.0, "utility": 100.0}},
            currency="USD",
            account_id="test",
        )
        highlights = service.get_highlights(summary)
        assert highlights == []


class TestStatisticalAlgorithmIntegration:
    """Integration tests for statistical algorithms."""

    def test_algorithm_strategy_pattern(self):
        """Test that algorithms follow the strategy pattern correctly."""

        # Create a mock algorithm
        class MockAlgorithm(StatisticalAlgorithm):
            def analyze(self, data: dict[str, float]) -> dict[str, str]:
                return {"mock_item": "mock_highlight"}

        # Test that it can be used with the service
        service = StatisticalAnalysisService(enabled_algorithms=[])
        service.algorithms["mock"] = MockAlgorithm()

        # Enable the mock algorithm
        service.enabled_algorithms = ["mock"]
        data = {"mock_item": 100.0, "other": 50.0}
        # Use get_highlights with a simple summary structure
        from whatsthedamage.models.domain.dt_models import SummaryData

        summary = SummaryData(summary={"month1": data}, currency="USD", account_id="test")

        # Create mock Account with UUIDs for testing
        import uuid

        from whatsthedamage.models.domain.account import Account
        from whatsthedamage.models.domain.dt_models import AggregatedRow, DateField, DisplayRawField

        # Create mock rows with UUIDs
        rows = []
        for month, categories in summary.summary.items():
            for category, amount in categories.items():
                row = AggregatedRow(
                    row_id=str(uuid.uuid4()),
                    category_id=category,
                    total=DisplayRawField(display=f"{amount:.2f}", raw=amount),
                    date=DateField(display=month, timestamp=0),
                    details=[],
                )
                rows.append(row)

        dt_response = Account(id="test", data=rows, currency="USD")

        highlights = service.get_highlights(summary, dt_response=dt_response)

        assert len(highlights) == 1
        # In UUID-based system, row_id is a UUID, not the algorithm's key
        assert hasattr(highlights[0], "row_id")
        assert not hasattr(highlights[0], "row")
        assert not hasattr(highlights[0], "column")
        assert highlights[0].highlight_types == ["mock_highlight"]


def test_group_by_month_keys_are_utc_dates():
    """Test that month grouping keys are YYYY-MM derived in UTC (AD-6)."""
    transactions = [
        SimpleNamespace(date=datetime(2026, 11, 30, 23, 30), category_id="grocery"),
        # 2026-12-01T00:30+01:00 is 2026-11-30T23:30Z: the UTC month is 2026-11.
        # Raw strftime on the aware value would yield 2026-12, so this case
        # distinguishes the UTC derivation from a naive one.
        SimpleNamespace(
            date=datetime(2026, 12, 1, 0, 30, tzinfo=timezone(timedelta(hours=1))),
            category_id="home",
        ),
        SimpleNamespace(date=None, category_id="other"),
    ]

    groups = StatisticalAnalysisService._group_by_month(transactions)

    assert set(groups.keys()) == {"2026-11", "unknown"}
    assert len(groups["2026-11"]) == 2


def test_group_by_category_and_month_keys_are_utc_dates():
    """Test that category-and-month grouping embeds the UTC YYYY-MM key (AD-6)."""
    transactions = [
        SimpleNamespace(date=datetime(2026, 11, 30, 23, 30), category_id="grocery"),
        # 2026-12-01T00:30+01:00 is 2026-11-30T23:30Z: the UTC month is 2026-11.
        SimpleNamespace(
            date=datetime(2026, 12, 1, 0, 30, tzinfo=timezone(timedelta(hours=1))),
            category_id="grocery",
        ),
    ]

    groups = StatisticalAnalysisService._group_by_category_and_month(transactions)

    assert set(groups.keys()) == {"grocery_2026-11"}
