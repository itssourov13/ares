"""GAU tool — fetch known URLs from the Wayback Machine and more."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult


class GAUTool(BaseTool):
    name = "gau"
    description = "Fetch known URLs from archive sources (Wayback, OTX, etc.)"
    category = "recon"
    is_aggressive = False
    output_format = "text"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["gau"]
        if kwargs.get("subdomains", False):
            args.append("--subs")
        if kwargs.get("threads"):
            args.extend(["--threads", str(kwargs["threads"])])
        if kwargs.get("json", False):
            args.append("--json")
        args.append(target)
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        urls = [line.strip() for line in result.lines if line.strip()]
        return [{"url": url, "type": "url"} for url in urls]

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("url_discovery", "Historical URL discovery", [], "text", True, False, False),
        ]

