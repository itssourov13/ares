"""Dirsearch tool — web path discovery."""

from __future__ import annotations

import json
from typing import Any

from ares.assessment.stages import default_wordlist
from ares.tools.base import BaseTool, ToolCapability, ToolResult


class DirsearchTool(BaseTool):
    name = "dirsearch"
    description = "Web path discovery via recursive brute force"
    category = "web"
    is_aggressive = True
    output_format = "json"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["dirsearch", "-u", target, "--format=json", "-o", "-"]
        wordlist = kwargs.get("wordlist") or default_wordlist()
        if wordlist:
            args.extend(["-w", wordlist])
        if kwargs.get("recursive", False):
            args.append("-r")
        if kwargs.get("extensions"):
            args.extend(["-e", kwargs["extensions"]])
        if kwargs.get("threads"):
            args.extend(["-t", str(kwargs["threads"])])
        if kwargs.get("exclude_status"):
            args.extend(["-x", kwargs["exclude_status"]])
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        data = result.json()
        findings = []
        if isinstance(data, dict):
            for path, info in (data.get("results") or {}).items():
                status = info.get("status") if isinstance(info, dict) else None
                findings.append({
                    "path": path,
                    "status": status,
                    "type": "endpoint",
                })
        return findings

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("path_discovery", "Recursive web path discovery", ["-r"], "json", True, False, True),
        ]

