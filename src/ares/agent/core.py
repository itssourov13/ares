"""
AI Agent Core — Hermes-inspired synchronous conversation loop
with Claude Code's Ask-Plan-Execute-Verify workflow pattern.

Architecture Source: Hermes Agent (AIAgent class in run_agent.py)
Pattern Source: Claude Code (Think-Act-Verify loop)
"""

from __future__ import annotations

import asyncio
import json
import time
import traceback
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, AsyncIterator, Callable

from ares.config.settings import Settings
from ares.executors.base import CommandResult
from ares.llm.base import LLMInterface
from ares.memory.manager import MemoryManager
from ares.tools.registry import ToolRegistry
from ares.utils.logger import get_logger, get_console


class AgentState(Enum):
    """States in the agent conversation loop."""
    IDLE = "idle"
    THINKING = "thinking"        # Claude Code: Think phase
    PLANNING = "planning"        # Claude Code: Plan phase  
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    EXECUTING = "executing"      # Claude Code: Execute phase
    VERIFYING = "verifying"      # Claude Code: Verify phase
    REPORTING = "reporting"
    ERROR = "error"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass
class AgentContext:
    """Context for the current agent run."""
    session_id: str = ""
    target: str = ""
    workspace: str = "default"
    state: AgentState = AgentState.IDLE
    reasoning_log: list[dict[str, Any]] = field(default_factory=list)
    current_plan: dict[str, Any] | None = None
    findings: list[dict[str, Any]] = field(default_factory=list)
    start_time: float = 0.0
    iteration_count: int = 0
    max_iterations: int = 50
    interrupt_requested: bool = False


