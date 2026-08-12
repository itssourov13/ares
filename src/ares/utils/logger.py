"""Logging infrastructure for ARES framework."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.logging import RichHandler
from rich.theme import Theme
from rich.traceback import install as install_rich_tracebacks

from ares.config.defaults import LOGS_DIR

# Install rich tracebacks globally
install_rich_tracebacks(show_locals=False)


# Custom theme for ARES logging
ARES_THEME = Theme(
    {
        "logging.level.debug": "dim cyan",
        "logging.level.info": "green",
        "logging.level.warning": "yellow",
        "logging.level.error": "bold red",
        "logging.level.critical": "bold red on white",
        "ares.target": "bold cyan",
        "ares.tool": "bold magenta",
        "ares.success": "bold green",
        "ares.failure": "bold red",
        "ares.highlight": "bold yellow",
        "ares.ai": "bold blue",
    }
)


class ARESLoggerAdapter(logging.LoggerAdapter):
    """Logger adapter that adds ARES-specific context."""

    def __init__(self, logger: logging.Logger, extra: dict[str, Any] | None = None) -> None:
        super().__init__(logger, extra or {})

    def process(
        self, msg: str, kwargs: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        extra = kwargs.get("extra", {})
        if "target" in extra:
            msg = f"[ares.target]{extra['target']}[/ares.target] | {msg}"
        if "tool" in extra:
            msg = f"[ares.tool]{extra['tool']}[/ares.tool] | {msg}"
        return msg, kwargs


_console = Console(theme=ARES_THEME)


def get_logger(name: str) -> logging.Logger:
    """Get a configured logger instance.

    Args:
        name: Logger name, typically __name__

    Returns:
        Configured Logger instance
    """
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)

    # Rich console handler for stdout
    rich_handler = RichHandler(
        console=_console,
        show_path=False,
        show_time=True,
        rich_tracebacks=True,
        tracebacks_show_locals=False,
        markup=True,
    )
    rich_handler.setLevel(logging.INFO)
    logger.addHandler(rich_handler)

    # File handler for persistent logs
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        LOGS_DIR / "ares.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d | %(message)s"
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    return logger


def set_verbose(verbose: bool = True) -> None:
    """Enable verbose (debug) logging on console handler."""
    for handler in logging.getLogger("ares").handlers:
        if isinstance(handler, RichHandler):
            handler.setLevel(logging.DEBUG if verbose else logging.INFO)
            break


def get_console() -> Console:
    """Get the shared ARES console instance."""
    return _console
