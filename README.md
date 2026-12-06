# Repository Analyzer

A Python command-line tool that inspects a project directory and generates **JSON** and **PDF** repository reports. It summarizes the repository structure, file types, file sizes, modification times and readable file contents, while keeping common dependency directories out of the scan.

The intended workflow is simple: install the tool once, open a terminal in any project directory, and run `repo-analyzer`.

---

## Features

- **Repository scanning** — recursively records files, directories, file extensions, sizes and modification times.
- **Repository statistics** — reports total file and directory counts, total size, file-type distribution, largest files and recently modified files.
- **Dependency-directory handling** — records the presence of `.venv`, `venv`, `env`, `node_modules` and `__pycache__` directories without traversing their contents.
- **Content extraction** — extracts text from supported source-code, configuration, markup and text files, as well as PDF and DOCX documents.
- **JSON report** — writes structured repository data for further processing.
- **PDF report** — produces a human-readable report with an overview, charts, directory hierarchy, file inventory, metadata and extracted file contents.
- **Logging** — records application events and warnings in a persistent log file.
- **Execution timing** — displays the total analysis duration in the terminal and records stage timings in the log.
- **Current-directory mode** — analyzes the terminal's current directory when no repository path is supplied.
- **Repeat-run handling** — excludes the generated JSON and PDF reports from subsequent scans of the same repository.

## Example output

A successful run displays a terminal summary similar to this:

```text
============================================================
REPOSITORY ANALYSIS COMPLETED
============================================================

Repository: D:\Projects\MyApplication

REPOSITORY SUMMARY
------------------------------------------------------------
Total files:       125
Total directories: 18
Total size:        2.45 MB

FILE TYPE DISTRIBUTION
------------------------------------------------------------
.py                         48
.md                         12
.json                        8

CONTENT EXTRACTION
------------------------------------------------------------
Successfully extracted: 110
Other statuses:         15

ACCESSIBILITY
------------------------------------------------------------
Inaccessible paths: 0

PERFORMANCE
------------------------------------------------------------
Total execution time: 1.234 seconds

GENERATED REPORTS
------------------------------------------------------------
JSON: D:\Projects\MyApplication\MyApplication_report.json
PDF:  D:\Projects\MyApplication\MyApplication_report.pdf

============================================================
ANALYSIS SUCCESSFUL
============================================================
```

The values above are illustrative; your results depend on the repository being analyzed.

---

## Requirements

For the automated Windows installation:

- Windows with **Windows PowerShell 5.1 or later**.
- **Python 3.10 or later** installed and discoverable through the Python Launcher (`py`) or the `python` command.
- An internet connection during installation so `pip` can download the project dependencies.
- Permission to write to the project directory and the current Windows user's PATH setting. Administrator privileges are not normally required because the installer updates the **User PATH**, not the system PATH.

The installer creates a project-local virtual environment. You do not need to activate it manually after installation.

## Installation (Windows — recommended)

### 1. Get the project files

Download or copy the complete Repository Analyzer project and extract it to a location that you intend to keep. The project root must contain `install.ps1`, `pyproject.toml` and the `src\repo_analyzer` package directory.

For example:

```text
repo_analyzer/
├── install.ps1
├── pyproject.toml
├── requirements.txt
├── README.md
├── src/
│   └── repo_analyzer/
│       ├── __init__.py
│       ├── analyzer.py
│       ├── cli.py
│       ├── content_extractor.py
│       ├── json_exporter.py
│       ├── logging_config.py
│       ├── models.py
│       ├── pdf_exporter.py
│       ├── report_paths.py
│       └── scanner.py
└── test/
    └── test_cli.py
```

Generated folders such as `.venv`, `build`, `dist` and `*.egg-info` do not need to be distributed. The installer creates `.venv` on the recipient's machine.

### 2. Run the installer once

Open **Windows PowerShell** in the extracted `repo_analyzer` project folder and run this single command:

```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force; .\install.ps1
```

This runs the installer in the current PowerShell process. The execution-policy change applies only to that process; it does not permanently lower the machine's execution policy.

The installer automatically:

1. Locates the project folder relative to `install.ps1`.
2. Finds Python 3 using the `py` launcher first, then `python`.
3. Creates a `.venv` virtual environment if one does not already exist.
4. Installs the project and dependencies declared in `pyproject.toml`.
5. Adds the environment's `Scripts` directory to the current Windows user's PATH, without adding duplicate entries.
6. Updates the current PowerShell process PATH so the command can be used immediately in that window.
7. Notifies Windows that the User PATH changed and verifies the installed command.

When the script reports `INSTALLATION COMPLETED SUCCESSFULLY`, installation is complete.

> **Important:** Run `install.ps1` directly as shown above. Do not launch it as a separate nested PowerShell process with `powershell -File .\install.ps1`; a child process cannot update the PATH of the PowerShell window that launched it.

### 3. Run Repository Analyzer

In the same PowerShell window, navigate to any project directory and run:

```powershell
cd "D:\Projects\MyApplication"
repo-analyzer
```

No virtual-environment activation and no repository path argument are required. The tool analyzes the directory in which the terminal is currently located.

To check that Windows can locate the command:

```powershell
Get-Command repo-analyzer
```

The command should resolve to the `repo-analyzer.exe` inside the Repository Analyzer project's `.venv\Scripts` directory.

New terminals should inherit the updated User PATH. If a terminal was already open before installation and cannot find the command, close that terminal window completely and open a new one.

**Keep the Repository Analyzer project folder in its installed location.** The PATH entry points to its `.venv\Scripts` directory. If you move or rename the project folder, run `install.ps1` again from its new location.

---

## Usage

### Analyze the current directory

```powershell
repo-analyzer
```

### Analyze a specific directory

```powershell
repo-analyzer "D:\Projects\MyApplication"
```

Paths containing spaces should be enclosed in quotation marks.

### View available options

```powershell
repo-analyzer --help
```

### Command-line options

| Option | Description | Default |
|---|---|---:|
| `path` | Repository directory to scan. Optional; uses the current working directory when omitted. | Current directory |
| `--max-file-size BYTES` | Maximum size of a file eligible for content extraction. Must be a positive integer. | `52428800` bytes (50 MiB) |
| `--top-n N` | Number of largest and recently modified files included in the summary. Must be zero or greater. | `10` |
| `--log-level LEVEL` | Minimum severity written to the log file. Choices: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. | `INFO` |

For example, scan a specific directory, include up to 20 largest/recent files, allow extraction of files up to 100 MiB, and enable debug logging:

```powershell
repo-analyzer "D:\Projects\MyApplication" --top-n 20 --max-file-size 104857600 --log-level DEBUG
```

`--max-file-size` is measured in bytes. Increasing it can increase memory use and report-generation time when large files are extracted.

---

## Generated reports

Both reports are saved directly in the root directory being analyzed. Their names are based on that directory's name.

For a repository folder named `MyApplication`, the files are:

```text
MyApplication/
├── MyApplication_report.json
└── MyApplication_report.pdf
```

### JSON report

The JSON report contains structured information including:

- Repository root path and report-generation timestamp.
- Directory hierarchy and file metadata.
- Summary statistics, file-type counts, largest files and recently modified files.
- Content-extraction records and their statuses.
- Inaccessible paths recorded during scanning.

### PDF report

The PDF is intended as a readable technical inventory of the repository. Depending on the repository contents, it includes:

- Repository overview and file-type distribution.
- Largest-file table and size-distribution chart.
- Recently modified files.
- Directory hierarchy, including dependency directories marked as not scanned.
- File inventory with paths, extensions, sizes and modification times.
- Per-file metadata and extracted content where supported.
- Extraction and accessibility information.

The generated report files are excluded from later scans of the same repository so they do not recursively become inputs to their own reports.

---

## File-content support and limitations

The scanner records files even when the content extractor does not support their format. An unsupported file is included in the inventory and contributes to repository statistics; its contents are simply not extracted.

### Supported content types