class AgentCore:
    """
    AI Agent Core — the heart of ARES.

    Implements Hermes Agent's synchronous conversation loop pattern:
    - One loop, one internal message format
    - Tool dispatch with retry/fallback
    - Callback-based observability
    - Interruptible execution

    Combined with Claude Code's workflow:
    - Ask (receive task)
    - Plan (analyze + propose)
    - Execute (take action)
    - Verify (check results, loop back on failure)
    """

    def __init__(
        self,
        settings: Settings,
        tool_registry: ToolRegistry,
        llm: LLMInterface,
        memory: MemoryManager,
    ) -> None:
        self._log = get_logger("ares.agent.core")
        self._console = get_console()
        self.settings = settings
        self.tools = tool_registry
        self.llm = llm
        self.memory = memory
        self.context = AgentContext()
        self._callbacks: list[Callable] = []
        self._tool_dispatch_count = 0

    # ------------------------------------------------------------------
    # Main Entry Point — The Agent Loop
    # ------------------------------------------------------------------

    async def run(
        self,
        task: str,
        target: str,
        context: dict[str, Any] | None = None,
    ) -> AgentContext:
        """
        Execute a task through the agent loop.

        Implements the Hermes Agent loop pattern:
        1. Call LLM with current message list + tool schemas
        2. Dispatch tool calls through tool registry
        3. Append results to message list
        4. Iterate until text response or iteration budget exhausted

        Combined with Claude Code's Ask-Plan-Execute-Verify phases.
        """
        self.context = AgentContext(
            session_id=f"ses_{int(time.time())}",
            target=target,
            start_time=time.time(),
            max_iterations=self.settings.llm.max_tokens // 100,
        )

        self._log.info(f"Agent run started | target={target} | task={task[:80]}...")
        self._notify_callbacks("start", task=task, target=target)

        # Phase 1: ASK — Understand the task
        self.context.state = AgentState.THINKING
        task_analysis = await self._analyze_task(task, target, context or {})

        if not task_analysis.get("understood", True):
            self.context.state = AgentState.ERROR
            self._log.error("Failed to understand the task")
            self._notify_callbacks("error", error="Task not understood")
            return self.context

        self._log.reasoning(
            f"Task understood: {task_analysis.get('summary', '')}"
        )

        # Phase 2: PLAN — Create execution plan
        self.context.state = AgentState.PLANNING
        plan = await self._create_plan(task_analysis)

        if not plan.get("steps"):
            self.context.state = AgentState.ERROR
            self._log.error("Failed to create execution plan")
            self._notify_callbacks("error", error="No plan generated")
            return self.context

        self.context.current_plan = plan
        self._log.reasoning(f"Created plan with {len(plan['steps'])} steps")
        self._log.reasoning(self._format_plan(plan))

        # Check for user confirmation if required
        if self.settings.execution.require_confirmation:
            self.context.state = AgentState.AWAITING_CONFIRMATION
            approved = await self._request_confirmation(plan)
            if not approved:
                self.context.state = AgentState.CANCELLED
                self._log.info("Plan rejected by user")
                self._notify_callbacks("cancelled")
                return self.context

        # Phase 3: EXECUTE — Run the plan
        self.context.state = AgentState.EXECUTING

        for step_idx, step in enumerate(plan["steps"]):
            if self.context.interrupt_requested:
                self.context.state = AgentState.CANCELLED
                break

            self._log.info(f"Executing step {step_idx + 1}/{len(plan['steps'])}: {step.get('name', '')}")
            self._notify_callbacks("step_start", step=step, index=step_idx)

            result = await self._execute_step(step, target)

            self.context.findings.extend(result.get("findings", []))
            self.context.reasoning_log.append({
                "step": step_idx,
                "name": step.get("name"),
                "tool": step.get("tool"),
                "result": result.get("summary", ""),
                "duration": result.get("duration", 0),
                "success": result.get("success", False),
            })

            self._notify_callbacks("step_complete", step=step, result=result)

            # Phase 4: VERIFY — Check step result (Claude Code pattern)
            if not result.get("success"):
                self.context.state = AgentState.VERIFYING
                fix_result = await self._attempt_auto_fix(step, result)
                if not fix_result:
                    self._log.warning(f"Step {step_idx + 1} failed, continuing...")

            self.context.iteration_count += 1
            if self.context.iteration_count >= self.context.max_iterations:
                self._log.warning("Max iterations reached, stopping")
                break

        # Compile and store results
        self.context.state = AgentState.REPORTING
        await self._finalize(target)

        self.context.state = AgentState.COMPLETED
        duration = time.time() - self.context.start_time
        self._log.info(
            f"Agent run completed | duration={duration:.1f}s | "
            f"findings={len(self.context.findings)} | "
            f"iterations={self.context.iteration_count}"
        )
        self._notify_callbacks("complete", context=self.context)

        return self.context

    # ------------------------------------------------------------------
    # Phase 1: ASK — Task Analysis
    # ------------------------------------------------------------------

    async def _analyze_task(
        self, task: str, target: str, context: dict[str, Any]
    ) -> dict[str, Any]:
        """Analyze the task to understand what needs to be done."""
        # Check memory for similar past tasks
        similar = await self.memory.search(
            query=f"{task} {target}",
            top_k=3,
        )

        prompt = f"""Analyze this penetration testing task:

TASK: {task}
TARGET: {target}
PREVIOUS CONTEXT: {json.dumps(context, indent=2)}
SIMILAR PAST TASKS: {json.dumps(similar, indent=2)}

Provide a JSON response:
{{
    "understood": true/false,
    "summary": "brief summary of what needs to be done",
    "scope": ["in-scope items"],
    "out_of_scope": ["out-of-scope items"],
    "risk_level": "low/medium/high/critical",
    "estimated_steps": 5,
    "key_concerns": ["potential issues"]
}}"""

        response = await self.llm.complete(prompt, temperature=0.1)
        return self._parse_llm_json(response, {
            "understood": True,
            "summary": task,
            "scope": [target],
            "out_of_scope": [],
            "risk_level": "medium",
            "estimated_steps": 5,
            "key_concerns": [],
        })

    # ------------------------------------------------------------------
    # Phase 2: PLAN — Create Execution Plan
    # ------------------------------------------------------------------

    async def _create_plan(self, task_analysis: dict[str, Any]) -> dict[str, Any]:
        """Create a multi-step execution plan using the AI planner."""
        available_tools = self.tools.summary()
        installed_tools = available_tools.get("installed_list", [])

        prompt = f"""Create a penetration testing execution plan.

CONTEXT: {json.dumps(task_analysis, indent=2)}
AVAILABLE TOOLS: {json.dumps(installed_tools, indent=2)}

Design a step-by-step plan. Each step should use one tool.
For each step, explain WHY this step is needed and WHAT we expect to find.

Respond in JSON:
{{
    "plan_name": "name for this plan",
    "estimated_duration_minutes": 30,
    "steps": [
        {{
            "name": "step name",
            "tool": "tool_name",
            "args": {{"arg1": "value1"}},
            "reasoning": "why this step is needed",
            "expected_result": "what we expect to find",
            "is_aggressive": false,
            "alternatives": ["tool1", "tool2"]
        }}
    ],
    "fallback_strategy": "what to do if steps fail",
    "success_criteria": ["condition1", "condition2"]
}}"""

        response = await self.llm.complete(prompt, temperature=0.2)
        return self._parse_llm_json(response, {
            "plan_name": "Fallback plan",
            "steps": [{"name": "Nmap scan", "tool": "nmap", "args": {}, "reasoning": "Port discovery", "expected_result": "Open ports", "is_aggressive": False, "alternatives": ["naabu"]}],
            "fallback_strategy": "continue",
            "success_criteria": ["completion"],
        })

    # ------------------------------------------------------------------
    # Phase 3: EXECUTE — Run Steps
    # ------------------------------------------------------------------

    async def _execute_step(
        self, step: dict[str, Any], target: str
    ) -> dict[str, Any]:
        """Execute a single plan step using the appropriate tool."""
        tool_name = step.get("tool", "")
        tool = self.tools.get(tool_name)

        if not tool:
            # Fallback: try alternative tools
            for alt in step.get("alternatives", []):
                tool = self.tools.get(alt)
                if tool:
                    self._log.info(f"Falling back to {alt} (primary {tool_name} not available)")
                    break

        if not tool:
            return {
                "success": False,
                "summary": f"Tool '{tool_name}' not available",
                "findings": [],
                "duration": 0,
                "error": f"Tool not found: {tool_name}",
            }

        if not tool.installed:
            return {
                "success": False,
                "summary": f"Tool '{tool_name}' is not installed",
                "findings": [],
                "duration": 0,
                "error": f"Tool not installed: {tool_name}",
            }

        start = time.time()
        try:
            result = await tool.execute(target, **step.get("args", {}))
            duration = time.time() - start

            # Parse findings from tool output
            findings = await self._extract_findings(tool_name, result, target)

            # Store in memory
            await self.memory.store(
                key=f"scan_{tool_name}_{target}_{int(time.time())}",
                data={
                    "tool": tool_name,
                    "target": target,
                    "findings_count": len(findings),
                    "success": result.success,
                    "summary": result.stdout[:500] if result.stdout else "",
                },
                metadata={
                    "type": "scan_result",
                    "tool": tool_name,
                    "target": target,
                    "duration": duration,
                },
            )

            return {
                "success": result.success,
                "summary": f"Found {len(findings)} items" if findings else "No findings",
                "findings": findings,
                "duration": duration,
                "return_code": result.return_code,
                "raw_output": result.stdout[:1000] if result.stdout else "",
            }

        except Exception as exc:
            duration = time.time() - start
            self._log.error(f"Step execution failed: {exc}")
            return {
                "success": False,
                "summary": f"Execution error: {exc}",
                "findings": [],
                "duration": duration,
                "error": str(exc),
            }

    async def _extract_findings(
        self, tool_name: str, result: CommandResult, target: str
    ) -> list[dict[str, Any]]:
        """Extract structured findings from tool output using AI."""
        if not result.stdout or not result.stdout.strip():
            return []

        # Use LLM to extract findings from raw output
        prompt = f"""Extract security findings from this {tool_name} output against {target}.

RAW OUTPUT:
{result.stdout[:3000]}

Extract each finding as JSON:
[
    {{
        "title": "finding title",
        "severity": "critical/high/medium/low/info",
        "evidence": "specific evidence from output",
        "type": "vulnerability/misconfiguration/information",
        "description": "what was found",
        "confidence": "high/medium/low"
    }}
]

Return empty list if no findings. Return ONLY valid JSON."""

        response = await self.llm.complete(prompt, temperature=0.0, max_tokens=2000)
        return self._parse_llm_json(response, [])

    # ------------------------------------------------------------------
    # Phase 4: VERIFY — Auto-Fix (Claude Code pattern)
    # ------------------------------------------------------------------

    async def _attempt_auto_fix(
        self, step: dict[str, Any], result: dict[str, Any]
    ) -> bool:
        """Attempt to recover from a failed step (Claude Code verify loop)."""
        error = result.get("error", "") or result.get("summary", "")
        self._log.reasoning(f"Attempting auto-fix for step '{step.get('name')}': {error[:100]}...")

        prompt = f"""A step failed. Determine if retrying with different parameters would help.

STEP: {json.dumps(step, indent=2)}
ERROR: {error}
OUTPUT: {result.get('raw_output', '')[:500]}

Can this be fixed? If yes, suggest new parameters.
Respond in JSON:
{{
    "can_fix": true/false,
    "fix_type": "retry/modify_params/use_alternative/skip",
    "new_args": {{}},
    "reasoning": "explanation"
}}"""

        response = await self.llm.complete(prompt, temperature=0.0)
        fix = self._parse_llm_json(response, {"can_fix": False})

        if fix.get("can_fix") and fix.get("fix_type") == "modify_params":
            step["args"] = {**step.get("args", {}), **fix.get("new_args", {})}
            retry_result = await self._execute_step(step, self.context.target)
            return retry_result.get("success", False)

        return False

    # ------------------------------------------------------------------
    # Finalization
    # ------------------------------------------------------------------

    async def _finalize(self, target: str) -> None:
        """Finalize the agent run — store results, generate summary."""
        # Store session in memory
        await self.memory.store(
            key=f"session_{self.context.session_id}",
            data={
                "target": target,
                "findings_count": len(self.context.findings),
                "steps_executed": len(self.context.reasoning_log),
                "duration": time.time() - self.context.start_time,
            },
            metadata={
                "type": "session",
                "target": target,
                "session_id": self.context.session_id,
            },
        )

        # Generate AI summary of findings
        if self.context.findings:
            prompt = f"""Summarize these penetration testing findings for {target}:

FINDINGS:
{json.dumps(self.context.findings, indent=2)[:2000]}

Provide a brief executive summary and risk assessment."""
            summary = await self.llm.complete(prompt, temperature=0.3)
            self._log.info(f"Assessment summary:\n{summary}")

    # ------------------------------------------------------------------
    # Confirmation / Interaction
    # ------------------------------------------------------------------

    async def _request_confirmation(self, plan: dict[str, Any]) -> bool:
        """Request user confirmation before executing the plan."""
        from ares.ui.prompts import confirm_plan

        return await confirm_plan(plan)

    def request_interrupt(self) -> None:
        """Request graceful interruption of the current run."""
        self.context.interrupt_requested = True
        self._log.info("Interrupt requested — will stop after current step")

    # ------------------------------------------------------------------
    # Callbacks
    # ------------------------------------------------------------------

    def register_callback(self, callback: Callable) -> None:
        """Register an event callback."""
        self._callbacks.append(callback)

    def _notify_callbacks(self, event: str, **data: Any) -> None:
        """Notify all registered callbacks of an event."""
        for cb in self._callbacks:
            try:
                cb(event, **data)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _parse_llm_json(self, text: str, default: Any) -> Any:
        """Parse JSON from LLM response with error handling."""
        # Strip code fences
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]

        text = text.strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try to find JSON object in text
            import re
            json_match = re.search(r'\{.*\}', text, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group())
                except json.JSONDecodeError:
                    pass
            json_match = re.search(r'\[.*\]', text, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group())
                except json.JSONDecodeError:
                    pass
            return default

    def _format_plan(self, plan: dict[str, Any]) -> str:
        """Format a plan for display."""
        lines = [f"📋 Plan: {plan.get('plan_name', 'Unnamed')}"]
        for i, step in enumerate(plan.get("steps", []), 1):
            aggressive = " ⚠️" if step.get("is_aggressive") else ""
            lines.append(f"  {i}. [{step.get('tool', '?')}]{aggressive} {step.get('name', '?')}")
            lines.append(f"     {step.get('reasoning', '')}")
        return "\n".join(lines)
