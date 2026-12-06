from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .models import RepositoryReport
from .report_paths import get_report_output_paths


logger = logging.getLogger(__name__)


def json_serializer(value: object) -> str:
    """Convert supported non-JSON values into serializable strings."""
    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, Path):
        return value.as_posix()

    raise TypeError(
        f"Object of type {type(value).__name__} is not JSON serializable"
    )


def repository_report_json(repository_report: RepositoryReport) -> str:
    """Serialize a RepositoryReport into an indented JSON string."""
    report_data = asdict(repository_report)
    return json.dumps(
        report_data,
        indent=4,
        ensure_ascii=False,
        default=json_serializer,
    )


def convert_repository_report(
    repository_report: RepositoryReport,
    root_path: str | Path | None = None,
) -> Path:
    """Write the repository-specific JSON report into the repository root."""
    root = Path(
        root_path if root_path is not None else repository_report.root_path
    ).expanduser().resolve()

    if not root.exists():
        logger.error("Cannot write JSON report; repository does not exist: %s", root)
        raise FileNotFoundError(f"Repository path does not exist: {root}")
    if not root.is_dir():
        logger.error("Cannot write JSON report; path is not a directory: %s", root)
        raise NotADirectoryError(f"Repository path is not a directory: {root}")

    json_path, _ = get_report_output_paths(root)
    logger.info("Writing JSON report: %s", json_path)

    try:
        serialized_report = repository_report_json(repository_report)
        json_path.write_text(serialized_report, encoding="utf-8")
        output_size = json_path.stat().st_size
    except OSError:
        logger.exception("Failed to generate JSON report: %s", json_path)
        raise
    except (TypeError, ValueError):
        logger.exception("Failed to serialize repository report as JSON.")
        raise

    logger.info(
        "JSON report generated successfully: %s (%s bytes)",
        json_path,
        output_size,
    )
    return json_path
