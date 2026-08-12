"""Generic catch-all parser for tools without dedicated parsers.

Uses the heuristic extractors from :mod:`ares.llm.base` so any tool
output can still yield structured findings for the pipeline.
"""

from __future__ import annotations

from typing import Any

from ares.llm.base import _heuristic_findings
from ares.parsers.base import BaseParser, ParseResult


class GenericParser(BaseParser):
    """Parse arbitrary tool output via heuristic pattern matching."""

    name = "generic"

    def __init__(self, tool_name: str = "") -> None:
        self.tool_name = tool_name or "generic"

    def parse(self, output: str, **kwargs: Any) -> ParseResult:
        entries = _heuristic_findings(self.tool_name, output)
        return ParseResult(tool=self.tool_name, entries=entries, raw=output)

