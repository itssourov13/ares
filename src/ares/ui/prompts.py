"""
Interactive prompts — user confirmation gates (OpenClaw human-in-the-loop pattern).

Architecture Source: OpenClaw (human-in-the-loop confirmation gates)
Pattern: Confirm before any active/disruptive action
"""

from __future__ import annotations

import json
from typing import Any

from ares.utils.logger import get_console


async def confirm_plan(plan: dict[str, Any]) -> bool:
    """Request user confirmation for an execution plan."""
    import questionary

    console = get_console()

    console.print("\n[bold cyan]📋 Assessment Plan[/]")
    console.print(f"  [bold]Name:[/] {plan.get('plan_name', 'Unnamed')}")
    console.print(f"  [bold]Estimated duration:[/] {plan.get('estimated_duration_minutes', '?')} min")
    console.print()

    steps = plan.get("steps", [])
    for i, step in enumerate(steps, 1):
        aggressive = " [bold red]⚠ AGGRESSIVE[/]" if step.get("is_aggressive") else ""
        console.print(f"  {i}. [bold]{step.get('tool', '?')}[/]{aggressive}")
        console.print(f"     [dim]{step.get('reasoning', '')}[/]")
    console.print()

    return await questionary.confirm("Proceed with this plan?", default=True).ask_async()


async def confirm_exploitation(description: str) -> bool:
    """Request confirmation before exploitation (safety gate)."""
    import questionary

    console = get_console()
    console.print(f"\n[bold red]⚠ EXPLOITATION REQUIRES APPROVAL[/]")
    console.print(f"  [bold]Action:[/] {description}")
    console.print(f"  [red]This may impact the target system![/]\n")

    return await questionary.confirm(
        "Approve exploitation attempt?",
        default=False,  # Default: NO for safety
    ).ask_async()


async def confirm_assessment(target: str, full_scan: bool = False) -> bool:
    """Request confirmation before starting an assessment."""
    import questionary

    console = get_console()

    scan_type = "[bold red]FULL[/]" if full_scan else "[bold yellow]STANDARD[/]"
    console.print(f"\n[bold cyan]🚀 Ready to start {scan_type} assessment[/]")
    console.print(f"  [bold]Target:[/] {target}")
    console.print(f"  [bold]Type:[/] {'Full (16-stage)' if full_scan else 'Standard'}")
    console.print()

    if full_scan:
        console.print("[yellow]⚠ This will perform active scanning against the target.[/]")
        console.print("[yellow]⚠ Ensure you have proper authorization.\n[/]")

    return await questionary.confirm("Start assessment?", default=True).ask_async()


async def confirm_tool_installation(tool_name: str, info: dict[str, str]) -> bool:
    """Request confirmation for tool installation."""
    import questionary

    console = get_console()

    console.print(f"\n[bold yellow]Missing Tool:[/] {tool_name}")
    console.print(f"  [bold]Purpose:[/] {info.get('purpose', 'N/A')}")

    install_cmd = info.get("apt") or info.get("go") or info.get("pip", "")
    console.print(f"  [bold]Install:[/] {install_cmd}")
    console.print(f"  [bold]Size:[/] {info.get('size', 'Unknown')}\n")

    return await questionary.confirm("Install now?", default=False).ask_async()


async def select_tools(tools: list[str], message: str = "Select tools to use:") -> list[str]:
    """Multi-select UI for choosing tools."""
    import questionary

    selected = await questionary.checkbox(
        message,
        choices=[questionary.Choice(title=t, value=t, checked=True) for t in tools],
    ).ask_async()

    return selected or []
