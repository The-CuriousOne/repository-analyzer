from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from .content_extractor import (
    DEFAULT_MAX_FILE_SIZE,
    iter_file_contents,
    iter_file_records,
)
from .json_exporter import convert_repository_report
from .models import (
    DirectoryRecord,
    RepositoryReport,
    RepositorySummary,
)
from .pdf_exporter import convert_repository_report_to_pdf
from .report_paths import get_report_output_paths
from .scanner import scan_directory

from time import perf_counter


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------
# Directory traversal
# ---------------------------------------------------------------------

def iter_directories(
    directory: DirectoryRecord,
) -> Iterator[DirectoryRecord]:
    """Yield descendant directories, including dependency directories.

    Dependency directories are counted as directory entries, but their
    children are not traversed because the scanner does not inspect them.
    """
    for subdirectory in directory.subdirectories:
        yield subdirectory

        if not subdirectory.is_dependency:
            yield from iter_directories(subdirectory)


# ---------------------------------------------------------------------
# Repository summary
# ---------------------------------------------------------------------

def build_repository_summary(
    root_directory: DirectoryRecord,
    inaccessible_paths: list[str],
    top_n: int = 10,
) -> RepositorySummary:
    """Build repository-wide statistics from the scanned directory tree."""
    if top_n < 0:
        raise ValueError("top_n cannot be negative.")

    file_records = list(iter_file_records(root_directory))
    total_directories = sum(1 for _ in iter_directories(root_directory))

    file_type_counts: dict[str, int] = {}
    for file_record in file_records:
        extension = (
            file_record.extension.casefold()
            if file_record.extension
            else "[No Extension]"
        )
        file_type_counts[extension] = file_type_counts.get(extension, 0) + 1

    total_size_bytes = sum(
        file_record.size_bytes for file_record in file_records
    )

    largest_files = sorted(
        file_records,
        key=lambda file_record: (
            -file_record.size_bytes,
            file_record.relative_path.casefold(),
        ),
    )[:top_n]

    recently_modified = sorted(
        file_records,
        key=lambda file_record: file_record.modified_at,
        reverse=True,
    )[:top_n]

    return RepositorySummary(
        total_files=len(file_records),
        total_directories=total_directories,
        total_size_bytes=total_size_bytes,
        file_type_counts=file_type_counts,
        largest_files=largest_files,
        recently_modified=recently_modified,
        inaccessible_paths=list(inaccessible_paths),
    )


# ---------------------------------------------------------------------
# Repository analysis
# ---------------------------------------------------------------------


def analyze_repository(
    root_path: Path,
    max_file: int = DEFAULT_MAX_FILE_SIZE,
    top_n: int = 10,
) -> RepositoryReport:

    root_path = Path(root_path).expanduser().resolve()

    if not root_path.exists():
        raise ValueError(f"Repository does not exist: {root_path}")

    if not root_path.is_dir():
        raise ValueError(f"Expected a directory: {root_path}")

    if max_file <= 0:
        raise ValueError("max_file_size must be greater than zero.")

    logger.info(
        "Repository analysis started: %s",
        root_path,
    )

    logger.debug(
        "Analysis configuration: max_file_size=%s bytes, top_n=%s",
        max_file,
        top_n,
    )

    inaccessible_paths = []

    # --------------------------------------------------
    # 1. Directory scanning
    # --------------------------------------------------

    scan_start = perf_counter()

    logger.info("Scanning repository directories and files.")

    root_directory = scan_directory(
        root_path,
        root_path,
        inaccessible_paths,
    )

    scan_duration = perf_counter() - scan_start

    logger.info(
        "Directory scanning completed in %.6f seconds.",
        scan_duration,
    )

    # --------------------------------------------------
    # 2. Repository summary generation
    # --------------------------------------------------

    summary_start = perf_counter()

    summary = build_repository_summary(
        root_directory,
        inaccessible_paths,
        top_n,
    )

    summary_duration = perf_counter() - summary_start

    logger.info(
        "Repository summary generated in %.6f seconds.",
        summary_duration,
    )

    logger.info(
        "Repository statistics: %s files, %s directories, %s bytes.",
        summary.total_files,
        summary.total_directories,
        summary.total_size_bytes,
    )

    if summary.inaccessible_paths:
        logger.warning(
            "%s repository paths could not be accessed.",
            len(summary.inaccessible_paths),
        )

    # --------------------------------------------------
    # 3. Content extraction
    # --------------------------------------------------

    extraction_start = perf_counter()

    logger.info("Starting file content extraction.")

    file_contents = list(
        iter_file_contents(
            root_path,
            root_directory,
            max_file,
        )
    )

    extraction_duration = perf_counter() - extraction_start

    logger.info(
        "Content extraction completed in %.6f seconds.",
        extraction_duration,
    )

    # Extraction status distribution
    status_counts = {}

    for record in file_contents:
        status_counts[record.extraction_status] = (
            status_counts.get(record.extraction_status, 0) + 1
        )

    logger.info(
        "Content extraction completed for %s file(s).",
        len(file_contents),
    )

    logger.debug(
        "Content extraction status distribution: %s",
        status_counts,
    )

    # --------------------------------------------------
    # 4. Create in-memory report
    # --------------------------------------------------

    report = RepositoryReport(
        root_path=root_path,
        generated_at=datetime.now(),
        root_directory=root_directory,
        summary=summary,
        file_contents=file_contents,
    )

    logger.info("In-memory repository report created.")

    return report


# ---------------------------------------------------------------------
# Full analysis and report generation
# ---------------------------------------------------------------------


def run_repository_analysis(
    root_path: Path,
    max_file: int = DEFAULT_MAX_FILE_SIZE,
    top_n: int = 10,
) -> RepositoryReport:

    total_start = perf_counter()

    logger.info("Starting complete repository analysis.")

    # --------------------------------------------------
    # 1. Scanning, summary and extraction
    # --------------------------------------------------

    analysis_start = perf_counter()

    report = analyze_repository(
        root_path,
        max_file,
        top_n,
    )

    analysis_duration = perf_counter() - analysis_start

    logger.info(
        "Scanning, summary and extraction completed in %.6f seconds.",
        analysis_duration,
    )

    output_root = Path(report.root_path)

    # --------------------------------------------------
    # 2. JSON export
    # --------------------------------------------------

    json_start = perf_counter()

    logger.info("Generating JSON report.")

    convert_repository_report(
        report,
        output_root,
    )

    json_duration = perf_counter() - json_start

    logger.info(
        "JSON export completed in %.6f seconds.",
        json_duration,
    )

    # --------------------------------------------------
    # 3. PDF export
    # --------------------------------------------------

    pdf_start = perf_counter()

    logger.info("Generating PDF report.")

    convert_repository_report_to_pdf(
        report,
        output_root,
    )

    pdf_duration = perf_counter() - pdf_start

    logger.info(
        "PDF export completed in %.6f seconds.",
        pdf_duration,
    )

    # --------------------------------------------------
    # 4. Total execution time
    # --------------------------------------------------

    total_duration = perf_counter() - total_start

    logger.info(
        "Complete analysis pipeline finished in %.6f seconds.",
        total_duration,
    )

    logger.info("Repository analysis finished successfully.")

    return report

