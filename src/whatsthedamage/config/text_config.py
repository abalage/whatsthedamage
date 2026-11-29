"""Configuration for text cleaning functionality."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, Field


class TextCleaningConfig(BaseModel):
    """Configuration for text cleaning functionality."""

    if TYPE_CHECKING:
        # Narrow pydantic's Any-typed inherited fields so the dataclass_transform
        # synthesized __init__ carries no explicit Any (mypy disallow_any_explicit).
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    unicode_normalization: bool = Field(default=True)
    whitespace_cleaning: bool = Field(default=True)
    replace_buggy_partners: bool = Field(default=True)
    remove_payment_providers: bool = Field(default=True)
    remove_hungarian_suffixes: bool = Field(default=True)
    remove_numbers: bool = Field(default=True)
    remove_punctuation: bool = Field(default=True)
    remove_comment_prefix: bool = Field(default=True)


class TextCleaningPatternsConfig(BaseModel):
    """Configuration for text cleaning patterns."""

    if TYPE_CHECKING:
        __pydantic_extra__: dict[str, object] | None = None
        __pydantic_private__: dict[str, object] | None = None

    payment_providers: list[str] = Field(default_factory=list)
    company_suffixes: list[str] = Field(default_factory=list)
    buggy_partner_replacements: dict[str, str] = Field(default_factory=dict)
