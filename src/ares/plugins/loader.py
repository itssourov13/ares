"""
Plugin Loader — Hermes Agent-style plugin discovery system.

Architecture Source: Hermes Agent (entry-point + directory-based discovery)
Pattern: Two plugin surfaces — pip entry_points + filesystem directories
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from pathlib import Path
from typing import Any

from ares.plugins.base import ARESPlugin
from ares.utils.logger import get_logger


class PluginLoader:
    """
    Hermes-style plugin loader with two discovery surfaces:

    1. Entry-point based (pip-installed plugins via ares.plugins entry point)
    2. Directory-based (user plugins in ~/.ares/plugins/)

    Plugin directory structure (Hermes convention):
    ~/.ares/plugins/
        my-plugin/
            __init__.py
            plugin.py     # Contains MyPlugin(ARESPlugin)
        another-plugin/
            __init__.py
            plugin.py
    """

    def __init__(self, plugin_dirs: list[Path] | None = None):
        self._log = get_logger("ares.plugins.loader")
        self._plugin_dirs = plugin_dirs or []
        self._loaded_plugins: dict[str, ARESPlugin] = {}

    def load_plugins(self) -> list[ARESPlugin]:
        """Load all discoverable plugins."""
        plugins = []

        # 1. Entry-point discovery (pip-installed plugins)
        plugins.extend(self._load_entry_point_plugins())

        # 2. Directory discovery (~/.ares/plugins/)
        for plugin_dir in self._plugin_dirs:
            plugins.extend(self._load_directory_plugins(plugin_dir))

        self._loaded_plugins = {p.name: p for p in plugins}
        self._log.info(f"Loaded {len(plugins)} plugins: {[p.name for p in plugins]}")
        return plugins

    def _load_entry_point_plugins(self) -> list[ARESPlugin]:
        """Load plugins registered via package entry points."""
        plugins = []

        def iter_eps():
            """Yield entry points from importlib.metadata, with a
            pkg_resources fallback for older environments."""
            try:
                from importlib.metadata import entry_points

                eps = entry_points(group="ares.plugins")
                return list(eps)
            except Exception:
                pass
            try:
                from pkg_resources import iter_entry_points

                return list(iter_entry_points(group="ares.plugins"))
            except ImportError:
                return []

        for entry_point in iter_eps():
            try:
                plugin_cls = entry_point.load()
                if inspect.ismodule(plugin_cls):
                    # Module-valued entry point: look for a plugin class.
                    plugin_cls = getattr(plugin_cls, "DefaultPlugin", None) or getattr(
                        plugin_cls, "Plugin", None
                    )
                if (
                    plugin_cls is not None
                    and inspect.isclass(plugin_cls)
                    and issubclass(plugin_cls, ARESPlugin)
                ):
                    plugin = plugin_cls()
                    plugins.append(plugin)
                    self._log.debug(f"Loaded entry-point plugin: {plugin.name}")
                else:
                    self._log.warning(
                        f"Entry point '{entry_point.name}' does not expose an ARESPlugin class"
                    )
            except Exception as exc:
                self._log.warning(f"Failed to load plugin '{entry_point.name}': {exc}")

        return plugins

    def _load_directory_plugins(self, plugin_dir: Path) -> list[ARESPlugin]:
        """Load plugins from filesystem directories."""
        plugins = []
        if not plugin_dir.exists():
            return plugins

        for item in plugin_dir.iterdir():
            if item.is_dir() and (item / "__init__.py").exists():
                plugin_name = item.name
                try:
                    # Try to import the plugin
                    spec = importlib.util.spec_from_file_location(
                        f"ares_plugin_{plugin_name}",
                        item / "__init__.py",
                        submodule_search_locations=[item],
                    )
                    if spec and spec.loader:
                        module = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(module)

                        # Find ARESPlugin subclasses in the module
                        for _, obj in inspect.getmembers(module):
                            if (inspect.isclass(obj) and 
                                issubclass(obj, ARESPlugin) and 
                                obj != ARESPlugin):
                                plugin = obj()
                                plugins.append(plugin)
                                self._log.debug(f"Loaded directory plugin: {plugin.name}")
                except Exception as exc:
                    self._log.warning(f"Failed to load plugin from '{item}': {exc}")

        return plugins

    def get_plugin(self, name: str) -> ARESPlugin | None:
        """Get a loaded plugin by name."""
        return self._loaded_plugins.get(name)

    def get_all_plugins(self) -> dict[str, ARESPlugin]:
        """Get all loaded plugins."""
        return self._loaded_plugins.copy()

    def get_tools_from_plugins(self) -> dict[str, Any]:
        """Aggregate all tool registrations from plugins."""
        tools = {}
        for plugin in self._loaded_plugins.values():
            if hasattr(plugin, "register_tools"):
                try:
                    plugin_tools = plugin.register_tools()
                    tools.update(plugin_tools)
                except Exception as exc:
                    self._log.warning(f"Plugin '{plugin.name}' tool registration failed: {exc}")
        return tools

    def get_parsers_from_plugins(self) -> dict[str, Any]:
        """Aggregate all parser registrations from plugins."""
        parsers = {}
        for plugin in self._loaded_plugins.values():
            if hasattr(plugin, "register_parsers"):
                try:
                    plugin_parsers = plugin.register_parsers()
                    parsers.update(plugin_parsers)
                except Exception as exc:
                    self._log.warning(f"Plugin '{plugin.name}' parser registration failed: {exc}")
        return parsers