- **Text and source files:** common programming-language, markup, configuration, data, script and text formats, including Python, Java, JavaScript/TypeScript, C/C++, C#, Go, Rust, Ruby, PHP, Swift, Kotlin, HTML, CSS, JSON, XML, YAML, TOML, INI, Markdown, reStructuredText, TXT, CSV, TSV, SQL, shell scripts, PowerShell scripts, batch files, logs and Jupyter notebooks.
- **Special text filenames:** files such as `Dockerfile`, `Makefile`, `.gitignore`, `.dockerignore`, `.gitattributes`, `.editorconfig`, `.npmrc`, `.nvmrc`, `.python-version` and `.gitmodules`.
- **Documents:** PDF and DOCX.

### Current limitations

- Excel workbooks such as `.xlsx` are detected and inventoried, but their contents are not currently extracted.
- Other unsupported formats are inventoried but not content-extracted.
- Image-only or scanned PDFs may not contain selectable text. OCR is not currently included.
- The default content-extraction limit is 50 MiB per file. Files above the configured limit are not extracted.
- Dependency directories named `.venv`, `venv`, `env`, `node_modules` and `__pycache__` are shown in the hierarchy, but their contents are intentionally not scanned.

---

## Logging

The application writes logs outside the repository being analyzed.

Default locations:

- **Windows:** `%LOCALAPPDATA%\RepoAnalyzer\logs\repo_analyzer.log`
- **macOS:** `~/Library/Logs/RepoAnalyzer/repo_analyzer.log`
- **Linux:** `$XDG_STATE_HOME/repo-analyzer/logs/repo_analyzer.log`, or `~/.local/state/repo-analyzer/logs/repo_analyzer.log` when `XDG_STATE_HOME` is not set.

Warnings and errors are also displayed in the terminal. Use `--log-level DEBUG` to record more detailed diagnostic information in the log file.

---

## Development and tests

The following instructions are for someone modifying the source code, not for an ordinary user installing the command.

From the project root, create and activate a development environment:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Run the CLI tests:

```powershell
python -m pytest .\test\test_cli.py -v
```

The project uses `pytest` for tests. The `[dev]` optional dependency group in `pyproject.toml` installs it alongside the runtime dependencies.

### Main project structure

```text
repo_analyzer/
├── install.ps1
├── pyproject.toml
├── requirements.txt
├── README.md
├── src/
│   └── repo_analyzer/
│       ├── analyzer.py           # Coordinates the analysis workflow
│       ├── cli.py                # Command-line interface and arguments
│       ├── content_extractor.py  # Reads supported file and document contents
│       ├── json_exporter.py      # Writes the JSON report
│       ├── logging_config.py     # Configures application logging
│       ├── models.py             # Dataclasses for report information
│       ├── pdf_exporter.py       # Builds the PDF report
│       ├── report_paths.py       # Determines report paths and exclusions
│       └── scanner.py            # Traverses directories and records files
└── test/
    └── test_cli.py               # CLI tests
```

### Runtime dependencies

Declared in `pyproject.toml`:

- `pymupdf` — PDF text extraction.
- `python-docx` — DOCX text extraction.
- `reportlab` (`>=4.2`) — PDF report generation.

The project requires Python `>=3.10`. `pytest` is included in the optional `dev` dependency group.

---

## Troubleshooting

### `repo-analyzer` is not recognized

1. Confirm the installation completed successfully.
2. Confirm that the Repository Analyzer project folder has not been moved or renamed.
3. Open a new PowerShell window. Existing terminal windows may still have an older PATH value.
4. Run `Get-Command repo-analyzer` to see whether PowerShell can locate the executable.
5. If the project was moved, run the installer again from the new project location:

   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass -Force; .\install.ps1
   ```

### Python 3 was not found during installation

Install Python 3.10 or later and ensure either the Python Launcher (`py`) or the `python` command is available in PATH. Then rerun the installer.

### Installation fails while downloading dependencies

Check the internet connection and rerun the installer. It reuses the existing `.venv` when present and runs `pip install .` again.

### A file is reported as unsupported

This is not necessarily an analysis failure. The file is still included in the repository inventory and statistics; its content format may simply not have an extractor yet.

### A report cannot be overwritten

Close the PDF or JSON report in any application that may be holding it open, check that you have write permission to the target directory, and run the command again.

---

## License

No license file is currently included in this project. Add an appropriate `LICENSE` file before distributing the project publicly or granting broader reuse rights.
