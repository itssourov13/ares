"""LLM abstraction layer — provider-agnostic interface.

Architecture Source:
- Hermes Agent: Provider-agnostic agent loop
- Aider: Architect/Editor dual-model routing

This module defines the :class:`LLMInterface` contract consumed by the
agent core, planner, orchestrator and assessment workflow, plus a
deterministic :class:`HeuristicLLM` implementation used when no remote
LLM is configured or reachable. HeuristicLLM keeps the full pipeline
functional offline by generating structured plans from the installed
tool set and extracting findings from raw tool output with pattern
matching.
"""

from __future__ import annotations

import abc
import json
import re
from typing import Any, AsyncIterator, ClassVar


class LLMInterface(abc.ABC):
    """Contract every LLM backend must implement.

    All consumers (agent core, planner, orchestrator, workflow) rely on
    exactly this surface, so backends are interchangeable at runtime.
    """

    #: Provider identifier used in diagnostics and routing decisions.
    provider_name: ClassVar[str] = "unknown"

    @abc.abstractmethod
    async def complete(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
    ) -> str:
        """Return the model's completion for ``prompt``."""
        raise NotImplementedError

    @abc.abstractmethod
    async def complete_json(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        """Return a JSON object response."""
        raise NotImplementedError

    @abc.abstractmethod
    async def stream(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> AsyncIterator[str]:
        """Yield completion tokens as they arrive."""
        raise NotImplementedError


def parse_json_response(text: str, default: Any) -> Any:
    """Parse JSON from an LLM response, tolerating markdown fences."""
    if not text:
        return default
    cleaned = text.strip()
    if "```json" in cleaned:
        cleaned = cleaned.split("```json", 1)[1].split("```", 1)[0]
    elif "```" in cleaned:
        cleaned = cleaned.split("```", 1)[1].split("```", 1)[0]
    cleaned = cleaned.strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    # Fallback: find first JSON array/object in text
    for pattern in (r"\{.*\}", r"\[.*\]"):
        match = re.search(pattern, cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                continue
    return default


# =============================================================================
# Heuristic (offline) LLM
# =============================================================================


def _extract_balanced_array(text: str, label: str = "FINDINGS:") -> str:
    """Return the balanced JSON array text following ``label``, or ``""``.

    Walks brackets with quote/escape awareness so trailing prompt text
    (e.g. a "Return JSON" template containing ``[...]``) is not captured.
    """
    idx = text.find(label)
    if idx == -1:
        return ""
    start = text.find("[", idx)
    if start == -1:
        return ""
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return ""


class HeuristicLLM(LLMInterface):
    """Deterministic offline fallback that emulates LLM JSON workflows.

    Used when ``litellm`` is unavailable or no API key is configured so
    that planning, execution, and finding extraction remain functional.
    Output is derived from the actual prompt content and installed tools
    — it never fabricates results that did not come from tool output.
    """

    # stage name -> candidate tools (in preference order)
    STAGE_TOOLS: dict[str, list[str]] = {
        "target_validation": ["httpx", "curl", "nmap"],
        "technology_fingerprinting": ["whatweb", "wafw00f", "httpx", "nmap"],
        "dns_enumeration": ["dnsx", "nmap", "subfinder"],
        "subdomain_discovery": ["subfinder", "amass", "assetfinder"],
        "http_probing": ["httpx", "nmap"],
        "port_scanning": ["nmap", "naabu"],
        "directory_discovery": ["ffuf", "gobuster", "dirsearch"],
        "parameter_discovery": ["ffuf", "katana"],
        "javascript_analysis": ["katana", "httpx"],
        "api_endpoint_discovery": ["katana", "httpx"],
        "secret_detection": ["trufflehog", "gau", "waybackurls"],
        "configuration_review": ["nikto", "curl", "nmap"],
        "vulnerability_scanning": ["nuclei", "nikto", "sqlmap"],
        "finding_correlation": [],
        "risk_prioritization": [],
        "report_generation": [],
    }

    DEFAULT_STAGE_ARGS: dict[str, dict[str, Any]] = {
        "port_scanning": {"top_ports": 1000, "service_detection": True, "script": ""},
        "subdomain_discovery": {"passive_only": True},
        "directory_discovery": {"wordlist": None, "extensions": "php,html,bak,txt"},
        "vulnerability_scanning": {"severity": "low"},
    }

    provider_name: ClassVar[str] = "heuristic"

    def __init__(self, available_tools: list[str] | None = None) -> None:
        self.available_tools = list(available_tools or [])
        self._log: Any = None

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def complete(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
    ) -> str:
        response = self._dispatch(prompt)
        if isinstance(response, (dict, list)):
            return json.dumps(response)
        return str(response)

    async def complete_json(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        response = self._dispatch(prompt)
        if isinstance(response, dict):
            return response
        return parse_json_response(str(response), {})

    async def stream(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> AsyncIterator[str]:
        response = await self.complete(prompt, system_prompt=system_prompt)
        for token in response.split(" "):
            yield token + " "

    # ------------------------------------------------------------------
    # Intent dispatch
    # ------------------------------------------------------------------

    def _dispatch(self, prompt: str) -> Any:
        p = prompt.strip()
        if "Create a penetration testing execution plan" in p:
            return self._plan(p)
        if "Plan this penetration testing stage" in p:
            return self._plan_stage(p)
        if "Analyze this penetration testing task" in p:
            return self._analyze_task(p)
        if "Extract security findings" in p or "Extract findings from" in p:
            return self._extract_findings(p)
        if "Analyze findings from stage" in p:
            return self._analyze_stage(p)
        if "Correlate and prioritize these findings" in p or "analyze these findings" in p:
            return self._correlate(p)
        if "A step failed" in p:
            return {"can_fix": False, "fix_type": "skip", "new_args": {}, "reasoning": "Offline mode: skipping failed step"}
        if "Summarize these penetration testing findings" in p or "generate an executive summary" in p:
            return self._summary(p)
        return p

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _installed(self, candidates: list[str]) -> list[str]:
        if not self.available_tools:
            return candidates
        return [t for t in candidates if t in self.available_tools]

    def _extract_json_block(self, prompt: str, label: str) -> list[str]:
        """Extract a JSON list value from an AVAILABLE TOOLS line."""
        match = re.search(rf"{label}:\s*(\[.*?\])", prompt, re.DOTALL)
        if not match:
            return []
        try:
            data = json.loads(match.group(1))
            return [str(x) for x in data] if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    def _extract_target(self, prompt: str) -> str:
        match = re.search(r"TARGET:\s*(\S+)", prompt)
        return match.group(1) if match else "target"

    # ------------------------------------------------------------------
    # Intent implementations
    # ------------------------------------------------------------------

    def _plan(self, prompt: str) -> dict[str, Any]:
        available = self._extract_json_block(prompt, "AVAILABLE TOOLS")
        self.available_tools = available or self.available_tools
        target = self._extract_target(prompt)

        stages = ["target_validation", "technology_fingerprinting", "http_probing",
                  "port_scanning", "subdomain_discovery", "vulnerability_scanning"]
        steps: list[dict[str, Any]] = []
        for stage in stages:
            tools = self._installed(self.STAGE_TOOLS.get(stage, []))
            if not tools:
                continue
            steps.append({
                "name": stage.replace("_", " ").title(),
                "tool": tools[0],
                "args": dict(self.DEFAULT_STAGE_ARGS.get(stage, {})),
                "reasoning": f"Automated {stage.replace('_', ' ')} against {target}",
                "expected_result": f"Data for {stage.replace('_', ' ')}",
                "is_aggressive": stage in ("vulnerability_scanning",),
                "alternatives": tools[1:],
            })
        if not steps:
            steps = [{
                "name": "Port scan",
                "tool": "nmap",
                "args": {"top_ports": 1000},
                "reasoning": f"Reconnaissance of {target}",
                "expected_result": "Open ports and services",
                "is_aggressive": False,
                "alternatives": ["naabu"],
            }]
        return {
            "plan_name": f"Standard assessment of {target}",
            "estimated_duration_minutes": 15,
            "steps": steps,
            "fallback_strategy": "skip failed steps and continue",
            "success_criteria": ["completion"],
        }

    def _plan_stage(self, prompt: str) -> dict[str, Any]:
        stage_match = re.search(r"STAGE:\s*(\S+)", prompt)
        stage = stage_match.group(1) if stage_match else ""
        tools = self._installed(self.STAGE_TOOLS.get(stage, []))
        aggressive = stage in ("vulnerability_scanning", "secret_detection")
        return {
            "tools": tools,
            "args": dict(self.DEFAULT_STAGE_ARGS.get(stage, {})),
            "reasoning": f"Heuristic plan for stage '{stage}' using available tools",
            "expected_results": "Structured output from selected tools",
            "is_aggressive": aggressive,
        }

    def _analyze_task(self, prompt: str) -> dict[str, Any]:
        target = self._extract_target(prompt)
        return {
            "understood": True,
            "summary": f"Assess {target} for exposed services, misconfigurations and vulnerabilities",
            "scope": [target],
            "out_of_scope": [],
            "risk_level": "medium",
            "estimated_steps": 6,
            "key_concerns": ["authorized scope only"],
        }

    def _extract_findings(self, prompt: str) -> list[dict[str, Any]]:
        tool_match = re.search(r"(\w+) output", prompt)
        tool = tool_match.group(1) if tool_match else ""
        out_match = re.search(r"OUTPUT:\s*(.*?)(?:\n\n|$)", prompt, re.DOTALL)
        output = out_match.group(1).strip() if out_match else ""
        return _heuristic_findings(tool, output)

    def _analyze_stage(self, prompt: str) -> dict[str, Any]:
        raw = _extract_balanced_array(prompt)
        findings: list[Any] = []
        if raw:
            try:
                findings = json.loads(raw)
            except json.JSONDecodeError:
                findings = []
        return {
            "findings": findings,
            "key_observations": [f["title"] for f in findings if isinstance(f, dict) and f.get("title")],
            "next_step_hints": [],
            "false_positives_removed": 0,
        }

    def _correlate(self, prompt: str) -> dict[str, Any]:
        raw = _extract_balanced_array(prompt)
        findings: list[Any] = []
        if raw:
            try:
                findings = json.loads(raw)
            except json.JSONDecodeError:
                findings = []
        deduped = _dedupe_findings(findings)
        counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
        for f in deduped:
            if isinstance(f, dict):
                sev = str(f.get("severity", "info")).lower()
                counts[sev if sev in counts else "info"] += 1
        return {"findings": deduped, **counts}

    def _summary(self, prompt: str) -> str:
        target = self._extract_target(prompt)
        raw = _extract_balanced_array(prompt)
        count = "N"
        if raw:
            try:
                count = str(len(json.loads(raw)))
            except json.JSONDecodeError:
                pass
        return (
            f"Automated assessment of {target} completed. "
            f"{count} findings were identified and are detailed in the attached report. "
            "Prioritize remediation of high and critical severity items first."
        )


# =============================================================================
# Heuristic finding extraction from raw tool output
# =============================================================================


_NMAP_SERVICE_RE = re.compile(r"^(\d+)/(tcp|udp)\s+(\S+)\s+(.*)$")
_NMAP_VERSION_RE = re.compile(r"^\s*\|?\s*([\w\-\.]+):\s*(.*)$")
_FFUF_STATUS_RE = re.compile(r"Status:\s*(\d+)")
_FFUF_PATH_RE = re.compile(r"^(\S+)\s+\[Status:\s*(\d+)")
_NUCLEI_RE = re.compile(
    r"\[(critical|high|medium|low|info)\]\s*(\S+)\s+(\S+)(?:\s+\[(\w+)\])?"
)
_IP_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


def _dedupe_findings(findings: list[Any]) -> list[Any]:
    """Remove duplicate findings, keying on title when present and on the
    tool/identity fields otherwise so untitled parser output is kept."""
    seen: set[tuple[str, ...]] = set()
    unique: list[Any] = []
    for f in findings:
        if not isinstance(f, dict):
            continue
        title = str(f.get("title", ""))
        if title:
            key = ("t", title, str(f.get("target", "")))
        else:
            key = (
                "i",
                str(f.get("tool", "")),
                str(f.get("type", "")),
                str(f.get("ip", "")),
                str(f.get("host", "")),
                str(f.get("port", "")),
                str(f.get("domain", "")),
                str(f.get("url", "")),
                str(f.get("path", "")),
                str(f.get("protocol", "")),
            )
        if key in seen:
            continue
        seen.add(key)
        unique.append(f)
    return unique


def _heuristic_findings(tool: str, output: str) -> list[dict[str, Any]]:
    """Extract findings from raw tool output without an LLM.

    Only output actually present in ``output`` becomes a finding — this
    fallback never invents data. Returns an empty list when nothing
    matches.
    """
    findings: list[dict[str, Any]] = []
    tool = (tool or "").lower()

    if tool == "nmap":
        for line in output.splitlines():
            line = line.strip()
            m = _NMAP_SERVICE_RE.match(line)
            if m:
                port, proto, service, version = m.groups()
                title = f"Open port {port}/{proto} ({service})"
                findings.append({
                    "title": title,
                    "severity": "info",
                    "evidence": line,
                    "type": "information",
                    "tool": "nmap",
                    "description": f"Service '{service}' is reachable on port {port}/{proto}."
                    + (f" Version: {version.strip()}" if version.strip() else ""),
                    "confidence": "high",
                })

    elif tool in ("httpx", "http"):
        for line in output.splitlines():
            m = re.search(r"\[(\d{3})\]\s*\[(\S+)\]\s*(\S+)", line)
            if m:
                status, title, url = m.groups()
                findings.append({
                    "title": f"HTTP service responds with {status}",
                    "severity": "info",
                    "evidence": line.strip(),
                    "type": "information",
                    "tool": "httpx",
                    "description": f"{url} returned HTTP {status}",
                    "confidence": "high",
                })

    elif tool in ("ffuf", "gobuster", "dirsearch"):
        for line in output.splitlines():
            m = _FFUF_PATH_RE.match(line.strip())
            if m:
                path, status = m.groups()
                findings.append({
                    "title": f"Discovered path {path} (HTTP {status})",
                    "severity": "info",
                    "evidence": line.strip(),
                    "type": "information",
                    "tool": tool,
                    "description": f"Accessible resource discovered at {path}",
                    "confidence": "medium",
                })

    elif tool in ("nuclei",):
        for line in output.splitlines():
            m = _NUCLEI_RE.search(line)
            if m:
                severity, template, host = m.groups()[:3]
                findings.append({
                    "title": f"Template match: {template}",
                    "severity": severity,
                    "evidence": line.strip(),
                    "type": "vulnerability",
                    "tool": "nuclei",
                    "description": f"Nuclei template '{template}' matched {host}",
                    "confidence": "medium",
                })

    elif tool in ("subfinder", "amass", "assetfinder"):
        seen: set[str] = set()
        for line in output.splitlines():
            host = line.strip().lower()
            if not host or host in seen:
                continue
            seen.add(host)
            findings.append({
                "title": f"Discovered subdomain {host}",
                "severity": "info",
                "evidence": host,
                "type": "information",
                "tool": tool,
                "description": "Subdomain discovered during enumeration",
                "confidence": "high",
            })

    elif tool == "sqlmap":
        for line in output.splitlines():
            if "is vulnerable" in line.lower() or "parameter" in line.lower():
                findings.append({
                    "title": f"SQL injection: {line.strip()}",
                    "severity": "high",
                    "evidence": line.strip(),
                    "type": "vulnerability",
                    "tool": "sqlmap",
                    "description": line.strip(),
                    "confidence": "medium",
                })

    elif tool in ("nikto", "whatweb", "wafw00f"):
        for line in output.splitlines():
            line = line.strip()
            if not line or line.startswith("-") or line.startswith("+"):
                continue
            if tool == "wafw00f" and "WAF" in line and ":" in line:
                findings.append({
                    "title": f"WAF detected: {line.split(':', 1)[-1].strip()}",
                    "severity": "info",
                    "evidence": line,
                    "type": "information",
                    "tool": tool,
                    "description": line,
                    "confidence": "medium",
                })
            elif tool == "nikto" and ("OSVDB" in line or "vuln" in line.lower()):
                findings.append({
                    "title": line[:80],
                    "severity": "medium",
                    "evidence": line,
                    "type": "vulnerability",
                    "tool": tool,
                    "description": line,
                    "confidence": "low",
                })

    return findings





