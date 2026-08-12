"""UI layer: interactive CLI, prompts, and console helpers."""

from ares.ui.cli import ARESCLI
from ares.ui.console import dim, error, info, section, success, table, warning
from ares.ui.progress import progress_bar, spinner

__all__ = [
    "ARESCLI",
    "dim",
    "error",
    "info",
    "progress_bar",
    "section",
    "spinner",
    "success",
    "table",
    "warning",
]

