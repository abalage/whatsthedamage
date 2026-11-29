"""Application configuration.

The configuration is coming from two directions:
1. arguments passed to the main method (AppArgs object)
2. read from a configuration file (AppConfig object).
"""

import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

import yaml
from pydantic import BaseModel, Field, ValidationError

from whatsthedamage.config import DEFAULT_CONFIG_PATH
from whatsthedamage.config.ml_config import MLConfig
from whatsthedamage.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class AppArgs:
    """Application arguments dataclass.

    Replaces the original TypedDict with a more flexible dataclass
    that supports methods and better IDE integration.
    """

    config: str
    filename: str
    category_id: str
    output_format: str
    nowrap: bool
    verbose: bool
    training_data: bool
    ml: bool
    log_level: str = "WARN"
    log_output: str = "stdout"
    log_format: str = "text"
    end_date: str | None = None
    filter: str | None = None
    output: str | None = None
    start_date: str | None = None
    csv_profile: str | None = None
    list_csv_profiles: bool = False


class CsvConfig(BaseModel):
    """CSV parsing configuration (dialect, delimiter, attribute mapping)."""

    if TYPE_CHECKING:
        # Narrow pydantic's Any-typed inherited fields so the dataclass_transform
        # synthesized __init__ carries no explicit Any (mypy disallow_any_explicit).
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    dialect: str = Field(default="excel-tab")
    delimiter: str = Field(default="\t")
    date_attribute_format: str = Field(default="%Y.%m.%d")
    attribute_mapping: dict[str, str] = Field(
        default_factory=lambda: {
            "date": "könyvelés dátuma",
            "type": "típus",
            "partner": "partner elnevezése",
            "amount": "összeg",
            "currency": "összeg devizaneme",
            "account": "könyvelési számla",
            "notice": "közlemény",
        }
    )


class CategoryDefinition(BaseModel):
    """Definition of a transaction category (id, name, patterns)."""

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    id: str
    default_name: str
    patterns: list[str]
    calculated: bool = False


AVAILABLE_CATEGORIES = [
    CategoryDefinition(id="balance", default_name="Balance", patterns=[], calculated=True),
    CategoryDefinition(id="clothes", default_name="Clothes", patterns=[]),
    CategoryDefinition(id="cost_of_living", default_name="Cost of Living", patterns=[], calculated=True),
    CategoryDefinition(id="deposit", default_name="Deposit", patterns=[]),
    CategoryDefinition(id="dining_out", default_name="Dining Out", patterns=[]),
    CategoryDefinition(
        id="electronics_digital_services", default_name="Electronics and Digital Services", patterns=[]
    ),
    CategoryDefinition(id="entertainment_and_leisure", default_name="Entertainment and Leisure", patterns=[]),
    CategoryDefinition(id="fee", default_name="Fee", patterns=[]),
    CategoryDefinition(id="grocery", default_name="Grocery", patterns=[]),
    CategoryDefinition(id="health", default_name="Health", patterns=[]),
    CategoryDefinition(id="home_maintenance", default_name="Home Maintenance", patterns=[]),
    CategoryDefinition(id="insurance", default_name="Insurance", patterns=[]),
    CategoryDefinition(id="interest", default_name="Interest", patterns=[]),
    CategoryDefinition(id="loan", default_name="Loan", patterns=[]),
    CategoryDefinition(id="other", default_name="Other", patterns=[]),
    CategoryDefinition(id="payment", default_name="Payment", patterns=[]),
    CategoryDefinition(id="refund", default_name="Refund", patterns=[]),
    CategoryDefinition(id="total_spendings", default_name="Total Spendings", patterns=[], calculated=True),
    CategoryDefinition(id="transfer", default_name="Transfer", patterns=[]),
    CategoryDefinition(id="transportation", default_name="Transportation", patterns=[]),
    CategoryDefinition(id="utility", default_name="Utility", patterns=[]),
    CategoryDefinition(id="withdrawal", default_name="Withdrawal", patterns=[]),
]

# Default categories that constitute Cost of Living
# These are category IDs (lowercase, underscores)
COST_OF_LIVING_CATEGORY_IDS = ["grocery", "loan", "transportation", "utility", "payment", "fee", "health"]


class EnricherPatternSets(BaseModel):
    """Regex pattern sets used by the enricher for type and partner fields."""

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    type: dict[str, list[str]] = Field(default_factory=dict)
    partner: dict[str, list[str]] = Field(default_factory=dict)


