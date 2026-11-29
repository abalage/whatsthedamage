"""Processing metadata model for CSV processing results.

This module provides the ProcessingMetadata model used throughout the application
for tracking processing statistics and metadata.
"""

from typing import TYPE_CHECKING

from pydantic import BaseModel, Field


class ProcessingMetadata(BaseModel):
    """Metadata for processing response.

    Contains statistics and contextual information about a processing operation,
    including row count, processing time, ML status, and date range filters.
    """

    if TYPE_CHECKING:
        # Narrow pydantic's Any-typed inherited fields so the dataclass_transform
        # synthesized __init__ carries no explicit Any (mypy disallow_any_explicit).
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    row_count: int = Field(description="Number of rows processed")
    processing_time: float = Field(description="Processing time in seconds")
    ml_enabled: bool = Field(description="Whether ML categorization was used")
    result_id: str = Field(description="Unique identifier for this processing result")
    date_range: dict[str, str] | None = Field(
        default=None, description="Date range filter applied (start and end dates)"
    )
