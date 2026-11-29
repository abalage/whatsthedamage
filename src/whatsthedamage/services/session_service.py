"""Session management service for web application state.

This service centralizes session management to eliminate direct session
manipulation across controllers and provide type-safe access to session data.
"""

import time
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from flask import session

from whatsthedamage.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class FormData:
    """Type-safe container for form data stored in session.

    Attributes:
        filename: Name of uploaded CSV file
        config: Config file path or name
        start_date: Filter start date string (YYYY-MM-DD format)
        end_date: Filter end date string (YYYY-MM-DD format)
        verbose: Verbose output flag
        filter: Month filter value
        ml: ML enrichment flag
    """

    filename: str | None = None
    config: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    verbose: bool = False
    filter: str | None = None
    ml: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "FormData":
        """Create FormData from dictionary.

        :param data: Dictionary with form data
        :returns: FormData instance
        :rtype: FormData
        """
        # Session payloads hold these exact field shapes; casts keep the
        # values untouched instead of re-validating them.
        return cls(
            filename=cast("str | None", data.get("filename")),
            config=cast("str | None", data.get("config")),
            start_date=cast("str | None", data.get("start_date")),
            end_date=cast("str | None", data.get("end_date")),
            verbose=bool(data.get("verbose", False)),
            filter=cast("str | None", data.get("filter")),
            ml=bool(data.get("ml", False)),
        )

    def to_dict(self) -> dict[str, object]:
        """Convert FormData to dictionary.

        :returns: Dictionary with form data
        :rtype: Dict[str, Any]
        """
        return {
            "filename": self.filename,
            "config": self.config,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "verbose": self.verbose,
            "filter": self.filter,
            "ml": self.ml,
        }


class SessionService:
    """Service for managing session state in Flask application.

    Centralizes session management to provide:
    - Type-safe access to session data
    - Consistent key naming
    - Cleanup and expiration logic
    - Prevention of memory leaks from large session data

    Attributes:
        SESSION_KEY_FORM_DATA: Key for storing form data
        SESSION_KEY_RESULT: Key for storing HTML result
        SESSION_KEY_TABLE_DATA: Key for storing table data
    """

    SESSION_KEY_FORM_DATA = "form_data"
    SESSION_KEY_RESULT = "result"
    SESSION_KEY_TABLE_DATA = "table_data"
    SESSION_KEY_UPLOADED_FILES = "uploaded_files"

    def store_form_data(self, form_data: dict[str, object]) -> None:
        """Store form data in session.

        :param form_data: Dictionary containing form data
        """
        session[self.SESSION_KEY_FORM_DATA] = form_data

    def retrieve_form_data(self) -> FormData | None:
        """Retrieve form data from session.

        :returns: FormData object if available, None otherwise
        :rtype: Optional[FormData]
        """
        data = session.get(self.SESSION_KEY_FORM_DATA)
        if data:
            return FormData.from_dict(data)
        return None

    def has_form_data(self) -> bool:
        """Check if form data exists in session.

        :returns: True if form data exists, False otherwise
        :rtype: bool
        """
        return self.SESSION_KEY_FORM_DATA in session

    def clear_form_data(self) -> None:
        """Remove form data from session."""
        session.pop(self.SESSION_KEY_FORM_DATA, None)

    def clear_result(self) -> None:
        """Remove result data from session."""
        session.pop(self.SESSION_KEY_RESULT, None)
        session.pop(self.SESSION_KEY_TABLE_DATA, None)

    def clear_session(self) -> None:
        """Clear all session data managed by this service."""
        self.clear_form_data()
        self.clear_result()

    def store_uploaded_file_reference(self, file_path: str, ttl: int = 600) -> None:
        """Store uploaded file reference with TTL.

        :param file_path: Path to the uploaded file
        :param ttl: Time to live in seconds (default: 600 = 10 minutes)
        """
        uploaded_files = session.get(self.SESSION_KEY_UPLOADED_FILES, {})
        uploaded_files[file_path] = time.time() + ttl
        session[self.SESSION_KEY_UPLOADED_FILES] = uploaded_files

    def get_uploaded_file_references(self) -> dict[str, float]:
        """Get uploaded file references with their expiry times.

        :returns: Dictionary of file_path: expiry_timestamp
        """
        result: dict[str, float] = session.get(self.SESSION_KEY_UPLOADED_FILES, {})
        return result

    def cleanup_expired_file_references(self, upload_folder: str) -> None:
        """Remove expired uploaded file references from disk and session.

        :param upload_folder: Path to the upload folder
        """
        current_time = time.time()
        uploaded_files = self.get_uploaded_file_references()

        # Remove expired files
        for file_path, expiry_time in list(uploaded_files.items()):
            if current_time > expiry_time:
                path = Path(file_path)
                if not path.is_absolute():
                    path = Path(upload_folder) / path

                try:
                    if path.exists():
                        if path.is_dir():
                            path.rmdir()
                        else:
                            path.unlink()
                except Exception as e:  # noqa: BLE001 - cleanup must continue past individual failures
                    logger.error(
                        f"Failed to remove expired file {path}: {e}",
                        extra={"context": {"file_path": str(path), "error": str(e)}},
                    )
                finally:
                    uploaded_files.pop(file_path, None)

        # Update session
        session[self.SESSION_KEY_UPLOADED_FILES] = uploaded_files
