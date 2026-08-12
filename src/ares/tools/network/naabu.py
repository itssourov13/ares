"""Naabu tool — fast SYN port scanning."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult
from ares.utils.helpers import extract_host_port


class NaabuTool(BaseTool):
    name = "naabu"
    description = "Fast port scanning with SYN and connect scans"
    category = "network"
    is_aggressive = True
    output_format = "json"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["naabu", "-host", extract_host_port(target), "-json", "-silent"]
        if kwargs.get("ports"):
            args.extend(["-p", str(kwargs["ports"])])
        if kwargs.get("top_ports"):
            args.extend(["-top-ports", str(kwargs["top_ports"])])
        if kwargs.get("rate"):
            args.extend(["-rate", str(kwargs["rate"])])
        if kwargs.get("exclude_cdn", False):
            args.append("-ec")
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        findings = []
        seen = set()
        import json

        for line in result.lines:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(entry, dict) and entry.get("port"):
                host = entry.get("ip") or entry.get("host") or ""
                key = (host, entry.get("port"), entry.get("protocol", "tcp"))
                if key in seen:
                    continue
                seen.add(key)
                findings.append({
                    "host": host,
                    "port": entry.get("port"),
                    "protocol": entry.get("protocol", "tcp"),
                    "type": "open_port",
                })
        return findings

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("port_scan", "Fast SYN port scanning", ["-json"], "json", True, False, True),
        ]



