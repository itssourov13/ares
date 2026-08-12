"""
Assessment Workflow — Full 16-stage penetration testing pipeline.

Architecture patterns:
- Claude Code: Ask-Plan-Execute-Verify loop for each stage
- OpenHands CodeAct: Execute + analyze pattern
- OpenClaw: Human-in-the-loop before active stages
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from ares.assessment.stages import STAGE_SPECS, AssessmentStages, default_wordlist
from ares.config.settings import Settings
from ares.llm.base import LLMInterface, parse_json_response
from ares.memory.manager import MemoryManager
from ares.models.target import Target
from ares.tools.registry import ToolRegistry
from ares.utils.helpers import ensure_dir, now_iso
from ares.utils.logger import get_logger, get_console


class AssessmentWorkflow:
    """
    Complete 16-stage penetration testing assessment workflow.

    Each stage follows Claude Code's Ask → Execute → Verify pattern:
    1. ASK: AI reasons about why this stage is needed
    2. PLAN: Selects best tool and arguments
    3. EXECUTE: Runs the tool
    4. VERIFY: AI parses and correlates results
    """

    STAGES = list(STAGE_SPECS.keys())
    STAGE_DESCRIPTIONS = {name: spec["description"] for name, spec in STAGE_SPECS.items()}

    def __init__(
        self,
        target: str,
        tool_registry: ToolRegistry,
        llm: LLMInterface,
        model_router: Any,
        memory: MemoryManager,
        settings: Settings,
    ):
        self._log = get_logger("ares.assessment.workflow")
        self._console = get_console()
        self.target = target
        self.tools = tool_registry
        self.llm = llm
        self.router = model_router
        self.memory = memory
        self.settings = settings
        self.findings: list[dict[str, Any]] = []
        self.errors: list[str] = []
        self.state: dict[str, Any] = {"target": target, "findings": {}}
        self.session_id: str = f"assessment_{int(time.time())}"

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def run(self, full: bool = True) -> list[dict[str, Any]]:
        """Execute the assessment workflow."""
        self._console.print(f"\n[bold cyan]Starting assessment of {self.target}[/]\n")

        # Create session
        self.session_id = await self.memory.create_session(self.target, self.session_id)
        started_at = now_iso()
        started_ts = time.time()

        stages = self.STAGES if full else self.STAGES[:6]  # Quick: first 6 stages
        stages_obj = AssessmentStages(self.llm, self.tools)
        wordlist = default_wordlist()

        for stage_idx, stage in enumerate(stages, 1):
            stage_desc = self.STAGE_DESCRIPTIONS.get(stage, stage)

            self._console.print(f"\n[bold cyan]Stage {stage_idx}/{len(stages)}: {stage}[/]")
            self._console.print(f"[dim]{stage_desc}[/]\n")

            # ASK phase: AI reasons about this stage
            plan = await self._reason_stage(stage, stage_desc)

            # Safety gate: confirm aggressive stages unless auto-proceed
            if plan.get("is_aggressive") and self._requires_confirmation():
                from ares.ui.prompts import confirm_exploitation

                if not await confirm_exploitation(f"Stage: {stage} — {stage_desc}"):
                    self._log.info(f"Skipped aggressive stage: {stage}")
                    self._console.print("[yellow]Skipped (requires approval)[/]")
                    continue

            # EXECUTE: run the tools
            stage_started = time.time()
            stage_started_at = now_iso()
            stage_findings: list[dict[str, Any]] = []
            tool_names = plan.get("tools") or []
            if not tool_names:
                # Fall back to the stage's default tool list
                tool_names = [
                    t for t in STAGE_SPECS[stage]["tools"]
                    if self.tools.get(t) and self.tools.get(t).installed
                ]
            executed_tools: list[str] = []
            for tool_name in tool_names:
                executed_tools.append(tool_name)
                result = await self._execute_tool(tool_name, plan.get("args", {}), wordlist)
                if result:
                    stage_findings.extend(result)

            # VERIFY: AI analyzes results
            analysis = await self._analyze_stage_results(stage, stage_findings)
            self.findings.extend(analysis.get("findings", []))
            self.state[f"stage_{stage}"] = {
                "findings": stage_findings,
                "analysis": analysis,
                "started_at": stage_started_at,
                "finished_at": now_iso(),
                "duration": time.time() - stage_started,
                "tools": executed_tools,
            }

            # Store in memory
            await self.memory.log_reasoning(
                self.session_id,
                stage_idx,
                stage,
                plan.get("reasoning", ""),
                json.dumps({"findings_count": len(stage_findings)}),
            )

            # Progress
            pct = (stage_idx / len(stages)) * 100
            self._console.print(
                f"[green]Stage {stage_idx} complete ({pct:.0f}%) | "
                f"{len(stage_findings)} findings[/]"
            )

        # Final correlation + prioritization
        await self._final_correlation()
        await self.memory.close_session(
            self.session_id, "Assessment completed", len(self.findings)
        )
        self._console.print(
            f"\n[bold green]Assessment complete: {len(self.findings)} total findings[/]"
        )
        self._export_results(started_at=started_at, started_ts=started_ts)
        return self.findings

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _requires_confirmation(self) -> bool:
        """Confirm aggressive stages unless auto-proceed or non-interactive."""
        if self.settings.auto_proceed:
            return False
        if not self.settings.execution.require_confirmation:
            return False
        return get_console().is_terminal

    async def _reason_stage(self, stage: str, description: str) -> dict[str, Any]:
        """ASK phase: AI reasons about what to do for this stage."""
        prompt = f"""Plan this penetration testing stage:

