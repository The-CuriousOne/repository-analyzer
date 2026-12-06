from __future__ import annotations

from pathlib import Path


def get_report_output_paths(root_path: str | Path) -> tuple[Path, Path]:
    """Return the JSON and PDF report paths for a repository root.

    A repository named ``abcd`` produces ``abcd_report.json`` and
    ``abcd_report.pdf`` in that repository's root directory.
    """
    root = Path(root_path).expanduser().resolve()
    repository_name = root.name or "repository"
    report_stem = f"{repository_name}_report"

    json_path = root / f"{report_stem}.json"
    pdf_path = root / f"{report_stem}.pdf"
    return json_path, pdf_path


def is_generated_report_file(root_path: str | Path, file_path: str | Path) -> bool:
    """Return True only for report files located directly in the root.

    The legacy names are also ignored so older generated reports are not
    accidentally counted as repository inputs after upgrading the project.
    """
    root = Path(root_path).expanduser().resolve()
    path = Path(file_path)

    try:
        is_root_level = path.parent.resolve() == root
    except OSError:
        return False

    if not is_root_level:
        return False

    json_path, pdf_path = get_report_output_paths(root)
    ignored_names = {
        json_path.name.casefold(),
        pdf_path.name.casefold(),
        "repository_report.json",
        "repository_report.pdf",
    }
    return path.name.casefold() in ignored_names
