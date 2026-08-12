"""Nikto tool — web server vulnerability scanner."""

from __future__ import annotations

import re
from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult

_OSVDB_RE = re.compile(r"^\+ (OSVDB-\d+):\s*(.+)$")


class NiktoTool(BaseTool):
    name = "nikto"
    description = "Web server vulnerability scanner"
    category = "web"
    is_aggressive = True
    output_format = "text"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["nikto", "-h", target, "-nointeractive"]
        if kwargs.get("port"):
            args.extend(["-p", str(kwargs["port"])])
        if kwargs.get("ssl", False):
            args.append("-ssl")
        if kwargs.get("tuning"):
            args.extend(["-Tuning", str(kwargs["tuning"])])
        if kwargs.get("max_time"):
            args.extend(["-maxtime", str(kwargs["max_time"])])
        if kwargs.get("format") == "json":
            args.extend(["-Format", "json"])
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        for line in result.lines:
            match = _OSVDB_RE.match(line)
            if match:
                osvdb, message = match.groups()
                findings.append({
                    "osvdb": osvdb,
                    "message": message,
                    "type": "vulnerability",
                })
        return findings

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("web_vuln_scan", "Web server vulnerability scanning", ["-nointeractive"], "text", True, False, True),
        ]

