"""Amass tool — comprehensive subdomain enumeration with OSINT."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult
from ares.utils.helpers import extract_host


class AmassTool(BaseTool):
    name = "amass"
    description = "In-depth subdomain enumeration and OSINT collection"
    category = "recon"
    is_aggressive = True
    output_format = "json"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["amass", "enum", "-d", extract_host(target)]
        if kwargs.get("passive", True):
            args.append("-passive")
        if kwargs.get("active"):
            args.append("-active")
        if kwargs.get("bruteforce"):
            args.append("-brute")
        if kwargs.get("min_recursive"):
            args.extend(["-min-for-recursive", str(kwargs["min_recursive"])])
        if kwargs.get("config"):
            args.extend(["-config", kwargs["config"]])
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        for line in result.lines:
            stripped = line.strip()
            # Skip amass section headers / status lines (they contain spaces
            # or no dot and are not subdomain names).
            if not stripped or " " in stripped or "." not in stripped:
                continue
            try:
                import json
                data = json.loads(line)
                findings.append({
                    "subdomain": data.get("name", ""),
                    "addresses": [a.get("ip", "") for a in data.get("addresses", [])],
                    "type": "subdomain",
                    "tool": "amass",
                    "source": data.get("discovered_by", ""),
                })
            except json.JSONDecodeError:
                findings.append({"subdomain": stripped, "type": "subdomain", "tool": "amass"})
        return findings



