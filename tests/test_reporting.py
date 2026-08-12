"""Regression tests for the report pipeline.

Targets the cross-format template bug where ``format: json`` rendered the
Markdown template (``template: default`` resolved straight to
``default.md.j2``), plus named-template variants and the inline fallback
that kicks in when template files are missing or empty.
"""

import json

import pytest

from ares.config.settings import ReportingConfig
from ares.reporting.base import ReportGenerator
from ares.reporting.html import HTMLReport
from ares.reporting.json_report import JSONReport
from ares.reporting.markdown import MarkdownReport

FINDINGS = [
    {
        "title": "Open port 4000",
        "severity": "info",
        "tool": "nmap",
        "type": "open_port",
        "evidence": "TCP port 4000 open",
        "target": "127.0.0.1:4000",
    },
    {
        "title": "Open port 8080",
        "severity": "info",
        "tool": "nmap",
        "type": "open_port",
        "evidence": "TCP port 8080 open",
        "target": "127.0.0.1:8080",
    },
    {
        "title": "Open port 9999",
        "severity": "info",
        "tool": "naabu",
        "type": "open_port",
        "evidence": "TCP port 9999 open",
        "target": "127.0.0.1:9999",
    },
]

RESULT = {
    "session_id": "test-session",
    "target": {"host": "127.0.0.1", "port": 8080, "url": "http://127.0.0.1:8080"},
    "findings": FINDINGS,
    "severity_counts": {"info": 3},
    "summary": "3 findings",
    "started_at": "2026-08-12T00:00:00Z",
    "finished_at": "2026-08-12T00:05:00Z",
}


def test_markdown_template_contains_findings():
    md = MarkdownReport(settings=ReportingConfig()).render(RESULT)
    assert md.startswith("#")
    assert "Open port 4000" in md
    assert "127.0.0.1:8080" in md


def test_json_is_valid_json_not_markdown():
    """Regression: json output previously contained the Markdown template."""
    raw = JSONReport(settings=ReportingConfig()).render(RESULT)
    parsed = json.loads(raw)
    assert parsed["report"]["format"] == "ares-json-report"
    assert len(parsed["findings"]) == 3
    assert not raw.lstrip().startswith("#")


def test_html_template_is_doctype_html():
    html = HTMLReport(settings=ReportingConfig()).render(RESULT)
    assert "<!DOCTYPE html>" in html
    assert "Open port 4000" in html


def test_named_template_variant_resolves():
    html = HTMLReport(settings=ReportingConfig(template="executive")).render(RESULT)
    assert "<!DOCTYPE html>" in html


def test_unknown_template_name_falls_back_to_default():
    md = MarkdownReport(settings=ReportingConfig(template="nope")).render(RESULT)
    assert "Open port 4000" in md


def test_inline_fallback_when_templates_missing(monkeypatch):
    monkeypatch.setattr("ares.reporting.base.TEMPLATE_FILES", {})
    md = MarkdownReport(settings=ReportingConfig()).render(RESULT)
    assert "Open port 4000" in md
    assert md.startswith("#")


@pytest.mark.parametrize(
    "generator,extension",
    [
        (MarkdownReport, "md"),
        (HTMLReport, "html"),
        (JSONReport, "json"),
    ],
)
def test_generate_writes_file(tmp_path, generator, extension):
    report = generator(output_dir=tmp_path, settings=ReportingConfig())
    path = report.generate(RESULT, filename=f"report.{extension}")
    assert path.exists()
    assert path.read_text(encoding="utf-8").strip()


def test_base_is_abstract():
    with pytest.raises(TypeError):
        ReportGenerator()  # type: ignore[abstract]

