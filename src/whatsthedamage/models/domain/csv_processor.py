"""CSV processor that reads, processes, and formats CSV transaction data."""

from whatsthedamage.config.config import AppContext
from whatsthedamage.models.domain.account import Account
from whatsthedamage.models.domain.csv_file_handler import CsvFileHandler
from whatsthedamage.models.domain.csv_row import CsvRow
from whatsthedamage.models.domain.rows_processor import RowsProcessor
from whatsthedamage.utils.logging import get_logger

logger = get_logger(__name__)


class CSVProcessor:
    """CSVProcessor encapsulates the processing of CSV files.

    It reads the CSV file, processes the rows using RowsProcessor, and formats the data for output.

    Attributes:
        config (AppConfig): The configuration object.
        args (AppArgs): The application arguments.
        processor (RowsProcessor): The RowsProcessor instance used to process the rows.
    """

    def __init__(self, context: AppContext) -> None:
        """Initializes the CSVProcessor with configuration and arguments.

        Args:
            context (AppContext): The application context containing configuration, csv_config, and arguments.
        """
        self.context = context
        self.args = context.args
        self.processor = RowsProcessor(self.context)
        self._rows: list[CsvRow] = []  # Cache for rows to avoid re-reading

    def process(self) -> dict[str, Account]:
        """Processes the CSV file and returns the Account structure for frontend (API v2).

        Only used for ML categorization.

        Returns:
            Dict[str, Account]: The account-compatible structure for frontend.
        """
        logger.info(f"Processing CSV file: {self.args.filename}")
        self._rows = self._read_csv_file()
        logger.debug(f"Read {len(self._rows)} rows from CSV file")
        result = self.processor.process_rows(self._rows)
        logger.info(f"Completed CSV processing with {len(result)} account responses")
        return result

    def _read_csv_file(self) -> list[CsvRow]:
        """Reads the CSV file and returns the rows.

        Returns:
            List[CsvRow]: The list of CsvRow objects.
        """
        logger.info(f"Reading CSV file: {self.args.filename}")
        try:
            csv_reader = CsvFileHandler(
                str(self.args.filename),
                str(self.context.csv_config.dialect),
                str(self.context.csv_config.delimiter),
                dict(self.context.csv_config.attribute_mapping),
            )
            csv_reader.read()
            rows = csv_reader.get_rows()
            logger.info(f"Successfully read {len(rows)} rows from CSV file")
            return rows
        except Exception as e:
            logger.error(f"Failed to read CSV file {self.args.filename}: {e}")
            raise
