"""Parser for sqlmap output (text and JSON modes)."""

from __future__ import annotations

import json
import re
from typing import Any

from ares.parsers.base import BaseParser, ParseResult


_VULN_RE = re.compile(
    r"Parameter:\s*(\S+).*?(?:is vulnerable|appears to be injectable)",
    re.IGNORECASE | re.DOTALL,
)
_BANNER_RE = re.compile(r"banner:\s*'(.*)'")
_DBMS_RE = re.compile(r"web application technology:\s*(.+)", re.IGNORECASE)


class SQLMapParser(BaseParser):
    """Extract injection points and database fingerprints from sqlmap."""

    name = "sqlmap"

    def parse(self, output: str, **kwargs: Any) -> ParseResult:
        entries: list[dict[str, Any]] = []

        # JSON mode
        try:
            data = json.loads(output)
            if isinstance(data, list):
                for item in data:
                    entries.append({
                        "type": "vulnerability",
                        "tool": "sqlmap",
                        "severity": "high",
                        "title": f"SQL injection: {item.get('url', '')}",
                        "payload": item.get("payload", ""),
                        "parameter": item.get("parameter", ""),
                        "evidence": json.dumps(item)[:500],
                    })
                return ParseResult(tool=self.name, entries=entries, raw=output)
        except json.JSONDecodeError:
            pass

        for match in _VULN_RE.finditer(output):
            param = match.group(1)
            block = match.group(0)[:400]
            entries.append({
                "type": "vulnerability",
                "tool": "sqlmap",
                "severity": "high",
                "title": f"SQL injection in parameter '{param}'",
                "parameter": param,
                "evidence": block,
            })

        banner = _BANNER_RE.search(output)
        if banner:
            entries.append({
                "type": "information",
                "tool": "sqlmap",
                "severity": "info",
                "title": f"Database banner: {banner.group(1)}",
                "evidence": banner.group(0),
            })

        return ParseResult(tool=self.name, entries=entries, raw=output)

