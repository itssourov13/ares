"""Progress display helpers for long-running operations."""

from __future__ import annotations

import contextlib
from typing import Any, Iterator

from ares.utils.logger import get_console


@contextlib.contextmanager
def spinner(description: str = "Working...") -> Iterator[None]:
    """Run a block with a spinner; falls back to plain output.

    Usage:
        with spinner("Scanning target"):
            await tool.execute(target)
    """
    console = get_console()
    try:
        from rich.progress import Progress, SpinnerColumn, TextColumn

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            transient=True,
        ) as progress:
            task = progress.add_task(description, total=None)
            try:
                yield
            finally:
                progress.stop_task(task)
    except ImportError:
        console.print(f"[dim]{description}...[/]")
        try:
            yield
        finally:
            pass


@contextlib.contextmanager
def progress_bar(
    total: int, description: str = "Processing..."
) -> Iterator[Any]:
    """Run a block with a determinate progress bar.

    Yields an ``advance`` callable. Falls back to plain output if Rich
    progress is unavailable.
    """
    console = get_console()
    try:
        from rich.progress import BarColumn, Progress, TextColumn

        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            console=console,
            transient=True,
        ) as progress:
            task = progress.add_task(description, total=total)

            def advance(amount: int = 1) -> None:
                progress.advance(task, amount)

            try:
                yield advance
            finally:
                progress.stop_task(task)
    except ImportError:
        console.print(f"[dim]{description}[/]")

        def advance(amount: int = 1) -> None:
            pass

        try:
            yield advance
        finally:
            pass

