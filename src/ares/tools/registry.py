"""Central tool registry — detection, discovery, and installation."""

from __future__ import annotations

import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from ares.tools.base import BaseTool
from ares.utils.logger import get_logger


# Known tool entry points (from pyproject.toml entry_points)
BUILTIN_TOOLS: dict[str, str] = {
    "nmap": "ares.tools.network.nmap:NmapTool",
    "httpx": "ares.tools.web.httpx:HTTPxTool",
    "ffuf": "ares.tools.web.ffuf:FFUFTool",
    "gobuster": "ares.tools.web.gobuster:GoBusterTool",
    "dirsearch": "ares.tools.web.dirsearch:DirsearchTool",
    "nuclei": "ares.tools.web.nuclei:NucleiTool",
    "sqlmap": "ares.tools.exploit.sqlmap:SQLMapTool",
    "nikto": "ares.tools.web.nikto:NiktoTool",
    "wafw00f": "ares.tools.web.wafw00f:Wafw00fTool",
    "whatweb": "ares.tools.web.whatweb:WhatWebTool",
    "subfinder": "ares.tools.recon.subfinder:SubfinderTool",
    "assetfinder": "ares.tools.recon.assetfinder:AssetfinderTool",
    "amass": "ares.tools.recon.amass:AmassTool",
    "dnsx": "ares.tools.network.dnsx:DNSxTool",
    "katana": "ares.tools.web.katana:KatanaTool",
    "gau": "ares.tools.recon.gau:GAUTool",
    "waybackurls": "ares.tools.recon.waybackurls:WaybackurlsTool",
    "naabu": "ares.tools.network.naabu:NaabuTool",
    "trufflehog": "ares.tools.misc.trufflehog:TruffleHogTool",
    "git-dumper": "ares.tools.exploit.git_dumper:GitDumperTool",
    "curl": "ares.tools.misc.curl:CurlTool",
    "jq": "ares.tools.misc.jq:JQTool",
}


