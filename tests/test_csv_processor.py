"""Tests for CSVProcessor."""

from unittest.mock import patch

import pytest

from whatsthedamage.models.domain.csv_processor import CSVProcessor


@pytest.fixture
def csv_file(tmp_path):
    """Write a small two-row CSV file and return its path."""
    path = tmp_path / "transactions.csv"
    path.write_text("date,amount\n2023-01-01,100.0\n2023-01-02,-50.5\n", encoding="utf-8")
    return str(path)


class TestCSVProcessorInit:
    """Tests for CSVProcessor construction."""

    def test_init_wires_context_args_and_processor(self, app_context):
        """Test that the processor exposes context, args and a RowsProcessor."""
        with patch("whatsthedamage.models.domain.csv_processor.RowsProcessor") as mock_rows:
            processor = CSVProcessor(app_context)

        assert processor.context is app_context
        assert processor.args is app_context.args
        assert processor.processor is mock_rows.return_value


class TestCSVProcessorProcess:
    """Tests for CSVProcessor.process."""

    def test_process_reads_csv_and_returns_accounts(self, app_context, csv_file):
        """Test that process reads the CSV and returns the processed account dict."""
        app_context.args.filename = csv_file
        expected = {"default_account": object()}
        with patch("whatsthedamage.models.domain.csv_processor.RowsProcessor") as mock_rows:
            mock_rows.return_value.process_rows.return_value = expected
            processor = CSVProcessor(app_context)
            result = processor.process()

        assert result is expected
        rows = mock_rows.return_value.process_rows.call_args[0][0]
        assert len(rows) == 2
        assert rows[0].amount == 100.0
        assert rows[1].amount == -50.5
        assert rows[0].date == "2023-01-01"

    def test_process_reraises_read_failures(self, app_context, tmp_path):
        """Test that CSV read failures are logged and re-raised."""
        app_context.args.filename = str(tmp_path / "missing.csv")
        with patch("whatsthedamage.models.domain.csv_processor.RowsProcessor"):
            processor = CSVProcessor(app_context)
            with pytest.raises(FileNotFoundError, match="missing.csv"):
                processor.process()
