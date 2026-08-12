"""Assessment stages — the 16-stage pipeline as executable graph nodes.

Each stage maps to a :class:`ares.agent.planner.GraphNode` whose
executor runs the appropriate installed tools, parses their output via
:mod:`ares.parsers`, and merges results into the shared
:class:`PlanningState` (LangGraph-style reducers).

Every executor is defensive: tool absence, timeouts, and parse failures
are recorded in ``state.errors``/``state.warnings`` and never abort the
pipeline.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Callable

from ares.parsers import get_parser
from ares.utils.logger import get_logger

# Default wordlists, with fallbacks for minimal installations.
WORDLISTS = [
    "/usr/share/wordlists/dirbuster/directory-list-2.3-medium.txt",
    "/usr/share/wordlists/dirb/common.txt",
    "/usr/share/wordlists/dirbuster/directory-list-lowercase-2.3-small.txt",
    "/usr/share/seclists/Discovery/Web-Content/common.txt",
]

# A stage's preferred tools, in preference order. Only installed tools
# are actually executed.
STAGE_SPECS: dict[str, dict[str, Any]] = {
    "target_validation": {
        "description": "Validate target format, resolve DNS, check reachability",
        "tools": ["httpx", "nmap", "curl"],
        "timeout": 60,
        "aggressive": False,
        "deps": [],
    },
    "technology_fingerprinting": {
        "description": "Identify web technologies, WAF, and server stack",
        "tools": ["whatweb", "wafw00f", "httpx"],
        "timeout": 120,
        "aggressive": False,
        "deps": ["target_validation"],
    },
    "dns_enumeration": {
        "description": "Analyze DNS records, check for zone transfers",
        "tools": ["dnsx", "nmap"],
        "timeout": 120,
        "aggressive": False,
        "deps": ["target_validation"],
    },
    "subdomain_discovery": {
        "description": "Enumerate subdomains via passive and active techniques",
        "tools": ["subfinder", "amass", "assetfinder"],
        "timeout": 180,
        "aggressive": False,
        "deps": ["target_validation"],
    },
    "http_probing": {
        "description": "Probe HTTP services, collect status codes and headers",
        "tools": ["httpx", "nmap"],
        "timeout": 120,
        "aggressive": False,
        "deps": ["target_validation"],
    },
    "port_scanning": {
        "description": "Discover open ports and running service versions",
        "tools": ["nmap", "naabu"],
        "timeout": 600,
        "aggressive": False,
        "deps": ["target_validation"],
    },
    "directory_discovery": {
        "description": "Fuzz for hidden directories, files, and backups",
        "tools": ["ffuf", "gobuster", "dirsearch"],
        "timeout": 300,
        "aggressive": False,
        "deps": ["http_probing"],
    },
    "parameter_discovery": {
        "description": "Discover parameters and fuzzing entry points",
        "tools": ["ffuf", "katana"],
        "timeout": 300,
        "aggressive": False,
        "deps": ["http_probing"],
    },
    "javascript_analysis": {
        "description": "Extract endpoints and secrets from JavaScript files",
        "tools": ["katana", "httpx"],
        "timeout": 300,
        "aggressive": False,
        "deps": ["http_probing"],
    },
    "api_endpoint_discovery": {
        "description": "Discover REST/GraphQL API endpoints",
        "tools": ["katana", "httpx"],
        "timeout": 300,
        "aggressive": False,
        "deps": ["http_probing"],
    },
    "secret_detection": {
        "description": "Scan for leaked credentials, tokens, and keys",
        "tools": ["trufflehog", "gau", "waybackurls"],
        "timeout": 300,
        "aggressive": True,
        "deps": ["target_validation"],
    },
    "configuration_review": {
        "description": "Check for misconfigurations, .git exposure, backups",
        "tools": ["nikto", "curl"],
        "timeout": 300,
        "aggressive": False,
        "deps": ["http_probing"],
    },
    "vulnerability_scanning": {
        "description": "Template-based CVE and vulnerability detection",
        "tools": ["nuclei", "nikto", "sqlmap"],
        "timeout": 600,
        "aggressive": True,
        "deps": ["http_probing"],
    },
    "finding_correlation": {
        "description": "AI-powered deduplication and correlation",
        "tools": [],
        "timeout": 60,
        "aggressive": False,
        "deps": [],
    },
    "risk_prioritization": {
        "description": "CVSS scoring and business impact assessment",
        "tools": [],
        "timeout": 60,
        "aggressive": False,
        "deps": ["finding_correlation"],
    },
    "report_generation": {
        "description": "Generate professional reports in all formats",
        "tools": [],
        "timeout": 60,
        "aggressive": False,
        "deps": ["risk_prioritization"],
    },
}

STAGE_ORDER = [
    "target_validation",
    "technology_fingerprinting",
    "dns_enumeration",
    "subdomain_discovery",
    "http_probing",
    "port_scanning",
    "directory_discovery",
    "parameter_discovery",
    "javascript_analysis",
    "api_endpoint_discovery",
    "secret_detection",
    "configuration_review",
    "vulnerability_scanning",
    "finding_correlation",
    "risk_prioritization",
    "report_generation",
]

_LOGGER = get_logger("ares.assessment.stages")

SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}


class AssessmentStages:
    """Builds and runs the 16 assessment stages as graph nodes."""

    def __init__(self, llm: Any, tools: Any) -> None:
        self.llm = llm
        self.tools = tools
        self.names = list(STAGE_ORDER)

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def all(self) -> list[Any]:
        """Return all stages as :class:`GraphNode` instances.

        The import is deferred to avoid a circular import between
        ``ares.agent.planner`` and this module.
        """
        from ares.agent.planner import GraphNode

        nodes: list[GraphNode] = []
        for name in STAGE_ORDER:
            spec = STAGE_SPECS[name]
            executor = self._executor_for(name)
            nodes.append(
                GraphNode(
                    name=name,
                    executor=executor,
                    description=spec["description"],
                    is_aggressive=spec["aggressive"],
                    dependencies=spec["deps"],
                    timeout=spec["timeout"],
                )
            )
        return nodes

    def _executor_for(self, name: str) -> Callable:
        """Return the async executor for a stage name."""
        async def executor(state: Any) -> Any:
            return await self._run_stage(state, name)
        return executor

    # ------------------------------------------------------------------
    # Stage runner
    # ------------------------------------------------------------------

    async def _run_stage(self, state: Any, name: str) -> Any:
        spec = STAGE_SPECS[name]
        tools = [t for t in spec["tools"] if self.tools.get(t) and self.tools.get(t).installed]

        for tool_name in tools:
            tool = self.tools.get(tool_name)
            try:
                result = await asyncio.wait_for(
                    tool.execute(state.target),
                    timeout=spec["timeout"],
                )
            except asyncio.TimeoutError:
                state.warnings.append(f"{name}/{tool_name}: timed out")
                continue
            except Exception as exc:
                state.errors.append(f"{name}/{tool_name}: {exc}")
                continue

            if not result.success or not result.stdout:
                state.warnings.append(f"{name}/{tool_name}: no output (rc={result.return_code})")
                continue

            entries = get_parser(tool_name).parse(result.stdout).entries or []
            self._merge_entries(state, name, tool_name, entries, result.stdout)

        return state

    # ------------------------------------------------------------------
    # State merge (LangGraph-style reducers)
    # ------------------------------------------------------------------

    def _merge_entries(
        self, state: Any, stage: str, tool_name: str, entries: list[dict[str, Any]], raw: str
    ) -> None:
        for entry in entries:
            entry.setdefault("stage", stage)
            entry.setdefault("tool", tool_name)
            entry.setdefault("target", state.target)
            entry.setdefault("evidence", entry.get("evidence") or raw[:500])

        if stage == "port_scanning":
            for e in entries:
                port = e.get("port")
                if port is not None and not any(p.get("port") == port for p in state.open_ports):
                    state.open_ports.append(e)
        elif stage == "subdomain_discovery":
            for e in entries:
                host = str(e.get("title", "")).replace("Discovered subdomain ", "")
                if host and host not in state.discovered_subdomains:
                    state.discovered_subdomains.append(host)
        elif stage in ("dns_enumeration", "target_validation"):
            state.discovered_hosts.extend(
                h for h in state.discovered_hosts + [e.get("host", "")] if h
            )
        elif stage in (
            "directory_discovery",
            "parameter_discovery",
            "javascript_analysis",
            "api_endpoint_discovery",
        ):
            for e in entries:
                title = str(e.get("title", ""))
                if title and title not in state.endpoints:
                    state.endpoints.append(title)
        elif stage in ("technology_fingerprinting", "http_probing"):
            for e in entries:
                title = str(e.get("title", ""))
                if title:
                    state.technologies.setdefault(tool_name, [])
                    if title not in state.technologies[tool_name]:
                        state.technologies[tool_name].append(title)
        elif stage == "secret_detection":
            state.secrets.extend(entries)
        elif stage in ("configuration_review", "vulnerability_scanning"):
            state.vulnerabilities.extend(entries)
        else:
            # findings correlation/prioritization handled downstream
            state.findings.extend(entries)

    # ------------------------------------------------------------------
    # Terminal stages (no tools)
    # ------------------------------------------------------------------

    async def correlate(self, state: Any) -> Any:
        """Deduplicate and merge vulnerabilities/findings into findings."""
        seen: set[tuple[str, str]] = set()
        combined = list(state.vulnerabilities) + list(state.secrets) + list(state.findings)
        for f in combined:
            if not isinstance(f, dict):
                continue
            key = (str(f.get("title", "")), str(f.get("target", "")))
            if key in seen:
                continue
            seen.add(key)
            state.findings.append(f)
        state.vulnerabilities = []
        return state

    async def prioritize(self, state: Any) -> Any:
        """Sort findings by severity and assign confidence."""
        for f in state.findings:
            sev = str(f.get("severity", "info")).lower()
            f["severity_rank"] = SEVERITY_RANK.get(sev, 0)
        state.findings.sort(key=lambda x: x.get("severity_rank", 0), reverse=True)
        return state


def default_wordlist() -> str:
    """Return the first existing wordlist path, else empty string."""
    for candidate in WORDLISTS:
        if Path(candidate).exists():
            return candidate
    return ""

