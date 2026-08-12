"""Plugin system: entry-point and directory-based discovery."""

from ares.plugins.base import ARESPlugin
from ares.plugins.loader import PluginLoader

__all__ = ["ARESPlugin", "PluginLoader"]

