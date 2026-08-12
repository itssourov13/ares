"""Waybackurls tool — historical URL retrieval from the Wayback Machine."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult


class WaybackurlsTool(BaseTool):
    name = "waybackurls"
    description = "Fetch historical URLs from the Wayback Machine"
    category = "recon"
    is_aggressive = False
    output_format = "text"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["waybackurls"]
        if kwargs.get("dates", False):
            args.append("-dates")
        if kwargs.get("no_subs", False):
            args.append("-no-subs")
        args.append(target)
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        urls = [line.strip() for line in result.lines if line.strip()]
        return [{"url": url, "type": "url"} for url in urls]

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("url_discovery", "Wayback Machine URL retrieval", [], "text", True, False, False),
        ]

