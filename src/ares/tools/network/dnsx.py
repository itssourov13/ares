"""DNSx tool — fast DNS probing and record resolution."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult
from ares.utils.helpers import extract_host


class DNSxTool(BaseTool):
    name = "dnsx"
    description = "Fast DNS probing and record resolution"
    category = "network"
    is_aggressive = False
    output_format = "text"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["dnsx"]
        if kwargs.get("record") in ("A", "AAAA", "CNAME", "MX", "TXT", "NS", "SOA"):
            args.append(f"-{kwargs['record'].lower()}")
        elif kwargs.get("record"):
            args.append(f"-{kwargs['record']}")
        if kwargs.get("resp", False):
            args.append("-resp")
        if kwargs.get("silent", True):
            args.append("-silent")
        args.extend(["-l", extract_host(target)])
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        records = [line.strip() for line in result.lines if line.strip()]
        return [{"record": record, "type": "dns_record"} for record in records]

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("dns_probe", "DNS resolution and probing", ["-silent"], "text", True, False, False),
        ]



