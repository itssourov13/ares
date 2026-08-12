"""Subfinder tool — passive subdomain enumeration."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult
from ares.utils.helpers import extract_host


class SubfinderTool(BaseTool):
    name = "subfinder"
    description = "Fast passive subdomain enumeration"
    category = "recon"
    output_format = "list"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["subfinder", "-d", extract_host(target), "-silent"]
        if kwargs.get("recursive", True):
            args.append("-recursive")
        if kwargs.get("all_sources", True):
            args.append("-all")
        if kwargs.get("sources"):
            args.extend(["-sources", kwargs["sources"]])
        if kwargs.get("threads"):
            args.extend(["-t", str(kwargs["threads"])])
        if kwargs.get("max_time"):
            args.extend(["-nW", str(kwargs["max_time"])])
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        return [{"subdomain": line.strip(), "type": "subdomain", "tool": "subfinder"}
                for line in result.lines if line.strip()]

