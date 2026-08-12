"""HTTPx tool implementation — HTTP probing and response analysis."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult


class HTTPxTool(BaseTool):
    name = "httpx"
    description = "HTTP probing, status codes, titles, and technology detection"
    category = "web"
    output_format = "json"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["httpx", "-u", target, "-json", "-silent"]
        if kwargs.get("tech_detect", True):
            args.append("-tech-detect")
        if kwargs.get("status_code", True):
            args.append("-status-code")
        if kwargs.get("title", True):
            args.append("-title")
        if kwargs.get("follow_redirects", True):
            args.append("-follow-redirects")
        if kwargs.get("threads"):
            args.extend(["-t", str(kwargs["threads"])])
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        for line in result.lines:
            try:
                import json
                data = json.loads(line)
                findings.append(data)
            except json.JSONDecodeError:
                continue
        return findings
