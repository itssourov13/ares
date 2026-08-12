"""TUI entry point — launches the interactive CLI shell.

A full Textual-based TUI can replace this entry point later; for now the
interactive Rich CLI provides the same command surface.
"""

from __future__ import annotations

import asyncio


def main() -> None:
    """Launch the interactive ARES shell."""
    from ares.ui.cli import _interactive_mode

    try:
        asyncio.run(_interactive_mode())
    except KeyboardInterrupt:
        pass


def run() -> None:
    """Alias used by the ``ares-interactive`` console script entry point."""
    main()


if __name__ == "__main__":
    run()


