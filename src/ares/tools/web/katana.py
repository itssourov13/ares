"""Katana tool — web crawling and endpoint discovery."""

from __future__ import annotations

import json
from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult


class KatanaTool(BaseTool):
    name = "katana"
    description = "Web crawler and endpoint discovery"
    category = "web"
    is_aggressive = True
    output_format = "json"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["katana", "-u", target, "-jsonl", "-silent"]
        if kwargs.get("depth"):
            args.extend(["-d", str(kwargs["depth"])])
        if kwargs.get("scope"):
            args.extend(["-scope", kwargs["scope"]])
        if kwargs.get("jc", False):
            args.append("-jc")
        if kwargs.get("js_crawl", False):
            args.append("-jscrawl")
        if kwargs.get("max_pages"):
            args.extend(["-c", str(kwargs["max_pages"])])
        if kwargs.get("field"):
            args.extend(["-f", kwargs["field"]])
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        for line in result.lines:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(entry, dict) and entry.get("request", {}).get("endpoint"):
                findings.append({
                    "endpoint": entry["request"]["endpoint"],
                    "method": entry["request"].get("method", "GET"),
                    "type": "endpoint",
                })
        return findings

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("crawling", "Web crawling and endpoint discovery", ["-jsonl"], "json", True, False, True),
            ToolCapability("js_analysis", "JavaScript endpoint extraction", ["-jc"], "json", True, False, True),
        ]

