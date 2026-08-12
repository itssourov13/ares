"""WAFW00F tool — WAF detection and fingerprinting."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult


class Wafw00fTool(BaseTool):
    name = "wafw00f"
    description = "Web application firewall detection"
    category = "web"
    is_aggressive = False
    output_format = "text"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["wafw00f", target]
        if kwargs.get("verbose", False):
            args.append("-v")
        if kwargs.get("follow_redirects", True):
            args.append("-r")
        if kwargs.get("find_all", False):
            args.append("-a")
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        for line in result.lines:
            if "is behind" in line and "WAF" in line:
                waf_name = line.split("WAF")[0].split("behind")[-1].strip()
                findings.append({
                    "waf": waf_name or "unknown",
                    "type": "waf",
                })
        return findings

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("waf_detection", "Detect WAF presence and vendor", [], "text", True, False, False),
        ]

