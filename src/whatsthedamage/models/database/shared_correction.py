"""Shared correction database model.

SQLAlchemy ORM model for storing anonymized shared corrections that can be
used across users (foundation for US-6).
"""

from datetime import UTC, datetime

from sqlalchemy import Column, DateTime, Index, Integer, String
from sqlalchemy.orm import relationship

from whatsthedamage.models.database.base import Base


class SharedCorrection(Base):
    """Shared correction database model for anonymized correction sharing.

    Stores corrections that have been shared by users (when they opt-in to sharing).
    These corrections are anonymized - they contain no user-specific information
    and are identified by SHA-256 hashes of the original partner names.

    Attributes:
        id: Primary key, auto-incrementing.
        original_partner_hash: SHA-256 hash of lowercase original_partner (64 char hex).
        corrected_partner: Shared corrected partner name (max 255 chars, nullable).
        corrected_category_id: Shared category identifier (max 50 chars, required).
        contributed_at: Timestamp when this correction was first contributed.
        contribution_count: Number of contributions with changed values;
            identical re-contributions do not increment it.

    Notices are never shared (see epic Decision #8); only merchant
    names and categories are contributed.
    """

    __tablename__ = "shared_corrections"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Anonymized lookup key - SHA-256 hash of lowercase original_partner
    original_partner_hash = Column(String(64), nullable=False)

    # Correction values (notices are never shared)
    corrected_partner = Column(String(255), nullable=True)
    corrected_category_id = Column(String(50), nullable=False)

    # Contribution metadata (anonymized)
    contributed_at = Column(DateTime, nullable=False, default=lambda: datetime.now(UTC))
    contribution_count = Column(Integer, nullable=False, default=1)

    # User linkage used solely for erasure/withdrawal (never exposed
    # via the API)
    contributions = relationship(
        "SharedCorrectionContribution",
        back_populates="shared_correction",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    # Indexes for performance
    __table_args__ = (
        Index("ix_shared_corrections_original_hash", "original_partner_hash", unique=True),
        Index("ix_shared_corrections_category", "corrected_category_id"),
        Index("ix_shared_corrections_contributed_at", "contributed_at"),
    )

    def __repr__(self) -> str:
        """Return string representation of SharedCorrection."""
        return (
            f"<SharedCorrection(id={self.id}, "
            f"original_partner_hash='{self.original_partner_hash[:16]}...', "
            f"corrected_category_id='{self.corrected_category_id}', "
            f"contribution_count={self.contribution_count})>"
        )
