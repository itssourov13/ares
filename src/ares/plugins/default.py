"""Default plugin — bundled with ARES.

Registers the ``diagnostics`` tool set and lifecycle hooks that log
assessment progress. This module is the ``ares.plugins.default`` entry
point referenced in pyproject.toml.
"""

from __future__ import annotations

from typing import Any

from ares.plugins.base import ARESPlugin
from ares.utils.logger import get_logger

_log = get_logger("ares.plugins.default")


class DefaultPlugin(ARESPlugin):
    """Ships with ARES; provides lifecycle hooks and a diagnostics tool."""

    name = "default"
    version = "1.0.0"
    description = "Default ARES plugin with lifecycle hooks and diagnostics"
    author = "ARES Team"

    def initialize(self) -> None:
        _log.debug("Default plugin initialized")

    def register_tools(self) -> dict[str, Any]:
        """Register a lightweight diagnostics tool."""
        from ares.tools.base import BaseTool, ToolCapability, ToolResult

        class DiagnosticsTool(BaseTool):
            name = "ares-diagnostics"
            description = "Reports framework and environment diagnostics"
            category = "misc"
            requires_target = False
            is_aggressive = False

            def _find_tool(self) -> Path | None:
                # This tool ships with the framework itself, so it is
                # "installed" whenever the package is importable.
                import sys
                from pathlib import Path as _Path

                try:
                    import ares.diagnostics  # noqa: F401
                except ImportError:
                    return None
                return _Path(sys.executable)

            def build_command(self, target: str, **kwargs: Any) -> list[str]:
                import sys

                return [sys.executable, "-m", "ares.diagnostics"]

            def parse_output(self, result: ToolResult) -> Any:
                return {"diagnostics": result.lines}

            def get_capabilities(self) -> list[ToolCapability]:
                return [
                    ToolCapability(
                        "diagnostics",
                        "Framework environment diagnostics",
                        requires_target=False,
                        is_aggressive=False,
                    )
                ]

        return {"ares-diagnostics": DiagnosticsTool()}

    def on_assessment_start(self, target: str) -> None:
        _log.info(f"Assessment started: {target}")

    def on_assessment_complete(self, findings: list[dict[str, Any]]) -> None:
        _log.info(f"Assessment complete: {len(findings)} findings")


plugin = DefaultPlugin()
__all__ = ["DefaultPlugin", "plugin"]




