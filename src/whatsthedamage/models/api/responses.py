"""API v2 Response Data Transfer Objects.

These Pydantic models define the exact contract for each API endpoint response,
ensuring type safety and consistency between backend and frontend.

Each endpoint in api/v2/endpoints.py should return one of these models.

For new endpoints, consider using the ApiEnvelope<T> wrapper for standardized
response format with metadata and hypermedia links.
"""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from whatsthedamage.models.common.display_fields import DisplayRawField
from whatsthedamage.models.domain.account import Account
from whatsthedamage.models.domain.dt_models import TransactionDetail

# =============================================================================
# Standard Response Envelope (for new endpoints)
# =============================================================================

T = TypeVar("T")


class ApiEnvelope(BaseModel, Generic[T]):
    """Standard response envelope for API v2 endpoints.

    Provides a consistent structure for all API responses, enabling:

    - Standardized metadata (status, timestamp, request_id)
    - Hypermedia navigation (links)
    - Consistent error handling format
    - Type-safe data payload

    Recommended for new endpoints. Existing endpoints maintain their specific
    response formats for backward compatibility.

    Attributes:
        status (str): Operation status ('success' or 'error')
        data (T): The endpoint-specific response payload
        meta (Dict[str, Any]): Response metadata (timestamp, request_id, version, etc.)
        links (Dict[str, str]): Hypermedia navigation links (self, related resources)
        timestamp (datetime): Response generation timestamp in UTC

    Example usage::

        @v2_bp.route('/new-endpoint')
        def new_endpoint():
            payload = SomeDataModel(...)
            return ApiEnvelope[SomeDataModel](
                status='success',
                data=payload,
                meta={'request_id': '...', 'version': 'v2'},
                links={'self': '/api/v2/new-endpoint'}
            )
    """

    if TYPE_CHECKING:
        # Narrow pydantic's Any-typed inherited fields so the dataclass_transform
        # synthesized __init__ carries no explicit Any (mypy disallow_any_explicit).
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    status: str = Field(default="success", description="Response status: 'success' for 2xx, 'error' for 4xx/5xx")
    data: T = Field(description="Endpoint-specific response data payload")
    meta: dict[str, object] = Field(
        default_factory=dict, description="Response metadata including timestamp, request_id, version"
    )
    links: dict[str, str] = Field(
        default_factory=dict, description="Hypermedia links for navigation (self, related, etc.)"
    )
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="Response generation timestamp in UTC"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "success",
                "data": {"result_id": "...", "items": []},
                "meta": {"request_id": "req_abc123", "version": "v2", "api_version": "2.0"},
                "links": {"self": "/api/v2/new-endpoint", "doc": "/docs/api/v2/new-endpoint"},
                "timestamp": "2025-01-01T00:00:00Z",
            }
        }
    )


# =============================================================================
# Process Endpoint Response


# =============================================================================
# Results Endpoint Responses
# =============================================================================


class DrilldownUrlInfo(BaseModel):
    """URL information for drilldown navigation."""

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    category_url: str = Field(description="URL to view category details")
    category_id: str = Field(description="Category identifier")


class MonthUrlInfo(BaseModel):
    """URL information for month navigation."""

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    month_url: str = Field(description="URL to view month details")
    month_id: str = Field(description="Month identifier")


class CellUrlInfo(BaseModel):
    """URL information for cell navigation."""

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    cell_url: str = Field(description="URL to view cell/transaction details")
    category_id: str = Field(description="Category identifier for the cell")
    month_id: str = Field(description="Month identifier for the cell")


class DrilldownUrls(BaseModel):
    """All drilldown URLs for a single account."""

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    account_id: str | None = Field(default=None, description="Account identifier")
    category_urls: dict[str, DrilldownUrlInfo] = Field(
        default_factory=dict, description="Category drilldown URLs mapped by category ID"
    )
    month_urls: dict[str, MonthUrlInfo] = Field(
        default_factory=dict, description="Month drilldown URLs mapped by month ID"
    )
    cell_urls: dict[str, CellUrlInfo] = Field(default_factory=dict, description="Cell drilldown URLs mapped by row ID")


class ResultsApiResponse(BaseModel):
    """Response for GET /api/v2/results/<result_id> endpoint.

    Returns cached processing results with drilldown URLs for frontend rendering.

    Attributes:
        result_id: UUID of the cached processing result
        accounts: List of Account objects with processing data
        highlights: Statistical highlights mapped by row_id to highlight types
        drilldown_urls_by_account: Navigation URLs for drilldown views organized by account
    """

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    result_id: str = Field(description="Unique identifier for this processing result")
    accounts: list[Account] = Field(description="List of account data with processing results")
    highlights: dict[str, list[str]] = Field(
        default_factory=dict, description="Statistical highlights mapped by row_id to highlight types"
    )
    drilldown_urls_by_account: dict[str, DrilldownUrls] = Field(
        default_factory=dict, description="Drilldown navigation URLs organized by account ID"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "result_id": "550e8400-e29b-41d4-a716-446655440000",
                "accounts_data": {
                    "accounts": [{"id": "account_1", "name": "Primary Account", "dt_response": {"data": []}}],
                    "highlights": {"row_abc123": ["outlier", "pareto"]},
                },
                "drilldown_urls_by_account": {},
            }
        }
    )


