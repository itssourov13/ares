"""``python -m ares.diagnostics`` — machine-readable environment diagnostics.

Used by the bundled ``ares-diagnostics`` plugin tool. Emits a compact
JSON document describing the runtime environment, tool availability,
and key paths.
"""

from __future__ import annotations

import json
import platform
import shutil
import sys
from pathlib import Path


def collect_diagnostics() -> dict:
    """Collect environment diagnostics without side effects."""
    from ares import VERSION
    from ares.config.defaults import ARES_HOME

    tools = {}
    for name in [
        "nmap",
        "httpx",
        "ffuf",
        "gobuster",
        "dirsearch",
        "nuclei",
        "sqlmap",
        "nikto",
        "wafw00f",
        "whatweb",
        "subfinder",
        "assetfinder",
        "amass",
        "dnsx",
        "katana",
        "gau",
        "waybackurls",
        "naabu",
        "trufflehog",
        "git-dumper",
        "curl",
        "jq",
    ]:
        tools[name] = shutil.which(name) is not None

    return {
        "ares_version": VERSION,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "home": str(ARES_HOME),
        "cwd": str(Path.cwd()),
        "tools": tools,
        "installed_count": sum(1 for v in tools.values() if v),
    }


def main() -> int:
    print(json.dumps(collect_diagnostics(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

