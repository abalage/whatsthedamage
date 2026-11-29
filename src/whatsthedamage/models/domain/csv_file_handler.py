"""CSV file handler that reads and writes CSV files with header mapping."""

import csv
from collections.abc import Sequence

from whatsthedamage.models.domain.csv_row import CsvRow
from whatsthedamage.utils.logging import get_logger

logger = get_logger(__name__)


class CsvFileHandler:
    """Handle reading and writing of CSV files with optional column mapping."""

    def __init__(
        self,
        filename: str,
        dialect: str = "excel-tab",
        delimiter: str = "\t",
        mapping: dict[str, str] | None = None,
    ):
        """Initialize the CsvFileReader with the path to the CSV file, dialect, delimiter, and optional mapping.

        :param filename: The path to the CSV file to read.
        :param dialect: The dialect to use for the CSV reader.
        :param delimiter: The delimiter to use for the CSV reader.
        :param mapping: Dictionary to map CSV column names to different names.
        """
        if mapping is None:
            mapping = {}
        self._filename: str = filename
        self._dialect: str = dialect
        self._delimiter: str = delimiter
        self._headers: Sequence[str] = []  # List to store header names
        self._rows: list[CsvRow] = []  # List to store CsvRow objects
        self._mapping: dict[str, str] = mapping

    def read(self) -> None:
        """Read the CSV file and populate headers and rows.

        :return: None
        """
        try:
            logger.info(f"Reading CSV file: {self._filename}")
            with open(self._filename, mode="r", newline="", encoding="utf-8") as file:
                csvreader = csv.DictReader(file, dialect=self._dialect, delimiter=self._delimiter, restkey="leftover")
                if csvreader.fieldnames is None or all(fieldname is None for fieldname in csvreader.fieldnames):
                    error_msg = "CSV file is empty or missing headers."
                    logger.error(error_msg)
                    raise ValueError(error_msg)
                self._headers = csvreader.fieldnames  # Save the header
                self._rows = [CsvRow(row, self._mapping) for row in csvreader]
                if not self._rows:
                    error_msg = "CSV file is empty or missing headers."
                    logger.error(error_msg)
                    raise ValueError(error_msg)
                logger.info(f"Successfully read {len(self._rows)} rows from {self._filename}")
        except FileNotFoundError:
            error_msg = f"The file '{self._filename}' was not found."
            logger.error(error_msg)
            raise FileNotFoundError(error_msg)
        except Exception as e:
            error_msg = f"An error occurred while reading the CSV file: {e}"
            logger.error(error_msg)
            raise

    def get_headers(self) -> Sequence[str]:
        """Get the headers of the CSV file.

        :return: A list of header names.
        """
        return self._headers

    def get_rows(self) -> list[CsvRow]:
        """Get the rows of the CSV file as CsvRow objects.

        :return: A list of CsvRow objects.
        """
        return self._rows

    def write(self, filename: str, rows: list[CsvRow]) -> None:
        """Write the CsvRow objects into a CSV file.

        :param filename: The path to the CSV file to write.
        :param rows: A list of CsvRow objects to write to the file.
        :return: None
        """
        if not rows:
            raise ValueError("No rows to write to the CSV file.")

        headers = list(self._mapping.keys())

        try:
            logger.info(f"Writing {len(rows)} rows to CSV file: {filename}")
            with open(filename, mode="w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=headers, dialect=self._dialect, delimiter=self._delimiter)
                writer.writeheader()
                for row in rows:
                    # Only write fields that are in the mapping to avoid extra fields like confidence
                    row_data = {key: getattr(row, key, None) for key in headers}
                    writer.writerow(row_data)
            logger.info(f"Successfully wrote {len(rows)} rows to {filename}")
        except Exception as e:
            error_msg = f"An error occurred while writing to the CSV file: {e}"
            logger.error(error_msg)
            raise
