"""JSON report generator — machine-readable assessment output."""

from __future__ import annotations

import json
from typing import Any

from ares import VERSION
from ares.reporting.base import ReportGenerator


class JSONReport(ReportGenerator):
    """Renders the full assessment result as pretty-printed JSON."""

    name = "json"
    label = "JSON Report"
    extension = "json"

    def render(self, result: AssessmentResult | dict[str, Any]) -> str:
        data = self.as_dict(result)
        rendered = self._render_template(self.settings.template, data)
        if rendered is not None:
            return rendered
        envelope = {
            "report": {
                "format": "ares-json-report",
                "version": 1,
                "generated_at": VERSION,
            },
            **data,
        }
        return json.dumps(envelope, indent=2, default=str)



