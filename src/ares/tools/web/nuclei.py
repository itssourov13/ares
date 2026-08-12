"""Nuclei tool implementation — template-based vulnerability scanning."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult


class NucleiTool(BaseTool):
    name = "nuclei"
    description = "Fast, template-based vulnerability scanning"
    category = "web"
    is_aggressive = True
    output_format = "json"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["nuclei", "-u", target, "-json", "-silent"]
        if kwargs.get("severity"):
            args.extend(["-severity", kwargs["severity"]])
        if kwargs.get("tags"):
            args.extend(["-tags", kwargs["tags"]])
        if kwargs.get("templates"):
            args.extend(["-t", kwargs["templates"]])
        if kwargs.get("rate_limit"):
            args.extend(["-rl", str(kwargs["rate_limit"])])
        if kwargs.get("concurrency"):
            args.extend(["-c", str(kwargs["concurrency"])])
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        for line in result.lines:
            try:
                import json
                data = json.loads(line)
                findings.append({
                    "title": data.get("info", {}).get("name", data.get("template-id", "")),
                    "severity": data.get("info", {}).get("severity", "unknown"),
                    "type": "vulnerability",
                    "template": data.get("template-id", ""),
                    "matched": data.get("matched-at", ""),
                    "url": data.get("url", ""),
                    "description": data.get("info", {}).get("description", ""),
                    "remediation": data.get("info", {}).get("remediation", ""),
                    "cve": data.get("info", {}).get("classification", {}).get("cve-id", []),
                    "tool": "nuclei",
                    "evidence": data.get("extracted-results", []),
                })
            except json.JSONDecodeError:
                continue
        return findings
