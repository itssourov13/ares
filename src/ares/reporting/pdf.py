"""PDF report generator.

Uses reportlab when available. In environments without reportlab the
generator degrades to writing the Markdown report with a ``.pdf``-suffixed
name and logs a warning — PDF rendering itself is documented as
environment-dependent.
"""

from __future__ import annotations

from typing import Any

from ares.reporting.base import ReportGenerator
from ares.reporting.markdown import MarkdownReport


class PDFReport(ReportGenerator):
    """Renders the assessment as a PDF via reportlab (optional dependency)."""

    name = "pdf"
    label = "PDF Report"
    extension = "pdf"

    def render(self, result: AssessmentResult | dict[str, Any]) -> str:
        """Render report content.

        Returns the rendered PDF as bytes wrapped in a string-compatible
        holder only for API compatibility; use :meth:`generate` for real
        PDF output.
        """
        raise RuntimeError(
            "PDFReport.render() is not meaningful for binary output. "
            "Use generate() instead."
        )

    def generate(
        self,
        result: AssessmentResult | dict[str, Any],
        filename: str | None = None,
    ) -> Any:
        """Write a PDF file, returning the output path.

        Falls back to Markdown content when reportlab is missing.
        """
        from ares.utils.helpers import ensure_dir

        if filename is None:
            filename = self._default_filename(result)
        output_path = self.settings.output_dir / filename
        ensure_dir(output_path.parent)

        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.units import mm
            from reportlab.platypus import (
                Paragraph,
                SimpleDocTemplate,
                Spacer,
                Table,
                TableStyle,
            )

            data = self.as_dict(result)
            target = data.get("target", {})
            host = target.get("host", "") if isinstance(target, dict) else str(target)

            styles = getSampleStyleSheet()
            story = [
                Paragraph(
                    f"ARES Security Assessment Report — {host}",
                    styles["Title"],
                ),
                Spacer(1, 4 * mm),
            ]
            meta_rows = [[key, str(value)] for key, value in self._metadata_rows(data)]
            meta_table = Table(meta_rows, colWidths=[40 * mm, 130 * mm])
            meta_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#1f2937")),
                        ("TEXTCOLOR", (0, 0), (0, -1), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                    ]
                )
            )
            story.append(meta_table)
            story.append(Spacer(1, 6 * mm))

            story.append(Paragraph("Findings", styles["Heading1"]))
            findings = data.get("findings", [])
            if not findings:
                story.append(Paragraph("No findings were recorded.", styles["BodyText"]))
            for finding in findings:
                if not isinstance(finding, dict):
                    continue
                title = Paragraph(
                    f"{finding.get('severity', 'info').upper()} — {finding.get('title', 'Untitled')}",
                    styles["Heading2"],
                )
                story.append(title)
                if finding.get("description"):
                    story.append(Paragraph(str(finding["description"]), styles["BodyText"]))
                if finding.get("recommendation") and self.settings.include_remediation:
                    story.append(
                        Paragraph(f"<b>Remediation:</b> {finding['recommendation']}", styles["BodyText"])
                    )
                story.append(Spacer(1, 3 * mm))

            doc = SimpleDocTemplate(str(output_path), pagesize=A4)
            doc.build(story)
            self._log.info(f"Wrote pdf report: {output_path}")
            return output_path

        except ImportError:
            self._log.warning(
                "reportlab not installed; writing markdown content instead of PDF. "
                "Install with: pip install ares-framework[reporting]"
            )
            fallback = MarkdownReport(output_dir=self.settings.output_dir, settings=self.settings)
            return fallback.generate(result, filename=output_path.name)

