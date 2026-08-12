"""Base plugin class — Hermes-style plugin interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class ARESPlugin(ABC):
    """Base class for all ARES plugins.

    Hermes Agent-inspired two-surface plugin system:
    - pip entry_points (ares.plugins)
    - Directory-based (~/.ares/plugins/)
    """

    name: str = ""
    version: str = "1.0.0"
    description: str = ""
    author: str = ""

    @abstractmethod
    def initialize(self) -> None:
        """Initialize the plugin."""
        ...

    def register_tools(self) -> dict[str, Any]:
        """Register custom tools. Override to provide tools."""
        return {}

    def register_parsers(self) -> dict[str, Any]:
        """Register custom parsers. Override to provide parsers."""
        return {}

    def register_workflows(self) -> list[dict[str, Any]]:
        """Register custom workflows. Override to provide workflows."""
        return []

    def register_commands(self) -> dict[str, Any]:
        """Register custom CLI commands. Override to provide commands."""
        return {}

    def on_assessment_start(self, target: str) -> None:
        """Hook called when an assessment starts."""
        pass

    def on_assessment_complete(self, findings: list[dict[str, Any]]) -> None:
        """Hook called when an assessment completes."""
        pass

    def on_finding(self, finding: dict[str, Any]) -> dict[str, Any] | None:
        """Hook called for each finding. Return modified finding or None to skip."""
        return finding
