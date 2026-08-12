"""Console helpers — rich output with consistent styling."""

from __future__ import annotations

from typing import Any

from ares.utils.logger import get_console


def info(message: str, **kwargs: Any) -> None:
    """Print an informational message."""
    get_console().print(f"[cyan]{message}[/]", **kwargs)


def success(message: str, **kwargs: Any) -> None:
    """Print a success message."""
    get_console().print(f"[bold green]✓ {message}[/]", **kwargs)


def warning(message: str, **kwargs: Any) -> None:
    """Print a warning message."""
    get_console().print(f"[yellow]⚠ {message}[/]", **kwargs)


def error(message: str, **kwargs: Any) -> None:
    """Print an error message."""
    get_console().print(f"[bold red]✗ {message}[/]", **kwargs)


def section(title: str) -> None:
    """Print a section header."""
    get_console().print(f"\n[bold magenta]── {title} {'─' * max(0, 60 - len(title))}[/]")


def dim(message: str, **kwargs: Any) -> None:
    """Print muted text."""
    get_console().print(f"[dim]{message}[/]", **kwargs)


def table(headers: list[str], rows: list[list[Any]]) -> None:
    """Print a table with the given headers and rows."""
    try:
        from rich.table import Table

        table_obj = Table(show_header=True, header_style="bold cyan")
        for header in headers:
            table_obj.add_column(str(header))
        for row in rows:
            table_obj.add_row(*[str(cell) for cell in row])
        get_console().print(table_obj)
    except ImportError:
        for header in headers:
            print(header, end="\t")
        print()
        for row in rows:
            print("\t".join(str(cell) for cell in row))

