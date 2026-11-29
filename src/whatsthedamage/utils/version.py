"""Application version utilities."""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version


def get_version() -> str:
    """Return the installed package version, or 'unknown' if not installed."""
    try:
        return pkg_version("whatsthedamage")
    except PackageNotFoundError:
        return "unknown"
