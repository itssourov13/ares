"""cURL tool — HTTP request primitive."""

from __future__ import annotations

import json
from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult


class CurlTool(BaseTool):
    name = "curl"
    description = "HTTP request utility for endpoint probing"
    category = "misc"
    requires_target = False
    is_aggressive = False
    output_format = "text"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        args = ["curl", "-sS", "-L"]
        if kwargs.get("method"):
            args.extend(["-X", str(kwargs["method"])])
        if kwargs.get("data"):
            args.extend(["-d", str(kwargs["data"])])
        if kwargs.get("headers"):
            for header in kwargs["headers"]:
                args.extend(["-H", str(header)])
        if kwargs.get("timeout"):
            args.extend(["--max-time", str(kwargs["timeout"])])
        if kwargs.get("follow", True):
            pass  # -L already included
        args.append(target)
        return args

    def parse_output(self, result: ToolResult) -> list[dict[str, Any]]:
        if not result.stdout:
            return []
        return [{"body_excerpt": result.stdout[:2000], "type": "http_response"}]

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("http_request", "Raw HTTP request/response", ["-sS"], "text", True, False, False),
        ]

