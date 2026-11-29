"""Display field models for formatted data representation.

These models represent data that has both a display format (for UI) and a raw value
(for processing/calculations). They are used throughout the application for amounts,
dates, and other formatted data.
"""

from typing import TYPE_CHECKING

from pydantic import BaseModel, Field


class DisplayRawField(BaseModel):
    """A value with both display format and raw numeric value.

    Used for amounts, totals, and other numeric values that need to be displayed
    in a formatted way (e.g., currency) while maintaining the raw value for
    calculations.

    Attributes:
        display: The formatted string representation (e.g., "-1,234.56 HUF")
        raw: The raw numeric value (float or int)
    """

    if TYPE_CHECKING:
        # Narrow pydantic's Any-typed inherited fields so the dataclass_transform
        # synthesized __init__ carries no explicit Any (mypy disallow_any_explicit).
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    display: str = Field(description="Formatted string representation of the value")
    raw: float | int = Field(description="Raw numeric value for calculations")


class DateField(BaseModel):
    """A date with both display format and Unix timestamp.

    Used for dates that need to be displayed in a human-readable format
    while maintaining a timestamp for sorting, filtering, and API contracts.

    Attributes:
        display: The formatted date string (e.g., "January 2024", "2024-01-15")
        timestamp: Unix timestamp (seconds since epoch) for programmatic use
    """

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    display: str = Field(description="Formatted date string for display")
    timestamp: int = Field(description="Unix timestamp in seconds")
