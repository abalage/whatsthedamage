"""Domain/business models for transaction processing.

This package provides a clean organization of domain-specific models.
"""

# CSV data models
from whatsthedamage.models.domain.account import Account
from whatsthedamage.models.domain.csv_file_handler import CsvFileHandler
from whatsthedamage.models.domain.csv_processor import CSVProcessor
from whatsthedamage.models.domain.csv_row import CsvRow

# Aggregation models
from whatsthedamage.models.domain.dt_models import (
    AggregatedRow,
    CellHighlight,
    DetailedResponse,
    DetailRow,  # Alias to TransactionDetail
    ProcessingResponse,
    StatisticalMetadata,
    SummaryData,
    TransactionDetail,
)

# Resolve forward references for Account model
Account.model_rebuild()

# Builder
# Calculators
from whatsthedamage.models.domain.dt_calculators import (
    create_balance_rows,
    create_cost_of_living_rows,
    create_total_spendings,
)
from whatsthedamage.models.domain.dt_response_builder import AccountResponseBuilder
from whatsthedamage.models.domain.row_enrichment import RowEnrichment
from whatsthedamage.models.domain.row_enrichment_ml import RowEnrichmentML

# Processing
from whatsthedamage.models.domain.row_filter import RowFilter
from whatsthedamage.models.domain.rows_processor import RowsProcessor

# Statistics
from whatsthedamage.models.domain.statistical_algorithms import (
    IQROutlierDetection,
    ParetoAnalysis,
    StatisticalAlgorithm,
)

__all__ = [
    # Aggregation models
    "Account",
    # Builder
    "AccountResponseBuilder",
    "AggregatedRow",
    "CSVProcessor",
    "CellHighlight",
    "CsvFileHandler",
    # CSV data models
    "CsvRow",
    "DetailRow",
    "DetailedResponse",
    "IQROutlierDetection",
    "ParetoAnalysis",
    "ProcessingResponse",
    "RowEnrichment",
    "RowEnrichmentML",
    # Processing
    "RowFilter",
    "RowsProcessor",
    # Statistics
    "StatisticalAlgorithm",
    "StatisticalMetadata",
    "SummaryData",
    "TransactionDetail",
    # Calculators
    "create_balance_rows",
    "create_cost_of_living_rows",
    "create_total_spendings",
]
