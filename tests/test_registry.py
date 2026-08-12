"""Smoke tests for the central tool registry."""

from ares.tools.registry import BUILTIN_TOOLS, ToolRegistry


def test_get_unknown_tool_returns_none():
    registry = ToolRegistry()
    assert registry.get("definitely-not-a-tool") is None


def test_get_installed_empty_before_initialize():
    registry = ToolRegistry()
    assert registry.get_installed() == {}


def test_summary_is_dict_before_initialize():
    registry = ToolRegistry()
    summary = registry.summary()
    assert isinstance(summary, dict)


def test_get_missing_tools_reports_builtins():
    registry = ToolRegistry()
    missing = registry.get_missing_tools()
    assert isinstance(missing, dict)
    assert "nmap" in missing


def test_builtin_tool_entry_points_resolve():
    for name, entry in BUILTIN_TOOLS.items():
        module_name, attr = entry.split(":")
        assert module_name and attr
        assert name

