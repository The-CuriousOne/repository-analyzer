
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from repo_analyzer import cli


# --------------------------------------------------
# Configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"


# --------------------------------------------------
# Helpers
# --------------------------------------------------

def run_module_cli(
    *arguments: str,
    cwd: Path,
) -> subprocess.CompletedProcess:
    """Execute the CLI as a separate Python process."""

    environment = os.environ.copy()

    existing_pythonpath = environment.get("PYTHONPATH", "")

    environment["PYTHONPATH"] = (
        str(SRC_PATH)
        + (os.pathsep + existing_pythonpath if existing_pythonpath else "")
    )

    command = [
        sys.executable,
        "-m",
        "repo_analyzer.cli",
        *map(str, arguments),
    ]

    return subprocess.run(
        command,
        cwd=cwd,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def create_sample_repository(root: Path) -> Path:
    """Create a small repository for CLI integration testing."""

    repository = root / "demo_repository"
    repository.mkdir()

    (repository / "README.md").write_text(
        "# Demo Repository\n\nRepository Analyzer integration test.",
        encoding="utf-8",
    )

    (repository / "main.py").write_text(
        'def main():\n    print("Hello from the demo repository")\n\n'
        'if __name__ == "__main__":\n    main()\n',
        encoding="utf-8",
    )

    return repository


# --------------------------------------------------
# Test 1: Help command
# --------------------------------------------------

def test_cli_help():

    result = run_module_cli("--help", cwd=PROJECT_ROOT)

    assert result.returncode == 0
    assert "--max-file-size" in result.stdout
    assert "--top-n" in result.stdout
    assert "Path to the repository" in result.stdout


# --------------------------------------------------
# Test 2: Successful execution
# --------------------------------------------------

def test_cli_success(tmp_path):

    repository = create_sample_repository(tmp_path)

    result = run_module_cli(
        str(repository),
        cwd=tmp_path,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "ANALYSIS SUCCESSFUL" in result.stdout

    json_path = repository / "demo_repository_report.json"
    pdf_path = repository / "demo_repository_report.pdf"

    assert json_path.exists()
    assert pdf_path.exists()

    assert json_path.stat().st_size > 0
    assert pdf_path.stat().st_size > 0

    with json_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    assert data["summary"]["total_files"] == 2

    extracted_paths = {
        record["relative_path"]
        for record in data["file_contents"]
    }

    assert "demo_repository_report.json" not in extracted_paths
    assert "demo_repository_report.pdf" not in extracted_paths


# --------------------------------------------------
# Test 3: Generated files excluded on repeated execution
# --------------------------------------------------

def test_cli_repeated_execution(tmp_path):

    repository = create_sample_repository(tmp_path)

    first_result = run_module_cli(
        str(repository),
        cwd=tmp_path,
    )

    assert first_result.returncode == 0, (
        first_result.stdout + first_result.stderr
    )

    with (repository / "demo_repository_report.json").open(
        "r",
        encoding="utf-8",
    ) as file:
        first_data = json.load(file)

    first_count = first_data["summary"]["total_files"]
    first_size = first_data["summary"]["total_size_bytes"]

    second_result = run_module_cli(
        str(repository),
        cwd=tmp_path,
    )

    assert second_result.returncode == 0, (
        second_result.stdout + second_result.stderr
    )

    with (repository / "demo_repository_report.json").open(
        "r",
        encoding="utf-8",
    ) as file:
        second_data = json.load(file)

    assert second_data["summary"]["total_files"] == first_count
    assert second_data["summary"]["total_size_bytes"] == first_size


# --------------------------------------------------
# Test 4: Non-existent repository
# --------------------------------------------------

def test_cli_missing_repository(tmp_path):

    missing_path = tmp_path / "does_not_exist"

    result = run_module_cli(
        str(missing_path),
        cwd=tmp_path,
    )

    assert result.returncode == 2
    assert "does not exist" in result.stderr.casefold()


# --------------------------------------------------
# Test 5: Path points to a file
# --------------------------------------------------

def test_cli_file_instead_of_directory(tmp_path):

    file_path = tmp_path / "README.md"
    file_path.write_text("Not a directory", encoding="utf-8")

    result = run_module_cli(
        str(file_path),
        cwd=tmp_path,
    )

    assert result.returncode == 2
    assert "expected a directory" in result.stderr.casefold()


# --------------------------------------------------
# Test 6: Invalid top-n
# --------------------------------------------------

@pytest.mark.parametrize("value", ["-1", "-10", "invalid"])
def test_cli_invalid_top_n(tmp_path, value):

    repository = create_sample_repository(tmp_path)

    result = run_module_cli(
        str(repository),
        "--top-n",
        value,
        cwd=tmp_path,
    )

    assert result.returncode == 2


# --------------------------------------------------
# Test 7: Invalid maximum file size
# --------------------------------------------------

@pytest.mark.parametrize("value", ["0", "-1", "invalid"])
def test_cli_invalid_max_file_size(tmp_path, value):

    repository = create_sample_repository(tmp_path)

    result = run_module_cli(
        str(repository),
        "--max-file-size",
        value,
        cwd=tmp_path,
    )

    assert result.returncode == 2


# --------------------------------------------------
# Test 8: Permission error handling
# --------------------------------------------------

def test_cli_permission_error(
    tmp_path,
    monkeypatch,
    capsys,
):

    repository = create_sample_repository(tmp_path)

    def simulate_permission_error(*args, **kwargs):
        raise PermissionError("Simulated PDF file lock")

    monkeypatch.setattr(
        cli,
        "run_repository_analysis",
        simulate_permission_error,
    )

    exit_code = cli.main([str(repository)])

    captured = capsys.readouterr()

    assert exit_code == 1
    assert "permission denied" in captured.err.casefold()
    assert "Simulated PDF file lock" in captured.err


# --------------------------------------------------
# Test 9: Other operating-system errors
# --------------------------------------------------

def test_cli_os_error(
    tmp_path,
    monkeypatch,
    capsys,
):

    repository = create_sample_repository(tmp_path)

    def simulate_os_error(*args, **kwargs):
        raise OSError("Simulated filesystem failure")

    monkeypatch.setattr(
        cli,
        "run_repository_analysis",
        simulate_os_error,
    )

    exit_code = cli.main([str(repository)])

    captured = capsys.readouterr()

    assert exit_code == 1
    assert "filesystem operation failed" in captured.err.casefold()


# --------------------------------------------------
# Test 10: Installed console script
# --------------------------------------------------

def test_installed_console_script():

    executable = shutil.which("repo-analyzer")

    if executable is None:
        pytest.skip(
            "Installed repo-analyzer executable was not found."
        )

    result = subprocess.run(
        [executable, "--help"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "--top-n" in result.stdout