STAGE: {stage}
DESCRIPTION: {description}
TARGET: {self.target}
AVAILABLE TOOLS: {json.dumps(self.tools.summary().get('installed_list', []))}

Respond as JSON:
{{
    "tools": ["tool_name"],
    "args": {{}},
    "reasoning": "why these tools and arguments",
    "expected_results": "what we expect to find",
    "is_aggressive": false
}}"""
        response = await self.llm.complete(prompt, temperature=0.2)
        return parse_json_response(
            response,
            {"tools": [], "args": {}, "reasoning": "", "expected_results": "", "is_aggressive": False},
        )

    async def _execute_tool(
        self, tool_name: str, args: dict[str, Any], wordlist: str = ""
    ) -> list[dict[str, Any]]:
        """Execute a single tool and extract findings."""
        tool = self.tools.get(tool_name)
        if not tool or not tool.installed:
            return []

        # Guard: ffuf needs an existing wordlist; fall back if missing.
        if tool_name in ("ffuf", "gobuster", "dirsearch") and "wordlist" not in args:
            if wordlist:
                args = {**args, "wordlist": wordlist}

        try:
            result = await tool.execute(self.target, **args)
        except Exception as exc:
            self._log.warning(f"{tool_name} execution failed: {exc}")
            self.errors.append(f"{tool_name} execution failed: {exc}")
            return []

        if not result.success or not result.stdout:
            self._log.debug(f"{tool_name}: no output (rc={result.return_code})")
            self.errors.append(f"{tool_name}: no output (rc={result.return_code})")
            return []

        # Prefer structured parser output when available.
        parsed = getattr(result, "parsed_data", None)
        parsed_findings: list[dict[str, Any]] = []
        if parsed:
            if isinstance(parsed, list):
                parsed_findings = [
                    p for p in parsed if isinstance(p, dict)
                ]
            elif isinstance(parsed, dict):
                parsed_findings = [parsed]

        # LLM extraction pass for unstructured output.
        findings: list[dict[str, Any]] = []
        if len(parsed_findings) < len(result.stdout.splitlines()):
            prompt = f"""Extract findings from {tool_name} output for {self.target}:

OUTPUT: {result.stdout[:3000]}

