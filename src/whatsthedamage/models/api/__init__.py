"""API-specific models for REST API v2 endpoints.

This package provides a clean organization of API-related models.
"""

# Request models
from whatsthedamage.models.api.requests import ProcessingRequest

# Response models
from whatsthedamage.models.api.responses import (
    ApiEnvelope,
    CategoryData,
    CategoryMonthsApiResponse,
    CategoryMonthTransactionsApiResponse,
    CellUrlInfo,
    DrilldownUrlInfo,
    DrilldownUrls,
    MonthCategoriesApiResponse,
    MonthData,
    MonthUrlInfo,
    RecalculateApiResponse,
    ResultsApiResponse,
)

__all__ = [
    # Response models
    "ApiEnvelope",
    "CategoryData",
    "CategoryMonthTransactionsApiResponse",
    "CategoryMonthsApiResponse",
    "CellUrlInfo",
    "DrilldownUrlInfo",
    "DrilldownUrls",
    "MonthCategoriesApiResponse",
    "MonthData",
    "MonthUrlInfo",
    # Request models
    "ProcessingRequest",
    "RecalculateApiResponse",
    "ResultsApiResponse",
]
