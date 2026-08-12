"""Parser registry — maps tool names to parser classes."""

from __future__ import annotations

from typing import Any

from ares.parsers.base import BaseParser, ParseResult
from ares.parsers.generic_parser import GenericParser
from ares.parsers.nmap_parser import NmapParser, NmapXmlParser
from ares.parsers.nuclei_parser import NucleiParser
from ares.parsers.sqlmap_parser import SQLMapParser

__all__ = [
    "BaseParser",
    "ParseResult",
    "GenericParser",
    "NmapParser",
    "NmapXmlParser",
    "NucleiParser",
    "SQLMapParser",
    "get_parser",
]


def get_parser(tool_name: str) -> BaseParser:
    """Return the most appropriate parser for a tool name."""
    tool = (tool_name or "").lower()
    if tool == "nmap":
        return NmapParser()
    if tool in ("nuclei",):
        return NucleiParser()
    if tool == "sqlmap":
        return SQLMapParser()
    return GenericParser(tool_name=tool)


def parse_output(tool_name: str, output: str, **kwargs: Any) -> ParseResult:
    """One-call convenience: parse raw output for a tool."""
    return get_parser(tool_name).parse(output, **kwargs)

