"""
``ares doctor`` — environment diagnostics (OpenClaw doctor pattern).

Checks Python environment, tool availability, config integrity, and
project layout; reports actionable remediation for each problem found.
"""

from __future__ import annotations

import importlib
import platform
import shutil
import sys
from pathlib import Path
from typing import Any

from ares import PROJECT_NAME, VERSION
from ares.config.defaults import ARES_HOME, TOOL_INSTALL_INFO
from ares.utils.logger import get_console


def _check_python() -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    console = get_console()
    console.print(f"[bold]Python:[/] {sys.version.split()[0]} ({platform.machine()})")
    if sys.version_info < (3, 11):
        issues.append({"severity": "error", "msg": "ARES requires Python >= 3.11"})
    return issues


def _check_tools() -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    console = get_console()

    try:
        from ares.tools.registry import registry

        detected = registry.initialize(force=True)
        console.print(
            f"[bold]Tools:[/] {detected['installed']}/{detected['total']} installed"
        )
        if detected["missing"]:
            console.print(
                f"  [yellow]Missing:[/] {', '.join(sorted(detected['missing_list']))}"
            )
            for name in sorted(detected["missing_list"]):
                info = TOOL_INSTALL_INFO.get(name, {})
                cmd = info.get("apt") or info.get("go") or info.get("pip", "")
                issues.append(
                    {
                        "severity": "warn",
                        "msg": f"Tool '{name}' not installed — {cmd}",
                    }
                )
    except Exception as exc:
        issues.append({"severity": "error", "msg": f"Tool registry failed: {exc}"})
    return issues


def _check_config() -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    console = get_console()

    try:
        from ares.config.settings import Settings

        settings = Settings.load()
        console.print(f"[bold]Config:[/] loaded from {settings.config_path or 'defaults'}")
        if settings.execution.safe_mode is not True and settings.execution.safe_mode is not False:
            issues.append({"severity": "warn", "msg": "safe_mode not set explicitly"})
    except Exception as exc:
        issues.append({"severity": "error", "msg": f"Config load failed: {exc}"})
    return issues


def _check_layout() -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    console = get_console()

    for path in [ARES_HOME]:
        if not path.exists():
            issues.append(
                {
                    "severity": "warn",
                    "msg": f"{path} missing — run 'ares init' to create it",
                }
            )

    pkg_dir = Path(__file__).resolve().parent.parent
    console.print(f"[bold]Package:[/] {pkg_dir}")
    for mod in [
        "ares.assessment.workflow",
        "ares.tools.registry",
        "ares.reporting.cli",
        "ares.agent.planner",
    ]:
        try:
            importlib.import_module(mod)
        except Exception as exc:
            issues.append({"severity": "error", "msg": f"Import {mod} failed: {exc}"})
    return issues


def _check_llm() -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    console = get_console()
    try:
        from ares.llm import create_llm

        llm = create_llm(None)
        console.print(f"[bold]LLM:[/] {type(llm).__name__} (offline fallback active)")
        name = getattr(llm, "provider_name", type(llm).__name__).lower()
        if name not in ("heuristic", "none"):
            console.print(f"  [green]Provider:[/] {name}")
        else:
            issues.append(
                {
                    "severity": "info",
                    "msg": "No LLM API key configured — heuristic offline mode in use",
                }
            )
    except Exception as exc:
        issues.append({"severity": "error", "msg": f"LLM init failed: {exc}"})
    return issues


def run_diagnostics() -> int:
    """Run all diagnostics and print a summary. Returns exit code."""
    console = get_console()

    console.print(f"[bold]{PROJECT_NAME} Doctor[/] v{VERSION}\n")

    all_issues: list[dict[str, Any]] = []
    for check in [_check_python, _check_tools, _check_config, _check_llm, _check_layout]:
        try:
            all_issues.extend(check())
        except Exception as exc:  # pragma: no cover - defensive
            all_issues.append({"severity": "error", "msg": f"{check.__name__}: {exc}"})

    console.print()
    if not all_issues:
        console.print("[bold green]✓ All checks passed.[/]")
        return 0

    console.print("[bold]Issues found:[/]")
    for issue in all_issues:
        icon = {
            "error": "[red]✗[/]",
            "warn": "[yellow]⚠[/]",
            "info": "[dim]ℹ[/]",
        }.get(issue["severity"], "[dim]ℹ[/]")
        console.print(f"  {icon} {issue['msg']}")

    errors = [i for i in all_issues if i["severity"] == "error"]
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(run_diagnostics())