# =============================================================================
# Drilldown Endpoint Responses
# =============================================================================


class MonthData(BaseModel):
    """Data for a single month in category months response.

    Frontend should use month_timestamp to format the month display name
    according to the current locale.
    """

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    month_timestamp: int = Field(description="Unix timestamp for the month")
    total: DisplayRawField = Field(description="Total amount with display and raw values")
    row_id: str = Field(description="Unique row identifier")
    cell_url: str = Field(description="URL for drilling down to cell details")


class CategoryMonthsApiResponse(BaseModel):
    """Response for GET /api/v2/results/<result_id>/accounts/<account_id>/categories/<category_id>/months endpoint.

    Returns month-by-month aggregation for a specific category.
    """

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    result_id: str = Field(description="Processing result identifier")
    account_id: str = Field(description="Account identifier")
    account_name: str = Field(description="Account display name")
    account_formatted_id: str = Field(description="Formatted account ID for display")
    account_currency: str = Field(description="Account currency code")
    category_id: str = Field(
        description=(
            "Category identifier (e.g., 'grocery'). Frontend should use /categories endpoint to get display name."
        )
    )
    data: list[MonthData] = Field(description="Month-by-month aggregation data for this category")
    highlights: dict[str, list[str]] | None = Field(
        default=None, description="Statistical highlights for drilldown rows, mapped by row_id to highlight types"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "result_id": "550e8400-e29b-41d4-a716-446655440000",
                "account_id": "account_1",
                "account_name": "Primary Account",
                "category_id": "cat_groceries",
                "category_name": "Groceries",
                "data": [
                    {
                        "month_timestamp": 1704067200,
                        "total": {"display": "-500.00", "raw": -500.0},
                        "row_id": "row_001",
                        "cell_url": "/api/v2/results/.../transactions",
                    }
                ],
                "highlights": {"row_001": ["outlier"]},
            }
        }
    )


class CategoryData(BaseModel):
    """Data for a single category in month categories response."""

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    category_id: str = Field(description="Category identifier")
    total: DisplayRawField = Field(description="Total amount with display and raw values")
    row_id: str = Field(description="Unique row identifier")
    category_url: str = Field(description="URL for drilling down to category details")


class MonthCategoriesApiResponse(BaseModel):
    """Response for GET /api/v2/results/<result_id>/accounts/<account_id>/months/<month_id>/categories endpoint.

    Returns category-by-category aggregation for a specific month.
    Frontend should use month_timestamp to format the month display name.
    """

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    result_id: str = Field(description="Processing result identifier")
    account_id: str = Field(description="Account identifier")
    account_name: str = Field(description="Account display name")
    account_formatted_id: str = Field(description="Formatted account ID for display")
    account_currency: str = Field(description="Account currency code")
    month_id: str = Field(description="Month identifier (opaque ID for URL routing)")
    month_timestamp: int = Field(description="Unix timestamp for the month")
    data: list[CategoryData] = Field(description="Category-by-category aggregation data for this month")
    highlights: dict[str, list[str]] | None = Field(
        default=None, description="Statistical highlights for drilldown rows, mapped by row_id to highlight types"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "result_id": "550e8400-e29b-41d4-a716-446655440000",
                "account_id": "account_1",
                "account_name": "Primary Account",
                "account_formatted_id": "12345678-12345678",
                "account_currency": "HUF",
                "month_id": "1672531200",
                "month_timestamp": 1672531200,
                "data": [
                    {
                        "category_id": "grocery",
                        "total": {"display": "-150.00", "raw": -150.0},
                        "row_id": "row_001",
                        "category_url": "/api/v2/results/.../transactions",
                    }
                ],
                "highlights": None,
            }
        }
    )


