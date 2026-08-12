"""Report generator interface — one abstraction for every output format."""

from __future__ import annotations

import abc
from pathlib import Path
from typing import Any

from ares.config.settings import ReportingConfig
from ares.models.assessment import AssessmentResult
from ares.utils.helpers import ensure_dir, now_iso, safe_filename
from ares.utils.logger import get_logger


#: Format name -> default Jinja2 file in ``ares/reporting/templates``.
#: A configured template name is resolved as ``<name>.<extension>.j2`` first,
#: then falls back to the format's default file here.
TEMPLATE_FILES: dict[str, str] = {
    "markdown": "default.md.j2",
    "html": "executive.html.j2",
    "json": "findings.json.j2",
}


class ReportGenerator(abc.ABC):
    """Base class for report generators (markdown, HTML, JSON, PDF)."""

    #: Machine identifier, e.g. "markdown"
    name: str = "base"
    #: Human-readable label
    label: str = "Base Report"
    #: Default file extension without dot
    extension: str = "txt"

    def __init__(
        self,
        output_dir: Path | str | None = None,
        settings: ReportingConfig | None = None,
    ) -> None:
        self._log = get_logger(f"ares.reporting.{self.name}")
        self.settings = settings or ReportingConfig()
        if output_dir is not None:
            self.settings.output_dir = Path(output_dir)
        ensure_dir(self.settings.output_dir)

    # ------------------------------------------------------------------
    # Interface
    # ------------------------------------------------------------------

    @abc.abstractmethod
    def render(self, result: AssessmentResult | dict[str, Any]) -> str:
        """Render the report content as a string."""

    def generate(
        self,
        result: AssessmentResult | dict[str, Any],
        filename: str | None = None,
    ) -> Path:
        """Render and write the report to disk, returning its path."""
        content = self.render(result)
        if filename is None:
            filename = self._default_filename(result)
        output_path = self.settings.output_dir / filename
        output_path.write_text(content, encoding="utf-8")
        self._log.info(f"Wrote {self.name} report: {output_path}")
        return output_path

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    @staticmethod
    def as_result(result: AssessmentResult | dict[str, Any]) -> AssessmentResult:
        """Normalize a dict into an AssessmentResult if needed."""
        if isinstance(result, AssessmentResult):
            return result
        return AssessmentResult.from_dict(result)

    @staticmethod
    def as_dict(result: AssessmentResult | dict[str, Any]) -> dict[str, Any]:
        if isinstance(result, dict):
            return result
        return result.to_dict()

    def _render_template(
        self, template_name: str, data: dict[str, Any]
    ) -> str | None:
        """Render ``data`` through the matching Jinja2 template.

        Resolution order: ``<template_name>.<extension>.j2`` (a named
        variant), then the format's default template file. Returns ``None``
        when no matching template exists or rendering fails so callers can
        fall back to inline rendering.
        """
        templates_dir = Path(__file__).resolve().parent / "templates"
        variant = (template_name or "").lower().strip()
        candidates = [f"{variant}.{self.extension}.j2"] if variant else []
        fallback = TEMPLATE_FILES.get(self.name)
        if fallback:
            candidates.append(fallback)

        seen: set[str] = set()
        for filename in candidates:
            if filename in seen:
                continue
            seen.add(filename)
            path = templates_dir / filename
            if not path.exists():
                continue
            content = path.read_text(encoding="utf-8")
            if not content.strip():
                continue
            try:
                from jinja2 import BaseLoader, Environment

                env = Environment(loader=BaseLoader(), autoescape=False)
                context = {
                    **data,
                    "company_name": self.settings.company_name,
                    "assessor_name": self.settings.assessor_name,
                }
                return env.from_string(content).render(**context)
            except Exception as exc:  # noqa: BLE001 - template bugs must not kill reports
                self._log.warning(f"Template render failed ({filename}): {exc}")
                continue
        return None

    def _default_filename(self, result: AssessmentResult | dict[str, Any]) -> str:
        data = self.as_dict(result)
        target = data.get("target", {})
        host = target.get("host") if isinstance(target, dict) else str(target)
        host = host or "unknown"
        session = data.get("session_id", "")
        stamp = now_iso().replace(":", "-").split(".")[0]
        base = safe_filename(f"{host}-{session or stamp}", fallback="assessment")
        return f"{base}.{self.extension}"

    def _metadata_rows(self, result: AssessmentResult | dict[str, Any]) -> list[tuple[str, str]]:
        data = self.as_dict(result)
        target = data.get("target", {})
        host = target.get("host", "") if isinstance(target, dict) else str(target)
        rows = [
            ("Target", str(host or "unknown")),
            ("Session", data.get("session_id", "")),
            ("Started", data.get("started_at", "")),
            ("Finished", data.get("finished_at", "")),
            ("Duration", f"{data.get('duration', 0.0):.1f}s"),
        ]
        if data.get("summary"):
            rows.append(("Summary", str(data["summary"])))
        return rows



