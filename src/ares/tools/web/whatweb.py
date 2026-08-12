"""WhatWeb tool — web technology fingerprinting."""

from __future__ import annotations

import re
from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult

_TECH_RE = re.compile(r"^([^\s\[\]]+)\s*\[?([^\[\]]*)\]?\s*$")


class WhatWebTool(BaseTool):
    name = "whatweb"
    description = "Web technology fingerprinting"
    category = "web"
    is_aggressive = False
    output_format = "text"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["whatweb", "--color=never", "--no-errors"]
        if kwargs.get("aggression"):
            args.append(f"--aggression={kwargs['aggression']}")
        if kwargs.get("quiet", True):
            args.append("--quiet")
        args.append(target)
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        for line in result.lines:
            if ":" not in line and "," not in line:
                continue
            # whatweb output: "http://host [200 OK] Title[...], Tech[ver], ..."
            if "[" in line:
                techs = re.findall(r"([A-Za-z][A-Za-z0-9 _.-]+?)(?:\[[^\]]*\])?", line.split("]", 1)[-1])
                findings.append({
                    "technologies": [t.strip() for t in techs if t.strip()],
                    "type": "technology",
                })
        return findings

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("tech_fingerprint", "Web technology fingerprinting", [], "text", True, False, False),
        ]

