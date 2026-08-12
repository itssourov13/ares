"""Reporting system — markdown, HTML, JSON, and PDF report generation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ares.config.settings import ReportingConfig
from ares.models.assessment import AssessmentResult
from ares.reporting.base import ReportGenerator
from ares.reporting.html import HTMLReport
from ares.reporting.json_report import JSONReport
from ares.reporting.markdown import MarkdownReport
from ares.reporting.pdf import PDFReport

REPORT_GENERATORS: dict[str, type[ReportGenerator]] = {
    "markdown": MarkdownReport,
    "html": HTMLReport,
    "json": JSONReport,
    "pdf": PDFReport,
}

SUPPORTED_FORMATS = tuple(REPORT_GENERATORS)


def get_reporter(format_name: str, **kwargs: Any) -> ReportGenerator:
    """Instantiate a report generator by name."""
    key = (format_name or "").lower()
    if key not in REPORT_GENERATORS:
        raise ValueError(
            f"Unknown report format '{format_name}'. "
            f"Supported: {', '.join(SUPPORTED_FORMATS)}"
        )
    return REPORT_GENERATORS[key](**kwargs)


def generate_reports(
    result: AssessmentResult | dict[str, Any],
    *,
    settings: ReportingConfig | None = None,
    output_dir: Path | str | None = None,
    formats: list[str] | None = None,
) -> list[Path]:
    """Generate reports in all requested formats.

    Returns the list of written report paths.
    """
    settings = settings or ReportingConfig()
    if output_dir is not None:
        settings.output_dir = Path(output_dir)
    wanted = [fmt.lower() for fmt in (formats or list(settings.formats))]
    paths: list[Path] = []
    for format_name in wanted:
        generator = get_reporter(format_name, settings=settings)
        paths.append(generator.generate(result))
    return paths


__all__ = [
    "HTMLReport",
    "JSONReport",
    "MarkdownReport",
    "PDFReport",
    "REPORT_GENERATORS",
    "SUPPORTED_FORMATS",
    "ReportGenerator",
    "generate_reports",
    "get_reporter",
]

