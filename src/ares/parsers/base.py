"""Base parser abstraction for security tool output.

Every parser consumes raw ``ToolResult``/text output and produces a
normalized, structured representation (typically a list of dicts) that
downstream stages and the reporting layer can consume regardless of the
source tool.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ParseResult:
    """Normalized output of a tool parser."""

    tool: str
    entries: list[dict[str, Any]] = field(default_factory=list)
    raw: str = ""
    error: str | None = None

    def __bool__(self) -> bool:
        return bool(self.entries)


class BaseParser(abc.ABC):
    """Abstract parser interface."""

    name: str = "base"

    @abc.abstractmethod
    def parse(self, output: str, **kwargs: Any) -> ParseResult:
        """Parse raw tool output into structured entries."""
        raise NotImplementedError

    def parse_result(self, result: Any, **kwargs: Any) -> ParseResult:
        """Parse a tool result object (duck-typed ``stdout``/``stderr``)."""
        output = getattr(result, "stdout", "") or ""
        stderr = getattr(result, "stderr", "") or ""
        parsed = self.parse(output, **kwargs)
        if not parsed.entries and stderr:
            parsed.error = stderr.strip()[:500] or None
        return parsed

