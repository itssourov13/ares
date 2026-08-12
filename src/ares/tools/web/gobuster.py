"""GoBuster tool — directory, file, and DNS content discovery."""

from __future__ import annotations

import re
from typing import Any

from ares.assessment.stages import default_wordlist
from ares.tools.base import BaseTool, ToolCapability, ToolResult

_PATH_RE = re.compile(r"^(/\S*)\s+\(Status:\s*(\d+)\)")


class GoBusterTool(BaseTool):
    name = "gobuster"
    description = "Directory, file, and DNS busting using wordlists"
    category = "web"
    is_aggressive = True
    output_format = "text"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        mode = kwargs.get("mode", "dir")
        wordlist = kwargs.get("wordlist") or default_wordlist()
        args = ["gobuster", mode]
        if wordlist:
            args.extend(["-w", wordlist])
        if kwargs.get("extensions"):
            args.extend(["-x", kwargs["extensions"]])
        args.extend(["-u", target.rstrip("/") + "/"])
        if kwargs.get("threads"):
            args.extend(["-t", str(kwargs["threads"])])
        if kwargs.get("status_codes"):
            args.extend(["-s", kwargs["status_codes"]])
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        for line in result.lines:
            match = _PATH_RE.match(line)
            if match:
                path, status = match.groups()
                findings.append({
                    "path": path,
                    "status": int(status),
                    "type": "directory" if status == "200" else "endpoint",
                })
        return findings

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("dir_busting", "Directory/file discovery", ["dir"], "text", True, False, True),
            ToolCapability("dns_enum", "DNS subdomain enumeration", ["dns"], "text", True, False, True),
        ]

