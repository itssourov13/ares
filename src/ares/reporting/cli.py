"""CLI entry point for standalone report generation (``ares-report``)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ares.config.settings import Settings
from ares.reporting import generate_reports, get_reporter


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ares-report",
        description="Generate ARES assessment reports from a findings JSON file.",
    )
    parser.add_argument("input", nargs="?", help="Path to the assessment JSON file (AssessmentResult.to_dict())")
    parser.add_argument(
        "-o", "--output-dir",
        default=None,
        help="Directory to write reports into (default: settings output_dir)",
    )
    parser.add_argument(
        "-f", "--formats",
        default=None,
        help="Comma-separated formats: markdown,html,json,pdf (default: from settings)",
    )
    parser.add_argument("--template", default=None, help="Report template name")
    parser.add_argument("--list-formats", action="store_true", help="List available formats and exit")
    return parser


def _load_assessment(path: str) -> dict[str, Any]:
    input_path = Path(path)
    if not input_path.exists():
        raise SystemExit(f"Error: input file not found: {input_path}")
    try:
        data = json.loads(input_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Error: invalid JSON in {input_path}: {exc}") from exc
    # Accept both a bare AssessmentResult dict and a {"report": ...} envelope.
    if isinstance(data, dict) and "report" in data and "findings" in data:
        data = dict(data)
        data.pop("report", None)
    return data


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings.load()

    if args.list_formats:
        from ares.reporting import REPORT_GENERATORS

        for name, generator in REPORT_GENERATORS.items():
            print(f"{name:10s} {generator.label}")
        return 0

    if args.output_dir:
        settings.reporting.output_dir = Path(args.output_dir)
    if args.template:
        settings.reporting.template = args.template

    data = _load_assessment(args.input)

    if args.formats:
        formats = [fmt.strip().lower() for fmt in args.formats.split(",") if fmt.strip()]
    else:
        formats = list(settings.reporting.formats)

    paths = generate_reports(data, settings=settings.reporting, formats=formats)
    for path in paths:
        print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())


