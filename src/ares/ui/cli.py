"""
CLI — Rich-based interactive command-line interface.

Architecture Source: Hermes Agent (CLI with slash commands, colorized output)
Pattern: Rich Console + click-style command routing
"""

from __future__ import annotations

import asyncio
import signal
import sys
from pathlib import Path
from typing import Any

import rich.markup

from ares import VERSION, PROJECT_NAME
from ares.config.settings import Settings
from ares.utils.logger import get_logger, get_console, set_verbose


class ARESCLI:
    """
    Main CLI interface — Hermes Agent-style interactive shell.

    Features:
    - Slash command routing (/target, /scan, /report, etc.)
    - Colorized output via Rich
    - Progress bars for long operations
    - Session management
    - Tab-completion
    """

    def __init__(self, settings: Settings | None = None):
        self._log = get_logger("ares.ui.cli")
        self._console = get_console()
        self.settings = settings or Settings.load()
        self._running = True
        self._current_target: str = ""
        self._agent = None
        self._tools = None

    def print_banner(self) -> None:
        """Print the ARES banner."""
        banner = f"""
[bold red]    ╔══════════════════════════════════════════════╗
    ║                                                  ║
    ║     [bold white]█████  ██████  ███████ ███████[/]       ║
     ║     [bold white]███  ██      ██ ██      ██[/]          ║
     ║     [bold white]████  █████  █████  ███████[/]         ║
     ║     [bold white]███   ██     ██         ██[/]          ║
     ║     [bold white]███   ██████ ███████ ███████[/]         ║
     ║                                                  ║
     ║     [bold yellow]{PROJECT_NAME}[/] [green]v{VERSION}[/]              ║
     ║     AI-Powered Penetration Testing Framework    ║
     ║                                                  ║
     ╚══════════════════════════════════════════════════╝[/]
        """
        self._console.print(banner)
        self._console.print(
            "[dim]Type [bold]/help[/] for commands, [bold]/quit[/] to exit[/]\n"
        )

    async def run_interactive(self) -> None:
        """Run the interactive CLI shell."""
        self.print_banner()

        # Setup signal handlers for graceful interruption
        loop = asyncio.get_event_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(
                    sig, lambda: asyncio.ensure_future(self._handle_interrupt())
                )
            except NotImplementedError:
                pass  # Windows doesn't support add_signal_handler

        while self._running:
            try:
                prompt = f"[bold cyan]ARES[/][dim]:[/] "
                if self._current_target:
                    prompt = f"[bold cyan]ARES[/][bold red]@{self._current_target}[/][dim]:[/] "

                line = await self._async_input(prompt)
                if not line:
                    continue

                line = line.strip()

                if line.startswith("/"):
                    await self._handle_command(line[1:])
                else:
                    await self._handle_natural_input(line)

            except (EOFError, KeyboardInterrupt):
                self._console.print("\n[yellow]Goodbye![/]")
                break
            except Exception as exc:
                self._console.print(f"[red]Error: {exc}[/]")

    async def _async_input(self, prompt: str) -> str:
        """Async-safe input with Rich prompt."""
        import questionary

        result = await questionary.text(
            rich.markup.strip_tags(prompt) if not self._console.is_terminal else "",
            qmark="",
            style=questionary.Style([
                ("question", "bold cyan"),
                ("answer", "bold white"),
            ]),
        ).ask_async()

        if result is None:
            return ""
        return result

    async def _handle_command(self, cmd_line: str) -> None:
        """Handle a slash command."""
        parts = cmd_line.split(maxsplit=1)
        cmd = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""

        commands = {
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
            "target": self._cmd_target,
            "scan": self._cmd_scan,
            "quick": self._cmd_quick,
            "full": self._cmd_full,
            "report": self._cmd_report,
            "tools": self._cmd_tools,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "workspace": self._cmd_workspace,
            "memory": self._cmd_memory,
            "clear": self._cmd_clear,
            "version": self._cmd_version,
            "history": self._cmd_history,
        }

        handler = commands.get(cmd)
        if handler:
            await handler(args)
        else:
            self._console.print(f"[red]Unknown command: /{cmd}[/]")
            self._console.print("Type [bold]/help[/] for available commands")

    async def _cmd_help(self, args: str = "") -> None:
        """Show help."""
        help_text = """
[bold]ARES Commands:[/]

  [bold]/target <url>[/]      Set the assessment target
  [bold]/scan[/]              Run a full assessment
  [bold]/quick[/]             Run a quick reconnaissance scan
  [bold]/full[/]              Run the complete 16-stage assessment
  [bold]/status[/]            Show current session status
  [bold]/tools[/]             List detected/installed tools
  [bold]/report[/]            Generate assessment report
  [bold]/config[/]            Show current configuration
  [bold]/workspace[/]         Manage workspaces
  [bold]/memory[/]            Show memory system stats
  [bold]/history[/]           Show session history
  [bold]/clear[/]             Clear the screen
  [bold]/version[/]           Show version info
  [bold]/quit[/] or [bold]/exit[/]    Exit ARES

[bold]Natural Language:[/]
  You can also type naturally, e.g., "scan example.com for open ports"
        """
        self._console.print(help_text)

    async def _cmd_target(self, args: str) -> None:
        """Set the assessment target."""
        if not args:
            self._console.print(f"[yellow]Current target:[/] {self._current_target or 'none'}")
            return

        self._current_target = args.strip()
        self._console.print(f"[green]✓[/] Target set to: [bold]{self._current_target}[/]")

        # Initialize tools if not done
        if not self._tools:
            await self._init_tools()

    async def _cmd_scan(self, args: str = "") -> None:
        """Run a scan."""
        if not self._current_target and not args:
            self._console.print("[red]No target set. Use /target <url> or /scan <url>[/]")
            return

        target = args.strip() or self._current_target
        self._current_target = target

        await self._run_assessment(target)

    async def _cmd_quick(self, args: str = "") -> None:
        """Run a quick recon scan."""
        target = args.strip() or self._current_target
        if not target:
            self._console.print("[red]No target set[/]")
            return

        self._console.print(f"[bold]Quick reconnaissance: {target}[/]")
        await self._run_quick_scan(target)

    async def _cmd_full(self, args: str = "") -> None:
        """Run the full 16-stage assessment."""
        target = args.strip() or self._current_target
        if not target:
            self._console.print("[red]No target set[/]")
            return

        self._console.print(f"[bold]Full assessment: {target}[/]")
        await self._run_assessment(target, full=True)

    async def _cmd_report(self, args: str = "") -> None:
        """Generate report."""
        self._console.print("[yellow]Report generation coming in next module[/]")

    async def _cmd_tools(self, args: str = "") -> None:
        """Show tool status."""
        if not self._tools:
            await self._init_tools()
        self._tools.print_status()

    async def _cmd_status(self, args: str = "") -> None:
        """Show session status."""
        self._console.print(f"[bold]Target:[/] {self._current_target or '[dim]not set[/]'}")
        self._console.print(f"[bold]Tools:[/] {len(self._tools.get_installed()) if self._tools else 'not initialized'} installed")
        self._console.print(f"[bold]Safe mode:[/] {'[green]ON[/]' if self.settings.execution.safe_mode else '[red]OFF[/]'}")

    async def _cmd_config(self, args: str = "") -> None:
        """Show configuration."""
        cfg = self.settings.model_dump_safe()
        import json
        self._console.print(json.dumps(cfg, indent=2, default=str))

    async def _cmd_workspace(self, args: str = "") -> None:
        """Manage workspaces."""
        self._console.print("[yellow]Workspace management coming soon[/]")

    async def _cmd_memory(self, args: str = "") -> None:
        """Show memory stats."""
        from ares.memory.manager import MemoryManager
        mgr = MemoryManager()
        await mgr.initialize()
        stats = await mgr.get_stats()
        import json
        self._console.print(json.dumps(stats, indent=2))

    async def _cmd_clear(self, args: str = "") -> None:
        """Clear screen."""
        self._console.clear()

    async def _cmd_version(self, args: str = "") -> None:
        """Show version."""
        self._console.print(f"[bold]{PROJECT_NAME}[/] version [green]{VERSION}[/]")

    async def _cmd_quit(self, args: str = "") -> None:
        """Exit ARES."""
        self._running = False
        self._console.print("[yellow]Shutting down...[/]")

    async def _cmd_history(self, args: str = "") -> None:
        """Show session history."""
        self._console.print("[yellow]Session history coming soon[/]")

    async def _handle_natural_input(self, text: str) -> None:
        """Process natural language input."""
        # Simple intent parsing
        text_lower = text.lower()

        if "target" in text_lower or "set" in text_lower:
            for word in text.split():
                if word.startswith(("http://", "https://", "www.")) or "." in word:
                    await self._cmd_target(word)
                    return

        if any(w in text_lower for w in ["scan", "test", "assess", "audit", "hack"]):
            for word in text.split():
                if word.startswith(("http://", "https://", "www.")) or "." in word:
                    self._current_target = word
                    await self._cmd_scan()
                    return
            if self._current_target:
                await self._cmd_scan()
            else:
                self._console.print("[yellow]What target should I scan?[/]")
            return

        self._console.print("[dim]I didn't understand. Try /help for commands.[/]")

    async def _init_tools(self) -> None:
        """Initialize the tool registry."""
        from ares.tools.registry import ToolRegistry, registry
        import rich.progress

        self._tools = registry

        with rich.progress.Progress(
            rich.progress.SpinnerColumn(),
            rich.progress.TextColumn("[progress.description]{task.description}"),
            transient=True,
        ) as progress:
            progress.add_task("Detecting security tools...", total=None)
            self._tools.initialize()

        # Check for missing required tools
        missing = self._tools.get_missing_tools()
        if missing:
            required = ["nmap", "curl", "jq"]
            missing_required = [m for m in missing if m in required]
            if missing_required:
                self._console.print(f"[yellow]⚠ Required tools missing: {', '.join(missing_required)}[/]")
                for tool_name in missing_required:
                    self._tools.prompt_install(tool_name)

    async def _run_assessment(self, target: str, full: bool = False, confirm: bool = True) -> None:
        """Run a full assessment."""
        from ares.assessment.workflow import AssessmentWorkflow
        from ares.llm import create_llm
        from ares.llm.router import build_router
        from ares.memory.manager import MemoryManager

        if not self._tools:
            await self._init_tools()

        # Initialize components — HeuristicLLM offline fallback when no
        # API key is configured or LiteLLM is unavailable.
        llm = create_llm(self.settings)
        router = build_router(llm)

        memory = MemoryManager()
        await memory.initialize()

        workflow = AssessmentWorkflow(
            target=target,
            tool_registry=self._tools,
            llm=llm,
            model_router=router,
            memory=memory,
            settings=self.settings,
        )

        # Confirm before starting (skip when --yes is given)
        if confirm:
            from ares.ui.prompts import confirm_assessment
            approved = await confirm_assessment(target, full_scan=full)
            if not approved:
                self._console.print("[yellow]Assessment cancelled[/]")
                return

        await workflow.run(full=full)

    async def _run_quick_scan(self, target: str) -> None:
        """Run a quick reconnaissance scan."""
        self._console.print(f"[bold]Quick scan of {target}...[/]")
        # Quick implementation
        from ares.tools.base import BaseTool
        from ares.tools.registry import registry

        for tool_name in ["whatweb", "httpx", "subfinder"]:
            tool = registry.get(tool_name)
            if tool and tool.installed:
                self._console.print(f"[cyan]Running {tool_name}...[/]")
                result = await tool.execute(target)
                if result.success and result.stdout:
                    self._console.print(result.stdout[:500])
            else:
                self._console.print(f"[dim]{tool_name} not available[/]")

    async def _handle_interrupt(self) -> None:
        """Handle SIGINT/SIGTERM gracefully."""
        self._console.print("\n[yellow]Interrupt received. Cleaning up...[/]")
        self._running = False


