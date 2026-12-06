
from __future__ import annotations

import logging
import os
import sys

from pathlib import Path


# --------------------------------------------------
# Logging configuration
# --------------------------------------------------

LOGGER_NAME = "repo_analyzer"

LOG_FORMAT = (
    "%(asctime)s | "
    "%(levelname)-8s | "
    "%(name)s | "
    "%(message)s"
)

DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


# --------------------------------------------------
# Default log-file location
# --------------------------------------------------

def get_default_log_path() -> Path:
    """
    Return the application's default log-file location.

    Logs are stored outside the repository being analyzed.
    """

    if os.name == "nt":

        base_path = Path(
            os.environ.get(
                "LOCALAPPDATA",
                Path.home() / "AppData" / "Local",
            )
        )

        return (
            base_path
            / "RepoAnalyzer"
            / "logs"
            / "repo_analyzer.log"
        )

    if sys.platform == "darwin":

        return (
            Path.home()
            / "Library"
            / "Logs"
            / "RepoAnalyzer"
            / "repo_analyzer.log"
        )

    base_path = Path(
        os.environ.get(
            "XDG_STATE_HOME",
            Path.home() / ".local" / "state",
        )
    )

    return (
        base_path
        / "repo-analyzer"
        / "logs"
        / "repo_analyzer.log"
    )


# --------------------------------------------------
# Logger configuration
# --------------------------------------------------

def configure_logging(
    file_level: int = logging.INFO,
    console_level: int = logging.WARNING,
    log_path: str | Path | None = None,
) -> Path | None:
    """
    Configure logging for the entire Repository Analyzer package.

    File handler:
        Records application events to a persistent log file.

    Console handler:
        Displays warnings and errors in the terminal.

    Returns:
        Path to the log file when file logging succeeds.
        None if the log file cannot be created.
    """

    logger = logging.getLogger(LOGGER_NAME)

    # Allow all log levels through the package logger.
    # Individual handlers decide which messages they process.
    logger.setLevel(logging.DEBUG)

    # Prevent messages from being duplicated by the root logger.
    logger.propagate = False

    # Remove previous handlers to avoid duplicate log messages.
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        fmt=LOG_FORMAT,
        datefmt=DATE_FORMAT,
    )

    # --------------------------------------------------
    # Console handler
    # --------------------------------------------------

    console_handler = logging.StreamHandler(sys.stderr)

    console_handler.setLevel(console_level)
    console_handler.setFormatter(formatter)

    logger.addHandler(console_handler)

    # --------------------------------------------------
    # File handler
    # --------------------------------------------------

    output_path = (
        Path(log_path).expanduser()
        if log_path is not None
        else get_default_log_path()
    )

    try:

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        file_handler = logging.FileHandler(
            output_path,
            mode="a",
            encoding="utf-8",
        )

        file_handler.setLevel(file_level)
        file_handler.setFormatter(formatter)

        logger.addHandler(file_handler)

    except OSError as error:

        logger.warning(
            "File logging could not be initialized: %s",
            error,
        )

        return None

    logger.info("Logging initialized.")
    logger.info("Log file location: %s", output_path)

    return output_path


# --------------------------------------------------
# Logger factory
# --------------------------------------------------

def get_logger(module_name: str) -> logging.Logger:
    """
    Return a logger associated with the Repository Analyzer package.
    """

    return logging.getLogger(module_name)