class ToolRegistry:
    """Central registry for discovering, loading, and managing tools.

    Features:
        - Auto-detection of installed tools
        - Version verification
        - Capability mapping
        - Plugin-based extensibility
        - Installation prompts for missing tools
    """

    def __init__(self) -> None:
        self._logger = get_logger("ares.tools.registry")
        self._tools: dict[str, BaseTool] = {}
        self._capability_map: dict[str, list[dict[str, Any]]] = {}
        self._initialized = False

    # ------------------------------------------------------------------
    # Initialization
    # ------------------------------------------------------------------

    def initialize(
        self,
        force: bool = False,
        tool_paths: dict[str, Path] | None = None,
    ) -> dict[str, Any]:
        """Discover and register all available tools.

        Args:
            force: Re-scan even if already initialized
            tool_paths: Optional mapping of tool name -> custom path

        Returns:
            Summary of detected tools
        """
        if self._initialized and not force:
            return self.summary()

        self._logger.info("Initializing tool registry...")

        # Load built-in tools
        for name, entry_point in BUILTIN_TOOLS.items():
            try:
                self._load_tool(name, entry_point, tool_paths)
            except Exception as exc:
                self._logger.debug(f"Failed to load tool '{name}': {exc}")

        # Load plugin-discovered tools
        self._load_plugin_tools(tool_paths)

        # Build capability map
        self._build_capability_map()

        self._initialized = True

        detected = self.summary()
        self._logger.info(
            f"Registry initialized: {detected['total']} tools "
            f"({detected['installed']} installed, "
            f"{detected['missing']} missing)"
        )
        return detected

    def _load_tool(
        self,
        name: str,
        entry_point: str,
        tool_paths: dict[str, Path] | None = None,
    ) -> None:
        """Load a single tool by entry point string."""
        module_path, class_name = entry_point.split(":", 1)
        try:
            module = importlib.import_module(module_path)
            tool_class = getattr(module, class_name)

            # Instantiate with optional custom path
            tool_path = (tool_paths or {}).get(name)
            tool: BaseTool = tool_class(tool_path=Path(tool_path) if tool_path else None)

            self._tools[name] = tool
            self._logger.debug(f"  {'✓' if tool.installed else ' '} {name}: {tool.version or 'detecting...'}")
        except ImportError as exc:
            self._logger.debug(f"  ✗ {name}: import failed ({exc})")
        except Exception as exc:
            self._logger.debug(f"  ✗ {name}: {exc}")

    def _load_plugin_tools(
        self, tool_paths: dict[str, Path] | None = None
    ) -> None:
        """Load tools registered via the plugin system."""
        try:
            from ares.plugins.loader import PluginLoader

            loader = PluginLoader()
            for plugin in loader.load_plugins():
                if hasattr(plugin, "register_tools"):
                    plugin_tools = plugin.register_tools()
                    for name, tool_class in plugin_tools.items():
                        if name not in self._tools:
                            tool_path = (tool_paths or {}).get(name)
                            if isinstance(tool_class, type):
                                tool = tool_class(
                                    tool_path=Path(tool_path) if tool_path else None
                                )
                            else:
                                # Plugin already provided an instance.
                                tool = tool_class
                            self._tools[name] = tool
                            self._logger.debug(f"  [plugin] ✓ {name}")
        except ImportError:
            pass  # Plugin system not available
        except Exception as exc:
            self._logger.warning(f"Plugin tool loading error: {exc}")

    def _build_capability_map(self) -> None:
        """Build a capability-to-tool mapping for AI reasoning."""
        self._capability_map = {}
        for name, tool in self._tools.items():
            if not tool.installed:
                continue
            for cap in tool.get_capabilities():
                key = cap.name.lower().replace(" ", "_")
                if key not in self._capability_map:
                    self._capability_map[key] = []
                self._capability_map[key].append(
                    {
                        "tool": name,
                        "description": cap.description,
                        "is_aggressive": cap.is_aggressive,
                        "output_format": cap.output_format,
                        "requires_target": cap.requires_target,
                    }
                )

    # ------------------------------------------------------------------
    # Tool Access
    # ------------------------------------------------------------------

    def get(self, name: str) -> BaseTool | None:
        """Get a tool by name."""
        return self._tools.get(name)

    def get_installed(self, category: str | None = None) -> dict[str, BaseTool]:
        """Get all installed tools, optionally filtered by category."""
        return {
            name: tool
            for name, tool in self._tools.items()
            if tool.installed and (category is None or tool.category == category)
        }

    def find_by_capability(self, capability: str) -> list[BaseTool]:
        """Find tools that provide a specific capability."""
        tools = []
        for name, tool in self._tools.items():
            if not tool.installed:
                continue
            for cap in tool.get_capabilities():
                if capability.lower() in cap.name.lower() or capability.lower() in cap.description.lower():
                    tools.append(tool)
                    break
        return tools

    def select_best_tool(
        self, capability: str, target: str | None = None
    ) -> BaseTool | None:
        """AI-driven tool selection — choose the best tool for a capability.

        Uses capability matching first, then falls back to name matching.
        """
        # Direct capability match
        tools = self.find_by_capability(capability)
        if tools:
            return tools[0]

        # Name-based fallback
        for name, tool in self._tools.items():
            if not tool.installed:
                continue
            if capability.lower() in name.lower():
                return tool

        return None

    # ------------------------------------------------------------------
    # Missing Tool Handling
    # ------------------------------------------------------------------

    def get_missing_tools(self) -> dict[str, dict[str, str]]:
        """Get information about missing but available tools."""
        from ares.config.defaults import TOOL_INSTALL_INFO

        missing = {}
        for name, info in TOOL_INSTALL_INFO.items():
            if name not in self._tools or not self._tools[name].installed:
                missing[name] = info
        return missing

    def prompt_install(self, tool_name: str) -> bool:
        """Prompt user to install a missing tool.

        Returns:
            True if installation was approved and completed
        """
        from ares.config.defaults import TOOL_INSTALL_INFO

        info = TOOL_INSTALL_INFO.get(tool_name)
        if not info:
            self._logger.warning(f"No install info available for '{tool_name}'")
            return False

        from rich.prompt import Confirm

        from ares.utils.logger import get_console

        console = get_console()

        console.print(f"\n[bold yellow]Missing Tool:[/] {tool_name}")
        console.print(f"  [bold]Purpose:[/] {info.get('purpose', 'N/A')}")

        # Show best install command
        install_cmd = info.get("apt") or info.get("go") or info.get("pip", "")
        console.print(f"  [bold]Install:[/] {install_cmd}")
        console.print(f"  [bold]Size:[/] {info.get('size', 'Unknown')}")
        console.print()

        if not Confirm.ask("Install now?", default=False):
            return False

        return self._run_installation(tool_name, install_cmd)

    def _run_installation(self, tool_name: str, command: str) -> bool:
        """Run the installation command."""
        from ares.utils.logger import get_console

        console = get_console()
        console.print(f"[bold]Installing {tool_name}...[/]")

        try:
            result = subprocess.run(
                command.split(),
                capture_output=True,
                text=True,
                timeout=300,
            )
            if result.returncode == 0:
                console.print(f"[green]✓[/] {tool_name} installed successfully")
                # Re-load the tool
                if tool_name in BUILTIN_TOOLS:
                    self._load_tool(tool_name, BUILTIN_TOOLS[tool_name])
                return True
            else:
                console.print(f"[red]✗[/] Installation failed: {result.stderr[:200]}")
                return False
        except subprocess.TimeoutExpired:
            console.print(f"[red]✗[/] Installation timed out")
            return False
        except Exception as exc:
            console.print(f"[red]✗[/] Installation error: {exc}")
            return False

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        """Get a summary of the registry state."""
        installed = {n: t for n, t in self._tools.items() if t.installed}
        missing = {n: t for n, t in self._tools.items() if not t.installed}

        return {
            "total": len(self._tools),
            "installed": len(installed),
            "missing": len(missing),
            "tools": {
                name: {
                    "version": tool.version,
                    "category": tool.category,
                    "installed": tool.installed,
                }
                for name, tool in self._tools.items()
            },
            "installed_list": list(installed.keys()),
            "missing_list": list(missing.keys()),
            "capabilities": list(self._capability_map.keys()),
        }

    def print_status(self) -> None:
        """Print a formatted status table to the console."""
        from rich.table import Table

        from ares.utils.logger import get_console

        console = get_console()

        table = Table(title="ARES Tool Registry")
        table.add_column("Tool", style="cyan")
        table.add_column("Status", style="bold")
        table.add_column("Version", style="green")
        table.add_column("Category", style="yellow")

        for name in sorted(self._tools.keys()):
            tool = self._tools[name]
            status = "[green]✓ Installed[/]" if tool.installed else "[red]✗ Missing[/]"
            version = tool.version or "-"
            table.add_row(name, status, version, tool.category)

        console.print(table)


# Global singleton
registry = ToolRegistry()

