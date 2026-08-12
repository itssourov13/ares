"""Report templates — simple string.Template based rendering.

Custom templates can be dropped into ``~/.ares/templates/`` as
``<name>.md`` / ``<name>.html`` and referenced via
``ReportingConfig.template``. Templates receive the full assessment dict
as ``$data`` (JSON-encoded for inline use) plus ``$target``, ``$summary``,
``$findings``, and ``$severity_counts`` convenience variables.
"""

from __future__ import annotations

import json
from pathlib import Path
from string import Template
from typing import Any

from ares.config.defaults import TEMPLATES_DIR
from ares.utils.logger import get_logger

_log = get_logger("ares.reporting.templates")

BUILTIN_TEMPLATES: dict[str, str] = {
    "default": "default",
    "compact": "compact",
    "executive": "executive",
}


class TemplateRenderer:
    """Renders a named template against assessment data."""

    def __init__(self, template_dir: Path | None = None) -> None:
        self._template_dir = Path(template_dir) if template_dir else TEMPLATES_DIR

    def template_path(self, name: str, extension: str = "md") -> Path | None:
        """Locate a template file, falling back to built-in defaults."""
        candidates = [
            self._template_dir / f"{name}.{extension}",
            self._template_dir / f"{name}.html",
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return None

    def render(
        self,
        template_name: str,
        data: dict[str, Any],
        extension: str = "md",
    ) -> str:
        """Render a template with the assessment data."""
        path = self.template_path(template_name, extension)
        if path is None:
            _log.warning(f"Template '{template_name}' not found; using fallback rendering")
            return self._fallback(data)

        try:
            source = path.read_text(encoding="utf-8")
            variables = {
                "data": json.dumps(data, indent=2, default=str),
                "target": data.get("target", {}).get("host", ""),
                "summary": data.get("summary", ""),
                "findings": json.dumps(data.get("findings", []), indent=2, default=str),
                "severity_counts": json.dumps(data.get("severity_counts", {}), default=str),
            }
            return Template(source).safe_substitute(**variables)
        except OSError as exc:
            _log.warning(f"Could not read template '{path}': {exc}")
            return self._fallback(data)

    @staticmethod
    def _fallback(data: dict[str, Any]) -> str:
        counts = data.get("severity_counts", {})
        return (
            f"# ARES Assessment — {data.get('target', {}).get('host', 'unknown')}\n\n"
            f"Findings: {len(data.get('findings', []))}\n"
            f"Severity: {counts}\n"
        )


def list_templates() -> list[str]:
    """List available template names."""
    names = list(BUILTIN_TEMPLATES)
    if TEMPLATES_DIR.exists():
        for path in TEMPLATES_DIR.iterdir():
            if path.is_file() and path.suffix in (".md", ".html"):
                names.append(path.stem)
    return sorted(set(names))

