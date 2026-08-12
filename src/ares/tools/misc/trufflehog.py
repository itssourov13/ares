"""TruffleHog tool — secret and credential scanning."""

from __future__ import annotations

import json
from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult


class TruffleHogTool(BaseTool):
    name = "trufflehog"
    description = "Secret and credential discovery in repos and filesystems"
    category = "misc"
    is_aggressive = False
    output_format = "json"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        source = kwargs.get("source", "filesystem")
        args = ["trufflehog", source, "--json"]
        if kwargs.get("only_verified", False):
            args.append("--only-verified")
        if kwargs.get("no_updates", True):
            args.append("--no-update")
        args.append(target)
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        for line in result.lines:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(entry, dict) and entry.get("DetectorName"):
                findings.append({
                    "detector": entry.get("DetectorName"),
                    "secret_type": entry.get("DecoderName", ""),
                    "raw": entry.get("Raw", ""),
                    "path": entry.get("SourceMetadata", {}).get("Data", {}).get("Filesystem", {}).get("file", ""),
                    "verified": entry.get("Verified", False),
                    "type": "secret",
                })
        return findings

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("secret_scan", "Secret and credential scanning", ["--json"], "json", True, False, False),
        ]

