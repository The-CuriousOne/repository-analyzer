from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .analyzer import run_repository_analysis
from .content_extractor import DEFAULT_MAX_FILE_SIZE
from .logging_config import configure_logging, get_logger
from .models import RepositoryReport
from .report_paths import get_report_output_paths

from time import perf_counter


logger = get_logger(__name__)


# ---------------------------------------------------------------------
# Argument validators
# ---------------------------------------------------------------------

def positive_int(value: str) -> int:
    """Convert a string to an integer greater than zero."""
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            f"Expected an integer, received '{value}'."
        ) from error

    if number <= 0:
        raise argparse.ArgumentTypeError(
            "Value must be greater than zero."
        )

    return number


def non_negative_int(value: str) -> int:
    """Convert a string to an integer greater than or equal to zero."""
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            f"Expected an integer, received '{value}'."
        ) from error

    if number < 0:
        raise argparse.ArgumentTypeError(
            "Value cannot be negative."
        )

    return number


# ---------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------

def create_parser() -> argparse.ArgumentParser:
    """Create and configure the Repository Analyzer argument parser."""
    parser = argparse.ArgumentParser(
        prog="repo-analyzer",
        description="Analyze a repository and generate JSON and PDF reports.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=Path.cwd(),
        help="Path to the repository to analyze. "
            "Defaults to the current working directory.",
    )

    parser.add_argument(
        "--max-file-size",
        type=positive_int,
        default=DEFAULT_MAX_FILE_SIZE,
        metavar="BYTES",
        help=(
            "Maximum file size permitted for content extraction, "
            "specified in bytes."
        ),
    )

    parser.add_argument(
        "--top-n",
        type=non_negative_int,
        default=10,
        metavar="N",
        help=(
            "Number of largest and recently modified files "
            "to include in the summary."
        ),
    )

    parser.add_argument(
        "--log-level",
        type=str.upper,
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default="INFO",
        metavar="LEVEL",
        help="Minimum severity level recorded in the log file.",
    )

    return parser


# ---------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------

def format_bytes(size_bytes: int) -> str:
    """Convert a byte count into a human-readable size."""
    if size_bytes < 1024:
        return f"{size_bytes} B"

    size = float(size_bytes)

    for unit in ("KB", "MB", "GB", "TB"):
        size /= 1024
        if size < 1024 or unit == "TB":
            return f"{size:.2f} {unit}"

    return f"{size_bytes} B"

def format_duration(seconds: float) -> str:
    """Format execution duration into a readable value."""

    if seconds < 1:
        return f"{seconds * 1000:.2f} ms"

    return f"{seconds:.3f} seconds"

def display_report_summary(
    report: RepositoryReport,
    log_path: Path | None = None,
    total_duration: float | None = None
) -> None:
    """Display the analysis summary and generated report locations."""
    summary = report.summary

    extracted_count = sum(
        1
        for record in report.file_contents
        if record.extraction_status.casefold() == "extracted"
    )
    other_status_count = len(report.file_contents) - extracted_count

    json_path, pdf_path = get_report_output_paths(report.root_path)

    print("\n" + "=" * 60)
    print("REPOSITORY ANALYSIS COMPLETED")
    print("=" * 60)
    print(f"\nRepository: {report.root_path}")

    print("\nREPOSITORY SUMMARY")
    print("-" * 60)
    print(f"Total files:       {summary.total_files:,}")
    print(f"Total directories: {summary.total_directories:,}")
    print(f"Total size:        {format_bytes(summary.total_size_bytes)}")

    print("\nFILE TYPE DISTRIBUTION")
    print("-" * 60)
    if summary.file_type_counts:
        for extension, count in sorted(
            summary.file_type_counts.items(),
            key=lambda item: (-item[1], item[0].casefold()),
        ):
            print(f"{extension:<20} {count:>8}")
    else:
        print("No files found.")

    print("\nCONTENT EXTRACTION")
    print("-" * 60)
    print(f"Successfully extracted: {extracted_count}")
    print(f"Other statuses:         {other_status_count}")

    print("\nACCESSIBILITY")
    print("-" * 60)
    print(f"Inaccessible paths: {len(summary.inaccessible_paths)}")
    for inaccessible_path in summary.inaccessible_paths:
        print(f"  - {inaccessible_path}")

    print("\nPERFORMANCE")
    print("-" * 60)

    if total_duration is not None:
        print(
            f"Total execution time: "
            f"{format_duration(total_duration)}"
        )

    print("\nGENERATED REPORTS")
    print("-" * 60)
    print(f"JSON: {json_path}")
    print(f"PDF:  {pdf_path}")
    if log_path is not None:
        print(f"Log:  {log_path}")

    print("\n" + "=" * 60)
    print("ANALYSIS SUCCESSFUL")
    print("=" * 60)