def main() -> None:
    """Entry point for the CLI (``ares``)."""
    if len(sys.argv) > 1:
        asyncio.run(_cli_mode(sys.argv[1:]))
    else:
        asyncio.run(_interactive_mode())


def scan_entry() -> None:
    """Console-script entry point for ``ares-scan <target> [--full]``.

    Runs a non-interactive assessment against the given target and is
    the backend for the ``ares-scan`` console script.
    """
    import sys

    args = sys.argv[1:]
    if not args:
        print("Usage: ares-scan <target> [--full]")
        raise SystemExit(2)

    full = "--full" in args
    positional = [a for a in args if not a.startswith("--")]
    if not positional:
        print("Usage: ares-scan <target> [--full]")
        raise SystemExit(2)

    cmd = ["full" if full else "scan", positional[0]]
    if "--yes" in args or "-y" in args:
        cmd.append("--yes")
    asyncio.run(_cli_mode(cmd))


def _print_usage() -> None:
    """Print the top-level CLI usage text."""
    print(f"ARES v{VERSION}")
    print("Usage: ares [command] [options]")
    print("  ares                     Interactive mode")
    print("  ares scan <url> [--yes]  Run standard assessment (--yes skips prompts)")
    print("  ares full <url> [--yes]  Run full 16-stage assessment")
    print("  ares quick <url>         Quick recon")
    print("  ares tools               List tools")
    print("  ares doctor              Run environment diagnostics")
    print("  ares init                Initialize config")
    print("  ares version             Show version")


