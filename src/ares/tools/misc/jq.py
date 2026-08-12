"""jq tool — JSON processing utility."""

from __future__ import annotations

from typing import Any

from ares.tools.base import BaseTool, ToolCapability, ToolResult


class JQTool(BaseTool):
    name = "jq"
    description = "JSON query and transformation utility"
    category = "misc"
    requires_target = False
    is_aggressive = False
    output_format = "text"

    def build_command(self, target: str, **kwargs: Any) -> list[str]:
        expression = kwargs.get("expression", ".")
        args = ["jq", str(expression)]
        if kwargs.get("raw", False):
            args.insert(1, "-r")
        if kwargs.get("compact", False):
            args.insert(1, "-c")
        if kwargs.get("input_file"):
            args.append(str(kwargs["input_file"]))
        return args

    def parse_output(self, result: ToolResult) -> Any:
        try:
            return result.json()
        except Exception:
            return [{"raw": line} for line in result.lines]

    def get_capabilities(self) -> list[ToolCapability]:
        return [
            ToolCapability("json_processing", "JSON query/transform", [], "text", False, False, False),
        ]