# ---------------------------------------------------------------------
# Main CLI execution
# ---------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    """Execute the CLI and return a process exit code.

    Exit codes:
        0: Analysis completed successfully.
        1: Application or filesystem failure.
        2: Invalid command-line arguments (handled by argparse).
    """
    parser = create_parser()
    args = parser.parse_args(argv)

    # Initialize logging after argument parsing so an invalid --log-level
    # is reported by argparse before application logging starts.
    log_path = configure_logging(
        file_level=getattr(logging, args.log_level),
    )

    logger.info("CLI execution started.")
    logger.debug("Repository path supplied: %s", args.path)
    logger.debug("Maximum file size: %s bytes", args.max_file_size)
    logger.debug("Top N: %s", args.top_n)
    logger.debug("Selected log level: %s", args.log_level)
    if log_path is not None:
        logger.debug("Log file: %s", log_path)

    # Validate and normalize the repository path.
    try:
        repository_path = args.path.expanduser().resolve(strict=True)

        if not repository_path.is_dir():
            parser.error(
                f"Expected a directory, received: {repository_path}"
            )

    except FileNotFoundError:
        logger.error("Repository does not exist: %s", args.path)
        parser.error(f"Repository does not exist: {args.path}")

    except PermissionError as error:
        logger.error(
            "Permission denied while accessing repository '%s': %s",
            args.path,
            error,
        )
        print(
            f"ERROR: Permission denied while accessing: {args.path}",
            file=sys.stderr,
        )
        print(f"Details: {error}", file=sys.stderr)
        return 1

    except OSError as error:
        logger.error("Could not validate repository path '%s': %s", args.path, error)
        print(
            f"ERROR: Could not access repository path: {args.path}",
            file=sys.stderr,
        )
        print(f"Details: {error}", file=sys.stderr)
        return 1

    # Run the existing analysis workflow.
    try:
        logger.info(
            "Starting analysis for repository: %s",
            repository_path,
        )

        execution_start = perf_counter()

        report = run_repository_analysis(
            repository_path,
            max_file=args.max_file_size,
            top_n=args.top_n,
        )

        total_duration = perf_counter() - execution_start

        logger.info(
            "CLI analysis completed in %.6f seconds.",
            total_duration,
        )

        display_report_summary(
            report,
            total_duration=total_duration,
        )

        logger.info("CLI execution completed successfully.")

        return 0

    except PermissionError as error:
        logger.error("Analysis failed due to a permission error: %s", error)
        print(
            "\nERROR: Permission denied while reading or writing files.",
            file=sys.stderr,
        )
        if error.filename:
            print(f"Path: {error.filename}", file=sys.stderr)
        print(
            "Close any open report files and check directory permissions.",
            file=sys.stderr,
        )
        print(f"Details: {error}", file=sys.stderr)
        return 1

    except OSError as error:
        logger.error("Filesystem operation failed: %s", error)
        print("\nERROR: A filesystem operation failed.", file=sys.stderr)
        if error.filename:
            print(f"Path: {error.filename}", file=sys.stderr)
        print(f"Details: {error}", file=sys.stderr)
        return 1

    except ValueError as error:
        logger.error("Analysis failed: %s", error)
        print(f"\nERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
