"""Parser for nuclei output (JSONL and text formats)."""

from __future__ import annotations

import json
import re
from typing import Any

from ares.parsers.base import BaseParser, ParseResult


_TXT_RE = re.compile(
    r"\[(critical|high|medium|low|info|unknown)\]\s*"
    r"(\S+)\s+(\S+)(?:\s+\[(\w+)\])?"
)


class NucleiParser(BaseParser):
    """Parse nuclei JSONL output into structured vulnerability entries."""

    name = "nuclei"

    def parse(self, output: str, **kwargs: Any) -> ParseResult:
        entries: list[dict[str, Any]] = []
        for raw_line in output.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("[") and "]" in line:
                entry = self._parse_text_line(line)
            else:
                entry = self._parse_json_line(line)
            if entry:
                entries.append(entry)
        return ParseResult(tool=self.name, entries=entries, raw=output)

    @staticmethod
    def _parse_json_line(line: str) -> dict[str, Any] | None:
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return None
        if not isinstance(data, dict):
            return None
        severity = str(data.get("info", {}).get("severity", "info"))
        template = str(data.get("template-id", data.get("templateID", "unknown")))
        return {
            "template_id": template,
            "severity": severity,
            "host": data.get("host", ""),
            "matched_at": data.get("matched-at", ""),
            "name": data.get("info", {}).get("name", template),
            "description": data.get("info", {}).get("description", ""),
            "tags": data.get("info", {}).get("tags", []),
            "type": "vulnerability",
            "tool": "nuclei",
        }

    @staticmethod
    def _parse_text_line(line: str) -> dict[str, Any] | None:
        m = _TXT_RE.search(line)
        if not m:
            return None
        severity, template, host = m.groups()[:3]
        return {
            "template_id": template,
            "severity": severity,
            "host": host,
            "matched_at": host,
            "name": template,
            "description": f"Nuclei template '{template}' matched {host}",
            "tags": [],
            "type": "vulnerability",
            "tool": "nuclei",
        }

