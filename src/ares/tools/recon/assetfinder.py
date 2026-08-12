"""Assetfinder tool — passive subdomain discovery via public sources."""

from __future__ import annotations

import json
from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult
from ares.utils.helpers import extract_host


class AssetfinderTool(BaseTool):
    name = "assetfinder"
    description = "Passive subdomain discovery from public datasets"
    category = "recon"
    is_aggressive = False
    output_format = "text"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["assetfinder", "--subs-only", extract_host(target)]
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        domains = [line.strip() for line in result.lines if line.strip()]
        return [{"domain": domain, "type": "subdomain"} for domain in domains]

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("subdomain_enum", "Passive subdomain discovery", ["--subs-only"], "text", True, False, False),
        ]



