import logging
import re
import sys
from pathlib import Path
from typing import Optional

try:
    from importlib import metadata as importlib_metadata
except ImportError:  # pragma: no cover - Python <3.8 fallback
    try:
        import importlib_metadata  # type: ignore
    except ImportError:  # pragma: no cover - backport not installed
        importlib_metadata = None  # type: ignore


def _load_version() -> str:
    if importlib_metadata is not None:
        try:
            return importlib_metadata.version("mf_media")
        except importlib_metadata.PackageNotFoundError:
            pass
        pyproject_path = Path(__file__).resolve().parent.parent / "pyproject.toml"
        if pyproject_path.is_file():
            text = pyproject_path.read_text(encoding="utf-8")
            match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
            if match:
                return match.group(1)
    return "unknown"


__version__ = _load_version()


def setup_logging(
    level: int = logging.INFO,
    format_str: Optional[str] = None,
    filename: Optional[str] = None,
    include_timestamp: bool = False,
    include_name: bool = False,
) -> logging.Logger:
    """
    Set up logging for the mf_media package.

    Parameters
    ----------
    level : int
        Logging level (e.g., logging.INFO, logging.DEBUG)
    format_str : str, optional
        Custom format string for log messages
    filename : str, optional
        If provided, log to this file instead of console

    Returns
    -------
    logging.Logger
        Configured logger instance
    """
    if format_str is None:
        if include_timestamp and include_name:
            format_str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        elif include_timestamp:
            format_str = "%(asctime)s - %(levelname)s - %(message)s"
        elif include_name:
            format_str = "%(name)s - %(levelname)s - %(message)s"
        else:
            format_str = "%(levelname)s - %(message)s"

    # Configure root logger
    logging.basicConfig(
        level=level,
        format=format_str,
        handlers=[
            (
                logging.FileHandler(filename)
                if filename
                else logging.StreamHandler(sys.stdout)
            )
        ],
        force=True,
    )

    # Get package logger
    logger = logging.getLogger("mf_media")
    return logger


# Set up default logger for the package
logger = setup_logging()


def get_logger(name: str = "mf_media") -> logging.Logger:
    """Get a logger instance for the mf_media package."""
    return logging.getLogger(name)


def set_log_level(level: int) -> None:
    """Set the logging level for all mf_media loggers."""
    loggers = [
        "mf_media",
        "mf_media.routines",
        "mf_media.compressor",
        "mf_media.main",
        "mf_media.gui",
    ]
    for logger_name in loggers:
        logging.getLogger(logger_name).setLevel(level)


# Export public API
__all__ = ["setup_logging", "get_logger", "set_log_level", "logger", "__version__"]
