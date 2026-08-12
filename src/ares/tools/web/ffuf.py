"""FFUF tool — web fuzzing and directory discovery."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult


class FFUFTool(BaseTool):
    name = "ffuf"
    description = "Fast web fuzzer for directory, file, and parameter discovery"
    category = "web"
    is_aggressive = True
    output_format = "json"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        wordlist = kwargs.get("wordlist", "/usr/share/wordlists/dirbuster/directory-list-2.3-medium.txt")
        args = ["ffuf", "-u", f"{target}/FUZZ", "-w", wordlist, "-json", "-silent"]
        if kwargs.get("extensions"):
            args.extend(["-e", kwargs["extensions"]])
        if kwargs.get("recursion", True):
            args.append("-recursion")
        if kwargs.get("recursion_depth"):
            args.extend(["-recursion-depth", str(kwargs["recursion_depth"])])
        if kwargs.get("threads"):
            args.extend(["-t", str(kwargs["threads"])])
        if kwargs.get("rate_limit"):
            args.extend(["-rate", str(kwargs["rate_limit"])])
        if kwargs.get("mc"):
            args.extend(["-mc", kwargs["mc"]])
        if kwargs.get("fc"):
            args.extend(["-fc", kwargs["fc"]])
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        for line in result.lines:
            try:
                import json
                data = json.loads(line)
                findings.append({
                    "url": data.get("url", ""),
                    "status": data.get("status", 0),
                    "size": data.get("length", 0),
                    "words": data.get("words", 0),
                    "lines": data.get("lines", 0),
                    "type": "discovered_path",
                    "tool": "ffuf",
                })
            except json.JSONDecodeError:
                parts = line.split()
                if len(parts) >= 4:
                    findings.append({
                        "status": parts[0] if parts[0].isdigit() else 0,
                        "size": parts[1] if len(parts) > 1 else "",
                        "url": parts[-1],
                        "type": "discovered_path",
                        "tool": "ffuf",
                    })
        return findings
