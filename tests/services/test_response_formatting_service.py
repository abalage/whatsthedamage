"""Tests for ResponseFormattingService.

Comprehensive test suite using parametrized tests for maintainability.
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pandas as pd
import pytest
from flask import Flask

from tests.utils.drilldown_test_data_builder import DrilldownTestDataBuilder
from whatsthedamage.models.api.common import ProcessingMetadata
from whatsthedamage.models.api.requests import ProcessingRequest
from whatsthedamage.models.common.display_fields import DateField, DisplayRawField
from whatsthedamage.models.domain.dt_models import (
    AggregatedRow,
    CellHighlight,
    ProcessingResponse,
    StatisticalMetadata,
    TransactionDetail,
)
from whatsthedamage.services.response_formatting_service import ResponseFormattingService


@pytest.fixture
def service():
    """Create a ResponseFormattingService instance for testing."""
    return ResponseFormattingService()


@pytest.fixture
def single_month_data():
    """Single month data for testing."""
    return {"Total": {"Grocery": 150.5, "Utilities": 80.0}}


class TestFormatAsHtmlTable:
    """Test suite for HTML table formatting."""

    def test_format_html_table(self, service, single_month_data):
        """Test HTML formatting with default settings."""
        html = service.format_as_html_table(single_month_data)
        assert "150.5" in html
        assert "<table" in html and "<thead>" in html

    @pytest.mark.parametrize(
        "data,categories",
        [
            ({"Total": {}}, []),
            ({"Total": {"A": 10.0}}, ["A"]),
            ({"Total": {"Zebra": 10.0, "Apple": 20.0, "Monkey": 15.0}}, ["Apple", "Monkey", "Zebra"]),
        ],
    )
    def test_category_handling(self, service, data, categories):
        """Test category sorting and presence in HTML."""
        html = service.format_as_html_table(data, "EUR")
        for cat in categories:
            assert cat in html
        # Verify alphabetical sorting
        if len(categories) > 1:
            positions = [html.find(cat) for cat in categories]
            assert positions == sorted(positions)

    def test_nan_handling(self, service):
        """Test that NaN values are replaced with 0."""
        data = {"Month1": {"Cat1": float("nan"), "Cat2": 50.0}}
        html = service.format_as_html_table(data)
        assert "0.0" in html

    def test_nowrap_option(self, service, single_month_data):
        """Test nowrap option affects pandas settings."""
        service.format_as_html_table(single_month_data, nowrap=True)
        assert pd.get_option("display.expand_frame_repr") is False


class TestFormatAsCsv:
    """Test suite for CSV formatting."""

    @pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
    def test_delimiters(self, service, single_month_data, delimiter):
        """Test CSV formatting with different delimiters."""
        csv = service.format_as_csv(single_month_data, delimiter=delimiter)
        assert delimiter in csv

    def test_currency_in_csv(self, service, single_month_data):
        """Test formatting in CSV output."""
        csv = service.format_as_csv(single_month_data)
        assert "150.5" in csv

    def test_csv_structure(self, service, single_month_data):
        """Test CSV contains expected headers and data."""
        csv = service.format_as_csv(single_month_data)
        assert "Total" in csv
        assert "Grocery" in csv
        assert "Utilities" in csv


class TestFormatAsJson:
    """Test suite for JSON formatting."""

    @pytest.mark.parametrize(
        "data,expected_keys",
        [
            ({"grocery": 150.5}, ["grocery"]),
            ({}, []),
            ({"a": 1, "b": 2}, ["a", "b"]),
        ],
    )
    def test_json_structure(self, service, data, expected_keys):
        """Test JSON formatting with various data structures."""
        json_str = service.format_as_json(data)
        parsed = json.loads(json_str)
        assert list(parsed.keys()) == expected_keys

    @pytest.mark.parametrize(
        "pretty,has_newlines",
        [
            (True, True),
            (False, False),
        ],
    )
    def test_pretty_print(self, service, pretty, has_newlines):
        """Test pretty print option."""
        json_str = service.format_as_json({"key": "value"}, pretty=pretty)
        assert ("\n" in json_str and "  " in json_str) == has_newlines

    @pytest.mark.parametrize(
        "data",
        [
            {"key": None},
            {"nested": {"key": "value"}},
            {"list": [1, 2, 3]},
            {"unicode": "Árvíztűrő tükörfúrógép"},
        ],
    )
    def test_complex_data_types(self, service, data):
        """Test JSON with complex data types."""
        json_str = service.format_as_json(data)
        assert json.loads(json_str) == data


class TestIntegration:
    """Integration tests for end-to-end scenarios."""

    def test_multiple_formats_consistency(self, service, single_month_data):
        """Test data consistency across formats."""
        html = service.format_as_html_table(single_month_data)
        csv = service.format_as_csv(single_month_data)

        for cat in ["Grocery", "Utilities"]:
            assert cat in html and cat in csv
        assert "150.5" in html and "150.5" in csv


class TestFormatForOutput:
    """Test suite for the comprehensive format_for_output method."""

    def test_html_output_format(self, service, single_month_data):
        """Test format_for_output with HTML format."""
        result = service.format_for_output(single_month_data, output_format="html")
        assert "<table" in result
        assert "150.5" in result

    def test_csv_file_output(self, service, single_month_data, tmp_path):
        """Test format_for_output with file output."""
        output_file = tmp_path / "test.csv"
        result = service.format_for_output(single_month_data, output_file=str(output_file))
        assert output_file.exists()
        content = output_file.read_text()
        assert "Grocery" in content
        assert result == content

    def test_string_output_default(self, service, single_month_data):
        """Test format_for_output with default string output."""
        result = service.format_for_output(single_month_data)
        assert "Grocery" in result
        assert "150.5" in result


@pytest.fixture
def dt_account():
    """Single Account with aggregated rows for testing."""
    return DrilldownTestDataBuilder.create_datatables_response(
        account_number="1234567812345678", categories=["Grocery"]
    )


@pytest.fixture
def dt_responses(dt_account):
    """Dict mapping a single account ID to its Account."""
    return {dt_account.id: dt_account}


@pytest.fixture
def multi_responses():
    """Dict mapping two account IDs to their Account objects."""
    return {
        "1111111111111111": DrilldownTestDataBuilder.create_datatables_response(account_number="1111111111111111"),
        "2222222222222222": DrilldownTestDataBuilder.create_datatables_response(account_number="2222222222222222"),
    }


def make_processing_response(account, result_id="res-1", highlights=None):
    """Create a ProcessingResponse wrapping the given account."""
    return ProcessingResponse(
        result_id=result_id,
        data={account.id: account},
        metadata=ProcessingMetadata(
            row_count=len(account.data), processing_time=0.5, ml_enabled=False, result_id=result_id
        ),
        statistical_metadata=StatisticalMetadata(highlights=highlights or []),
    )


class TestFormatAccountId:
    """Test suite for account ID formatting."""

    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("", ""),
            ("12345678", "12345678"),
            ("12345", "12345"),
            ("1234567890123456", "12345678-90123456"),
            ("123456781234567890", "12345678-12345678-90"),
        ],
    )
    def test_format_account_id(self, service, raw, expected):
        """Test dashes are inserted every 8 digits."""
        assert service.format_account_id(raw) == expected


class TestFormatAsString:
    """Test suite for plain string formatting."""

    def test_string_output(self, service, single_month_data):
        """Test basic string output contains data."""
        result = service.format_as_string(single_month_data)
        assert "Grocery" in result
        assert "150.5" in result

    def test_nowrap_option(self, service, single_month_data):
        """Test nowrap option affects pandas settings."""
        service.format_as_string(single_month_data, nowrap=True)
        assert pd.get_option("display.expand_frame_repr") is False

    def test_nan_replaced_with_zero(self, service):
        """Test that NaN values are replaced with 0 in string output."""
        data = {"Month1": {"Cat1": float("nan"), "Cat2": 50.0}}
        result = service.format_as_string(data)
        assert "0.0" in result


class TestSelectAccountValidation:
    """Test suite for account selection and validation."""

    def test_empty_responses_raise_value_error(self, service):
        """Test that empty responses raise ValueError."""
        with pytest.raises(ValueError, match="No account data available."):
            service.format_datatables_as_string({})

    def test_multiple_accounts_without_id_raise_value_error(self, service, multi_responses):
        """Test that multiple accounts without account_id raise ValueError."""
        with pytest.raises(ValueError, match="Multiple accounts found"):
            service.format_datatables_as_string(multi_responses)

    def test_multiple_accounts_error_lists_available(self, service, multi_responses):
        """Test the error message lists available account IDs."""
        with pytest.raises(ValueError, match="Available accounts: 1111111111111111, 2222222222222222"):
            service.format_datatables_as_string(multi_responses)

    def test_unknown_account_id_raise_value_error(self, service, dt_responses):
        """Test that unknown account_id raises ValueError."""
        with pytest.raises(ValueError, match="not found in responses"):
            service.format_datatables_as_string(dt_responses, account_id="9999")


class TestFormatDatatablesAsHtmlTable:
    """Test suite for formatting Account as HTML table."""

    def test_single_account_auto_selected(self, service, dt_responses):
        """Test single account is formatted without explicit account_id."""
        html = service.format_datatables_as_html_table(dt_responses)
        assert "<table" in html
        assert "Grocery" in html

    def test_explicit_account_id(self, service, dt_responses, dt_account):
        """Test formatting with an explicit account_id."""
        html = service.format_datatables_as_html_table(dt_responses, account_id=dt_account.id)
        assert "Grocery" in html

    def test_calculated_rows_included(self, service, dt_responses, dt_account):
        """Test calculated rows (e.g. Balance) are included in HTML output."""
        dt_account.data.append(DrilldownTestDataBuilder.create_aggregated_row(category="Balance", is_calculated=True))
        html = service.format_datatables_as_html_table(dt_responses)
        assert "Balance" in html

    def test_nowrap_option(self, service, dt_responses):
        """Test nowrap option affects pandas settings."""
        service.format_datatables_as_html_table(dt_responses, nowrap=True)
        assert pd.get_option("display.expand_frame_repr") is False


class TestFormatDatatablesAsCsv:
    """Test suite for formatting Account as CSV."""

    def test_single_account_excludes_calculated_rows(self, service, dt_responses, dt_account):
        """Test calculated rows are excluded from CSV output."""
        dt_account.data.append(DrilldownTestDataBuilder.create_aggregated_row(category="Balance", is_calculated=True))
        csv = service.format_datatables_as_csv(dt_responses)
        assert "Grocery" in csv
        assert "Balance" not in csv

    def test_custom_delimiter(self, service, dt_responses):
        """Test custom delimiter is used in CSV output."""
        csv = service.format_datatables_as_csv(dt_responses, delimiter=";")
        assert ";" in csv


class TestFormatDatatablesAsString:
    """Test suite for formatting Account as plain string."""

    def test_single_account_includes_calculated_rows(self, service, dt_responses, dt_account):
        """Test calculated rows are included in string output."""
        dt_account.data.append(DrilldownTestDataBuilder.create_aggregated_row(category="Balance", is_calculated=True))
        result = service.format_datatables_as_string(dt_responses)
        assert "Grocery" in result
        assert "Balance" in result

    def test_nowrap_option(self, service, dt_responses):
        """Test nowrap option affects pandas settings."""
        service.format_datatables_as_string(dt_responses, nowrap=True)
        assert pd.get_option("display.expand_frame_repr") is False


class TestFormatDatatablesForOutput:
    """Test suite for formatting Account for various output types."""

    def test_html_output_format(self, service, dt_responses):
        """Test HTML output format."""
        result = service.format_datatables_for_output(dt_responses, output_format="html")
        assert "<table" in result
        assert "Grocery" in result

    def test_csv_file_output(self, service, dt_responses, tmp_path):
        """Test CSV file output writes the file and returns CSV content."""
        output_file = tmp_path / "test.csv"
        result = service.format_datatables_for_output(dt_responses, output_file=str(output_file))
        assert output_file.exists()
        assert "Grocery" in result
        assert result == output_file.read_text()

    def test_default_string_output(self, service, dt_responses):
        """Test default string output."""
        result = service.format_datatables_for_output(dt_responses)
        assert "Grocery" in result

    def test_multiple_accounts_raise_without_id(self, service, multi_responses):
        """Test multiple accounts without account_id raise ValueError."""
        with pytest.raises(ValueError, match="Multiple accounts found"):
            service.format_datatables_for_output(multi_responses)


class TestFormatAllAccountsForOutput:
    """Test suite for formatting all accounts for output."""

    def test_empty_responses_return_empty_string(self, service):
        """Test empty responses produce an empty string."""
        assert service.format_all_accounts_for_output({}) == ""

    def test_single_account_no_header(self, service, dt_responses):
        """Test single account output has no account header."""
        result = service.format_all_accounts_for_output(dt_responses)
        assert "Grocery" in result
        assert "Account:" not in result

    def test_multiple_accounts_with_headers(self, service, multi_responses):
        """Test multiple accounts get headers with formatted IDs in sorted order."""
        result = service.format_all_accounts_for_output(multi_responses)
        assert "Account: 11111111-11111111" in result
        assert "Account: 22222222-22222222" in result
        assert "=" * 60 in result
        assert result.index("11111111-11111111") < result.index("22222222-22222222")

    def test_output_file_written_once(self, service, multi_responses, tmp_path):
        """Test the combined result is written to the output file."""
        output_file = tmp_path / "all.txt"
        result = service.format_all_accounts_for_output(multi_responses, output_file=str(output_file))
        assert output_file.exists()
        assert output_file.read_text() == result

    def test_html_format_multiple_accounts(self, service, multi_responses):
        """Test HTML output contains one table per account."""
        result = service.format_all_accounts_for_output(multi_responses, output_format="html")
        assert result.count("<table") == 2


class TestPrepareAccountsForTemplate:
    """Test suite for preparing accounts for Jinja2 template rendering."""

    def test_single_account_without_highlights(self, service, dt_responses, dt_account):
        """Test structure for a single account without highlights."""
        result = service.prepare_accounts_for_template(dt_responses, StatisticalMetadata(highlights=[]))
        assert result["has_multiple_accounts"] is False
        assert result["highlights"] == {}
        assert len(result["accounts"]) == 1
        account = result["accounts"][0]
        assert account["id"] == dt_account.id
        assert account["formatted_id"] == "12345678-12345678"
        assert account["currency"] == dt_account.currency
        assert account["dt_response"] is dt_account
        assert account["highlights"] == {}

    def test_multiple_accounts_flag(self, service, multi_responses):
        """Test the multi-account flag and sorted order."""
        result = service.prepare_accounts_for_template(multi_responses, StatisticalMetadata(highlights=[]))
        assert result["has_multiple_accounts"] is True
        assert [account["id"] for account in result["accounts"]] == ["1111111111111111", "2222222222222222"]

    def test_highlights_filtered_per_account(self, service, dt_responses, dt_account):
        """Test highlights are filtered to row IDs existing in each account."""
        existing_row_id = dt_account.data[0].row_id
        metadata = StatisticalMetadata(
            highlights=[
                CellHighlight(row_id=existing_row_id, highlight_types=["outlier"]),
                CellHighlight(row_id="nonexistent-row", highlight_types=["pareto"]),
            ]
        )
        result = service.prepare_accounts_for_template(dt_responses, metadata)
        account = result["accounts"][0]
        assert account["highlights"] == {existing_row_id: ["outlier"]}
        assert result["highlights"] == {
            existing_row_id: ["outlier"],
            "nonexistent-row": ["pareto"],
        }

    def test_highlights_for_same_row_id_combined(self, service, dt_responses, dt_account):
        """Test highlight types for the same row ID are combined."""
        row_id = dt_account.data[0].row_id
        metadata = StatisticalMetadata(
            highlights=[
                CellHighlight(row_id=row_id, highlight_types=["outlier"]),
                CellHighlight(row_id=row_id, highlight_types=["pareto"]),
            ]
        )
        result = service.prepare_accounts_for_template(dt_responses, metadata)
        assert result["highlights"] == {row_id: ["outlier", "pareto"]}


class TestBuildApiDetailedResponse:
    """Test suite for building API detailed responses."""

    def test_aggregates_rows_sorted_by_account_id(self, service, multi_responses):
        """Test rows from all accounts are combined in account ID order."""
        params = ProcessingRequest()
        response = service.build_api_detailed_response(multi_responses, {"row_count": 6}, params, 1.5, "res-1")
        expected = multi_responses["1111111111111111"].data + multi_responses["2222222222222222"].data
        assert response.data == expected
        assert response.metadata.row_count == 6
        assert response.metadata.processing_time == 1.5
        assert response.metadata.ml_enabled is False
        assert response.metadata.result_id == "res-1"

    def test_processing_metadata_object(self, service, dt_responses):
        """Test ProcessingMetadata objects are accepted for metadata."""
        metadata = ProcessingMetadata(row_count=7, processing_time=2.0, ml_enabled=True, result_id="res-2")
        params = ProcessingRequest(ml_enabled=True)
        response = service.build_api_detailed_response(dt_responses, metadata, params, 2.0, "res-2")
        assert response.metadata.row_count == 7
        assert response.metadata.ml_enabled is True

    def test_dict_metadata_missing_row_count_defaults_to_zero(self, service, dt_responses):
        """Test dict metadata without row_count defaults to 0."""
        params = ProcessingRequest()
        response = service.build_api_detailed_response(dt_responses, {}, params, 0.1, "res-3")
        assert response.metadata.row_count == 0

    @pytest.mark.parametrize(
        "start_date,end_date,expected",
        [
            (None, None, None),
            ("2024.01.01", None, {"start": "2024.01.01"}),
            (None, "2024.12.31", {"end": "2024.12.31"}),
            ("2024.01.01", "2024.12.31", {"start": "2024.01.01", "end": "2024.12.31"}),
        ],
    )
    def test_date_range(self, service, dt_responses, start_date, end_date, expected):
        """Test date range is built from request parameters."""
        params = ProcessingRequest(start_date=start_date, end_date=end_date)
        response = service.build_api_detailed_response(dt_responses, {"row_count": 1}, params, 0.1, "res-4")
        assert response.metadata.date_range == expected


class TestFormatProcessingResponseForFrontend:
    """Test suite for formatting cached results for the frontend."""

    def test_none_raises_value_error(self, service):
        """Test that a None cached result raises ValueError."""
        with pytest.raises(ValueError, match="Result data not found or expired."):
            service.format_processing_response_for_frontend(None)

    def test_empty_data_returns_empty_accounts(self, service):
        """Test an empty data dict yields an empty accounts list."""
        cached = ProcessingResponse(
            result_id="res-1",
            data={},
            metadata=ProcessingMetadata(row_count=0, processing_time=0.1, ml_enabled=False, result_id="res-1"),
            statistical_metadata=StatisticalMetadata(highlights=[]),
        )
        result = service.format_processing_response_for_frontend(cached)
        assert result.result_id == "res-1"
        assert result.accounts == []
        assert result.highlights == {}
        assert result.drilldown_urls_by_account == {}

    def test_single_account_with_fallback_drilldown_urls(self, service, dt_account):
        """Test fallback drilldown URLs are generated without a Flask service."""
        cached = make_processing_response(dt_account)
        result = service.format_processing_response_for_frontend(cached)
        assert result.result_id == "res-1"
        assert result.accounts == [dt_account]
        urls = result.drilldown_urls_by_account[dt_account.id]
        assert set(urls.month_urls) == {"1704067200", "1706745600"}
        assert urls.month_urls["1704067200"].month_url == (
            f"/results/res-1/accounts/{dt_account.id}/months/1704067200/categories"
        )

    def test_highlights_from_statistical_metadata(self, service, dt_account):
        """Test highlights are extracted from the statistical metadata."""
        row_id = dt_account.data[0].row_id
        cached = make_processing_response(
            dt_account, highlights=[CellHighlight(row_id=row_id, highlight_types=["outlier"])]
        )
        result = service.format_processing_response_for_frontend(cached)
        assert result.highlights == {row_id: ["outlier"]}

    def test_result_without_statistical_metadata_has_no_highlights(self, service):
        """Test a cached result lacking statistical metadata yields empty highlights."""
        cached = SimpleNamespace(result_id="res-1", data={})
        result = service.format_processing_response_for_frontend(cached)
        assert result.highlights == {}
        assert result.accounts == []

    def test_drilldown_service_registered_in_flask_app(self, service, dt_account):
        """Test drilldown URLs come from the registered service when available."""
        app = Flask(__name__)
        drilldown_service = MagicMock()
        drilldown_service.generate_drilldown_urls.return_value = {
            "category_urls": {"grocery": {"category_url": "/cat-url", "category_id": "grocery"}},
            "month_urls": {"1704067200": {"month_url": "/month-url", "month_id": "1704067200"}},
            "cell_urls": {"row-1": {"cell_url": "/cell-url", "category_id": "grocery", "month_id": "1704067200"}},
        }
        app.extensions["drilldown_response_service"] = drilldown_service
        cached = make_processing_response(dt_account)
        with app.app_context():
            result = service.format_processing_response_for_frontend(cached)
        drilldown_service.generate_drilldown_urls.assert_called_once_with("res-1", dt_account.id, dt_account)
        urls = result.drilldown_urls_by_account[dt_account.id]
        assert urls.category_urls["grocery"].category_url == "/cat-url"
        assert urls.month_urls["1704067200"].month_url == "/month-url"
        assert urls.cell_urls["row-1"].cell_url == "/cell-url"

    def test_flask_app_without_drilldown_service_uses_fallback(self, service, dt_account):
        """Test fallback URLs are used inside an app lacking the drilldown service."""
        app = Flask(__name__)
        cached = make_processing_response(dt_account)
        with app.app_context():
            result = service.format_processing_response_for_frontend(cached)
        urls = result.drilldown_urls_by_account[dt_account.id]
        assert set(urls.month_urls) == {"1704067200", "1706745600"}


class TestConvertAggregatedRowsToFrontend:
    """Test suite for converting aggregated rows to frontend dicts."""

    def _make_row_with_details(self):
        """Create an AggregatedRow with a fully populated transaction detail."""
        detail = TransactionDetail(
            row_id="d1",
            date=DateField(display="2024-01-15", timestamp=1705276800),
            amount=DisplayRawField(display="-12,500.00", raw=-12500.0),
            merchant="TESCO",
            currency="HUF",
            type="purchase",
            confidence=0.9,
            notice="memo",
        )
        return AggregatedRow(
            row_id="r-1",
            category_id="Grocery",
            total=DisplayRawField(display="100.00", raw=100.0),
            date=DateField(display="January 2024", timestamp=1704067200),
            details=[detail],
        )

    def test_row_with_details(self, service):
        """Test fully populated rows and details are converted."""
        result = service._convert_aggregated_rows_to_frontend([self._make_row_with_details()])
        assert len(result) == 1
        row = result[0]
        assert row["category_id"] == "Grocery"
        assert row["row_id"] == "r-1"
        assert row["date"] == {"display": "January 2024", "timestamp": 1704067200}
        assert row["total"] == {"display": "100.00", "raw": 100.0}
        detail = row["details"][0]
        assert detail["date"]["display"] == "2024-01-15"
        assert detail["amount"]["display"] == "-12,500.00"
        assert detail["merchant"] == "TESCO"
        assert detail["currency"] == "HUF"
        assert detail["type"] == "purchase"
        assert detail["confidence"] == 0.9
        assert detail["notice"] == "memo"
        assert detail["row_id"] == "d1"

    def test_row_with_empty_details(self, service):
        """Test rows with empty details produce an empty details list."""
        row = self._make_row_with_details()
        row.details = []
        result = service._convert_aggregated_rows_to_frontend([row])
        assert result[0]["details"] == []

    def test_row_without_details_attribute(self, service):
        """Test rows lacking a details attribute produce an empty details list."""
        row = SimpleNamespace(
            category_id="Grocery",
            date=SimpleNamespace(display="January 2024", timestamp=1704067200),
            total=SimpleNamespace(display="100.00", raw=100.0),
            row_id="r-1",
        )
        result = service._convert_aggregated_rows_to_frontend([row])
        assert result[0]["details"] == []

    def test_detail_with_missing_optional_attributes(self, service):
        """Test details lacking optional attributes get default values."""
        row = SimpleNamespace(
            category_id="Grocery",
            date=SimpleNamespace(display="January 2024", timestamp=1704067200),
            total=SimpleNamespace(display="100.00", raw=100.0),
            row_id="r-1",
            details=[
                SimpleNamespace(
                    date=SimpleNamespace(display="2024-01-15"),
                    amount=SimpleNamespace(display="-1.00"),
                    merchant="TESCO",
                )
            ],
        )
        result = service._convert_aggregated_rows_to_frontend([row])
        detail = result[0]["details"][0]
        assert detail["currency"] == ""
        assert detail["type"] == ""
        assert detail["confidence"] is None
        assert detail["notice"] is None
        assert detail["row_id"] == ""


class TestGenerateDrilldownUrlsFallback:
    """Test suite for the fallback drilldown URL generation."""

    def test_all_url_types_generated(self, service):
        """Test category, month and cell URLs are generated with deduplication."""
        category_urls, month_urls, cell_urls = {}, {}, {}
        dt_response_data = [
            {"category": "grocery", "date": {"timestamp": 1704067200}, "row_id": "row-1"},
            {"category": "grocery", "date": {"timestamp": 1704067200}, "row_id": "row-2"},
            {"category": "", "date": {}, "row_id": ""},
        ]
        service._generate_drilldown_urls_fallback(
            "res-1", "acct-1", dt_response_data, category_urls, month_urls, cell_urls
        )
        assert set(category_urls) == {"grocery"}
        assert category_urls["grocery"].category_url == "/results/res-1/accounts/acct-1/categories/grocery/months"
        assert set(month_urls) == {"1704067200"}
        assert month_urls["1704067200"].month_url == "/results/res-1/accounts/acct-1/months/1704067200/categories"
        assert set(cell_urls) == {"row-1", "row-2"}
        assert cell_urls["row-1"].cell_url == (
            "/results/res-1/accounts/acct-1/categories/grocery/months/1704067200/transactions"
        )
        assert cell_urls["row-1"].category_id == "grocery"
        assert cell_urls["row-1"].month_id == "1704067200"