Return JSON list of findings:
[{{"title":"","severity":"","evidence":"","type":"","tool":"{tool_name}"}}]"""
            response = await self.llm.complete(prompt, temperature=0.0, max_tokens=1000)
            findings = parse_json_response(response, [])

        # Merge: prefer parser entries, append LLM-only entries (dedup by title).
        seen = {str(f.get("title")) for f in parsed_findings}
        for f in findings:
            if isinstance(f, dict) and str(f.get("title")) not in seen:
                parsed_findings.append(f)
                seen.add(str(f.get("title")))

        for f in parsed_findings:
            f.setdefault("tool", tool_name)
            f.setdefault("target", self.target)
            f.setdefault("severity", "info")
        return parsed_findings

    async def _analyze_stage_results(self, stage: str, findings: list[Any]) -> dict[str, Any]:
        """VERIFY phase: AI analyzes the results."""
        if not findings:
            return {
                "findings": findings,
                "key_observations": [],
                "next_step_hints": [],
                "false_positives_removed": 0,
            }
        prompt = f"""Analyze findings from stage '{stage}' for {self.target}:

FINDINGS: {json.dumps(findings, indent=2)}

Return JSON:
{{"findings": [...], "key_observations": ["..."], "next_step_hints": ["..."], "false_positives_removed": 0}}"""
        response = await self.llm.complete(prompt, temperature=0.1)
        return parse_json_response(response, {"findings": findings})

    async def _final_correlation(self) -> None:
        """Final deduplication and prioritization pass."""
        if not self.findings:
            return
        prompt = f"""Correlate and prioritize these findings for {self.target}:

FINDINGS: {json.dumps(self.findings, indent=2)}

1. Deduplicate (same finding from different tools)
2. Correlate related issues
3. Assign CVSS scores
4. Sort by severity

Return JSON: {{"findings": [...], "critical": 0, "high": 0, "medium": 0, "low": 0}}"""
        response = await self.llm.complete(prompt, temperature=0.1)
        correlated = parse_json_response(response, {"findings": self.findings})
        findings = correlated.get("findings") if isinstance(correlated, dict) else None
        if findings:
            self.findings = findings

        # Deterministic severity ordering as a safety net.
        rank = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
        self.findings.sort(
            key=lambda f: rank.get(str(f.get("severity", "info")).lower(), 0),
            reverse=True,
        )

    def _export_results(self, started_at: str, started_ts: float) -> Path | None:
        """Persist the run as AssessmentResult-shaped JSON for ``ares-report``."""
        stages: list[dict[str, Any]] = []
        for stage_name in STAGE_SPECS:
            data = self.state.get(f"stage_{stage_name}")
            if not isinstance(data, dict):
                continue
            stages.append({
                "name": stage_name,
                "status": "success",
                "started_at": data.get("started_at", ""),
                "finished_at": data.get("finished_at", ""),
                "duration": data.get("duration", 0.0),
                "tool": ", ".join(data.get("tools", [])),
                "command": "",
                "output": "",
                "findings": [
                    f for f in data.get("findings", []) if isinstance(f, dict)
                ],
                "error": "",
            })

        counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
        for finding in self.findings:
            sev = str(finding.get("severity", "info")).lower()
            if sev in counts:
                counts[sev] += 1

        result = {
            "session_id": self.session_id,
            "target": Target(raw=self.target).to_dict(),
            "started_at": started_at,
            "finished_at": now_iso(),
            "duration": max(0.0, time.time() - started_ts),
            "stages": stages,
            "findings": self.findings,
            "summary": (
                f"Assessment of {self.target} completed with "
                f"{len(self.findings)} findings."
            ),
            "errors": self.errors,
            "severity_counts": counts,
        }

        try:
            out_dir = self.settings.reporting.output_dir
            ensure_dir(out_dir)
            output_path = out_dir / f"{self.session_id}.json"
            output_path.write_text(
                json.dumps(result, indent=2, default=str), encoding="utf-8"
            )
        except Exception as exc:  # noqa: BLE001 - export must never break the run
            self._log.warning(f"Result export failed: {exc}")
            return None

        self._log.info(f"Assessment results written to {output_path}")
        self._console.print(f"[dim]Results: {output_path}[/]")
        return output_path



