"""Agent workflow — high-level plan→execute→analyze loop."""

from __future__ import annotations

from typing import Any

from ares.agent.architect import PlanningAgent
from ares.llm.base import LLMInterface
from ares.memory.manager import MemoryManager
from ares.models.finding import Finding
from ares.tools.registry import ToolRegistry
from ares.utils.logger import get_logger


class AgentWorkflow:
    """Orchestrates an agent-driven assessment loop.

    Pattern: plan → execute → analyze → consolidate, with memory-backed
    reasoning logs and stop conditions enforced by the caller.
    """

    def __init__(
        self,
        llm: LLMInterface,
        tools: ToolRegistry,
        memory: MemoryManager | None = None,
        router: Any | None = None,
        max_steps: int = 16,
    ) -> None:
        self._log = get_logger("ares.agent.workflow")
        self.llm = llm
        self.tools = tools
        self.memory = memory
        self.router = router
        self.max_steps = max_steps
        self.findings: list[Finding] = []
        self.planner = PlanningAgent(llm, tools, max_steps=max_steps)

    async def run(
        self, target: str, *, full: bool = False, stop_event: Any | None = None
    ) -> list[Finding]:
        """Execute an assessment against a target and return findings."""
        self.findings = []
        session_id = ""
        if self.memory is not None:
            session_id = await self.memory.create_session(
                target=target, plan_name="agent_workflow"
            )

        plan = await self.planner.create_plan(target, full=full)
        self._log.info(f"Plan: {plan.get('plan_name')} ({len(plan.get('steps', []))} steps)")

        for index, step in enumerate(plan.get("steps", [])):
            if stop_event is not None and stop_event.is_set():
                self._log.info("Stop event set; halting workflow")
                break
            if index >= self.max_steps:
                break

            tool_name = step.get("tool", "")
            tool = self.tools.get(tool_name)
            if tool is None or not tool.installed:
                self._log.debug(f"Skipping unavailable tool: {tool_name}")
                continue

            self._log.info(f"[{index + 1}/{len(plan.get('steps', []))}] {tool_name}")
            try:
                result = await tool.execute(
                    step.get("target_arg") or target,
                    timeout=self._timeout_for(tool_name),
                )
                if result.success and result.has_output:
                    findings = await self._extract_findings(
                        target, tool_name, result.stdout
                    )
                    self.findings.extend(findings)
                    if self.memory is not None and findings:
                        await self.memory.store(
                            content=(
                                f"{tool_name} found {len(findings)} items: "
                                + "; ".join(f.title for f in findings[:5])
                            ),
                            kind="finding",
                            session_id=session_id,
                        )
            except Exception as exc:
                self._log.warning(f"Step failed ({tool_name}): {exc}")

        if self.memory is not None:
            await self.memory.close_session(
                session_id, summary="Agent workflow completed", findings=len(self.findings)
            )

        self.findings = self._dedupe(self.findings)
        return self.findings

    async def _extract_findings(
        self, target: str, tool_name: str, output: str
    ) -> list[Finding]:
        """Convert tool output to findings via the LLM interface."""
        try:
            from ares.parsers import parse_output

            items = parse_output(tool_name, output)
            if items:
                return [
                    Finding(
                        title=item.get("title", f"{tool_name} observation"),
                        severity=item.get("severity", "info"),
                        target=item.get("target") or target,
                        type=item.get("type", "information"),
                        tool=tool_name,
                        evidence=item.get("evidence", "") or output[:500],
                        description=item.get("description", ""),
                        recommendation=item.get("recommendation", ""),
                        confidence=item.get("confidence", "medium"),
                    )
                    for item in items
                ]
        except Exception as exc:
            self._log.debug(f"Parser extraction failed ({tool_name}): {exc}")

        prompt = (
            "Extract findings from tool output for "
            f"target {target}.\n\nTOOL: {tool_name}\n\nOUTPUT:\n{output[:4000]}\n\n"
            "Return JSON list of findings, each with title, severity, "
            "description, recommendation."
        )
        raw = await self.llm.complete(prompt)
        try:
            import json

            items = json.loads(raw)
        except json.JSONDecodeError:
            return []
        if not isinstance(items, list):
            return []

        return [
            Finding(
                title=str(item.get("title", f"{tool_name} observation")),
                severity=str(item.get("severity", "info")),
                target=target,
                type=str(item.get("type", "vulnerability")),
                tool=tool_name,
                description=str(item.get("description", "")),
                recommendation=str(item.get("recommendation", "")),
                evidence=output[:500],
                confidence=str(item.get("confidence", "medium")),
            )
            for item in items
            if isinstance(item, dict) and item.get("title")
        ]

    @staticmethod
    def _timeout_for(tool_name: str) -> int:
        generous = {"nmap", "amass", "nikto", "gobuster", "dirsearch", "ffuf", "sqlmap"}
        return 600 if tool_name in generous else 120

    @staticmethod
    def _dedupe(findings: list[Finding]) -> list[Finding]:
        seen: set[tuple[str, str]] = set()
        unique: list[Finding] = []
        for finding in findings:
            key = (finding.title, finding.target)
            if key not in seen:
                seen.add(key)
                unique.append(finding)
        return unique