class CategoryMonthTransactionsApiResponse(BaseModel):
    """Response for the category-month transactions drilldown endpoint.

    Serves GET /api/v2/results/<result_id>/accounts/<account_id>/categories/
    <category_id>/months/<month_id>/transactions.

    Returns individual transaction details for a specific category and month.
    Frontend should use month_timestamp to format the month display name.
    """

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    result_id: str = Field(description="Processing result identifier")
    account_id: str = Field(description="Account identifier")
    account_name: str = Field(description="Account display name")
    account_formatted_id: str = Field(description="Formatted account ID for display")
    account_currency: str = Field(description="Account currency code")
    category_id: str = Field(
        description=(
            "Category identifier (e.g., 'grocery'). Frontend should use /categories endpoint to get display name."
        )
    )
    month_id: str = Field(description="Month identifier (opaque ID for URL routing)")
    month_timestamp: int = Field(description="Unix timestamp for the month")
    data: list[TransactionDetail] = Field(description="Individual transaction details")
    highlights: dict[str, list[str]] | None = Field(
        default=None, description="Statistical highlights for transactions, mapped by row_id to highlight types"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "result_id": "550e8400-e29b-41d4-a716-446655440000",
                "account_id": "account_1",
                "account_name": "Primary Account",
                "account_formatted_id": "12345678-12345678",
                "account_currency": "HUF",
                "category_id": "grocery",
                "month_id": "1672531200",
                "month_timestamp": 1672531200,
                "data": [
                    {
                        "date": {"display": "2023-01-01", "timestamp": 1672531200},
                        "amount": {"display": "-100.00", "raw": -100.0},
                        "merchant": "TESCO",
                        "currency": "HUF",
                        "type": "card_payment",
                        "confidence": 0.95,
                        "notice": "Payment for groceries",
                        "row_id": "detail_1",
                        "category_id": "grocery",
                        "month_id": "1672531200",
                    }
                ],
                "highlights": None,
            }
        }
    )


# =============================================================================
# Recalculate Statistics Endpoint Response
# =============================================================================


class RecalculateApiResponse(BaseModel):
    """Response for POST /api/v2/recalculate-statistics endpoint.

    Returns updated statistical highlights with new algorithm settings.

    Attributes:
        status: Operation status (always 'success' for 200 responses)
        result_id: Processing result identifier (None = all user transactions)
        highlights: Updated statistical highlights mapped by cell ID to highlight types
        algorithms: List of algorithm names used (e.g., ['iqr', 'pareto'])
        direction: Analysis direction ('rows' or 'columns')
    """

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    status: str = Field(default="success", description="Operation status")
    result_id: str | None = Field(
        default=None, description="Processing result identifier (None = all user transactions)"
    )
    highlights: dict[str, list[str]] = Field(
        description="Updated statistical highlights mapped by cell ID to list of highlight types"
    )
    algorithms: list[str] = Field(description="List of algorithm names used (e.g., ['iqr', 'pareto'])")
    direction: str = Field(
        description="Analysis direction: 'rows' for row-based analysis or 'columns' for column-based analysis"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "success",
                "result_id": "550e8400-e29b-41d4-a716-446655440000",
                "highlights": {"row_abc123": ["outlier", "pareto"], "row_def456": ["outlier"]},
                "algorithms": ["iqr", "pareto"],
                "direction": "columns",
            }
        }
    )


# =============================================================================
# Transaction / Correction Entity Responses
# =============================================================================


class TransactionApi(BaseModel):
    """API representation of a persisted Transaction entity.

    Built directly from the SQLAlchemy entity (from_attributes), the
    datetimes serialize to ISO 8601 strings on model_dump(). The
    account falls back to 'unknown' when missing.

    Attributes:
        id: Transaction identifier.
        user_id: Owner identifier.
        result_id: Processing result identifier.
        date: Transaction date.
        transaction_type: Transaction type (debit/credit).
        original_partner: Original partner name from the CSV.
        amount: Transaction amount.
        currency: Currency code.
        account: Account identifier ('unknown' when missing).
        deduplication_hash: SHA-256 hash of the deduplication key.
        category_id: Assigned category identifier.
        partner: Corrected partner name.
        notice: Transaction notice/comment.
        original_category_id: Category before the first correction.
        original_notice: Notice before the first correction.
        confidence: Categorization confidence score.
        created_at: Creation timestamp.
        updated_at: Last update timestamp.
    """

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    user_id: int | None = None
    result_id: str | None = None
    date: datetime | None = None
    transaction_type: str | None = None
    original_partner: str | None = None
    amount: float | None = None
    currency: str | None = None
    account: str | None = None
    deduplication_hash: str | None = None
    category_id: str | None = None
    partner: str | None = None
    notice: str | None = None
    original_category_id: str | None = None
    original_notice: str | None = None
    confidence: float | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("account", mode="before")
    @classmethod
    def _account_fallback(cls, value: str | None) -> str | None:
        """Default a missing account to 'unknown'."""
        return value if value else "unknown"


class CorrectionApi(BaseModel):
    """API representation of a persisted merchant-rule Correction.

    Attributes:
        id: Correction identifier.
        user_id: Owner identifier.
        original_partner: Original partner name the rule matches.
        corrected_partner: Corrected partner name.
        corrected_category_id: Corrected category identifier.
        created_at: Creation timestamp.
        updated_at: Last update timestamp.
    """

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    user_id: int | None = None
    original_partner: str | None = None
    corrected_partner: str | None = None
    # Rules tolerate non-string category values; sharing rejects them
    corrected_category_id: object | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