class AppConfig(BaseModel):
    """Application configuration loaded from the YAML config file."""

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    enricher_pattern_sets: EnricherPatternSets
    text_cleaning: dict[str, object] | None = Field(default_factory=dict)
    enabled_statistical_algorithms: list[str] = Field(default_factory=lambda: ["iqr", "pareto"])
    cache_ttl: int = Field(default=1800)  # 30 minutes in seconds
    ml_config: MLConfig = Field(default_factory=MLConfig)  # ML configuration including confidence threshold


class AppContext:
    """AppContext encapsulates the application configuration, CSV configuration, and arguments.

    Attributes:
        config (AppConfig): The application configuration.
        csv_config (CsvConfig): The CSV parsing configuration (from profile or config file).
        args (AppArgs): The application arguments.
    """

    def __init__(self, config: AppConfig, args: AppArgs, csv_config: CsvConfig):
        """Initialize the application context with config, args, and CSV config."""
        self.config: AppConfig = config
        self.args: AppArgs = args
        self.csv_config: CsvConfig = csv_config


def load_config(config_path: str | None) -> AppConfig:
    """Load the application configuration from a YAML file.

    :param config_path: Path to the YAML configuration file.
    :return: An AppConfig object.
    """
    if not config_path or config_path == "":
        logger.info("No configuration file provided, loading default config from %s", DEFAULT_CONFIG_PATH)
        config_path = DEFAULT_CONFIG_PATH
    try:
        with open(config_path, "r", encoding="utf-8") as file:
            config_data = yaml.safe_load(file)
            config = AppConfig(**config_data)
        return config
    except yaml.YAMLError as e:
        logger.error(f"Configuration file '{config_path}' is not a valid YAML: {e}")
        sys.exit(1)
    except ValidationError as e:
        logger.error(f"Configuration validation error: {e}")
        sys.exit(1)
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    except FileNotFoundError:
        logger.error(f"Configuration file '{config_path}' not found")
        sys.exit(1)


def get_assignable_categories() -> list[CategoryDefinition]:
    """Get categories that can be assigned to a transaction.

    Excludes calculated categories (Balance, Cost of Living, Total
    Spendings), which are computed aggregates and never assigned to
    individual transactions.

    Returns:
        List of assignable CategoryDefinition objects.
    """
    return [cat for cat in AVAILABLE_CATEGORIES if not cat.calculated]


def get_category_by_id(category_id: str) -> CategoryDefinition | None:
    """Get CategoryDefinition by ID.

    Args:
        category_id: The category ID to look up (e.g., 'grocery', 'clothes')

    Returns:
        The CategoryDefinition object if found, None otherwise.
    """
    for cat in AVAILABLE_CATEGORIES:
        if cat.id == category_id:
            return cat
    return None


def get_category_display_name(category_id: str) -> str:
    """Get display name for a category ID.

    Returns the plain English default_name from CategoryDefinition.
    This is used by CLI and any backend code that needs to display category names.
    For frontend display, use category_id as translation key in frontend PO files.

    Args:
        category_id: The category ID to get display name for (e.g., 'grocery')

    Returns:
        The display name, or the category_id if not found.
    """
    category = get_category_by_id(category_id)
    if category:
        return category.default_name
    return category_id  # fallback to ID if not found


def get_category_id_from_name(category_name: str) -> str:
    """Get category ID from a display name.

    This function tries to find a matching category by comparing the input
    against both the default_name and id fields. It also handles common
    transformations like replacing spaces with underscores.

    Args:
        category_name: The display name or ID to look up (e.g., 'Grocery', 'grocery',
                      'Cost of Living', 'cost_of_living', 'Konyha')

    Returns:
        The category ID if found, otherwise returns the lowercased input
        with spaces replaced by underscores as a fallback.
    """
    # First, try exact match on id
    for cat in AVAILABLE_CATEGORIES:
        if cat.id == category_name:
            return cat.id

    # Then, try exact match on default_name
    for cat in AVAILABLE_CATEGORIES:
        if cat.default_name == category_name:
            return cat.id

    # Try case-insensitive match on id
    category_lower = category_name.lower()
    for cat in AVAILABLE_CATEGORIES:
        if cat.id == category_lower:
            return cat.id

    # Try case-insensitive match on default_name
    for cat in AVAILABLE_CATEGORIES:
        if cat.default_name.lower() == category_lower:
            return cat.id

    # Fallback: convert input to ID format (lowercase, underscores for spaces)
    # This handles ML predictions that use display names
    normalized = category_lower.replace(" ", "_")
    for cat in AVAILABLE_CATEGORIES:
        if cat.id == normalized:
            return cat.id

    # If still not found, return the normalized version
    # This could happen with translated names, but we'll use it as-is
    return normalized
