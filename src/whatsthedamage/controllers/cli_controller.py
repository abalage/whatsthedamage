"""CLI controller for whatsthedamage."""

import argparse
import sys

from whatsthedamage.config.config import AppArgs
from whatsthedamage.utils.version import get_version


class CLIController:
    """Command-line argument parser for the whatsthedamage CLI."""

    def __init__(self) -> None:
        """Initialize the underlying argument parser."""
        self.parser = self._setup_parser()

    def _setup_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            description="A CLI tool to categorize your bank transactions saved in CSV files."
        )
        parser.add_argument("filename", type=str, help="The CSV file to read.")
        parser.add_argument("--start-date", type=str, help="Start date (e.g. YYYY.MM.DD.)")
        parser.add_argument("--end-date", type=str, help="End date (e.g. YYYY.MM.DD.)")
        parser.add_argument("--verbose", "-v", action="store_true", help="Print categorized rows for troubleshooting.")
        parser.add_argument(
            "--version",
            action="version",
            version=f"whatsthedamage v{get_version()}",
            help="Show the version of the program.",
        )
        parser.add_argument("--config", "-c", type=str, help="Path to the configuration file.")
        parser.add_argument(
            "--category-id",
            type=str,
            default="category_id",
            help="The attribute to categorize by. (default: category_id)",
        )
        parser.add_argument(
            "--output", "-o", type=str, help="Save the result into a CSV file with the specified filename."
        )
        parser.add_argument(
            "--output-format", type=str, default="csv", help="Supported formats are: html, csv. (default: csv)."
        )
        parser.add_argument(
            "--nowrap",
            "-n",
            action="store_true",
            help="Do not wrap the output text. Useful for viewing the output without line wraps.",
        )
        parser.add_argument(
            "--filter", "-f", type=str, help="Filter by category. Use it in conjunction with --verbose."
        )
        parser.add_argument(
            "--training-data",
            action="store_true",
            help="Print training data in JSON format to STDERR. Use 2> redirection to save it to a file.",
        )
        parser.add_argument(
            "--ml",
            action="store_true",
            help="Use machine learning for categorization instead of regular expressions. (experimental)",
        )
        parser.add_argument(
            "--log-level",
            type=str,
            default="WARN",
            help="Set the logging level (DEBUG, INFO, WARN, ERROR). Default: WARN",
        )
        parser.add_argument(
            "--log-output",
            type=str,
            default="stdout",
            help="Set the logging output (stdout or filename). Default: stdout",
        )
        parser.add_argument(
            "--log-format", type=str, default="text", help="Set the logging format (text or json). Default: text"
        )
        parser.add_argument("--csv-profile", type=str, default="kh-hu", help="CSV profile ID (Default: kh-hu)")
        parser.add_argument("--list-csv-profiles", action="store_true", help="List available CSV profiles and exit")
        return parser

    def parse_arguments(self) -> AppArgs:
        """Parse command-line arguments into an AppArgs instance.

        Returns:
            The parsed application arguments.
        """
        parsed_args = self.parser.parse_args()

        # Handle --list-csv-profiles flag
        if parsed_args.list_csv_profiles:
            from whatsthedamage.config.csv_profiles import get_all_csv_profiles

            for p in get_all_csv_profiles():
                print(f"{p.id:<20} {p.name:<25} v{p.version} {'(default)' if p.is_default else ''}")
            sys.exit(0)

        return AppArgs(
            category_id=parsed_args.category_id,
            config=parsed_args.config,
            end_date=parsed_args.end_date,
            filename=parsed_args.filename,
            filter=parsed_args.filter,
            nowrap=parsed_args.nowrap,
            output_format=parsed_args.output_format,
            output=parsed_args.output,
            start_date=parsed_args.start_date,
            verbose=parsed_args.verbose,
            training_data=parsed_args.training_data,
            ml=parsed_args.ml,
            log_level=parsed_args.log_level,
            log_output=parsed_args.log_output,
            log_format=parsed_args.log_format,
            csv_profile=parsed_args.csv_profile,
            list_csv_profiles=parsed_args.list_csv_profiles,
        )