async def _cli_mode(args: list[str]) -> None:
    """Handle non-interactive CLI mode."""
    # Global help flags
    if args in (["-h"], ["--help"], ["help"]):
        _print_usage()
        return

    settings = Settings.load()
    cli = ARESCLI(settings)

    command = args[0]
    rest = args[1:]
    skip_confirm = "--yes" in rest or "-y" in rest
    positional = [a for a in rest if not a.startswith("-")]

    if command in ("scan", "full"):
        if "-h" in rest or "--help" in rest:
            print(f"Usage: ares {command} <url> [--yes]")
            return
        target = positional[0] if positional else ""
        if not target:
            print(f"Usage: ares {command} <url> [--yes]")
            return
        await cli._cmd_target(target)
        await cli._run_assessment(target, full=(command == "full"), confirm=not skip_confirm)
    elif command == "quick":
        target = positional[0] if positional else ""
        if target:
            await cli._cmd_target(target)
            await cli._cmd_quick()
    elif command == "tools":
        await cli._init_tools()
        cli._tools.print_status()
    elif command == "doctor":
        from ares.ui.doctor import run_diagnostics
        run_diagnostics()
    elif command == "version":
        await cli._cmd_version()
    elif command == "init":
        _init_ares()
    else:
        _print_usage()


def _init_ares() -> None:
    """Initialize ARES home directory structure."""
    from ares.config.defaults import ARES_HOME, CONFIG_DIR, LOGS_DIR, MEMORY_DIR, PLUGINS_DIR, REPORTS_DIR, WORKSPACE_DIR

    dirs = [ARES_HOME, CONFIG_DIR, LOGS_DIR, MEMORY_DIR, PLUGINS_DIR, REPORTS_DIR, WORKSPACE_DIR]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    # Create default config
    config_file = CONFIG_DIR / "ares.yaml"
    if not config_file.exists():
        settings = Settings()
        settings.save(config_file)
        print(f"Created default config at {config_file}")

    print(f"ARES initialized at {ARES_HOME}")


async def _interactive_mode() -> None:
    """Run interactive CLI."""
    settings = Settings.load()
    cli = ARESCLI(settings)
    await cli.run_interactive()


if __name__ == "__main__":
    main()




